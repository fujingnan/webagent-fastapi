"""Model Control Protocol (MCP) 抽象层

本模块提供统一的AI模型调用接口，支持多种后端：
1. OpenAI 兼容 API - 官方 OpenAI 或第三方兼容服务
2. OpenRouter - 多模型聚合服务
3. 本地 vLLM - 自托管大语言模型

主要功能：
- 统一的聊天接口 (chat)
- 页面摘要生成 (summarize_page)
- 基于上下文的问答 (answer_question)
- 自动故障转移和错误处理
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

import httpx

from app.config import get_settings


class MCPClient:
    """AI模型客户端统一抽象层
    
    设计原则：
    - 优先级配置：OpenAI > OpenRouter > 本地vLLM
    - 统一的错误处理和超时控制
    - 支持热切换不同模型后端
    - 详细的错误信息便于故障排查
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        # 配置HTTP客户端，设置合理的超时时间
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(90, read=90, connect=10))
        self._openrouter_endpoint = "https://openrouter.ai/api/v1/chat/completions"
        base_url = self._settings.openai_api_base or "https://api.openai.com/v1"
        self._openai_endpoint = base_url.rstrip("/") + "/chat/completions"

    async def chat(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 512,
        **kwargs: Any,
    ) -> str:
        """统一的聊天接口，自动选择最佳后端服务
        
        后端选择优先级：
        1. API 模式 + OpenAI Key → OpenAI 兼容接口
        2. API 模式 + OpenRouter Key → OpenRouter 聚合服务
        3. Local 模式 + vLLM Endpoint → 本地大模型
        4. 无可用配置 → 抛出明确错误信息
        
        参数：
            messages: 对话消息列表，格式为 [{"role": "user/system", "content": "..."}]
            temperature: 生成温度，0.0-1.0，越小越确定
            max_tokens: 最大生成token数
            **kwargs: 其他模型特定参数
            
        返回：
            str: 模型生成的回复内容
            
        异常：
            RuntimeError: 当没有配置可用模型后端时
        """
        # API 模式优先尝试云端服务
        if self._settings.model_mode == "api":
            if self._settings.openai_api_key:
                return await self._call_openai(messages, temperature, max_tokens, **kwargs)
            if self._settings.openrouter_api_key:
                return await self._call_openrouter(messages, temperature, max_tokens, **kwargs)
            raise RuntimeError("OPENAI_API_KEY 和 OPENROUTER_API_KEY 均未配置，请在 .env 中配置")

        # 本地模式使用 vLLM
        return await self._call_local(messages, temperature, max_tokens, **kwargs)

    async def summarize_page(self, url: str, text: str) -> str:
        """网页内容摘要生成
        
        功能：分析网页文本，提取关键信息和功能结构
        
        摘要内容包含：
        - 页面核心功能描述
        - 重要按钮和操作入口
        - 表单字段和输入控件
        - 导航路径和页面结构
        
        参数：
            url: 网页URL，提供上下文信息
            text: 网页文本内容，会截取前2000字符
            
        返回：
            str: 结构化的中文摘要列表
        """
        # 构建专门的提示词，指导AI进行网页分析
        prompt = (
            "你是一个资深产品分析师。请阅读以下网页文本内容，提炼核心功能、关键按钮、表单字段和导航路径。"
            "输出需简洁的中文要点列表。页面 URL: {url}\n\n正文:\n{text}"
        ).format(url=url, text=text[:2000])
        
        # 系统角色定义，确保理解任务目标
        messages = [
            {"role": "system", "content": "你是一名擅长信息架构分析的网页智能体。"},
            {"role": "user", "content": prompt},
        ]
        
        # 使用较低温度确保输出稳定准确
        return await self.chat(messages, temperature=0.3, max_tokens=256)

    async def answer_question(self, question: str, context: str) -> str:
        messages = [
            {
                "role": "system",
                "content": (
                    "你是一个知识图谱分析助手，请根据提供的网页导航上下文回答用户问题。"
                    "如果缺少信息，请诚实说明。"
                ),
            },
            {
                "role": "user",
                "content": f"问题: {question}\n\n上下文:\n{context[:3500]}",
            },
        ]
        return await self.chat(messages, temperature=0.2, max_tokens=400)

    async def _call_openai(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        **kwargs: Any,
    ) -> str:
        """Call a generic OpenAI-compatible chat completions API.

        通过 OPENAI_API_BASE / OPENAI_API_KEY / OPENAI_MODEL 进行配置，
        可指向官方 OpenAI，也可以是其他兼容服务（如通义千问等）。
        """
        if not self._settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY 未配置")

        try:
            # 使用 OpenAI SDK 替代直接 HTTP 请求，支持通义千问等兼容服务
            from openai import AsyncOpenAI
            
            client = AsyncOpenAI(
                api_key=self._settings.openai_api_key,
                base_url=self._settings.openai_api_base or "https://dashscope.aliyuncs.com/compatible-mode/v1"
            )
            
            completion = await client.chat.completions.create(
                model=self._settings.openai_model,
                messages=list(messages),
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs
            )
            
            return completion.choices[0].message.content.strip()
            
        except ImportError:
            # 如果没有安装 openai 库，回退到原始 HTTP 请求方式
            headers = {
                "Authorization": f"Bearer {self._settings.openai_api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self._settings.openai_model,
                "messages": list(messages),
                "temperature": temperature,
                "max_tokens": max_tokens,
                **kwargs
            }
            response = await self._client.post(self._openai_endpoint, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            raise RuntimeError(f"调用 OpenAI 兼容 API 失败: {e}")

    async def _call_openrouter(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        **kwargs: Any,
    ) -> str:
        if not self._settings.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY 未配置")

        headers = {
            "Authorization": f"Bearer {self._settings.openrouter_api_key}",
            "HTTP-Referer": "https://web-agent.local",
            "X-Title": "Web Agent",
        }
        payload = {
            "model": self._settings.openrouter_model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        response = await self._client.post(self._openrouter_endpoint, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()

    async def _call_local(
        self,
        messages: Sequence[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        **kwargs: Any,
    ) -> str:
        if not self._settings.vllm_endpoint:
            raise RuntimeError("VLLM_ENDPOINT 未配置")

        payload = {
            "model": self._settings.vllm_model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        response = await self._client.post(self._settings.vllm_endpoint, json=payload)
        response.raise_for_status()
        data = response.json()
        if "choices" not in data:
            raise RuntimeError(f"vLLM 响应异常: {data}")
        return data["choices"][0]["message"]["content"].strip()


mcp_client = MCPClient()

__all__ = ["mcp_client", "MCPClient"]
