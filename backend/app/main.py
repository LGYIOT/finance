from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from redis.asyncio import Redis
from .cache import QuoteCache
from .config import get_settings
from .providers.base import ProviderError
from .providers.twelvedata import TwelveDataProvider
from .schemas import Market, Quote, Freshness

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.redis = redis
    app.state.cache = QuoteCache(redis, settings.cache_ttl_seconds, settings.stale_after_seconds)
    app.state.provider = (
        TwelveDataProvider(settings.provider_api_key, settings.provider_base_url, settings.provider_timeout_seconds)
        if settings.can_serve_provider_data else None
    )
    yield
    await redis.aclose()

app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.2.0"}

@app.get("/api/v1/quotes/{market}/{exchange}/{symbol}", response_model=Quote)
async def get_quote(market: Market, exchange: str, symbol: str, request: Request):
    provider = request.app.state.provider
    if provider is None:
        raise HTTPException(status_code=503, detail={
            "code": "DATA_PROVIDER_NOT_CONFIGURED",
            "message": "A licensed market-data provider is not enabled for this environment.",
        })
    cache = request.app.state.cache
    cache_key = f"quote:{provider.name}:{market.value}:{exchange.upper()}:{symbol.upper()}"
    cached = await cache.get(cache_key)
    if cached:
        return cached
    try:
        quote = await provider.get_quote(market, exchange, symbol)
    except ValueError:
        raise HTTPException(status_code=422, detail={"code": "INVALID_INSTRUMENT", "message": "Unsupported market, exchange, or symbol."})
    except ProviderError:
        stale = await cache.get(cache_key)
        if stale:
            stale.freshness = Freshness.STALE
            return stale
        raise HTTPException(status_code=502, detail={"code": "PROVIDER_UNAVAILABLE", "message": "Market data is temporarily unavailable."})
    await cache.set(quote)
    return quote
