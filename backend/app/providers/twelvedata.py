from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
import httpx
from ..schemas import Market, Quote, DelayStatus, Freshness, MarketStatus
from .base import ProviderError, as_decimal, utc_now

# Explicit venue mapping; never infer a global symbol from a ticker alone.
VENUES = {
    ("CN", "SSE"): "SH",
    ("CN", "SZSE"): "SZ",
    ("CN", "BSE"): "BJ",
    ("HK", "HKEX"): "HK",
    ("US", "NASDAQ"): "NASDAQ",
    ("US", "NYSE"): "NYSE",
    ("US", "AMEX"): "AMEX",
}

def provider_symbol(market: Market, exchange: str, symbol: str) -> str:
    venue = VENUES.get((market.value, exchange.upper()))
    if not venue:
        raise ValueError("Unsupported market/exchange combination")
    clean = symbol.strip().upper()
    if not clean or len(clean) > 24 or not all(c.isalnum() or c in ".-" for c in clean):
        raise ValueError("Invalid symbol")
    return f"{clean}:{venue}"

def _parse_timestamp(payload: dict[str, Any]) -> datetime | None:
    raw = payload.get("datetime") or payload.get("timestamp")
    if not raw:
        return None
    try:
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw, tz=timezone.utc)
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None

class TwelveDataProvider:
    name = "Twelve Data"

    def __init__(self, api_key: str, base_url: str, timeout: float = 8.0):
        self.api_key, self.base_url, self.timeout = api_key, base_url.rstrip("/"), timeout

    async def get_quote(self, market: Market, exchange: str, symbol: str) -> Quote:
        remote_symbol = provider_symbol(market, exchange, symbol)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    f"{self.base_url}/quote",
                    params={"symbol": remote_symbol, "apikey": self.api_key},
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("Market data provider is temporarily unavailable") from exc
        if not isinstance(payload, dict) or payload.get("status") == "error" or payload.get("code"):
            raise ProviderError("Market data provider rejected the quote request")

        last = as_decimal(payload.get("close") or payload.get("price"))
        previous = as_decimal(payload.get("previous_close"))
        change = as_decimal(payload.get("change"))
        change_pct = as_decimal(payload.get("percent_change"))
        if last is None:
            raise ProviderError("Provider response did not contain a valid price")
        if change is None and previous is not None:
            change = last - previous
        if change_pct is None and previous not in (None, Decimal("0")) and change is not None:
            change_pct = change / previous * Decimal("100")

        return Quote(
            market=market, exchange=exchange.upper(), symbol=symbol.upper(),
            name=payload.get("name"), currency=payload.get("currency"),
            last_price=last, previous_close=previous, change=change,
            change_percent=change_pct, volume=as_decimal(payload.get("volume")),
            market_status=MarketStatus.UNKNOWN,
            # The API response alone is not treated as proof of real-time entitlement.
            delay_status=DelayStatus.UNKNOWN, freshness=Freshness.FRESH,
            provider=self.name, provider_timestamp=_parse_timestamp(payload),
            fetched_at=utc_now(),
        )
