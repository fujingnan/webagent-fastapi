"""Application configuration module."""

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings
import os


class Settings(BaseSettings):
    """Centralised application settings loaded from environment variables."""

    env: str = Field(default="development")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    frontend_origin: str = Field(default="http://localhost:4173")

    mysql_host: str = Field(default="localhost")
    mysql_port: int = Field(default=3306)
    mysql_user: str = Field(default="root")
    mysql_password: str = Field(default="fujingnan")
    mysql_db: str = Field(default="webagent")

    redis_url: str = Field(default="redis://192.168.0.100:6379/0")

    milvus_path: str = Field(default="storage/milvus/milvus.db")
    milvus_host: str = Field(
        default="local",
        description="Milvus 连接方式：local 使用本地 Lite 文件，其它值视为远程 host",
    )
    milvus_port: int = Field(default=19530)

    chroma_host: str = Field(
        default="local",
        description="Chroma 连接方式：local 使用本地文件，其它值视为远程 HTTP host",
    )
    chroma_port: int = Field(default=8000)

    vector_backend: str = Field(
        default="auto",
        description="向量存储后端：auto(默认，Windows 用 chroma，其他用 milvus)、milvus 或 chroma",
    )

    model_mode: str = Field(default="api", description="api or local")

    # OpenAI 兼容 API 配置（推荐优先使用，可指向官方或第三方兼容服务）
    openai_api_key: str | None = None
    openai_api_base: str | None = Field(default=None, description="OpenAI 兼容服务的 API Base，如 https://api.openai.com/v1")
    openai_model: str = Field(default="gpt-4o-mini")

    # OpenRouter 兼容 API（可选，用于通过 OpenRouter 聚合多模型）
    openrouter_api_key: str | None = None
    # qwen model list https://bailian.console.aliyun.com/?tab=doc#/doc/?type=model&url=2840914
    openrouter_model: str = Field(default="qwen2-72b-instruct")

    # 本地 vLLM 配置
    vllm_endpoint: str | None = None
    vllm_model: str = Field(default="qwen2-7b-instruct")

    task_log_channel_prefix: str = Field(default="webagent:logs")

    max_crawl_depth: int = Field(default=3)
    max_pages: int = Field(default=100)
    third_party_max_depth: int = Field(default=1)
    third_party_whitelist: str = Field(default="")

    playwright_max_contexts: int = Field(default=3)
    login_wait_timeout: int = Field(default=600)

    # Playwright 浏览器模式配置
    # 默认以有头浏览器 + 持久化上下文运行，便于人工登录并复用登录态
    playwright_headless: bool = Field(default=False)
    playwright_use_persistent_context: bool = Field(default=True)
    playwright_user_data_dir: str = Field(default="storage/playwright_user_data")

    # CDP 模式配置（参考 crawler-proj）：使用系统浏览器 + 调试端口
    playwright_use_cdp: bool = Field(
        default=False,
        description="是否使用 CDP 模式连接系统浏览器 (Chrome/Edge)",
    )
    playwright_cdp_debug_port: int = Field(default=9222)
    playwright_cdp_browser_path: str | None = None
    playwright_cdp_auto_close_browser: bool = Field(default=False)

    session_secret: str = Field(default="super-secret")

    model_config = {
        "env_file": os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "protected_namespaces": (),
        "extra": "ignore",  # 忽略额外的环境变量
    }

    @property
    def async_database_url(self) -> str:
        return (
            "mysql+asyncmy://"
            f"{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}"
        )

    @property
    def sync_database_url(self) -> str:
        return (
            "mysql+pymysql://"
            f"{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}"
        )

    @property
    def allowed_third_party_domains(self) -> List[str]:
        return [d.strip() for d in self.third_party_whitelist.split(",") if d.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""

    return Settings()
