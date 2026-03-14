"""Schemas for trade-calendar style APIs."""

from datetime import date

from pydantic import BaseModel


class TradeDayResponse(BaseModel):
    """Single trade day response.

    Attributes:
        date: Requested date.
        is_trade_day: Whether date exists in market data.
    """

    date: date
    is_trade_day: bool


class NearestTradeDayResponse(BaseModel):
    """Nearest trade day response.

    Attributes:
        date: Anchor date.
        trade_day: Nearest trading day or null.
    """

    date: date
    trade_day: date | None
