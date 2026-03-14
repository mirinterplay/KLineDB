"""Pydantic schemas for K-line API responses."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class KlineItem(BaseModel):
    """Single K-line data item returned by API.

    Attributes:
        symbol: Stock symbol.
        trade_date: Trading date.
        fq: Adjustment type.
        open: Opening price.
        close: Closing price.
        high: Highest price.
        low: Lowest price.
        volume: Trading volume.
        amount: Trading amount.
        amplitude: Amplitude.
        pct_change: Percentage change.
        change: Absolute change.
        turnover_rate: Turnover rate.
    """

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    trade_date: date
    fq: str
    open: float
    close: float
    high: float
    low: float
    volume: float
    amount: float
    amplitude: float
    pct_change: float
    change: float
    turnover_rate: float


class KlineResponse(BaseModel):
    """Response payload for K-line query API.

    Attributes:
        symbol: Stock symbol.
        fq: Adjustment type.
        total: Total number of matched rows.
        count: Number of returned items in current page.
        page: Current page number.
        page_size: Current page size.
        items: K-line data items.
    """

    symbol: str
    fq: str
    total: int
    count: int
    page: int
    page_size: int
    items: list[KlineItem]
