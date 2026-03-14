"""Repository for stock master data access.

Encapsulates CRUD and state transition operations for ``stock_basic``.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.stock_basic import StockBasic


class StockRepository:
    """Data access object for stock metadata.

    Args:
        db: SQLAlchemy session.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_active_symbols(self) -> list[str]:
        """List active stock symbols.

        Returns:
            A list of stock symbols with status ``1``.
        """
        stmt = select(StockBasic.symbol).where(StockBasic.status == 1)
        return [row[0] for row in self.db.execute(stmt).all()]

    def list_active_codes(self) -> list[str]:
        """Backward-compatible alias of ``list_active_symbols``."""
        return self.list_active_symbols()

    def get_by_symbol(self, symbol: str) -> StockBasic | None:
        """Get stock metadata by symbol.

        Args:
            symbol: Stock symbol.

        Returns:
            Matching ``StockBasic`` record if found, otherwise ``None``.
        """
        stmt = select(StockBasic).where(StockBasic.symbol == symbol)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_code(self, code: str) -> StockBasic | None:
        """Backward-compatible alias of ``get_by_symbol``."""
        return self.get_by_symbol(code)

    def list_by_symbols(self, symbols: list[str]) -> list[StockBasic]:
        """List stock metadata by symbol set.

        Args:
            symbols: Stock symbols.

        Returns:
            Matched stock records ordered by symbol.
        """
        if not symbols:
            return []
        stmt = select(StockBasic).where(StockBasic.symbol.in_(symbols)).order_by(StockBasic.symbol.asc())
        return self.db.execute(stmt).scalars().all()

    def list_by_codes(self, codes: list[str]) -> list[StockBasic]:
        """Backward-compatible alias of ``list_by_symbols``."""
        return self.list_by_symbols(codes)

    def upsert(
        self,
        symbol: str,
        name: str = '',
        cate: str = 'stock',
        exchange: str | None = None,
        list_date: date | None = None,
        delist_date: date | None = None,
        status: int = 1,
        remark: str | None = None,
    ) -> StockBasic:
        """Insert or update a stock metadata record.

        Args:
            symbol: Stock symbol.
            name: Stock name.
            cate: Security category.
            exchange: Exchange identifier.
            list_date: Listing date.
            delist_date: Delisting date.
            status: Trading status.
            remark: Optional comment.

        Returns:
            The created or updated ``StockBasic`` object.
        """
        stock = self.get_by_symbol(symbol)
        if stock is None:
            stock = StockBasic(
                symbol=symbol,
                name=name,
                cate=cate,
                exchange=exchange,
                list_date=list_date,
                delist_date=delist_date,
                status=status,
                remark=remark,
            )
            self.db.add(stock)
            return stock

        stock.name = name or stock.name
        stock.cate = cate or stock.cate
        stock.exchange = exchange
        stock.list_date = list_date
        stock.delist_date = delist_date
        stock.status = status
        stock.remark = remark
        return stock

    def mark_delisted_symbols(self, alive_symbols: set[str]) -> int:
        """Mark missing active symbols as delisted.

        Args:
            alive_symbols: Symbols present in the latest provider stock list.

        Returns:
            Number of records updated from active to delisted.
        """
        stmt = select(StockBasic).where(StockBasic.status == 1)
        active = self.db.execute(stmt).scalars().all()
        changed = 0
        for stock in active:
            if stock.symbol not in alive_symbols:
                stock.status = 0
                stock.delist_date = date.today()
                changed += 1
        return changed

    def mark_delisted_codes(self, alive_codes: set[str]) -> int:
        """Backward-compatible alias of ``mark_delisted_symbols``."""
        return self.mark_delisted_symbols(alive_codes)
