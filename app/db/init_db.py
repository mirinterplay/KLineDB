"""Database initialization helpers.

This module imports model metadata and creates required tables in MySQL.
"""

from app.db.base import Base
from app.db.session import engine
from app.models import data_sync_log, stock_basic, stock_kline_day, sync_task_config


def init_db() -> None:
    """Create all ORM-mapped tables if they do not exist."""
    # Import side effects register models into metadata.
    _ = (stock_basic, stock_kline_day, sync_task_config, data_sync_log)
    Base.metadata.create_all(bind=engine)


if __name__ == '__main__':
    init_db()
