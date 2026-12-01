from hmac import compare_digest
from uuid import uuid4

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from ..domain import MARKET_EXCHANGES, Instrument, Market
from ..providers.base import ProviderError, ProviderRateLimited
from ..services.collector import QuoteCollector

router = APIRouter(prefix="/market", tags=["market"])


class CollectRequest(BaseModel):
    instruments: list[Instrument] = Field(min_length=1, max_length=500)


def response(data=None, *, status=200, code=None, message=None):
    return JSONResponse(
        status_code=status,
        content={
            "data": data,
            "meta": {"request_id": uuid4().hex},
            "error": {"code": code, "message": message} if code else None,
        },
    )


@router.get("/quotes")
async def get_quotes(request: Request, market: Market, symbols: str, exchange: str | None = None):
    requested = list(dict.fromkeys(s.strip().upper() for s in symbols.split(",") if s.strip()))
    if not requested or len(requested) > 100 or len(symbols) > 6500:
        return response(status=422, code="INVALID_SYMBOL", message="Provide 1 to 100 symbols.")
    exchanges = [exchange.strip().upper()] if exchange is not None else sorted(MARKET_EXCHANGES[market])
    try:
        groups = [
            [Instrument(market=market, exchange=item, symbol=symbol) for item in exchanges]
            for symbol in requested
        ]
    except ValidationError:
        return response(status=422, code="INVALID_SYMBOL", message="Invalid market, exchange, or symbol.")

    provider = request.app.state.provider
    if provider is None:
        return response(status=503, code="PROVIDER_DISABLED", message="No quote source is enabled.")
    cache = request.app.state.quote_cache
    ip = request.client.host if request.client else "unknown"
    if not await cache.allow_public_read(ip, request.app.state.settings.quote_rate_limit_per_minute):
        return response(status=429, code="RATE_LIMITED", message="Too many quote requests.")

    results = []
    for candidates in groups:
        quotes = await cache.get_many([cache.key(provider.name, item) for item in candidates])
        if len(quotes) > 1:
            return response(status=409, code="AMBIGUOUS_SYMBOL", message="Specify the exchange.")
        if not quotes:
            return response(status=503, code="QUOTE_UNAVAILABLE", message="No collected quote is available yet.")
        results.append(quotes[0].model_dump(mode="json"))
    return response(data=results)


@router.post("/internal/collect")
async def collect_quotes(payload: CollectRequest, request: Request, authorization: str | None = Header(default=None)):
    settings = request.app.state.settings
    expected = f"Bearer {settings.collector_token}".encode()
    if not settings.collector_token or not compare_digest((authorization or "").encode(), expected):
        return response(status=401, code="AUTH_REQUIRED", message="Collector authentication required.")
    provider = request.app.state.provider
    if provider is None:
        return response(status=503, code="PROVIDER_DISABLED", message="No provider enabled.")
    collector = QuoteCollector(provider, request.app.state.quote_cache)
    try:
        return response(data=await collector.collect(payload.instruments))
    except ProviderRateLimited:
        return response(status=503, code="QUOTE_PROVIDER_RATE_LIMITED", message="Quote source quota exceeded.")
    except ProviderError:
        return response(status=502, code="QUOTE_PROVIDER_UNAVAILABLE", message="Quote source temporarily unavailable.")
