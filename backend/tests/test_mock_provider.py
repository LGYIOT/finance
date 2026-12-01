import pytest
from app.domain import Instrument, Market
from app.providers.mock import MockProvider

@pytest.mark.asyncio
async def test_mock_quotes_are_explicitly_marked():
    quote = (await MockProvider().get_quotes([Instrument(market=Market.US, exchange="NASDAQ", symbol="TEST")]))[0]
    assert quote.is_mock is True
    assert quote.provider.startswith("MOCK")
