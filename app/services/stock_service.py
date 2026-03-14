"""Service layer for stock metadata queries."""

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.stock_basic import StockBasic
from app.models.stock_kline_day import StockKlineDay


class StockService:
    """Application service for stock metadata APIs.

    Args:
        db: SQLAlchemy session.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_stocks(
        self,
        status: int | None = 1,
        limit: int = 5000,
        offset: int = 0,
    ) -> list[tuple[StockBasic, int]]:
        """List stocks with optional status filter and K-line row count.

        Args:
            status: ``1`` active, ``0`` delisted, ``None`` all.
            limit: Maximum rows to return.
            offset: Pagination offset.

        Returns:
            Tuples of stock metadata and related K-line record count.
        """
        kline_cnt_subq = (
            select(
                StockKlineDay.symbol.label('symbol'),
                func.count(StockKlineDay.id).label('kline_count'),
            )
            .group_by(StockKlineDay.symbol)
            .subquery()
        )

        stmt: Select = (
            select(StockBasic, func.coalesce(kline_cnt_subq.c.kline_count, 0))
            .outerjoin(kline_cnt_subq, StockBasic.symbol == kline_cnt_subq.c.symbol)
            .order_by(StockBasic.symbol.asc())
            .offset(offset)
            .limit(limit)
        )
        if status is not None:
            stmt = stmt.where(StockBasic.status == status)

        return self.db.execute(stmt).all()
