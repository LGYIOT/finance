import pytest
from app.domain import Instrument, Market
from app.services.collector import deduplicate_instruments

def test_deduplicates_by_market_exchange_symbol():
    items = [
        Instrument(market=Market.US, exchange="NASDAQ", symbol="AAPL"),
        Instrument(market=Market.US, exchange="nasdaq", symbol="aapl"),
        Instrument(market=Market.HK, exchange="HKEX", symbol="AAPL"),
    ]
    result = deduplicate_instruments(items)
    assert len(result) == 2
    assert result[0].market == Market.US
