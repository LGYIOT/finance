from datetime import datetime, timezone
from decimal import Decimal
import pytest
from app.domain import Instrument, Market, InstrumentType, Freshness
from app.providers.normalize import decimal_or_none, normalize_twelvedata_quote

def instrument():
    return Instrument(market=Market.US, exchange="NASDAQ", symbol="AAPL", instrument_type=InstrumentType.STOCK, currency="USD")

def test_decimal_parser():
    assert decimal_or_none("1,234.50") == Decimal("1234.50")
    assert decimal_or_none(None) is None
    assert decimal_or_none("N/A") is None

def test_quote_normalization_and_derived_change():
    now = datetime.now(timezone.utc)
    quote = normalize_twelvedata_quote(instrument(), {"price":"101.25","previous_close":"100","volume":"12"}, now)
    assert quote.last_price == Decimal("101.25")
    assert quote.change == Decimal("1.25")
    assert quote.change_percent == Decimal("1.25")
    assert quote.delay_status.value == "UNKNOWN"
    assert quote.provider_timestamp is None
    assert quote.fetched_at == now

def test_missing_price_is_rejected():
    with pytest.raises(ValueError):
        normalize_twelvedata_quote(instrument(), {"previous_close":"100"}, datetime.now(timezone.utc))
