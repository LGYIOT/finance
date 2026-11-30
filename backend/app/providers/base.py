from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Protocol
from ..schemas import Market, Quote

class ProviderError(Exception):
    """Safe, provider-neutral upstream failure."""

class MarketDataProvider(Protocol):
    async def get_quote(self, market: Market, exchange: str, symbol: str) -> Quote: ...

def as_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        return None

def utc_now() -> datetime:
    return datetime.now(timezone.utc)
