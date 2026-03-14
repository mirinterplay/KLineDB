"""Manual synchronization API routes."""

import logging
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db_session
from app.services.sync_service import SyncService
from collector.stock_collector import StockCollector

router = APIRouter(prefix='/sync', tags=['sync'])
settings = get_settings()
logger = logging.getLogger(__name__)


def _reject_symbols_query(request: Request) -> None:
    """Reject deprecated symbols query parameter for sync endpoints."""
    if request.query_params.get('symbols') is not None or request.query_params.get('codes') is not None:
        raise HTTPException(
            status_code=400,
            detail='`symbols/codes` query parameter is disabled. Use full-market sync endpoints without symbols.',
        )


@router.post('/stock-list')
def sync_stock_list(db: Session = Depends(get_db_session)):
    """Trigger stock-list synchronization manually.

    Args:
        db: Request-scoped SQLAlchemy session.

    Returns:
        Dictionary with inserted/updated/delisted counts.

    Raises:
        HTTPException: If provider call or synchronization fails.
    """
    service = SyncService(db)
    try:
        logger.info('manual trigger: /sync/stock-list')
        stocks = StockCollector().fetch_stock_list()
        return service.sync_stock_list(stocks=stocks)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post('/kline/full')
def sync_kline_full(
    request: Request,
    db: Session = Depends(get_db_session),
):
    """Trigger full K-line synchronization manually.

    Args:
        db: Request-scoped SQLAlchemy session.

    Returns:
        Summary dictionary for full sync execution.
    """
    _reject_symbols_query(request)
    logger.info('manual trigger: /sync/kline/full')
    service = SyncService(db)
    summary = service.sync_kline_full()
    return summary.__dict__


@router.post('/kline/increment')
def sync_kline_increment(
    request: Request,
    db: Session = Depends(get_db_session),
):
    """Trigger incremental K-line synchronization manually.

    Args:
        db: Request-scoped SQLAlchemy session.

    Returns:
        Summary dictionary for incremental sync execution.
    """
    _reject_symbols_query(request)
    logger.info('manual trigger: /sync/kline/increment')
    service = SyncService(db)
    summary = service.sync_kline_increment()
    return summary.__dict__


@router.post('/test/clear')
def clear_test_data(
    clear_stock_basic: bool = Query(True, description='是否清空 stock_basic', examples=[True]),
    clear_kline: bool = Query(True, description='是否清空 stock_kline_day', examples=[True]),
    clear_logs: bool = Query(True, description='是否清空 data_sync_log', examples=[True]),
    clear_tasks: bool = Query(False, description='是否清空 sync_task_config', examples=[False]),
    db: Session = Depends(get_db_session),
):
    """Clear test data tables.

    This endpoint is protected by ``ALLOW_TEST_DATA_RESET`` and should only be
    enabled in test environments.

    Args:
        clear_stock_basic: Whether to delete stock basic table data.
        clear_kline: Whether to delete daily K-line table data.
        clear_logs: Whether to delete sync log table data.
        clear_tasks: Whether to delete task config table data.
        db: Request-scoped SQLAlchemy session.

    Returns:
        Deleted row counts for selected tables.

    Raises:
        HTTPException: If reset feature is disabled.
    """
    if not settings.allow_test_data_reset:
        raise HTTPException(
            status_code=403,
            detail='Test data reset is disabled. Set ALLOW_TEST_DATA_RESET=true to enable.',
        )

    service = SyncService(db)
    deleted = service.clear_test_data(
        clear_stock_basic=clear_stock_basic,
        clear_kline=clear_kline,
        clear_logs=clear_logs,
        clear_tasks=clear_tasks,
    )
    return {
        'ok': True,
        'deleted': deleted,
    }
