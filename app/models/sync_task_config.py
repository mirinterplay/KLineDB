"""Synchronization task configuration model.

Defines cron-based task metadata used by scheduler and bootstrap setup.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SyncTaskConfig(Base):
    """ORM model for synchronization task configuration.

    Attributes:
        id: Surrogate primary key.
        task_name: Unique task name.
        task_type: Task category.
        enabled: Whether task is enabled.
        cron_expr: Cron expression.
        cate: Security category.
        kline_type: K-line type.
        fq: Adjustment type.
        limit_days: Data fetch window.
        description: Human-readable description.
        created_at: Creation timestamp.
        updated_at: Last update timestamp.
    """

    __tablename__ = 'sync_task_config'

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    task_type: Mapped[str] = mapped_column(String(32), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    cron_expr: Mapped[str] = mapped_column(String(64))

    cate: Mapped[str] = mapped_column(String(16), default='stock')
    kline_type: Mapped[str] = mapped_column(String(16), default='day')
    fq: Mapped[str] = mapped_column(String(16), default='前复权')
    limit_days: Mapped[int] = mapped_column(Integer, default=60)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
