"""Repository for synchronization logs.

Handles creation and completion updates for task execution logs.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.data_sync_log import DataSyncLog


class SyncLogRepository:
    """Data access object for sync log entries.

    Args:
        db: SQLAlchemy session.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        task_name: str,
        run_id: str,
        status: str,
        symbol: str | None = None,
        msg: str | None = None,
        records: int = 0,
    ) -> DataSyncLog:
        """Create a log entry in running state or initial state.

        Args:
            task_name: Task name.
            run_id: Logical execution batch ID.
            status: Initial log status.
            symbol: Optional stock symbol for per-item log.
            msg: Optional message.
            records: Initial records count.

        Returns:
            Created ``DataSyncLog`` object.
        """
        log = DataSyncLog(
            task_name=task_name,
            run_id=run_id,
            symbol=symbol,
            status=status,
            msg=msg,
            records=records,
            started_at=datetime.utcnow(),
        )
        self.db.add(log)
        return log

    def finish(self, log: DataSyncLog, status: str, msg: str | None = None, records: int = 0) -> None:
        """Mark a log as finished.

        Args:
            log: Existing log object.
            status: Final status.
            msg: Optional final message.
            records: Final affected record count.
        """
        log.status = status
        log.msg = msg
        log.records = records
        log.finished_at = datetime.utcnow()
