from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "finance-market-api"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 5
    stale_after_seconds: int = 30
    provider_name: str = "twelvedata"
    provider_base_url: str = "https://api.twelvedata.com"
    provider_api_key: str = ""
    provider_enabled: bool = False
    redistribution_approved: bool = False
    provider_timeout_seconds: float = 8.0
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def can_serve_provider_data(self) -> bool:
        return self.provider_enabled and bool(self.provider_api_key) and (
            self.environment != "production" or self.redistribution_approved
        )

@lru_cache
def get_settings() -> Settings:
    return Settings()
