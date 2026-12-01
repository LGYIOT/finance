import asyncio
from datetime import datetime, timezone
from time import monotonic
from typing import Any

import httpx

from ..domain import FundNav, Instrument, InstrumentType, Market, NormalizedBoard, NormalizedQuote
from .base import ProviderError, ProviderRateLimited
from .normalize import normalize_twelvedata_quote


class TwelveDataProvider:
    """Quotes only. Vendor authorization is sent in a header, never in subrequest URLs."""

    name = "Twelve Data"

    def __init__(self, api_key: str, base_url: str, timeout: float = 8.0,
                 batch_size: int = 20, *, transport: httpx.AsyncBaseTransport | None = None):
        self.api_key, self.base_url = api_key, base_url.rstrip("/")
        self.timeout, self.batch_size, self.transport = timeout, batch_size, transport
        self._blocked_until = 0.0
        self._quota_until = 0.0
        self._consecutive_failures = 0
        self._lock = asyncio.Lock()

    @staticmethod
    def _request_path(instrument: Instrument) -> str:
        symbol = instrument.provider_symbol or instrument.symbol
        params = {"symbol": symbol}
        if ":" not in symbol:
            params["exchange"] = instrument.exchange
        return "/quote?" + str(httpx.QueryParams(params))

    @staticmethod
    def _is_rate_limited(value: dict[str, Any]) -> bool:
        return str(value.get("code")) == "429"

    def _stop_for_quota(self, retry_after: str | None = None) -> None:
        seconds = 60
        if retry_after:
            try:
                seconds = max(1, int(retry_after))
            except ValueError:
                from email.utils import parsedate_to_datetime
                try:
                    seconds = max(1, (parsedate_to_datetime(retry_after)
                                     - datetime.now(timezone.utc)).total_seconds())
                except (ValueError, TypeError, OverflowError):
                    pass
        self._quota_until = monotonic() + seconds

    async def _post_batch(self, client: httpx.AsyncClient, batch: list[Instrument]) -> dict[str, Any]:
        # The vendor's support guide documents id-to-path JSON without nested credentials.
        body = {f"q{i}": self._request_path(item) for i, item in enumerate(batch)}
        for attempt in range(2):
            try:
                response = await client.post(f"{self.base_url}/batch", json=body,
                    headers={"Authorization": f"apikey {self.api_key}"})
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                if attempt == 0:
                    await asyncio.sleep(0.2)
                    continue
                raise ProviderError("Market data provider unavailable") from exc
            except httpx.HTTPError as exc:
                # Do not replay a POST whose upstream processing status is unknown.
                raise ProviderError("Market data provider unavailable") from exc
            if response.status_code == 429:
                self._stop_for_quota(response.headers.get("Retry-After"))
                raise ProviderRateLimited("Market data quota exceeded")
            if response.is_error:
                raise ProviderError("Market data provider unavailable")
            try:
                data = response.json()
            except ValueError as exc:
                raise ProviderError("Invalid provider batch response") from exc
            if not isinstance(data, dict):
                raise ProviderError("Invalid provider batch response")
            if self._is_rate_limited(data):
                self._stop_for_quota(response.headers.get("Retry-After"))
                raise ProviderRateLimited("Market data quota exceeded")
            if data.get("status") == "error":
                raise ProviderError("Market data provider rejected batch")
            results = data.get("data", data)
            if not isinstance(results, dict) or not any(f"q{i}" in results for i in range(len(batch))):
                raise ProviderError("Invalid provider batch response")
            return results
        raise ProviderError("Market data provider unavailable")

    async def get_quotes(self, instruments: list[Instrument]) -> list[NormalizedQuote]:
        instruments = [i for i in instruments if i.instrument_type != InstrumentType.OPEN_END_FUND]
        if not instruments:
            return []
        results: list[NormalizedQuote] = []
        async with self._lock:
            if monotonic() < self._quota_until:
                raise ProviderRateLimited("Market data provider cooling down")
            if monotonic() < self._blocked_until:
                raise ProviderError("Market data provider cooling down")
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport, trust_env=False) as client:
                for start in range(0, len(instruments), self.batch_size):
                    batch = instruments[start:start + self.batch_size]
                    try:
                        payload = await self._post_batch(client, batch)
                    except ProviderRateLimited:
                        if results:
                            break
                        raise
                    except ProviderError:
                        self._consecutive_failures += 1
                        if self._consecutive_failures >= 3:
                            self._blocked_until = monotonic() + 30
                            self._consecutive_failures = 0
                        if results:
                            break
                        raise
                    self._consecutive_failures = 0
                    fetched_at = datetime.now(timezone.utc)
                    rate_limited = False
                    for i, instrument in enumerate(batch):
                        item = payload.get(f"q{i}")
                        if not isinstance(item, dict):
                            continue
                        rate_limited |= self._is_rate_limited(item)
                        if item.get("status") in ("error", "failed"):
                            continue
                        item = item.get("response", item.get("data", item))
                        if not isinstance(item, dict):
                            continue
                        rate_limited |= self._is_rate_limited(item)
                        if item.get("status") in ("error", "failed") or self._is_rate_limited(item):
                            continue
                        try:
                            results.append(normalize_twelvedata_quote(instrument, item, fetched_at))
                        except ValueError:
                            continue
                    if rate_limited:
                        self._stop_for_quota()
                        if not results:
                            raise ProviderRateLimited("Market data quota exceeded")
                        break
        return results

    async def get_indices(self, market: Market) -> list[NormalizedQuote]:
        raise ProviderError("Index catalog is not configured for this provider account")

    async def get_boards(self, market: Market, board_type: str) -> list[NormalizedBoard]:
        raise ProviderError("Sector/board coverage is not configured for this provider account")

    async def search_instruments(self, query: str, market: Market | None = None) -> list[Instrument]:
        raise ProviderError("Instrument catalog search is not configured")

    async def get_fund_nav(self, fund_codes: list[str]) -> list[FundNav]:
        raise ProviderError("Open-end fund NAV source is not configured")
