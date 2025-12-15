"""Asynchronous Playwright crawler implementation."""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
from collections import deque
from dataclasses import dataclass, field
from typing import Deque
from urllib.parse import urljoin, urlparse

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout
from redis import asyncio as aioredis
from sqlalchemy import update

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.models import CrawlTask, FunctionalPath, Page, PageType, Site
from app.services.log_stream import task_log_stream
from app.services.mcp_client import mcp_client
from app.services.page_classifier import classify_page_type
from app.services.playwright_pool import BrowserLease, browser_pool
from app.services.vector_store import get_vector_store  # ✅ 修改：仅导入函数

logger = logging.getLogger(__name__)
settings = get_settings()
redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)

# 轻量 HTML 压缩：去掉脚本/style 区块以及常见的 data-* 属性，降低存储成本
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*?>[\s\S]*?</\\1>", re.IGNORECASE)
_DATA_ATTR_RE = re.compile(r"\sdata-[a-zA-Z0-9_-]+=([\"])[^\"]*\\1|\sdata-[a-zA-Z0-9_-]+=('[^']*')")


def _compact_html(html: str | None) -> str | None:
    if not html:
        return html
    compacted = _SCRIPT_STYLE_RE.sub("", html)
    compacted = _DATA_ATTR_RE.sub("", compacted)
    return compacted


@dataclass(slots=True)
class CrawlNode:
    url: str
    depth: int
    action_path: list[str] = field(default_factory=list)
    referer: str | None = None
    third_party_hops: int = 0


@dataclass(slots=True)
class CrawlConfig:
    site_id: int
    start_url: str
    depth_limit: int
    max_pages: int
    third_party_max_depth: int
    allowed_third_party: set[str]
    require_login_first: bool = False
    skip_login: bool = False


@dataclass(slots=True)
class CrawlResult:
    site_id: int
    pages_processed: int
    paths_discovered: int
    status: str
    message: str | None = None

    def to_dict(self) -> dict[str, str | int | None]:
        return {
            "site_id": self.site_id,
            "pages_processed": self.pages_processed,
            "paths_discovered": self.paths_discovered,
            "status": self.status,
            "message": self.message,
        }


class LoginPause(Exception):
    """Raised when crawl must wait for user login."""


class CrawlCancelled(Exception):
    """Raised when a cancellation signal is received."""


class WebCrawler:
    """Controls the breadth-first exploration process."""

    ACTION_SELECTOR = (
        "a[href], button, [role=button], input[type=button], input[type=submit],"
        " .btn, [data-action]"
    )
    SOCIAL_KEYWORDS = {"share", "微博", "twitter", "facebook", "广告", "sponsor"}
    LOGIN_BUTTON_KEYWORDS = (
        "登录",
        "login",
        "log in",
        "sign in",
        "signin",
        "账号登录",
        "帐号登录",
    )

    LOGOUT_BUTTON_KEYWORDS = (
        "logout",
        "log out",
        "sign out",
        "退出登录",
        "退出 登陆",
        "退出",
        "登出",
        "sign off",)

    def __init__(self, task_id: str, config: CrawlConfig) -> None:
        self.task_id = task_id
        self.config = config
        self.primary_domain = urlparse(config.start_url).netloc
        self.queue: Deque[CrawlNode] = deque([CrawlNode(url=config.start_url, depth=0)])
        self.visited: set[str] = set()
        self.pages_processed = 0
        self.paths_discovered = 0
        self.cancel_key = f"task:{self.task_id}:cancelled"
        self.login_key = f"task:{self.task_id}:login_status"
        self.login_completed = False
        self._login_waiting = False
        self.require_login_first = config.require_login_first
        self.skip_login = config.skip_login

    async def run(self) -> CrawlResult:
        status = "completed"
        message = None
        try:
            async with AsyncSessionLocal() as session:
                await self._update_site_status(session, "running")
                await self._update_task_status(session, "running")
                await self._crawl_loop(session)
        except LoginPause:
            status = "paused"
            message = "等待用户登录"
        except CrawlCancelled:
            status = "cancelled"
            message = "任务被手动取消"
        except Exception as exc:  # pragma: no cover - defensive logging
            status = "failed"
            message = str(exc)
            logger.exception("Crawler crashed: %s", exc)
            raise
        finally:
            async with AsyncSessionLocal() as session:
                await self._update_site_status(session, status)
                await self._update_task_status(session, status, message)

        await task_log_stream.publish_async(
            self.task_id,
            {"type": "finished", "status": status, "message": message},
        )
        return CrawlResult(
            site_id=self.config.site_id,
            pages_processed=self.pages_processed,
            paths_discovered=self.paths_discovered,
            status=status,
            message=message,
        )

    async def _crawl_loop(self, session) -> None:
        # 如果配置了“先登录”且没有选择跳过登录，则在正式 BFS 前尝试一次预登录
        if self.require_login_first and not self.skip_login and not self.login_completed:
            await self._perform_initial_login_if_possible()

        while self.queue and self.pages_processed < self.config.max_pages:
            await self._ensure_not_cancelled()
            node = self.queue.popleft()
            if node.url in self.visited:
                continue
            self.visited.add(node.url)
            await self._emit_log("navigate", {"url": node.url, "depth": node.depth})
            try:
                actions, page_type = await self._process_page(node, session)
            except LoginPause:
                raise
            except CrawlCancelled:
                raise
            except Exception as exc:
                logger.error("Error while processing page %s: %s", node.url, exc, exc_info=True)
                await self._emit_log(
                    "page_error", {"url": node.url, "error": str(exc)}
                )
                continue

            self.pages_processed += 1
            # 媒体流和明显第三方页面不再向下扩展；
            # 当配置为 skip_login 时，登录页也视为终止节点
            if page_type in {PageType.CONTENT_STREAM, PageType.THIRD_PARTY} or (
                    self.skip_login and page_type == PageType.LOGIN
            ):
                continue

            # 不再限制每页只取前 20 个动作，按去重后的全部可点击入口扩展队列
            for action in actions:
                if not action.get("href"):
                    continue
                label = action.get("label") or action.get("text") or "action"
                label_lower = str(label).strip().lower()
                # “退出/Logout”等按钮只记录路径，不自动点击，避免把刚登录成功的会话登出
                if any(kw in label_lower for kw in self.LOGOUT_BUTTON_KEYWORDS):
                    continue
                normalized = self._normalize_url(node.url, action["href"])
                if not normalized or normalized in self.visited:
                    continue
                new_depth = node.depth + 1
                if new_depth > self.config.depth_limit:
                    continue
                domain = urlparse(normalized).netloc
                third_party_hops = node.third_party_hops
                if domain != self.primary_domain:
                    if domain not in self.config.allowed_third_party:
                        third_party_hops += 1
                        if third_party_hops > self.config.third_party_max_depth:
                            continue
                self.queue.append(
                    CrawlNode(
                        url=normalized,
                        depth=new_depth,
                        action_path=node.action_path + [label],
                        referer=node.url,
                        third_party_hops=third_party_hops,
                    )
                )

    async def _process_page(self, node: CrawlNode, session) -> tuple[list[dict], PageType]:
        """使用 Playwright 抓取单个页面、处理登录态并写入数据库与向量库。

        登录相关说明：
        - 如果当前页面被识别为登录/验证码页（PageType.LOGIN），会通过 Redis + WebSocket
          通知前端弹出登录提示。
        - 用户在 Playwright 打开的浏览器窗口中完成登录后，在前端点击“我已完成登录”，
          后端收到 token 后继续执行当前页面的解析。
        - 为了确保登录态生效，这里会在登录完成后用同一个 BrowserContext 重新打开当前 URL，
          并重新抓取内容和可点击入口。
        """
        async with await browser_pool.acquire() as lease:
            await self._ensure_not_cancelled()

            # 第一次打开页面（可能是未登录态）
            await self._goto_with_retry(lease, node.url)
            title = await lease.page.title()
            raw_text = await lease.page.inner_text("body")
            html = await lease.page.content()

            domain = urlparse(node.url).netloc
            is_douyin_domain = "douyin.com" in domain
            actions = await self._extract_actions_from_page(
                lease.page,
                is_douyin=is_douyin_domain,
            )

            snippet = raw_text[:800]
            page_type = classify_page_type(node.url, title, snippet, html[:2000])

            # 非主域名且不在白名单内的域统一视作三方域
            if domain != self.primary_domain and domain not in self.config.allowed_third_party:
                page_type = PageType.THIRD_PARTY

            # 登录/验证码页处理逻辑
            if page_type == PageType.LOGIN:
                # 当任务配置为跳过登录时，不触发登录流程，仅记录当前登录页并终止从该页继续扩展
                if self.skip_login:
                    await task_log_stream.publish_async(
                        self.task_id,
                        {
                            "type": "login_skipped",
                            "message": "检测到登录页，根据任务配置已跳过登录，仅记录该页面内容",
                            "url": node.url,
                        },
                    )
                elif self.login_completed:
                    await task_log_stream.publish_async(
                        self.task_id,
                        {
                            "type": "info",
                            "message": "Encountered login gate again but login already confirmed, skipping prompt",
                            "url": node.url,
                        },
                    )
                else:
                    logger.info("Login gate detected at %s, waiting for user login", node.url)
                    await self._handle_login(node)
                    logger.info(
                        "Login completed signal received for task %s, reloading page %s",
                        self.task_id,
                        node.url,
                    )

                    # 使用同一个 BrowserContext 重新打开当前 URL，以复用登录态
                    await self._goto_with_retry(lease, node.url)
                    title = await lease.page.title()
                    raw_text = await lease.page.inner_text("body")
                    html = await lease.page.content()

                    domain = urlparse(node.url).netloc
                    is_douyin_domain = "douyin.com" in domain
                    actions = await self._extract_actions_from_page(
                        lease.page,
                        is_douyin=is_douyin_domain,
                    )

                    snippet = raw_text[:800]
                    page_type = classify_page_type(node.url, title, snippet, html[:2000])

                    if domain != self.primary_domain and domain not in self.config.allowed_third_party:
                        page_type = PageType.THIRD_PARTY

        # ==== 以下逻辑不再依赖 Playwright page/context，可以在浏览器释放后执行 ====
        try:
            summary = await mcp_client.summarize_page(node.url, raw_text)
        except RuntimeError as e:
            error_text = str(e)
            if (
                    "OPENAI_API_KEY 未配置" in error_text
                    or "OPENROUTER_API_KEY 未配置" in error_text
                    or "VLLM_ENDPOINT 未配置" in error_text
                    or "OPENAI_API_KEY 和 OPENROUTER_API_KEY 均未配置" in error_text
            ):
                # 使用简单的文本摘要作为后备方案
                summary = raw_text[:200] + "..." if len(raw_text) > 200 else raw_text
                logger.warning("未配置大模型服务，使用简单文本摘要: %s", e)
                await task_log_stream.log_async(
                    self.task_id,
                    "WARNING",
                    f"未配置大模型服务，使用简单文本摘要: {e}",
                    url=node.url,
                )
            else:
                logger.error("页面摘要生成失败: %s", e)
                await task_log_stream.log_async(
                    self.task_id,
                    "ERROR",
                    f"页面摘要生成失败: {e}",
                    url=node.url,
                )
                raise

        page_record = await self._persist_page(
            session,
            node,
            title,
            summary,
            raw_text,
            html,
            page_type,
        )

        # ✅ 在函数内部获取 vector_store 实例（单例，线程安全）
        try:
            vs = get_vector_store()
            await asyncio.to_thread(
                vs.upsert_page,
                page_record.id,
                self.config.site_id,
                raw_text,
            )
            await self._emit_log(
                "vector",
                {
                    "message": f"Successfully upserted page {page_record.id} to vector store",
                    "page_id": page_record.id,
                },
            )
        except Exception as e:
            error_msg = f"Failed to upsert page {page_record.id} to vector store: {e}"
            logger.error(error_msg)
            await self._emit_log(
                "error",
                {
                    "message": error_msg,
                    "page_id": page_record.id,
                    "error_type": "vector_store_error",
                },
            )
            # 不重新抛出异常，继续处理其他页面，但记录错误以便后续分析

        await self._persist_paths(session, page_record.id, node, actions)
        return actions, page_type

    async def _perform_initial_login_if_possible(self) -> None:
        """在正式 BFS 前，根据 require_login_first 开关尝试一次“先登录”。

        - 如果起始 URL 本身已被识别为登录/验证码页，则直接进入统一的登录等待流程；
        - 否则在首页上尝试点击“登录”相关按钮或链接以唤起登录页/登录弹窗；
        - 找不到合适的登录入口时不会报错，而是记录一条提示日志并按未登录状态继续。
        """
        async with await browser_pool.acquire() as lease:
            await self._ensure_not_cancelled()
            await self._goto_with_retry(lease, self.config.start_url)

            title = await lease.page.title()
            raw_text = await lease.page.inner_text("body")
            html = await lease.page.content()

            snippet = raw_text[:800]
            page_type = classify_page_type(
                self.config.start_url,
                title,
                snippet,
                html[:2000],
            )

            domain = urlparse(self.config.start_url).netloc
            if domain != self.primary_domain and domain not in self.config.allowed_third_party:
                page_type = PageType.THIRD_PARTY

            current_url = lease.page.url
            node = CrawlNode(url=current_url, depth=0)

            # 如果当前页已经是登录/验证码页，则直接进入登录流程
            if page_type == PageType.LOGIN:
                logger.info(
                    "require_login_first is enabled and start_url %s is a login page, waiting for user login first",
                    current_url,
                )
                await self._handle_login(node)
                return

            # 否则尝试在首页上寻找“登录”入口
            clicked = await self._click_login_entry(lease)
            if clicked:
                # 点击成功后给用户一个提示，让其在打开的登录界面中完成登录
                await lease.page.wait_for_timeout(500)
                login_url = lease.page.url
                logger.info(
                    "Clicked login entry on %s, current URL after click: %s",
                    current_url,
                    login_url,
                )
                await task_log_stream.publish_async(
                    self.task_id,
                    {
                        "type": "info",
                        "message": "已根据任务配置自动点击登录入口，请在打开的登录页中完成登录",
                        "url": login_url,
                    },
                )
                await self._handle_login(CrawlNode(url=login_url, depth=0))
                return

            # 未能自动找到明显的登录按钮时，仍然保持当前页面打开，让用户手动完成登录
            await task_log_stream.publish_async(
                self.task_id,
                {
                    "type": "info",
                    "message": "require_login_first 已启用，但未在首页找到明显的登录入口，请在当前页面手动完成登录后点击“我已完成登录”继续",
                    "url": current_url,
                },
            )
            await self._handle_login(node)

    async def _click_login_entry(self, lease: BrowserLease) -> bool:
        """在当前页面上尝试寻找并点击“登录”相关按钮或链接。"""
        try:
            clicked = await lease.page.evaluate(
                """
                (keywords) => {
                    const selector = "a[href], button, [role=button], input[type=button], input[type=submit], .btn, [data-action]";
                    const elements = Array.from(document.querySelectorAll(selector));
                    const lowerKeywords = keywords.map((k) => k.toLowerCase());
                    for (const el of elements) {
                        const text = (el.innerText || el.value || el.getAttribute("aria-label") || "").trim().toLowerCase();
                        const href = (el.getAttribute("href") || el.getAttribute("data-href") || "").toLowerCase();
                        const haystack = (text + " " + href).trim();
                        if (!haystack) {
                            continue;
                        }
                        if (lowerKeywords.some((k) => haystack.includes(k))) {
                            try {
                                el.scrollIntoView({ behavior: "instant", block: "center", inline: "center" });
                            } catch (e) {}
                            el.click();
                            return true;
                        }
                    }
                    return false;
                }
                """,
                list(self.LOGIN_BUTTON_KEYWORDS),
            )
            return bool(clicked)
        except Exception as exc:  # pragma: no cover - 容错处理
            logger.warning("Auto click login entry failed: %s", exc, exc_info=True)
            return False

    async def _goto_with_retry(self, lease: BrowserLease, url: str) -> None:
        """页面导航并带有限次重试。

        - 使用 `domcontentloaded` 作为统一等待条件，兼容长连接站点
        - 首次加载后额外等待 1.5s，给 SPA 框架挂载主要内容与按钮
        - 捕获 `PlaywrightTimeout/PlaywrightError` 并最多重试 3 次
        - 每次失败会通过日志流发布 `retry` 事件（包含 attempt 与错误）
        """
        for attempt in range(3):
            try:
                # 统一使用 domcontentloaded，避免部分站点因长连接导致 networkidle 超时
                await lease.page.goto(url, wait_until="domcontentloaded")
                # 给 SPA 一点额外时间挂载主要内容和按钮
                await lease.page.wait_for_timeout(1500)
                return
            except (PlaywrightTimeout, PlaywrightError) as e:
                if attempt == 2:
                    raise
                await lease.page.wait_for_timeout(1000)
                await self._emit_log("retry", {"url": url, "attempt": attempt + 1, "error": str(e)})

    async def _extract_actions_from_page(self, playwright_page, *, is_douyin: bool = False) -> list[dict]:
        """从当前页面抽取可操作元素（按钮/链接/输入等）。

        - 生成每个元素的 `label/text/xpath/href/tag` 信息
        - 过滤过长的 label（>80）与社交分享类元素，避免噪声
        - 对抖音页面（`is_douyin=True`）在缺少文本时允许用 `href` 生成短标签
        - 返回清洗后的动作列表，用于持久化与 BFS 队列扩展
        """
        elements = await playwright_page.eval_on_selector_all(
            self.ACTION_SELECTOR,
            """
            (elements) => {
                const getXPath = (el) => {
                    if (el.id) {
                        return `//*[@id='${el.id}']`;
                    }
                    const parts = [];
                    while (el && el.nodeType === 1) {
                        let index = 1;
                        let sibling = el.previousSibling;
                        while (sibling) {
                            if (sibling.nodeType === 1 && sibling.nodeName === el.nodeName) {
                                index += 1;
                            }
                            sibling = sibling.previousSibling;
                        }
                        parts.unshift(`${el.nodeName.toLowerCase()}[${index}]`);
                        el = el.parentNode;
                    }
                    return '/' + parts.join('/');
                };

                return elements.map((el) => ({
                    text: (el.innerText || el.value || '').trim(),
                    label: (el.getAttribute('aria-label') || '').trim(),
                    href: el.href || el.getAttribute('data-href') || el.getAttribute('onclick'),
                    tag: el.tagName.toLowerCase(),
                    xpath: getXPath(el),
                }));
            }
            """,
        )
        actions: list[dict] = []
        for element in elements:
            label = element.get("text") or element.get("label")

            if not label:
                # 对 Douyin 放宽限制：允许使用 href 生成简短 label，尽量挖出更多可点击入口
                if is_douyin and element.get("href"):
                    href_value = str(element.get("href"))
                    # 只取路径或末尾 30 个字符，避免 label 过长难以阅读
                    label = href_value.split("?")[0][-30:] or href_value[-30:]
                else:
                    continue

            label_str = str(label).strip()
            if not label_str:
                continue

            # 如果 label 已经长到像一整段文章内容，则把它视为内容卡片而非功能按钮
            # 这类元素不会作为功能路径，也不会用于后续 BFS 点击
            MAX_LABEL_LENGTH = 80
            if len(label_str) > MAX_LABEL_LENGTH:
                continue

            if label_str.lower() in self.SOCIAL_KEYWORDS:
                continue

            element["label"] = label_str
            actions.append(element)

        return actions

    async def _persist_page(
            self,
            session,
            node: CrawlNode,
            title: str | None,
            summary: str,
            raw_text: str,
            html: str,
            page_type: PageType,
    ) -> Page:
        compact_html = _compact_html(html)
        page = Page(
            site_id=self.config.site_id,
            url=node.url,
            depth=node.depth,
            title=title,
            summary=summary,
            raw_text=raw_text[:20000],
            html=(compact_html or "")[:200000],  # 轻量压缩后再截断
            page_type=page_type,
        )
        session.add(page)
        await session.flush()
        await session.commit()
        return page

    async def _persist_paths(self, session, page_id: int, node: CrawlNode, actions: list[dict]) -> None:
        """持久化当前页上所有可识别的动作路径。

        为避免 MySQL `VARCHAR(255)` 上的超长文本错误：
        - 对 `action_label` 做长度截断（最长 200 字符，结尾追加省略号）；
        - 同步使用截断后的 label 作为 `action_path` 的最后一步，避免 JSON 过大。
        """
        for action in actions:
            # 这里强制优先使用在 _extract_actions_from_page 中已经清洗过的 label，
            # 确保功能路径只由按钮文案组成，而不会混入页面标题等其它内容。
            raw_label = action.get("label") or action.get("text")
            if not raw_label:
                continue

            label_str = str(raw_label).strip()
            if not label_str:
                continue

            # 防止超出数据库字段长度：最长 200 字符，多余部分使用省略号截断
            if len(label_str) > 200:
                label = label_str[:197] + "..."
            else:
                label = label_str

            path = FunctionalPath(
                site_id=self.config.site_id,
                page_id=page_id,
                action_path=node.action_path + [label],
                action_label=label,
                xpath=action.get("xpath"),
                meta_data={"href": action.get("href"), "tag": action.get("tag")},
            )
            session.add(path)
            self.paths_discovered += 1

        try:
            await session.commit()
        except Exception as exc:  # pragma: no cover - 防御性处理
            await session.rollback()
            logger.error(
                "Failed to persist functional paths for page %s: %s",
                page_id,
                exc,
                exc_info=True,
            )

    async def _handle_login(self, node: CrawlNode) -> None:
        """登录流程处理：在检测到登录页时触发人工协作。

        - 若已完成登录则直接返回；若已在等待则重复提示后返回
        - 设置 Redis `login_status` 为 `waiting:{token}` 并发布 `login_required` 事件
        - 阻塞等待 `_wait_for_login_resume(token)`，收到后标记完成并发布 `login_success`
        """
        if self.login_completed:
            return
        if self._login_waiting:
            await task_log_stream.publish_async(
                self.task_id,
                {
                    "type": "info",
                    "message": "仍在等待用户完成登录，重复检测到登录页",
                    "url": node.url,
                },
            )
            return

        self._login_waiting = True
        token = secrets.token_urlsafe(8)
        await redis_client.set(self.login_key, f"waiting:{token}", ex=settings.login_wait_timeout)

        # 发布登录请求事件，前端会显示登录提示窗口
        await task_log_stream.publish_async(
            self.task_id,
            {
                "type": "login_required",
                "token": token,
                "url": node.url,
                "message": "检测到登录页，请在前端完成登录并提交 token 继续",
            },
        )

        try:
            # 等待用户完成登录
            await self._wait_for_login_resume(token)
            self.login_completed = True

            # 登录完成后，发布登录成功事件
            await task_log_stream.publish_async(
                self.task_id,
                {
                    "type": "login_success",
                    "message": "用户已完成登录，继续爬取",
                },
            )
        finally:
            self._login_waiting = False

    async def _wait_for_login_resume(self, token: str) -> None:
        """等待前端提交登录 token 并继续执行。

        - 在 `settings.login_wait_timeout` 时间窗口内轮询 Redis `login_status`
        - 收到匹配 token 后清理键并发布 `login_continue` 事件
        - 超时则抛出 `LoginPause`，上层会把任务状态更新为 `paused`
        """
        deadline = asyncio.get_event_loop().time() + settings.login_wait_timeout
        while asyncio.get_event_loop().time() < deadline:
            await self._ensure_not_cancelled()
            value = await redis_client.get(self.login_key)
            if value == token:
                await redis_client.delete(self.login_key)
                await task_log_stream.publish_async(
                    self.task_id,
                    {"type": "login_continue", "token": token},
                )
                return
            await asyncio.sleep(2)
        raise LoginPause()

    async def _update_site_status(self, session, status: str) -> None:
        await session.execute(
            update(Site)
            .where(Site.id == self.config.site_id)
            .values(status=status)
        )
        await session.commit()

    async def _update_task_status(self, session, status: str, error: str | None = None) -> None:
        await session.execute(
            update(CrawlTask)
            .where(CrawlTask.task_id == self.task_id)
            .values(status=status, error=error)
        )
        await session.commit()

    async def _ensure_not_cancelled(self) -> None:
        flag = await redis_client.get(self.cancel_key)
        if flag == "1":
            raise CrawlCancelled()

    async def _emit_log(self, event: str, data: dict | None = None) -> None:
        payload = {"type": event, "data": data or {}}
        await task_log_stream.publish_async(self.task_id, payload)

    def _normalize_url(self, base: str, href: str | None) -> str | None:
        if not href:
            return None
        href = href.strip()
        if href.startswith("javascript:") or href.startswith("mailto:"):
            return None
        parsed = urlparse(href)
        if parsed.scheme in {"http", "https"}:
            return href
        return urljoin(base, href)
