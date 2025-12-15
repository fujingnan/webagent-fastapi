"""Shared Playwright browser context pool."""

from __future__ import annotations

import asyncio
import os
import platform
import socket
import subprocess
import time
from dataclasses import dataclass
from typing import AsyncIterator

from playwright.async_api import Browser, BrowserContext, Page, async_playwright, Error

from ..config import get_settings

settings = get_settings()


@dataclass
class BrowserLease:
    """Represents a leased browser context and page."""

    context: BrowserContext
    page: Page
    pool: "PlaywrightContextPool"
    close_context: bool = True
    _released: bool = False

    async def close(self) -> None:
        if self._released:
            return
        try:
            await self.page.close()
        finally:
            if self.close_context:
                await self.context.close()
            self.pool.release()
            self._released = True

    async def __aenter__(self) -> "BrowserLease":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:  # pragma: no cover - contextual cleanup
        await self.close()


class PlaywrightContextPool:
    """Maintains a reusable Chromium browser and hands out isolated contexts."""

    def __init__(self, max_contexts: int) -> None:
        self._max_contexts = max_contexts
        self._semaphore = asyncio.Semaphore(max_contexts)
        # _browser 在普通模式下是 Browser，在持久化模式下是 BrowserContext
        self._browser: Browser | BrowserContext | None = None
        self._playwright = None
        self._cdp_browser: Browser | None = None
        self._cdp_process: subprocess.Popen | None = None
        self._cdp_debug_port: int | None = None
        self._lock = asyncio.Lock()

    async def _ensure_browser(self) -> None:
        """确保浏览器实例可用，支持持久化上下文模式保存登录状态"""
        if self._browser:
            return
        
        async with self._lock:
            # 双重检查锁定
            if self._browser:
                return
            
            # 清理现有资源
            self._browser = None
            if self._cdp_browser is not None:
                try:
                    await self._cdp_browser.close()
                except Exception:
                    pass
                self._cdp_browser = None
            if self._cdp_process is not None and getattr(settings, "playwright_cdp_auto_close_browser", False):
                try:
                    self._cdp_process.terminate()
                except Exception:
                    pass
                self._cdp_process = None

            playwright = await async_playwright().start()
            self._playwright = playwright

            # 优先支持 CDP 模式：参考 crawler-proj，通过系统浏览器 + 调试端口接入
            if getattr(settings, "playwright_use_cdp", False):
                try:
                    await self._start_cdp_browser(playwright)
                    return
                except Exception as e:
                    print(f"CDP 模式启动失败，回退到普通模式: {e}")
                    # 清理失败的 CDP 资源
                    if self._cdp_process:
                        try:
                            self._cdp_process.terminate()
                        except:
                            pass
                        self._cdp_process = None
                    self._cdp_browser = None
                    self._cdp_debug_port = None

            launch_args = [
                "--disable-dev-shm-usage",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process",
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--no-sandbox",
                "--disable-gpu",
                "--enable-features=NetworkService,NetworkServiceInProcess",
                "--dns-server=8.8.8.8,1.1.1.1",
                "--font-render-hinting=none",
                "--disable-font-subpixel-positioning",
            ]

            # 始终使用持久化上下文模式，确保登录状态被保存
            # 即使浏览器被关闭，用户数据目录中的登录状态仍然保留
            self._browser = await playwright.chromium.launch_persistent_context(
                user_data_dir=settings.playwright_user_data_dir,
                headless=settings.playwright_headless,
                args=launch_args,
            )

    async def _start_cdp_browser(self, playwright) -> None:
        """使用 CDP 模式启动/连接系统浏览器，并设置共享 BrowserContext。

        逻辑参考 crawler-proj 中的 CDPBrowserManager：
        - 选择浏览器路径（可配置或自动探测）
        - 启动带 remote-debugging-port 的 Chrome/Edge
        - 等待调试端口就绪后，通过 connect_over_cdp 接入
        - 复用现有上下文，或创建一个新的上下文，并挂到 pool 的 _browser 上
        """
        browser_path = self._resolve_cdp_browser_path()

        # 选择/占用调试端口
        start_port = getattr(settings, "playwright_cdp_debug_port", 9222)
        self._cdp_debug_port = self._find_available_port(start_port)

        # 准备命令行参数（基本沿用 crawler-proj 的 BrowserLauncher 配置）
        args: list[str] = [
            browser_path,
            f"--remote-debugging-port={self._cdp_debug_port}",
            "--remote-debugging-address=127.0.0.1",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--disable-features=TranslateUI",
            "--disable-ipc-flooding-protection",
            "--disable-hang-monitor",
            "--disable-prompt-on-repost",
            "--disable-sync",
            "--disable-web-security",
            "--disable-features=VizDisplayCompositor",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--dns-server=8.8.8.8,1.1.1.1",
            "--font-render-hinting=none",
            "--disable-font-subpixel-positioning",
        ]

        # 无头/有头模式控制（建议在本地调试时关闭 headless 便于人工登录）
        if getattr(settings, "playwright_headless", False):
            args.extend([
                "--headless",
                "--disable-gpu",
            ])
        else:
            args.extend([
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
            ])

        # 使用配置中的用户数据目录，复用登录态
        user_data_dir = getattr(settings, "playwright_user_data_dir", "storage/playwright_user_data")
        if user_data_dir:
            os.makedirs(user_data_dir, exist_ok=True)
            args.append(f"--user-data-dir={os.path.abspath(user_data_dir)}")

        # 启动浏览器进程
        print(f"启动浏览器进程: {' '.join(args)}")
        try:
            # 在Windows上，使用creationflags避免控制台窗口
            if platform.system() == "Windows":
                self._cdp_process = subprocess.Popen(  # type: ignore[assignment]
                    args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,  # type: ignore[attr-defined]
                )
            else:
                self._cdp_process = subprocess.Popen(  # type: ignore[assignment]
                    args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    preexec_fn=os.setsid,
                )
            
            # 等待一小段时间让进程启动
            await asyncio.sleep(1)
            
            # 检查进程是否还在运行
            if self._cdp_process.poll() is not None:
                stdout, stderr = self._cdp_process.communicate()
                error_msg = f"浏览器进程启动失败，退出码: {self._cdp_process.returncode}"
                if stderr:
                    error_msg += f", stderr: {stderr.decode('utf-8', errors='ignore')}"
                if stdout:
                    error_msg += f", stdout: {stdout.decode('utf-8', errors='ignore')}"
                raise RuntimeError(error_msg)
            
            print(f"浏览器进程已启动，PID: {self._cdp_process.pid}")
            
            # 等待额外的时间让浏览器完全启动并打开调试端口
            print("等待浏览器完全启动...")
            await asyncio.sleep(3)
            
        except Exception as e:
            raise RuntimeError(f"启动浏览器进程失败: {e}")

        # 等待 CDP 调试端口就绪
        await self._wait_for_cdp_ready(self._cdp_debug_port)

        # 通过 CDP 连接到浏览器；Playwright 会自动解析 /json/version
        cdp_endpoint = f"http://127.0.0.1:{self._cdp_debug_port}"
        browser = await playwright.chromium.connect_over_cdp(cdp_endpoint)
        self._cdp_browser = browser

        # 复用现有上下文或创建新的上下文，并将其视作共享 BrowserContext
        contexts = browser.contexts
        if contexts:
            context = contexts[0]
        else:
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                accept_downloads=True,
            )

        self._browser = context

    def _resolve_cdp_browser_path(self) -> str:
        """确定要用于 CDP 的浏览器可执行路径。"""
        # 优先使用配置显式指定的路径
        configured_path = getattr(settings, "playwright_cdp_browser_path", None)
        if configured_path:
            if os.path.isfile(configured_path) and os.access(configured_path, os.X_OK):
                return configured_path
            else:
                print(f"警告：配置的浏览器路径不存在或不可执行: {configured_path}")
                raise RuntimeError(f"配置的浏览器路径不存在: {configured_path}")

        candidates = self._detect_browser_paths()
        if not candidates:
            raise RuntimeError(
                "未找到可用的 Chrome/Edge 浏览器，请在配置中设置 PLAYWRIGHT_CDP_BROWSER_PATH"
            )
        
        print(f"使用浏览器路径: {candidates[0]}")
        return candidates[0]

    def _detect_browser_paths(self) -> list[str]:
        """参考 crawler-proj 的 BrowserLauncher，按系统猜测浏览器安装路径。"""
        system = platform.system()
        paths: list[str] = []

        if system == "Windows":
            possible_paths = [
                os.path.expandvars(r"%PROGRAMFILES%\\Google\\Chrome\\Application\\chrome.exe"),
                os.path.expandvars(r"%PROGRAMFILES(X86)%\\Google\\Chrome\\Application\\chrome.exe"),
                os.path.expandvars(r"%LOCALAPPDATA%\\Google\\Chrome\\Application\\chrome.exe"),
                os.path.expandvars(r"%PROGRAMFILES%\\Microsoft\\Edge\\Application\\msedge.exe"),
                os.path.expandvars(r"%PROGRAMFILES(X86)%\\Microsoft\\Edge\\Application\\msedge.exe"),
            ]
        elif system == "Darwin":
            possible_paths = [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            ]
        else:
            # Linux 等其他系统
            possible_paths = [
                "/usr/bin/google-chrome",
                "/usr/bin/google-chrome-stable",
                "/usr/bin/google-chrome-beta",
                "/usr/bin/google-chrome-unstable",
                "/usr/bin/chromium-browser",
                "/usr/bin/chromium",
                "/snap/bin/chromium",
                "/usr/bin/microsoft-edge",
                "/usr/bin/microsoft-edge-stable",
            ]

        for path in possible_paths:
            if os.path.isfile(path) and os.access(path, os.X_OK):
                paths.append(path)

        return paths

    def _find_available_port(self, start_port: int) -> int:
        """从给定起始端口开始，寻找一个可用端口。"""
        port = start_port
        while port < start_port + 100:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                try:
                    s.bind(("127.0.0.1", port))
                    return port
                except OSError:
                    port += 1
        raise RuntimeError(f"无法找到可用的调试端口（尝试范围 {start_port}-{port - 1}）")

    async def _wait_for_cdp_ready(self, debug_port: int | None, timeout: float = 30.0) -> None:
        """等待 CDP 调试端口可访问。"""
        if debug_port is None:
            raise RuntimeError("CDP 调试端口未设置")

        print(f"等待 CDP 端口 {debug_port} 就绪，超时时间: {timeout} 秒")
        start_time = time.monotonic()
        attempt = 0
        
        while time.monotonic() - start_time < timeout:
            attempt += 1
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(1.0)
                    result = s.connect_ex(("127.0.0.1", debug_port))
                    if result == 0:
                        print(f"CDP 端口 {debug_port} 在第 {attempt} 次尝试后成功连接")
                        return
                    else:
                        print(f"第 {attempt} 次尝试连接 CDP 端口 {debug_port} 失败，错误码: {result}")
            except OSError as e:
                print(f"第 {attempt} 次尝试连接 CDP 端口 {debug_port} 时发生 OSError: {e}")

            await asyncio.sleep(0.5)

        elapsed = time.monotonic() - start_time
        raise RuntimeError(f"浏览器在 {elapsed:.1f} 秒内未能在端口 {debug_port} 上就绪（尝试了 {attempt} 次）")

    async def acquire(self) -> BrowserLease:
        """Acquire a fresh browser context + page pair."""

        await self._semaphore.acquire()
        try:
            await self._ensure_browser()
            assert self._browser is not None  # for type checkers

            try:
                # 持久化模式下 _browser 本身就是 BrowserContext；否则是 Browser
                if isinstance(self._browser, BrowserContext):
                    context = self._browser
                    page = await context.new_page()
                    close_context = False
                else:
                    context = await self._browser.new_context(
                        viewport={"width": 1920, "height": 1080},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                        accept_downloads=True,
                        java_script_enabled=True,
                        ignore_https_errors=True,
                    )
                    page = await context.new_page()
                    close_context = True
            except Error as exc:
                # 如果浏览器或上下文被外部关闭（例如用户关闭窗口），尝试重建一次
                if "has been closed" not in str(exc):
                    raise

                # 清理 CDP 相关资源，避免占用旧端口/进程
                self._browser = None
                if self._cdp_browser is not None:
                    try:
                        await self._cdp_browser.close()
                    except Exception:
                        pass
                    self._cdp_browser = None
                if self._cdp_process is not None and getattr(settings, "playwright_cdp_auto_close_browser", False):
                    try:
                        self._cdp_process.terminate()
                    except Exception:
                        pass
                    self._cdp_process = None

                await self._ensure_browser()
                assert self._browser is not None

                if isinstance(self._browser, BrowserContext):
                    context = self._browser
                    page = await context.new_page()
                    close_context = False
                else:
                    context = await self._browser.new_context(
                        viewport={"width": 1920, "height": 1080},
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
                        accept_downloads=True,
                        java_script_enabled=True,
                        ignore_https_errors=True,
                    )
                    page = await context.new_page()
                    close_context = True

            # 增加页面导航超时时间，特别是针对抖音等复杂网站
            page.set_default_navigation_timeout(60000)
            # 增加页面等待函数超时时间
            page.set_default_timeout(60000)
            return BrowserLease(context=context, page=page, pool=self, close_context=close_context)
        except Exception:
            # 如果在创建页面前失败，归还信号量，避免泄漏
            self._semaphore.release()
            raise

    def release(self) -> None:
        """Release a permit back to the pool."""

        self._semaphore.release()

    async def shutdown(self) -> None:
        """Close browser resources gracefully."""

        if self._browser:
            # Browser 和 BrowserContext 都有 close 方法，这里统一处理
            await self._browser.close()
            self._browser = None

        if self._cdp_browser is not None:
            try:
                await self._cdp_browser.close()
            except Exception:
                pass
            self._cdp_browser = None

        if self._cdp_process is not None and getattr(settings, "playwright_cdp_auto_close_browser", True):
            try:
                self._cdp_process.terminate()
            except Exception:
                pass
            self._cdp_process = None

        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

    async def __aenter__(self) -> "PlaywrightContextPool":  # pragma: no cover - helper
        await self._ensure_browser()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:  # pragma: no cover - helper
        await self.shutdown()


def get_browser_pool() -> PlaywrightContextPool:
    """Return a singleton-like pool instance."""

    # simple module-level cache
    global _browser_pool
    try:
        return _browser_pool
    except NameError:
        _browser_pool = PlaywrightContextPool(settings.playwright_max_contexts)
        return _browser_pool


browser_pool = get_browser_pool()
