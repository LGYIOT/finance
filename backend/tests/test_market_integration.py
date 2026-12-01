from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
import shutil
import socket
import subprocess
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from redis import Redis
from redis.exceptions import ConnectionError

from app.config import Settings
from app.main import create_app
from app.providers.twelvedata import TwelveDataProvider

pytestmark = pytest.mark.integration
PREFIX = "/api/v1/market"
SECURITY = {"market": "US", "exchange": "NASDAQ", "symbol": "AAPL"}
AUTH = {"Authorization": "Bearer test-collector-token"}


@pytest.fixture(scope="module")
def redis_url(tmp_path_factory):
    if external := os.environ.get("TEST_REDIS_URL"):
        with Redis.from_url(external) as connection:
            connection.ping()
        yield external
        return
    binary = os.environ.get("TEST_REDIS_SERVER") or shutil.which("redis-server")
    if not binary:
        pytest.skip("set TEST_REDIS_URL or install redis-server to run integration tests")
    folder = tmp_path_factory.mktemp("quotes-redis")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"redis://127.0.0.1:{port}/0"
    with (folder / "redis.log").open("w+") as logfile:
        proc = subprocess.Popen([
            binary, "--bind", "127.0.0.1", "--port", str(port), "--save", "", "--appendonly", "no"
        ], stdout=logfile, stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    logfile.seek(0)
                    pytest.fail(logfile.read())
                try:
                    with Redis.from_url(url, socket_connect_timeout=0.2) as connection:
                        connection.ping()
                    break
                except ConnectionError:
                    time.sleep(0.025)
            else:
                pytest.fail("Redis did not start")
            yield url
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


@contextmanager
def client_for(url, *, handler=None, **options):
    options.setdefault("mock_provider_enabled", handler is None)
    settings = Settings(app_env="development", redis_url=url, collector_token="test-collector-token", **options)
    factory = None
    if handler:
        def factory(config):
            return TwelveDataProvider("test-vendor-key", "https://quotes.test",
                                      transport=httpx.MockTransport(handler))
    with TestClient(create_app(settings, provider_factory=factory), client=("198.51.100.31", 50000)) as client:
        yield client


def clear_test_keys(url, provider):
    # Only names used by this suite; do not flush a shared database.
    with Redis.from_url(url) as redis:
        for pattern in [f"quote:{provider}:US:*:AAPL", "lock:collect:US:*:AAPL", "limit:quote:*"]:
            keys = list(redis.scan_iter(pattern)) if pattern.startswith("quote:") or pattern.startswith("lock:") else []
            if pattern.startswith("limit:"):
                from hashlib import sha256
                digest = sha256(b"198.51.100.31").hexdigest()
                keys = list(redis.scan_iter(f"limit:quote:*:{digest}"))
            if keys:
                redis.delete(*keys)


@pytest.fixture
def isolated_redis(redis_url):
    for provider in ("Twelve Data", "MOCK (DEVELOPMENT ONLY)"):
        clear_test_keys(redis_url, provider)
    yield redis_url
    for provider in ("Twelve Data", "MOCK (DEVELOPMENT ONLY)"):
        clear_test_keys(redis_url, provider)


def test_mock_collects_once_and_reads_redis_snapshot(isolated_redis):
    url = isolated_redis
    keys = {"market": "US", "symbols": "AAPL"}
    with client_for(url) as client:
        assert client.get("/health").status_code == 200
        assert client.get(f"{PREFIX}/quotes", params=keys).json()["error"]["code"] == "QUOTE_UNAVAILABLE"
        endpoint = f"{PREFIX}/internal/collect"
        instrument_list = {"instruments": [SECURITY, {**SECURITY, "symbol": "aapl"}]}
        assert client.post(endpoint, json=instrument_list).status_code == 401
        result = client.post(endpoint, headers=AUTH, json=instrument_list)
        assert result.status_code == 200
        assert result.json()["data"] == {"requested": 2, "deduplicated": 1, "stored": 1, "skipped": 0}
        assert client.post(endpoint, headers=AUTH, json=instrument_list).json()["data"]["stored"] == 0
        got = client.get(f"{PREFIX}/quotes", params=keys)
        assert got.status_code == 200
        item = got.json()["data"][0]
        assert item["symbol"] == "AAPL" and item["is_mock"] is True and item["freshness"] == "FRESH"

        with Redis.from_url(url, decode_responses=True) as redis:
            import json
            cache_key = "quote:MOCK (DEVELOPMENT ONLY):US:NASDAQ:AAPL"
            assert redis.ttl(cache_key) > 0
            cached = json.loads(redis.get(cache_key))
            cached["fetched_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            redis.set(cache_key, json.dumps(cached), keepttl=True)
        assert client.get(f"{PREFIX}/quotes", params=keys).json()["data"][0]["freshness"] == "STALE"
        assert client.get(f"{PREFIX}/quotes", params={**keys, "exchange": "HKEX"}).status_code == 422
        assert client.get(f"{PREFIX}/quotes", params={**keys, "market": "BAD"}).json()["error"]["code"] == "VALIDATION_ERROR"


def test_twelvedata_fixture_redis_cache_only_read_and_rate_limit(isolated_redis):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"data": {"q0": {"response": {
            "close": "23.99", "currency": "USD", "timestamp": 1751400000,
            "vendor_private": "do not expose",
        }}}})

    with client_for(isolated_redis, handler=handler, quote_rate_limit_per_minute=2) as client:
        collect = client.post(f"{PREFIX}/internal/collect", headers=AUTH, json={"instruments": [SECURITY]})
        assert collect.json()["data"]["stored"] == 1
        for _ in range(2):
            res = client.get(f"{PREFIX}/quotes", params={"market": "US", "exchange": "NASDAQ", "symbols": "AAPL"})
            assert res.status_code == 200
            assert res.json()["data"][0]["last_price"] == "23.99"
            assert "vendor_private" not in res.text and "test-vendor-key" not in res.text
        res = client.get(f"{PREFIX}/quotes", params={"market": "US", "exchange": "NASDAQ", "symbols": "AAPL"})
        assert res.status_code == 429
        assert calls == 1


def test_vendor_error_remains_private(isolated_redis):
    def handler(request):
        return httpx.Response(429, text="do-not-expose")

    with client_for(isolated_redis, handler=handler) as client:
        res = client.post(f"{PREFIX}/internal/collect", headers=AUTH, json={"instruments": [SECURITY]})
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "QUOTE_PROVIDER_RATE_LIMITED"
        assert "do-not-expose" not in res.text


@pytest.mark.parametrize("options", [
    {"mock_provider_enabled": True},
    {"provider_enabled": True, "provider_api_key": "fake-test-key"},
])
def test_production_fails_closed_without_rights_or_on_mock(isolated_redis, options):
    settings = Settings(app_env="production", redis_url=isolated_redis, **options)
    with pytest.raises(ValueError), TestClient(create_app(settings)):
        pass
