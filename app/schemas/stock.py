"""Pydantic schemas for stock metadata APIs."""

from datetime import date

from pydantic import BaseModel


class StockItem(BaseModel):
    """Single stock metadata item returned by API.

    Attributes:
        symbol: Stock symbol.
        name: Stock name.
        cate: Security category.
        exchange: Exchange identifier.
        list_date: Listing date.
        delist_date: Delisting date.
        status: Trading status.
        kline_count: Number of related K-line rows.
    """

    symbol: str
    name: str
    cate: str
    exchange: str | None
    list_date: date | None
    delist_date: date | None
    status: int
    kline_count: int


class StockListResponse(BaseModel):
    """Response payload for stock list API.

    Attributes:
        count: Number of returned items.
        items: Stock metadata items.
    """

    count: int
    items: list[StockItem]
