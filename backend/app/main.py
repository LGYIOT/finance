from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from .api.quotes import response, router as quotes_router
from .config import Settings, get_settings
from .providers.mock import MockProvider
from .providers.twelvedata import TwelveDataProvider
from .services.quote_cache import QuoteCache


def create_app(settings: Settings | None = None, *, redis_factory=None, provider_factory=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or get_settings()
        config.validate_provider_mode()
        app.state.settings = config
        if provider_factory is not None:
            provider = provider_factory(config)
        elif config.provider_enabled:
            provider = TwelveDataProvider(config.provider_api_key, config.provider_base_url,
                config.provider_timeout_seconds, config.provider_batch_size)
        else:
            provider = MockProvider() if config.mock_provider_enabled else None
        redis = (redis_factory or Redis.from_url)(config.redis_url, decode_responses=True)
        app.state.redis = redis
        app.state.quote_cache = QuoteCache(redis, config.quote_cache_ttl_seconds,
            config.quote_fresh_seconds, config.quote_closed_ttl_seconds, config.quote_index_ttl_seconds)
        app.state.provider = provider
        try:
            yield
        finally:
            await redis.aclose()

    app = FastAPI(title="WeChat Stock Market API", version="0.2.0", lifespan=lifespan)
    app.include_router(quotes_router, prefix="/api/v1")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return response(status=422, code="VALIDATION_ERROR", message="Invalid request parameters.")

    @app.exception_handler(RedisError)
    async def cache_error(request, exc):
        return response(status=503, code="CACHE_UNAVAILABLE", message="Quote cache temporarily unavailable.")

    @app.get("/health")
    async def health():
        return {"status": "ok", "version": "0.2.0"}

    return app


app = create_app()
