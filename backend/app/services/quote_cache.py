from datetime import datetime, timezone
from hashlib import sha256

from redis.asyncio import Redis

from ..domain import Freshness, Instrument, InstrumentType, MarketStatus, NormalizedQuote


class QuoteCache:
    def __init__(self, redis: Redis, ttl_seconds: int, fresh_seconds: int,
                 closed_ttl_seconds: int | None = None, index_ttl_seconds: int | None = None):
        self.redis, self.ttl_seconds, self.fresh_seconds = redis, ttl_seconds, fresh_seconds
        self.closed_ttl_seconds = closed_ttl_seconds or ttl_seconds
        self.index_ttl_seconds = index_ttl_seconds or ttl_seconds

    @staticmethod
    def key(provider: str, instrument: Instrument) -> str:
        return f"quote:{provider}:{instrument.identity}"

    def _decode(self, raw: str) -> NormalizedQuote:
        quote = NormalizedQuote.model_validate_json(raw)
        age = (datetime.now(timezone.utc) - quote.fetched_at).total_seconds()
        quote.freshness = Freshness.STALE if age > self.fresh_seconds else Freshness.FRESH
        return quote

    async def get(self, key: str) -> NormalizedQuote | None:
        raw = await self.redis.get(key)
        return self._decode(raw) if raw else None

    async def get_many(self, keys: list[str]) -> list[NormalizedQuote]:
        values = await self.redis.mget(keys)
        return [self._decode(raw) for raw in values if raw]

    async def set(self, key: str, quote: NormalizedQuote) -> None:
        ttl = self.ttl_seconds
        if quote.market_status == MarketStatus.CLOSED:
            ttl = self.closed_ttl_seconds
        elif quote.instrument_type == InstrumentType.INDEX:
            ttl = self.index_ttl_seconds
        await self.redis.set(key, quote.model_dump_json(), ex=ttl)

    async def acquire_lock(self, identity: str, seconds: int = 60) -> bool:
        return bool(await self.redis.set(f"lock:collect:{identity}", "1", ex=seconds, nx=True))

    async def allow_public_read(self, ip: str, limit: int) -> bool:
        # Time-bucketed counter; expiry is in the same transaction as the increment.
        now = int(datetime.now(timezone.utc).timestamp())
        key = f"limit:quote:{now // 60}:{sha256(ip.encode()).hexdigest()}"
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 60, nx=True)
            count, _ = await pipe.execute()
        return count <= limit
