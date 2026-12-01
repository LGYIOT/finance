# FastAPI market data service

This is an additive Python backend alongside the existing Android Gradle/Kotlin project.
It runs on FastAPI and Redis; neither MySQL nor a WeChat client is needed for this quote slice.
Use Redis 7+, reachable privately. The backend Dockerfile builds the API image only.

## Local development

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

No source is enabled by default. Set `MOCK_PROVIDER_ENABLED=true` locally for deterministic,
clearly labeled quotes. Mock mode is disallowed in production. For authorized Twelve Data
development testing, use `PROVIDER_ENABLED=true` with a key supplied via secrets, not source control.
Enable the live source in production only after the [licensing gate](../docs/MARKET_DATA_LICENSING.md)
is cleared; `PROVIDER_PUBLIC_DISPLAY_APPROVED=true` records that operator decision.

- Use a high-entropy `COLLECTOR_TOKEN` and restrict collector access to internal networks.
  `POST /api/v1/market/internal/collect` requires Bearer auth and a body like
  `{"instruments":[{"market":"US","exchange":"NASDAQ","symbol":"AAPL"}]}`.
- Read `GET /api/v1/market/quotes?market=US&exchange=NASDAQ&symbols=AAPL`.
  Exchange may be omitted if only one matching exchange is cached. Cross-listed results
  must be disambiguated by specifying an exchange. The public API never calls the vendor.
- Futures, boards, NAV, and unsupported instruments are not inferred from stock quotes.
  Market and delay status remain unknown when the vendor does not provide enough information.
- The public quote route applies a Redis-backed IP limit. In production, configure proxy trust
  at the server and do not trust arbitrary client-supplied forwarding headers. Retention is
  configurable for default/closed-market/index snapshots, subject to the vendor agreement.
- Configure the provider batch size and collection cadence to your actual credit limits.
  The adapter uses bounded connection retries plus process-local cooldown/circuit breaker;
  plan-wide distributed credit accounting and automated scheduling are not implemented.

## Tests

```bash
cd backend
python -m pytest -q
# Explicitly run the Redis integration subset:
TEST_REDIS_URL=redis://127.0.0.1:6379/0 python -m pytest -q -m integration
```

Use an isolated test Redis, never a production database. If `redis-server` is on PATH, the
suite starts an instance on loopback; `TEST_REDIS_SERVER` can point to a specific binary.
Without a test Redis or Redis binary the integration tests are skipped. CI supplies Redis
and treats connection failures as test failures. Vendor HTTP is simulated; no API key is needed.
