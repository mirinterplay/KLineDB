"""Repository for K-line data persistence and queries.

Provides upsert and query operations on daily K-line table.
"""

from datetime import date

from sqlalchemy import Select, func, select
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

    def get_latest_trade_date(self, code: str, fq: str = '前复权') -> date | None:
        """Get the latest stored trade date for one stock.

        Args:
            code: Stock code.
            fq: Adjustment type.

        Returns:
            Latest trade date if present, otherwise ``None``.
        """
        stmt = select(func.max(StockKlineDay.trade_date)).where(
            StockKlineDay.code == code,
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
        code: str,
        start: date | None,
        end: date | None,
        fq: str,
    ) -> int:
        """Count K-line rows for a stock with optional date range.

        Args:
            code: Stock code.
            start: Inclusive start date.
            end: Inclusive end date.
            fq: Adjustment type.

        Returns:
            Total number of matched rows.
        """
        stmt = select(func.count()).select_from(StockKlineDay).where(
            StockKlineDay.code == code,
            StockKlineDay.fq == fq,
        )
        if start:
            stmt = stmt.where(StockKlineDay.trade_date >= start)
        if end:
            stmt = stmt.where(StockKlineDay.trade_date <= end)
        return int(self.db.execute(stmt).scalar_one() or 0)

    def query_kline(
        self,
        code: str,
        start: date | None,
        end: date | None,
        fq: str,
        page: int = 1,
        page_size: int = 200,
    ) -> list[StockKlineDay]:
        """Query K-line rows by code and date range with pagination.

        Args:
            code: Stock code.
            start: Inclusive start date.
            end: Inclusive end date.
            fq: Adjustment type.
            page: Page number starting from 1.
            page_size: Number of rows per page.

        Returns:
            Ordered K-line rows in descending trade date.
        """
        stmt: Select = select(StockKlineDay).where(
            StockKlineDay.code == code,
            StockKlineDay.fq == fq,
        )
        if start:
            stmt = stmt.where(StockKlineDay.trade_date >= start)
        if end:
            stmt = stmt.where(StockKlineDay.trade_date <= end)

        offset = (page - 1) * page_size
        stmt = stmt.order_by(StockKlineDay.trade_date.desc()).offset(offset).limit(page_size)
        return self.db.execute(stmt).scalars().all()
