import pytest
from app.providers.twelvedata import provider_symbol, _parse_timestamp
from app.schemas import Market

@pytest.mark.parametrize(("market","exchange","symbol","expected"), [
    (Market.CN, "SSE", "600000", "600000:SH"),
    (Market.CN, "SZSE", "000001", "000001:SZ"),
    (Market.HK, "HKEX", "0700", "0700:HK"),
    (Market.US, "NASDAQ", "AAPL", "AAPL:NASDAQ"),
])
def test_provider_symbol(market, exchange, symbol, expected):
    assert provider_symbol(market, exchange, symbol) == expected

def test_unknown_exchange_rejected():
    with pytest.raises(ValueError):
        provider_symbol(Market.CN, "UNKNOWN", "600000")

def test_invalid_symbol_rejected():
    with pytest.raises(ValueError):
        provider_symbol(Market.US, "NASDAQ", "AAPL&apikey=leak")

def test_provider_timestamp_parses_utc():
    assert _parse_timestamp({"datetime":"2026-11-30 10:00:00"}) is not None
