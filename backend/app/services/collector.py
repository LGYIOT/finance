from ..domain import Instrument, instrument_identity
from ..providers.base import MarketDataProvider
from .quote_cache import QuoteCache

def deduplicate_instruments(instruments: list[Instrument]) -> list[Instrument]:
    unique: dict[str, Instrument] = {}
    for instrument in instruments:
        unique.setdefault(instrument.identity, instrument)
    return list(unique.values())

class QuoteCollector:
    """Shared collection service. Invoke from a scheduled worker, not once per end user."""
    def __init__(self, provider: MarketDataProvider, cache: QuoteCache):
        self.provider, self.cache = provider, cache

    async def collect(self, instruments: list[Instrument]) -> dict[str, int]:
        unique = deduplicate_instruments(instruments)
        if not unique:
            return {"requested": 0, "deduplicated": 0, "stored": 0, "skipped": 0}
        locked: list[Instrument] = []
        for item in unique:
            if await self.cache.acquire_lock(item.identity):
                locked.append(item)
        if not locked:
            return {"requested": len(instruments), "deduplicated": len(unique), "stored": 0, "skipped": len(unique)}
        quotes = await self.provider.get_quotes(locked)
        by_identity = {instrument_identity(q.market, q.exchange, q.symbol): q for q in quotes}
        stored = 0
        for item in locked:
            quote = by_identity.get(item.identity)
            if quote is not None:
                await self.cache.set(self.cache.key(quote.provider, item), quote)
                stored += 1
        return {"requested": len(instruments), "deduplicated": len(unique), "stored": stored, "skipped": len(unique) - stored}
