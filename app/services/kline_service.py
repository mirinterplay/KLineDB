"""Service layer for K-line query use cases."""

from datetime import date

from sqlalchemy.orm import Session

from app.repositories.kline_repo import KlineRepository


class KlineService:
    """Application service for querying K-line data.

    Args:
        db: SQLAlchemy session.
    """

    def __init__(self, db: Session) -> None:
        self.repo = KlineRepository(db)

    def get_kline(
        self,
        code: str,
        start: date | None,
        end: date | None,
        fq: str = '前复权',
        page: int = 1,
        page_size: int = 200,
    ) -> tuple[list, int]:
        """Query K-line records for a stock.

        Args:
            code: Stock code.
            start: Inclusive start date.
            end: Inclusive end date.
            fq: Adjustment type.
            page: Page number starting from 1.
            page_size: Number of rows per page.

        Returns:
            A tuple of (rows, total_count).
        """
        total = self.repo.count_kline(code=code, start=start, end=end, fq=fq)
        rows = self.repo.query_kline(
            code=code,
            start=start,
            end=end,
            fq=fq,
            page=page,
            page_size=page_size,
        )
        return rows, total
