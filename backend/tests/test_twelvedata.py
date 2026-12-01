from datetime import datetime, timezone
from decimal import Decimal
import json

import httpx
import pytest
from pydantic import ValidationError

from app.domain import Instrument, Market
from app.providers.base import ProviderError, ProviderRateLimited
from app.providers.normalize import parse_provider_timestamp
from app.providers.twelvedata import TwelveDataProvider


def stock(symbol="AAPL", **kwargs):
    return Instrument(market=Market.US, exchange="NASDAQ", symbol=symbol, **kwargs)


@pytest.mark.parametrize(("market", "exchange", "symbol"), [
    (Market.CN, "SSE", "600000"),
    (Market.CN, "SZSE", "000001"),
    (Market.HK, "HKEX", "0700"),
    (Market.US, "NASDAQ", "AAPL"),
])
def test_canonical_quote_request(market, exchange, symbol):
    instrument = Instrument(market=market, exchange=exchange, symbol=symbol)
    assert TwelveDataProvider._request_path(instrument) == f"/quote?symbol={symbol}&exchange={exchange}"


def test_override_encoded_and_invalid_identity_rejected():
    assert TwelveDataProvider._request_path(stock(provider_symbol="AAPL:NASDAQ")) == "/quote?symbol=AAPL%3ANASDAQ"
    with pytest.raises(ValidationError):
        stock("AAPL&apikey=bad")
    with pytest.raises(ValidationError):
        Instrument(market=Market.US, exchange="SSE", symbol="AAPL")


def test_provider_timestamp_handles_market_timezone():
    assert parse_provider_timestamp({"datetime": "2026-07-01 09:30:00"}, "America/New_York") == datetime(
        2026, 7, 1, 13, 30, tzinfo=timezone.utc
    )
    assert parse_provider_timestamp({"datetime": "2026-07-01 09:30:00"}) is None
    assert parse_provider_timestamp({"timestamp": 0}) == datetime(1970, 1, 1, tzinfo=timezone.utc)


async def test_batch_wrappers_partial_failure_and_chunking():
    requests = []

    def handler(request):
        assert request.headers["Authorization"] == "apikey test-key"
        assert not request.url.query
        body = json.loads(request.content)
        assert "test-key" not in request.content.decode()
        requests.append(body)
        if len(requests) == 1:
            return httpx.Response(200, json={"status": "success", "data": {
                "q1": {"status": "failed", "response": {"code": 404, "status": "error"}},
                "q0": {"status": "success", "response": {"close": "123.45", "timestamp": 1751400000}},
            }})
        return httpx.Response(200, json={"q0": {"status": "ok", "data": {"close": "7"}}})

    provider = TwelveDataProvider("test-key", "https://quotes.test", batch_size=2,
                                  transport=httpx.MockTransport(handler))
    quotes = await provider.get_quotes([stock("AAPL"), stock("MISSING"), stock("MSFT")])
    assert requests == [
        {"q0": "/quote?symbol=AAPL&exchange=NASDAQ", "q1": "/quote?symbol=MISSING&exchange=NASDAQ"},
        {"q0": "/quote?symbol=MSFT&exchange=NASDAQ"},
    ]
    assert [q.symbol for q in quotes] == ["AAPL", "MSFT"]
    assert quotes[0].last_price == Decimal("123.45")
    assert quotes[0].provider_timestamp != quotes[0].fetched_at


@pytest.mark.parametrize("nested", [False, True])
async def test_rate_limit_does_not_replay_or_continue(nested):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        if nested:
            return httpx.Response(200, json={"q0": {"response": {"status": "error", "code": 429}}})
        return httpx.Response(429, headers={"Retry-After": "15"}, text="private vendor diagnostic")

    provider = TwelveDataProvider("test-key", "https://quotes.test", transport=httpx.MockTransport(handler))
    for _ in range(2):
        with pytest.raises(ProviderRateLimited, match="quota exceeded|cooling down"):
            await provider.get_quotes([stock()])
    assert calls == 1


async def test_read_timeout_does_not_replay_ambiguous_post():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("private vendor diagnostic", request=request)

    provider = TwelveDataProvider("test-key", "https://quotes.test", transport=httpx.MockTransport(handler))
    for _ in range(3):
        with pytest.raises(ProviderError, match="provider unavailable"):
            await provider.get_quotes([stock()])
    with pytest.raises(ProviderError, match="cooling down"):
        await provider.get_quotes([stock()])
    assert calls == 3


@pytest.mark.parametrize("payload", [[], {"status": "error", "code": 401}, {"unexpected": True}])
async def test_invalid_batch_response(payload):
    provider = TwelveDataProvider("test-key", "https://quotes.test", transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    with pytest.raises(ProviderError):
        await provider.get_quotes([stock()])
