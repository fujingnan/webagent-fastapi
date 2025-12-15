"""SQLAlchemy ORM models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy import JSON, Column, DateTime, Enum as PgEnum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class PageType(str, Enum):
    """页面类型枚举：用于路由与后续处理决策。

    - FUNCTIONAL：功能性页面（含可点击入口、表单、按钮等）
    - CONTENT_STREAM：纯内容流页面（视频流/时间线等），通常不继续扩展
    - LOGIN：登录或验证码门禁页，触发登录等待/续跑逻辑
    - THIRD_PARTY：第三方域名页面，按白名单与最大跳数限制扩展
    - STATIC：静态信息页（条款/隐私/关于），通常不继续扩展
    """
    FUNCTIONAL = "functional"
    CONTENT_STREAM = "content_stream"
    LOGIN = "login"
    THIRD_PARTY = "third_party"
    STATIC = "static"


class Site(Base):
    __tablename__ = "sites"

    """站点主记录。

    字段含义：
    - url：起始 URL
    - status：站点的爬取状态（pending/running/paused/completed/failed）
    - depth_limit：最大爬取深度
    - max_pages：最大页面数限制
    - notes：人工备注
    - created_at/updated_at：时间戳
    关系：
    - pages：一对多，关联 `Page`
    - paths：一对多，关联 `FunctionalPath`
    - tasks：一对多，关联 `CrawlTask`
    """

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    depth_limit: Mapped[int] = mapped_column(Integer, default=3)
    max_pages: Mapped[int] = mapped_column(Integer, default=100)
    notes: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    pages: Mapped[list[Page]] = relationship("Page", back_populates="site")
    paths: Mapped[list[FunctionalPath]] = relationship("FunctionalPath", back_populates="site")
    tasks: Mapped[list[CrawlTask]] = relationship("CrawlTask", back_populates="site")


class Page(Base):
    __tablename__ = "pages"

    """页面记录。

    字段含义：
    - site_id：所属站点 ID
    - url：页面 URL（站点内唯一约束详见 SQL 脚本）
    - depth：该页面在 BFS 中的深度
    - title/summary：标题与摘要（摘要由 MCP 或回退策略生成）
    - raw_text/html：正文文本与压缩后的 HTML（截断以控制存储）
    - page_type：页面类型枚举，影响扩展与登录处理
    - vector_id：向量库中的记录标识（可选）
    - created_at：创建时间
    关系：
    - site：多对一，关联 `Site`
    - paths：一对多，关联 `FunctionalPath`
    """

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    depth: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str | None] = mapped_column(String(512))
    summary: Mapped[str | None] = mapped_column(Text)
    raw_text: Mapped[str | None] = mapped_column(LONGTEXT)
    html: Mapped[str | None] = mapped_column(LONGTEXT)
    page_type: Mapped[PageType] = mapped_column(PgEnum(PageType), default=PageType.FUNCTIONAL)
    vector_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    site: Mapped[Site] = relationship("Site", back_populates="pages")
    paths: Mapped[list[FunctionalPath]] = relationship("FunctionalPath", back_populates="page")


class FunctionalPath(Base):
    __tablename__ = "functional_paths"

    """功能路径记录：描述从某页面出发的一条可操作路径。

    字段含义：
    - site_id/page_id：归属站点与页面
    - action_path：按顺序记录从入口到当前按钮的文案列表
    - action_label：当前动作的短标签（清洗/截断后）
    - xpath：DOM 节点的 XPath，便于定位
    - meta_data：额外的动作元数据（如 href/tag）
    - created_at：创建时间
    关系：
    - site/page：分别指向 `Site` 与 `Page`
    """

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    action_path: Mapped[dict] = mapped_column(JSON)
    action_label: Mapped[str] = mapped_column(String(255))
    xpath: Mapped[str | None] = mapped_column(Text)
    meta_data: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    site: Mapped[Site] = relationship("Site", back_populates="paths")
    page: Mapped[Page] = relationship("Page", back_populates="paths")


class CrawlTask(Base):
    __tablename__ = "crawl_tasks"

    """爬虫任务登记表。

    字段含义：
    - site_id：所属站点 ID
    - task_id：Celery 任务 ID（唯一）
    - status：任务状态（pending/queued/running/paused/completed/failed 等）
    - error：错误信息（如失败时的异常摘要）
    - created_at/updated_at：时间戳
    关系：
    - site：多对一，关联 `Site`
    """

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    task_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    site: Mapped[Site] = relationship("Site", back_populates="tasks")
