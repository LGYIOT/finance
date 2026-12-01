from datetime import datetime, timezone
from decimal import Decimal
from ..domain import Instrument, Market, NormalizedQuote, NormalizedBoard, FundNav, Freshness, DelayStatus, MarketStatus
from .base import ProviderError

class MockProvider:
    """Deterministic test/development provider. Never use for production display."""
    name = "MOCK (DEVELOPMENT ONLY)"

    async def get_quotes(self, instruments: list[Instrument]) -> list[NormalizedQuote]:
        now = datetime.now(timezone.utc)
        return [NormalizedQuote(
            market=i.market, exchange=i.exchange, symbol=i.symbol, name=i.name,
            instrument_type=i.instrument_type, currency=i.currency,
            last_price=Decimal("1.00"), previous_close=Decimal("1.00"),
            change=Decimal("0"), change_percent=Decimal("0"),
            market_status=MarketStatus.UNKNOWN, delay_status=DelayStatus.UNKNOWN,
            freshness=Freshness.FRESH, provider=self.name, fetched_at=now, is_mock=True,
        ) for i in instruments]

    async def get_indices(self, market: Market) -> list[NormalizedQuote]:
        return await self.get_quotes([])

    async def get_boards(self, market: Market, board_type: str) -> list[NormalizedBoard]:
        return []

    async def search_instruments(self, query: str, market: Market | None = None) -> list[Instrument]:
        return []

    async def get_fund_nav(self, fund_codes: list[str]) -> list[FundNav]:
        return []
