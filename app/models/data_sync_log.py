"""Synchronization execution log model.

Stores per-run and per-stock execution status for auditing and troubleshooting.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DataSyncLog(Base):
    """ORM model for synchronization logs.

    Attributes:
        id: Surrogate primary key.
        task_name: Task name.
        run_id: Logical execution batch identifier.
        code: Stock code for item-level logs.
        status: Execution status.
        msg: Error or diagnostic message.
        records: Number of affected records.
        started_at: Start timestamp.
        finished_at: End timestamp.
    """

    __tablename__ = 'data_sync_log'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_name: Mapped[str] = mapped_column(String(64), index=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    code: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), index=True, comment='success/failed/running')
    msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    records: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
