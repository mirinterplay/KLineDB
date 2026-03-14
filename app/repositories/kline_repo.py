"""Repository for K-line data persistence and queries.

Provides upsert and query operations on daily K-line table.
"""

from datetime import date

from sqlalchemy import Select, and_, func, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from app.models.stock_kline_day import StockKlineDay


class KlineRepository:
    """Data access object for daily K-line records.

    Args:
        db: SQLAlchemy session.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_latest_trade_date(self, symbol: str, fq: str = '前复权') -> date | None:
        """Get the latest stored trade date for one stock.

        Args:
            symbol: Stock symbol.
            fq: Adjustment type.

        Returns:
            Latest trade date if present, otherwise ``None``.
        """
        stmt = select(func.max(StockKlineDay.trade_date)).where(
            StockKlineDay.symbol == symbol,
            StockKlineDay.fq == fq,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def upsert_batch(self, rows: list[dict]) -> int:
        """Bulk upsert K-line rows.

        Args:
            rows: Parsed K-line row dictionaries.

        Returns:
            Number of affected rows reported by MySQL driver.
        """
        if not rows:
            return 0

        stmt = insert(StockKlineDay).values(rows)
        update_cols = {
            'open': stmt.inserted.open,
            'close': stmt.inserted.close,
            'high': stmt.inserted.high,
            'low': stmt.inserted.low,
            'volume': stmt.inserted.volume,
            'amount': stmt.inserted.amount,
            'amplitude': stmt.inserted.amplitude,
            'pct_change': stmt.inserted.pct_change,
            'change': stmt.inserted.change,
            'turnover_rate': stmt.inserted.turnover_rate,
            'updated_at': stmt.inserted.updated_at,
        }
        ondup = stmt.on_duplicate_key_update(**update_cols)
        result = self.db.execute(ondup)
        return result.rowcount or 0

    def count_kline(
        self,
        symbol: str,
        start: date | None,
        end: date | None,
        fq: str,
    ) -> int:
        """Count K-line rows for a stock with optional date range.

        Args:
            symbol: Stock symbol.
            start: Inclusive start date.
            end: Inclusive end date.
            fq: Adjustment type.

        Returns:
            Total number of matched rows.
        """
        stmt = select(func.count()).select_from(StockKlineDay).where(
            StockKlineDay.symbol == symbol,
            StockKlineDay.fq == fq,
        )
        if start:
            stmt = stmt.where(StockKlineDay.trade_date >= start)
        if end:
            stmt = stmt.where(StockKlineDay.trade_date <= end)
        return int(self.db.execute(stmt).scalar_one() or 0)

    def query_kline(
        self,
        symbol: str,
        start: date | None,
        end: date | None,
        fq: str,
        page: int = 1,
        page_size: int = 200,
    ) -> list[StockKlineDay]:
        """Query K-line rows by symbol and date range with pagination.

        Args:
            symbol: Stock symbol.
            start: Inclusive start date.
            end: Inclusive end date.
            fq: Adjustment type.
            page: Page number starting from 1.
            page_size: Number of rows per page.

        Returns:
            Ordered K-line rows in descending trade date.
        """
        stmt: Select = select(StockKlineDay).where(
            StockKlineDay.symbol == symbol,
            StockKlineDay.fq == fq,
        )
        if start:
            stmt = stmt.where(StockKlineDay.trade_date >= start)
        if end:
            stmt = stmt.where(StockKlineDay.trade_date <= end)

        offset = (page - 1) * page_size
        stmt = stmt.order_by(StockKlineDay.trade_date.desc()).offset(offset).limit(page_size)
        return self.db.execute(stmt).scalars().all()

    def query_multi_kline(
        self,
        symbols: list[str],
        start: date | None,
        end: date | None,
        fq: str,
    ) -> list[StockKlineDay]:
        """Query K-line rows for multiple stocks in one date range.

        Args:
            symbols: Stock symbol list.
            start: Inclusive start date.
            end: Inclusive end date.
            fq: Adjustment type.

        Returns:
            Ordered K-line rows by date then symbol.
        """
        if not symbols:
            return []

        stmt: Select = select(StockKlineDay).where(
            StockKlineDay.symbol.in_(symbols),
            StockKlineDay.fq == fq,
        )
        if start:
            stmt = stmt.where(StockKlineDay.trade_date >= start)
        if end:
            stmt = stmt.where(StockKlineDay.trade_date <= end)

        stmt = stmt.order_by(StockKlineDay.trade_date.asc(), StockKlineDay.symbol.asc())
        return self.db.execute(stmt).scalars().all()

    def query_kline_by_date(
        self,
        trade_date: date,
        fq: str,
        symbols: list[str] | None = None,
    ) -> list[StockKlineDay]:
        """Query cross-sectional K-line rows for one trading day.

        Args:
            trade_date: Trading date.
            fq: Adjustment type.
            symbols: Optional stock symbol filter.

        Returns:
            Matched rows ordered by symbol.
        """
        stmt: Select = select(StockKlineDay).where(
            StockKlineDay.trade_date == trade_date,
            StockKlineDay.fq == fq,
        )
        if symbols:
            stmt = stmt.where(StockKlineDay.symbol.in_(symbols))

        stmt = stmt.order_by(StockKlineDay.symbol.asc())
        return self.db.execute(stmt).scalars().all()

    def list_trade_days(
        self,
        start: date,
        end: date,
    ) -> list[date]:
        """List distinct trade days from market data.

        Args:
            start: Inclusive start date.
            end: Inclusive end date.

        Returns:
            Sorted trade-day list.
        """
        stmt = (
            select(StockKlineDay.trade_date)
            .where(
                and_(
                    StockKlineDay.trade_date >= start,
                    StockKlineDay.trade_date <= end,
                )
            )
            .group_by(StockKlineDay.trade_date)
            .order_by(StockKlineDay.trade_date.asc())
        )
        return [row[0] for row in self.db.execute(stmt).all()]

    def has_trade_day(self, day: date) -> bool:
        """Check whether a date exists in market data.

        Args:
            day: Date to check.

        Returns:
            ``True`` if at least one K-line row exists.
        """
        stmt = select(func.count()).select_from(StockKlineDay).where(StockKlineDay.trade_date == day)
        return bool(self.db.execute(stmt).scalar_one() or 0)

    def get_next_trade_day(self, day: date) -> date | None:
        """Get nearest trade day after input date.

        Args:
            day: Anchor date.

        Returns:
            Next trade day if present.
        """
        stmt = (
            select(StockKlineDay.trade_date)
            .where(StockKlineDay.trade_date > day)
            .group_by(StockKlineDay.trade_date)
            .order_by(StockKlineDay.trade_date.asc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_prev_trade_day(self, day: date) -> date | None:
        """Get nearest trade day before input date.

        Args:
            day: Anchor date.

        Returns:
            Previous trade day if present.
        """
        stmt = (
            select(StockKlineDay.trade_date)
            .where(StockKlineDay.trade_date < day)
            .group_by(StockKlineDay.trade_date)
            .order_by(StockKlineDay.trade_date.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()
