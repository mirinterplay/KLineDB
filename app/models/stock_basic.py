"""Stock master data model.

Defines metadata for listed/delisted stocks and supports IPO/delist lifecycle
tracking.
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, synonym

from app.db.base import Base


class StockBasic(Base):
    """ORM model for stock basic information.

    Attributes:
        id: Surrogate primary key.
        symbol: Stock symbol.
        code: Backward-compatible alias to ``symbol``.
        name: Stock name.
        cate: Security category, default ``stock``.
        exchange: Exchange identifier, such as SH/SZ.
        list_date: IPO date.
        delist_date: Delisting date.
        status: Trading status, ``1`` active and ``0`` delisted.
        remark: Additional notes.
        created_at: Creation timestamp.
        updated_at: Last update timestamp.
    """

    __tablename__ = 'stock_basic'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    # Keep legacy attribute name for compatibility while DB column is symbol.
    code = synonym('symbol')

    name: Mapped[str] = mapped_column(String(64), default='')
    cate: Mapped[str] = mapped_column(String(16), default='stock')
    exchange: Mapped[str | None] = mapped_column(String(16), nullable=True)
    list_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delist_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[int] = mapped_column(Integer, default=1, comment='1=上市,0=退市')
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
