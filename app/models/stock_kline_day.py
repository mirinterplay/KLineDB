"""Daily K-line market data model.

Stores OHLCV and related indicators for each stock and trade date.
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StockKlineDay(Base):
    """ORM model for daily K-line records.

    Attributes:
        id: Surrogate primary key.
        code: Stock code.
        trade_date: Trading date.
        fq: Adjustment type.
        open: Opening price.
        close: Closing price.
        high: Highest price.
        low: Lowest price.
        volume: Trading volume.
        amount: Trading amount.
        amplitude: Intraday amplitude.
        pct_change: Percentage change.
        change: Absolute price change.
        turnover_rate: Turnover rate.
        created_at: Creation timestamp.
        updated_at: Last update timestamp.
    """

    __tablename__ = 'stock_kline_day'
    __table_args__ = (
        UniqueConstraint('code', 'trade_date', 'fq', name='uq_code_date_fq'),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), index=True)
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    fq: Mapped[str] = mapped_column(String(16), default='前复权')

    open: Mapped[float] = mapped_column(Numeric(18, 4))
    close: Mapped[float] = mapped_column(Numeric(18, 4))
    high: Mapped[float] = mapped_column(Numeric(18, 4))
    low: Mapped[float] = mapped_column(Numeric(18, 4))
    volume: Mapped[float] = mapped_column(Numeric(24, 4), default=0)
    amount: Mapped[float] = mapped_column(Numeric(24, 4), default=0)
    amplitude: Mapped[float] = mapped_column(Numeric(10, 4), default=0)
    pct_change: Mapped[float] = mapped_column(Numeric(10, 4), default=0)
    change: Mapped[float] = mapped_column(Numeric(18, 4), default=0)
    turnover_rate: Mapped[float] = mapped_column(Numeric(10, 4), default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
