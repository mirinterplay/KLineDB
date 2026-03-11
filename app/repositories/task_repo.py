"""Repository for synchronization task configuration.

Provides query and bootstrap upsert operations for scheduler task metadata.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.sync_task_config import SyncTaskConfig


class TaskConfigRepository:
    """Data access object for sync task configurations.

    Args:
        db: SQLAlchemy session.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_enabled(self) -> list[SyncTaskConfig]:
        """List all enabled synchronization tasks.

        Returns:
            Enabled task configurations.
        """
        stmt = select(SyncTaskConfig).where(SyncTaskConfig.enabled.is_(True))
        return self.db.execute(stmt).scalars().all()

    def get_by_name(self, task_name: str) -> SyncTaskConfig | None:
        """Get task configuration by task name.

        Args:
            task_name: Unique task name.

        Returns:
            Matching task config if found, otherwise ``None``.
        """
        stmt = select(SyncTaskConfig).where(SyncTaskConfig.task_name == task_name)
        return self.db.execute(stmt).scalar_one_or_none()

    def upsert_default_tasks(self, full_cron: str, inc_cron: str, list_cron: str) -> None:
        """Insert or update built-in default task definitions.

        Args:
            full_cron: Cron expression for full sync task.
            inc_cron: Cron expression for incremental sync task.
            list_cron: Cron expression for stock-list sync task.
        """
        defaults = [
            {
                'task_name': 'sync_stock_list',
                'task_type': 'stock_list',
                'cron_expr': list_cron,
                'limit_days': 0,
                'description': '同步股票列表并识别新增/退市',
            },
            {
                'task_name': 'sync_kline_full',
                'task_type': 'kline_full',
                'cron_expr': full_cron,
                'limit_days': 8000,
                'description': '全量补齐历史K线',
            },
            {
                'task_name': 'sync_kline_increment',
                'task_type': 'kline_increment',
                'cron_expr': inc_cron,
                'limit_days': 60,
                'description': '交易日增量同步K线',
            },
        ]

        for row in defaults:
            task = self.get_by_name(row['task_name'])
            if task is None:
                task = SyncTaskConfig(**row)
                self.db.add(task)
            else:
                task.task_type = row['task_type']
                task.cron_expr = row['cron_expr']
                task.description = row['description']
                task.limit_days = row['limit_days']
