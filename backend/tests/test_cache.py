from datetime import datetime, timezone, timedelta
import fakeredis.aioredis
import pytest
from app.domain import Instrument, Market, NormalizedQuote, Freshness
from app.services.quote_cache import QuoteCache

@pytest.mark.asyncio
async def test_cache_freshness_and_key():
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    cache = QuoteCache(redis, ttl_seconds=60, fresh_seconds=5)
    instrument = Instrument(market=Market.US, exchange="NASDAQ", symbol="AAPL")
    quote = NormalizedQuote(market=Market.US, exchange="NASDAQ", symbol="AAPL",
        last_price="100", provider="test", fetched_at=datetime.now(timezone.utc)-timedelta(seconds=10))
    key = cache.key("test", instrument)
    await cache.set(key, quote)
    loaded = await cache.get(key)
    assert loaded.freshness == Freshness.STALE
    assert key == "quote:test:US:NASDAQ:AAPL"
    await redis.aclose()
