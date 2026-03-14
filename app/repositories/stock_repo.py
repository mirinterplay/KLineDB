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

    def list_active_codes(self) -> list[str]:
        """List active stock codes.

        Returns:
            A list of stock codes with status ``1``.
        """
        stmt = select(StockBasic.code).where(StockBasic.status == 1)
        return [row[0] for row in self.db.execute(stmt).all()]

    def get_by_code(self, code: str) -> StockBasic | None:
        """Get stock metadata by code.

        Args:
            code: Stock code.

        Returns:
            Matching ``StockBasic`` record if found, otherwise ``None``.
        """
        stmt = select(StockBasic).where(StockBasic.code == code)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_by_codes(self, codes: list[str]) -> list[StockBasic]:
        """List stock metadata by code set.

        Args:
            codes: Stock codes.

        Returns:
            Matched stock records ordered by code.
        """
        if not codes:
            return []
        stmt = select(StockBasic).where(StockBasic.code.in_(codes)).order_by(StockBasic.code.asc())
        return self.db.execute(stmt).scalars().all()

    def upsert(
        self,
        code: str,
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
            code: Stock code.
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
        stock = self.get_by_code(code)
        if stock is None:
            stock = StockBasic(
                code=code,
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

    def mark_delisted_codes(self, alive_codes: set[str]) -> int:
        """Mark missing active codes as delisted.

        Args:
            alive_codes: Codes present in the latest provider stock list.

        Returns:
            Number of records updated from active to delisted.
        """
        stmt = select(StockBasic).where(StockBasic.status == 1)
        active = self.db.execute(stmt).scalars().all()
        changed = 0
        for stock in active:
            if stock.code not in alive_codes:
                stock.status = 0
                stock.delist_date = date.today()
                changed += 1
        return changed
