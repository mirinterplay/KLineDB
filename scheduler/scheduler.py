"""Cron scheduler entrypoint.

Registers and runs periodic synchronization jobs for stock list and K-line data.
"""

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.sync_service import SyncService
from collector.stock_collector import StockCollector

settings = get_settings()


def _cron(expr: str) -> CronTrigger:
    """Parse five-field cron expression to APScheduler trigger.

    Args:
        expr: Cron expression in ``minute hour day month weekday`` format.

    Returns:
        APScheduler ``CronTrigger`` object.
    """
    minute, hour, day, month, weekday = expr.split()
    return CronTrigger(
        minute=minute,
        hour=hour,
        day=day,
        month=month,
        day_of_week=weekday,
        timezone=settings.timezone,
    )


def run_sync_stock_list() -> None:
    """Execute stock-list synchronization job once."""
    db = SessionLocal()
    try:
        service = SyncService(db)
        stocks = StockCollector().fetch_stock_list()
        service.sync_stock_list(stocks=stocks)
    finally:
        db.close()


def run_sync_kline_full() -> None:
    """Execute full K-line synchronization job once."""
    db = SessionLocal()
    try:
        service = SyncService(db)
        service.sync_kline_full()
    finally:
        db.close()


def run_sync_kline_increment() -> None:
    """Execute incremental K-line synchronization job once."""
    db = SessionLocal()
    try:
        service = SyncService(db)
        service.sync_kline_increment()
    finally:
        db.close()


def start_scheduler() -> None:
    """Start blocking scheduler and register all default jobs."""
    scheduler = BlockingScheduler(timezone=settings.timezone)
    scheduler.add_job(run_sync_stock_list, _cron(settings.cron_stock_list_sync), id='sync_stock_list')
    scheduler.add_job(run_sync_kline_full, _cron(settings.cron_full_sync), id='sync_kline_full')
    scheduler.add_job(run_sync_kline_increment, _cron(settings.cron_increment_sync), id='sync_kline_increment')
    scheduler.start()


if __name__ == '__main__':
    start_scheduler()
