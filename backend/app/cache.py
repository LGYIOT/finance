import json
from datetime import datetime, timezone
from typing import Any
from redis.asyncio import Redis
from .schemas import Quote, Freshness

class QuoteCache:
    def __init__(self, redis: Redis, ttl_seconds: int, stale_after_seconds: int):
        self.redis, self.ttl_seconds, self.stale_after_seconds = redis, ttl_seconds, stale_after_seconds

    @staticmethod
    def key(quote: Quote) -> str:
        return f"quote:{quote.provider}:{quote.market}:{quote.exchange}:{quote.symbol}"

    async def get(self, key: str) -> Quote | None:
        raw = await self.redis.get(key)
        if not raw:
            return None
        quote = Quote.model_validate_json(raw)
        age = (datetime.now(timezone.utc) - quote.fetched_at).total_seconds()
        quote.freshness = Freshness.STALE if age > self.stale_after_seconds else Freshness.FRESH
        return quote

    async def set(self, quote: Quote) -> None:
        await self.redis.set(self.key(quote), quote.model_dump_json(), ex=self.ttl_seconds)
