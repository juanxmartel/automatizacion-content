from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: str
    tavily_api_key: str
    jina_api_key: str | None = None
    openai_api_key: str | None = None
    hf_key: str | None = None  # Higgsfield API key (format: "api_key:api_secret")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/automatizacion_content"

    anthropic_model_writer: str = "claude-sonnet-4-6"
    anthropic_model_copy: str = "claude-sonnet-4-6"
    anthropic_model_extractor: str = "claude-haiku-4-5-20251001"

    image_provider: Literal["openai"] = "openai"
    image_model: str = "gpt-image-2"
    image_size: str = "1024x1024"
    image_quality: str = "high"

    video_provider: Literal["higgsfield"] = "higgsfield"
    video_model: str = "higgsfield-dop"
    video_duration: int = 5
    video_aspect_ratio: str = "16:9"

    scrape_max_concurrency: int = 5
    image_max_concurrency: int = 3
    http_timeout_connect: float = 10.0
    http_timeout_read: float = 30.0
    retry_max_attempts: int = 3

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    admin_token: str | None = None
    niches_host_allowlist: str | None = None  # CSV; None = block-list mode only

    langgraph_strict_msgpack: bool = Field(default=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
