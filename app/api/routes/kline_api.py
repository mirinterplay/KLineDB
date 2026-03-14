"""K-line query API routes."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.kline import KlineItem, KlineResponse
from app.services.kline_service import KlineService

router = APIRouter(prefix='/kline', tags=['kline'])


@router.get('', response_model=KlineResponse)
def get_kline(
    symbol: str = Query(..., description='股票代码', examples=['600519']),
    start: date | None = Query(None, description='开始日期 YYYY-MM-DD', examples=['2024-01-01']),
    end: date | None = Query(None, description='结束日期 YYYY-MM-DD', examples=['2024-12-31']),
    fq: str = Query('前复权', description='复权类型', examples=['前复权']),
    ktype: str = Query('day', description='K线类型，目前仅支持 day', examples=['day']),
    page: int = Query(1, ge=1, description='页码，从 1 开始', examples=[1]),
    page_size: int = Query(200, ge=1, le=1000, description='每页条数，默认 200', examples=[200]),
    db: Session = Depends(get_db_session),
):
    """Query daily K-line data for one stock.

    Args:
        symbol: Stock symbol.
        start: Optional inclusive start date.
        end: Optional inclusive end date.
        fq: Adjustment type.
        ktype: K-line type. Only ``day`` is supported currently.
        page: Page number starting from 1.
        page_size: Number of rows per page.
        db: Request-scoped SQLAlchemy session.

    Returns:
        K-line response payload.
    """
    if ktype != 'day':
        return KlineResponse(symbol=symbol, fq=fq, total=0, count=0, page=page, page_size=page_size, items=[])

    service = KlineService(db)
    rows, total = service.get_kline(
        symbol=symbol,
        start=start,
        end=end,
        fq=fq,
        page=page,
        page_size=page_size,
    )
    items = [KlineItem.model_validate(row) for row in rows]
    return KlineResponse(
        symbol=symbol,
        fq=fq,
        total=total,
        count=len(items),
        page=page,
        page_size=page_size,
        items=items,
    )
