"""Bootstrap script for database and default task setup."""

from app.core.config import get_settings
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.repositories.task_repo import TaskConfigRepository


def run() -> None:
    """Initialize schema and upsert default synchronization tasks."""
    settings = get_settings()
    init_db()

    db = SessionLocal()
    try:
        repo = TaskConfigRepository(db)
        repo.upsert_default_tasks(
            full_cron=settings.cron_full_sync,
            inc_cron=settings.cron_increment_sync,
            list_cron=settings.cron_stock_list_sync,
        )
        db.commit()
    finally:
        db.close()


if __name__ == '__main__':
    run()
