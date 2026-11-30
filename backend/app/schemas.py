from datetime import datetime
from decimal import Decimal
from enum import Enum
from pydantic import BaseModel, ConfigDict

class Market(str, Enum):
    CN = "CN"
    HK = "HK"
    US = "US"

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

class Quote(BaseModel):
    model_config = ConfigDict(use_enum_values=True)
    market: Market
    exchange: str
    symbol: str
    name: str | None = None
    instrument_type: str = "EQUITY"
    currency: str | None = None
    last_price: Decimal | None = None
    previous_close: Decimal | None = None
    change: Decimal | None = None
    change_percent: Decimal | None = None
    volume: Decimal | None = None
    turnover: Decimal | None = None
    market_status: MarketStatus = MarketStatus.UNKNOWN
    delay_status: DelayStatus = DelayStatus.UNKNOWN
    freshness: Freshness = Freshness.UNAVAILABLE
    provider: str
    provider_timestamp: datetime | None = None
    fetched_at: datetime
    message: str | None = None
