"""Question answering service built on Milvus + MCP."""

from __future__ import annotations

import asyncio
import re
from typing import List

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import Page
from app.schemas import QARequest, QAResponse, PageSummary
from app.services.mcp_client import mcp_client
from app.services.vector_store import VectorHit, get_vector_store  # ← 改这里


def _extract_keywords(text: str) -> list[str]:
    """从用户问题中提取中英文关键词，用于简单匹配。

    - 中文：提取连续的汉字片段，并生成长度为 2~3 的子串（如“专栏在哪”→“专栏”“栏在”“在哪”等）。
    - 英文/数字：按非字母数字分词，过滤掉过短的 token。
    """
    keywords: set[str] = set()
    stripped = text.strip()
    if not stripped:
        return []

    # 提取中文连续片段
    chinese_seqs = re.findall(r"[\u4e00-\u9fff]+", stripped)
    for seq in chinese_seqs:
        if len(seq) == 1:
            keywords.add(seq)
        elif len(seq) == 2:
            keywords.add(seq)
        else:
            for n in (2, 3):
                if len(seq) < n:
                    continue
                for i in range(len(seq) - n + 1):
                    keywords.add(seq[i : i + n])

    # 提取英文和数字 token
    for part in re.split(r"[^0-9A-Za-z]+", stripped):
        token = part.strip().lower()
        if len(token) >= 2:
            keywords.add(token)

    return list(keywords)


class QAService:
    """Orchestrates retrieval augmented QA over crawled pages."""

    async def answer(self, payload: QARequest) -> QAResponse:
        # ✅ 每次调用时获取实例（单例，无性能损失）
        vector_store = get_vector_store()
        # 执行向量搜索获取相关页面片段
        # Args:
        #   payload.site_id: 站点ID，用于限定搜索范围
        #   payload.question: 用户提问内容，用于向量相似度计算
        #   5: 返回的top-k结果数量
        # Returns:
        #   List[VectorHit]: 包含page_id和相似度分数的搜索结果列表

        hits: List[VectorHit] = await asyncio.to_thread(
            vector_store.search, payload.site_id, payload.question, 5
        )
        if not hits:
            # 向量检索无结果时，退回到简单的数据库模糊匹配，尽量给出参考页面
            async with AsyncSessionLocal() as session:
                pages = (
                    await session.scalars(
                        select(Page).where(Page.site_id == payload.site_id)
                    )
                ).all()

            keywords = _extract_keywords(payload.question)
            scored_pages: list[tuple[Page, int]] = []
            for page in pages:
                text = (page.summary or "") + " " + (page.raw_text or "")
                text_lower = text.lower()
                score = sum(text_lower.count(kw) for kw in keywords)
                if score > 0:
                    scored_pages.append((page, score))

            scored_pages.sort(key=lambda item: item[1], reverse=True)
            top_pages = [page for page, _ in scored_pages[:5]]

            if not top_pages:
                return QAResponse(
                    answer="暂无相关信息。站点内容中未找到与问题明显相关的文本。",
                    confidence=0.0,
                    sources=[],
                )

            context_segments = []
            sources: List[PageSummary] = []
            for page in top_pages:
                snippet = page.summary or (page.raw_text or "")[:500]
                context_segments.append(f"[{page.title or page.url}]\n{snippet}")
                sources.append(PageSummary.model_validate(page))

            context = "\n\n".join(context_segments)

            # 尝试在关键词筛选出的页面上仍然调用一次大模型
            try:
                answer = await mcp_client.answer_question(payload.question, context)
            except RuntimeError as e:
                error_text = str(e)
                if (
                    "OPENAI_API_KEY 未配置" in error_text
                    or "OPENROUTER_API_KEY 未配置" in error_text
                    or "VLLM_ENDPOINT 未配置" in error_text
                    or "OPENAI_API_KEY 和 OPENROUTER_API_KEY 均未配置" in error_text
                ):
                    # 模型服务未正确配置时，退回纯关键词提示
                    answer = (
                        "根据站点页面中的关键词匹配，我找到了与您的问题相关的内容，"
                        "已在参考页面中列出。由于当前未正确配置大模型服务，只能基于关键词做粗略匹配。"
                    )
                else:
                    raise

            best_score = scored_pages[0][1]
            confidence = float(min(1.0, 0.1 * best_score))
            return QAResponse(answer=answer, confidence=confidence, sources=sources)

        page_ids = [hit.page_id for hit in hits]
        async with AsyncSessionLocal() as session:
            pages = (
                await session.scalars(select(Page).where(Page.id.in_(page_ids)))
            ).all()
        pages_map = {page.id: page for page in pages}
        ordered_pages = [pages_map[pid] for pid in page_ids if pid in pages_map]
        context_segments = []
        sources: List[PageSummary] = []
        for page in ordered_pages:
            snippet = page.summary or (page.raw_text or "")[:500]
            context_segments.append(f"[{page.title or page.url}]\n{snippet}")
            sources.append(PageSummary.model_validate(page))
        context = "\n\n".join(context_segments)
        try:
            answer = await mcp_client.answer_question(payload.question, context)
        except RuntimeError as e:
            error_text = str(e)
            if (
                "OPENAI_API_KEY 未配置" in error_text
                or "OPENROUTER_API_KEY 未配置" in error_text
                or "VLLM_ENDPOINT 未配置" in error_text
                or "OPENAI_API_KEY 和 OPENROUTER_API_KEY 均未配置" in error_text
            ):
                # 使用简单的关键词匹配作为后备方案（支持中文分词）
                context_lower = context.lower()
                keywords = _extract_keywords(payload.question)

                if any(kw in context_lower for kw in keywords):
                    answer = "根据页面内容，我找到了一些相关信息。由于未配置大模型服务，无法提供详细分析。建议配置OpenRouter API或本地vLLM服务以获得更好的问答体验。"
                else:
                    answer = "抱歉，未找到相关信息。由于未配置大模型服务，无法进行智能匹配。建议配置OpenRouter/OpenAI API或本地vLLM服务。"
            else:
                raise
        confidence = float(hits[0].score)
        return QAResponse(answer=answer, confidence=confidence, sources=sources)


qa_service = QAService()  # ← 注意：你之前拼错了 "aq_service"

__all__ = ["qa_service", "QAService"]