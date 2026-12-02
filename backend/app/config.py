from functools import lru_cache
from uuid import UUID

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "postgresql+asyncpg://expression:expression@localhost:5432/expression_network"
    dev_user_id: UUID = UUID("00000000-0000-0000-0000-000000000001")
    cors_origins: str = "http://localhost:10086,http://127.0.0.1:10086"
    dictionary_api_base_url: str = "https://v2.xxapi.cn/api/englishwords"
    provider_timeout_seconds: float = 12.0
    doubao_api_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    doubao_api_key: str | None = None
    ark_api_key: str | None = None
    doubao_model: str = "doubao-seed-2-0-lite-260428"
    ai_daily_limit: int = 30
    ai_provider: str = "cloudflare-workers-ai"
    ai_model: str = "@cf/zai-org/glm-4.7-flash"
    cloudflare_account_id: str | None = None
    cloudflare_api_token: str | None = None

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def effective_doubao_api_key(self) -> str | None:
        return self.doubao_api_key or self.ark_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()

