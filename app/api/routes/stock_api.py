"""Stock metadata API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.stock import StockItem, StockListResponse
from app.services.stock_service import StockService

router = APIRouter(prefix='/stocks', tags=['stocks'])


@router.get('', response_model=StockListResponse)
def list_stocks(
    status: int | None = Query(1, description='1=上市,0=退市, null=全部', examples=[1]),
    limit: int = Query(5000, ge=1, le=20000, examples=[100]),
    offset: int = Query(0, ge=0, examples=[0]),
    db: Session = Depends(get_db_session),
):
    """List stocks with optional status filter.

    Args:
        status: ``1`` for active, ``0`` for delisted, ``None`` for all.
        limit: Maximum rows to return.
        offset: Pagination offset.
        db: Request-scoped SQLAlchemy session.

    Returns:
        Stock list response payload.
    """
    service = StockService(db)
    rows = service.list_stocks(status=status, limit=limit, offset=offset)
    items = [
        StockItem(
            symbol=stock.symbol,
            name=stock.name,
            cate=stock.cate,
            exchange=stock.exchange,
            list_date=stock.list_date,
            delist_date=stock.delist_date,
            status=stock.status,
            kline_count=int(kline_count or 0),
        )
        for stock, kline_count in rows
    ]
    return StockListResponse(count=len(items), items=items)
