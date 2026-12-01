from datetime import datetime
from decimal import Decimal
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class Market(str, Enum):
    CN = "CN"
    HK = "HK"
    US = "US"

class InstrumentType(str, Enum):
    STOCK = "STOCK"
    ETF = "ETF"
    INDEX = "INDEX"
    OPEN_END_FUND = "OPEN_END_FUND"

class DelayStatus(str, Enum):
    REALTIME = "REALTIME"
    DELAYED = "DELAYED"
    UNKNOWN = "UNKNOWN"

class Freshness(str, Enum):
    FRESH = "FRESH"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"

class MarketStatus(str, Enum):
    PRE_MARKET = "PRE_MARKET"
    OPEN = "OPEN"
    BREAK = "BREAK"
    CLOSED = "CLOSED"
    AFTER_HOURS = "AFTER_HOURS"
    UNKNOWN = "UNKNOWN"

MARKET_EXCHANGES = {
    Market.CN: {"SSE", "SZSE", "BSE"},
    Market.HK: {"HKEX"},
    Market.US: {"NASDAQ", "NYSE", "NYSEARCA", "NYSEAMERICAN", "CBOE", "BATS", "IEX"},
}


def instrument_identity(market: Market | str, exchange: str, symbol: str) -> str:
    return f"{Market(market).value}:{exchange.upper()}:{symbol.upper()}"


class Instrument(BaseModel):
    model_config = ConfigDict(frozen=True)
    market: Market
    exchange: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9]+$")
    symbol: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9.^_-]+$")
    name: str | None = None
    instrument_type: InstrumentType = InstrumentType.STOCK
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")
    timezone: str | None = None
    provider_symbol: str | None = Field(
        default=None, max_length=64, pattern=r"^[A-Za-z0-9.^_-]+(?::[A-Za-z0-9]+)?$"
    )

    @field_validator("symbol", "exchange", "currency")
    @classmethod
    def normalize_case(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None

    @model_validator(mode="after")
    def validate_exchange(self):
        if self.exchange not in MARKET_EXCHANGES[self.market]:
            raise ValueError("Exchange is not supported for this market")
        return self

    @property
    def identity(self) -> str:
        return instrument_identity(self.market, self.exchange, self.symbol)

class NormalizedQuote(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    market: Market
    exchange: str
    symbol: str
    name: str | None = None
    instrument_type: InstrumentType = InstrumentType.STOCK
    currency: str | None = None
    last_price: Decimal | None = None
    previous_close: Decimal | None = None
    change: Decimal | None = None
    change_percent: Decimal | None = None
    volume: Decimal | None = None
    turnover: Decimal | None = None
    market_status: MarketStatus = MarketStatus.UNKNOWN
    delay_status: DelayStatus = DelayStatus.UNKNOWN
    freshness: Freshness = Freshness.FRESH
    provider: str
    provider_timestamp: datetime | None = None
    fetched_at: datetime
    is_mock: bool = False

class NormalizedBoard(BaseModel):
    market: Market
    board_id: str
    name: str
    board_type: str
    classification_source: str
    change_percent: Decimal | None = None
    provider: str

class FundNav(BaseModel):
    code: str
    name: str | None = None
    nav: Decimal
    nav_date: str
    currency: str | None = None
    provider: str
