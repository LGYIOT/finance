from functools import lru_cache
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: Literal["development", "test", "staging", "production"] = "development"
    redis_url: str = "redis://localhost:6379/0"
    provider: str = "twelvedata"
    provider_api_key: str = ""
    provider_base_url: str = "https://api.twelvedata.com"
    provider_enabled: bool = False
    provider_public_display_approved: bool = False
    mock_provider_enabled: bool = False
    provider_public_display_approved: bool = False
    collector_token: str = ""
    quote_cache_ttl_seconds: int = Field(86400, gt=0)
    quote_closed_ttl_seconds: int = Field(172800, gt=0)
    quote_index_ttl_seconds: int = Field(43200, gt=0)
    quote_rate_limit_per_minute: int = Field(120, gt=0)
    quote_fresh_seconds: int = Field(15, gt=0)
    provider_timeout_seconds: float = Field(8.0, gt=0, le=30)
    provider_batch_size: int = Field(20, ge=1, le=100)
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    def validate_provider_mode(self) -> None:
        if self.app_env == "production" and self.mock_provider_enabled:
            raise ValueError("Mock provider must never be enabled in production")
        if self.provider_enabled and self.mock_provider_enabled:
            raise ValueError("Select either the real or mock provider, not both")
        if self.provider_enabled and self.provider != "twelvedata":
            raise ValueError("Unknown quote provider")
        if self.app_env == "production" and self.provider_enabled and not self.provider_public_display_approved:
            raise ValueError("Production provider requires verified public display approval")
        if self.provider_enabled and not self.provider_api_key:
            raise ValueError("PROVIDER_API_KEY is required when PROVIDER_ENABLED=true")

@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_provider_mode()
    return settings
