from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from ..domain import Instrument, NormalizedQuote, MarketStatus, DelayStatus, Freshness

def decimal_or_none(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        parsed = Decimal(str(value).replace(",", ""))
        return parsed if parsed.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None

def parse_provider_timestamp(payload: dict[str, Any], exchange_timezone: str | None = None) -> datetime | None:
    raw = payload.get("last_quote_at", payload.get("timestamp"))
    if raw is not None:
        try:
            return datetime.fromtimestamp(float(raw), tz=timezone.utc)
        except (ValueError, TypeError, OverflowError, OSError):
            pass
    raw = payload.get("datetime")
    if raw:
        try:
            parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                zone = payload.get("exchange_timezone") or exchange_timezone
                if not isinstance(zone, str):
                    return None
                parsed = parsed.replace(tzinfo=ZoneInfo(zone))
            return parsed.astimezone(timezone.utc)
        except (ValueError, ZoneInfoNotFoundError):
            return None
    return None

def normalize_twelvedata_quote(instrument: Instrument, payload: dict[str, Any], fetched_at: datetime) -> NormalizedQuote:
    last = decimal_or_none(payload.get("price"))
    if last is None:
        last = decimal_or_none(payload.get("close"))
    previous = decimal_or_none(payload.get("previous_close"))
    change = decimal_or_none(payload.get("change"))
    pct = decimal_or_none(payload.get("percent_change"))
    if last is None:
        raise ValueError("Quote payload has no valid last price")
    if change is None and previous is not None:
        change = last - previous
    if pct is None and previous not in (None, Decimal("0")) and change is not None:
        pct = change / previous * Decimal("100")
    return NormalizedQuote(
        market=instrument.market, exchange=instrument.exchange, symbol=instrument.symbol,
        name=payload.get("name") or instrument.name, instrument_type=instrument.instrument_type,
        currency=payload.get("currency") or instrument.currency, last_price=last,
        previous_close=previous, change=change, change_percent=pct,
        volume=decimal_or_none(payload.get("volume")), turnover=decimal_or_none(payload.get("turnover")),
        market_status=MarketStatus.OPEN if payload.get("is_market_open") is True else MarketStatus.UNKNOWN,
        delay_status=DelayStatus.UNKNOWN,
        freshness=Freshness.FRESH, provider="Twelve Data",
        provider_timestamp=parse_provider_timestamp(payload, instrument.timezone), fetched_at=fetched_at,
    )
