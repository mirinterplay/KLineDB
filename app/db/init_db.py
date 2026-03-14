"""Database initialization helpers.

This module imports model metadata and creates required tables in MySQL.
"""

from sqlalchemy import text

from app.db.base import Base
from app.db.session import engine
from app.models import data_sync_log, stock_basic, stock_kline_day, sync_task_config


def _column_exists(conn, table: str, column: str) -> bool:
    sql = text(
        """
        SELECT COUNT(*)
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = :table
          AND column_name = :column
        """
    )
    return bool(conn.execute(sql, {'table': table, 'column': column}).scalar() or 0)


def _rename_column_if_needed(conn, table: str, old: str, new: str, ddl_type: str) -> None:
    if _column_exists(conn, table, new):
        return
    if not _column_exists(conn, table, old):
        return
    conn.execute(text(f'ALTER TABLE {table} CHANGE COLUMN {old} {new} {ddl_type}'))


def _index_exists(conn, table: str, index_name: str) -> bool:
    sql = text(
        """
        SELECT COUNT(*)
        FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = :table
          AND index_name = :index_name
        """
    )
    return bool(conn.execute(sql, {'table': table, 'index_name': index_name}).scalar() or 0)


def _constraint_exists(conn, table: str, constraint_name: str) -> bool:
    sql = text(
        """
        SELECT COUNT(*)
        FROM information_schema.table_constraints
        WHERE table_schema = DATABASE()
          AND table_name = :table
          AND constraint_name = :constraint_name
        """
    )
    return bool(conn.execute(sql, {'table': table, 'constraint_name': constraint_name}).scalar() or 0)


def _safe_exec(conn, sql: str) -> None:
    try:
        conn.execute(text(sql))
    except Exception:
        # Keep init resilient across existing heterogeneous schemas.
        pass


def _migrate_code_to_symbol(conn) -> None:
    # stock_basic: code -> symbol
    _rename_column_if_needed(conn, 'stock_basic', 'code', 'symbol', 'VARCHAR(16) NOT NULL')
    if _index_exists(conn, 'stock_basic', 'idx_stock_code') and not _index_exists(conn, 'stock_basic', 'idx_stock_symbol'):
        _safe_exec(conn, 'ALTER TABLE stock_basic RENAME INDEX idx_stock_code TO idx_stock_symbol')
    if _constraint_exists(conn, 'stock_basic', 'uq_stock_code') and not _constraint_exists(conn, 'stock_basic', 'uq_stock_symbol'):
        _safe_exec(conn, 'ALTER TABLE stock_basic RENAME INDEX uq_stock_code TO uq_stock_symbol')

    # stock_kline_day: code -> symbol
    _rename_column_if_needed(conn, 'stock_kline_day', 'code', 'symbol', 'VARCHAR(16) NOT NULL')
    if _index_exists(conn, 'stock_kline_day', 'idx_code') and not _index_exists(conn, 'stock_kline_day', 'idx_symbol'):
        _safe_exec(conn, 'ALTER TABLE stock_kline_day RENAME INDEX idx_code TO idx_symbol')
    if _constraint_exists(conn, 'stock_kline_day', 'uq_code_date_fq') and not _constraint_exists(conn, 'stock_kline_day', 'uq_symbol_date_fq'):
        _safe_exec(conn, 'ALTER TABLE stock_kline_day RENAME INDEX uq_code_date_fq TO uq_symbol_date_fq')

    # data_sync_log: code -> symbol
    _rename_column_if_needed(conn, 'data_sync_log', 'code', 'symbol', 'VARCHAR(16) NULL')


def init_db() -> None:
    """Create all ORM-mapped tables if they do not exist and apply lightweight migrations."""
    # Import side effects register models into metadata.
    _ = (stock_basic, stock_kline_day, sync_task_config, data_sync_log)

    # First ensure tables exist, then run column/index rename migration.
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        _migrate_code_to_symbol(conn)


if __name__ == '__main__':
    init_db()
