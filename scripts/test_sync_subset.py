"""Subset synchronization smoke test script.

This script is intended for test environments. It selects a subset of stocks
from the provider industry snapshot, optionally clears old data, and writes
recent K-line rows into MySQL for quick end-to-end verification.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.repositories.kline_repo import KlineRepository
from app.repositories.stock_repo import StockRepository
from app.services.sync_service import SyncService
from collector.kline_collector import KlineCollector
from collector.stock_collector import StockCollector


@dataclass
class TestResult:
    """Execution summary for subset synchronization.

    Attributes:
        selected: Number of selected stock symbols.
        success: Number of successful K-line pulls.
        failed: Number of failed K-line pulls.
        records: Number of upserted K-line rows.
    """

    selected: int
    success: int
    failed: int
    records: int


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed argument namespace.
    """
    parser = argparse.ArgumentParser(description='Test sync for subset of stocks')
    parser.add_argument('--count', type=int, default=10, help='Number of stock symbols to test')
    parser.add_argument('--days', type=int, default=20, help='K-line length for each stock')
    parser.add_argument('--clear', action='store_true', help='Clear stock/kline/log tables before test')
    parser.add_argument(
        '--isolate',
        action='store_true',
        help='Mark all existing stocks inactive, then activate selected test stocks only',
    )
    return parser.parse_args()


def run_test(count: int, days: int, clear: bool, isolate: bool) -> TestResult:
    """Run subset data synchronization test.

    Args:
        count: Number of stocks to test.
        days: Number of K-line rows requested per stock.
        clear: Whether to clear test data before execution.
        isolate: Whether to set only selected stocks as active.

    Returns:
        Aggregated test result.
    """
    settings = get_settings()
    db = SessionLocal()

    try:
        if clear:
            SyncService(db).clear_test_data(
                clear_stock_basic=True,
                clear_kline=True,
                clear_logs=True,
                clear_tasks=False,
            )

        stock_collector = StockCollector()
        raw_stocks = stock_collector.fetch_stock_list()
        picked = raw_stocks[:count]

        if not picked:
            raise RuntimeError('No stocks returned by provider industry() response.')

        stock_repo = StockRepository(db)
        kline_repo = KlineRepository(db)
        kline_collector = KlineCollector()

        if isolate:
            db.execute(text('UPDATE stock_basic SET status = 0'))

        symbols: list[str] = []
        for item in picked:
            symbol = str(item.get('symbol', '')).strip()
            if not symbol:
                continue
            symbols.append(symbol)
            stock_repo.upsert(
                symbol=symbol,
                name=str(item.get('name', '')).strip(),
                cate=str(item.get('cate', 'stock')),
                exchange=item.get('exchange'),
                status=1,
                remark=item.get('remark'),
            )

        db.commit()

        success = 0
        failed = 0
        records = 0

        for symbol in symbols:
            try:
                rows = kline_collector.fetch_kline_rows(
                    symbol=symbol,
                    cate='stock',
                    fq=settings.default_fq,
                    kline_type='day',
                    limit=days,
                )
                records += kline_repo.upsert_batch(rows)
                success += 1
                db.commit()
            except Exception as exc:  # noqa: BLE001
                failed += 1
                db.rollback()
                print(f'[WARN] symbol={symbol} failed: {exc}')

        return TestResult(selected=len(symbols), success=success, failed=failed, records=records)
    finally:
        db.close()


def main() -> None:
    """CLI entrypoint.

    python -m scripts.test_sync_subset --count 10 --days 20

    2026-03-11 22:36:57 - sql_client - INFO - 获取数据库服务器地址成功
    2026-03-11 22:36:57 - sql_client - INFO - 获取数据库服务器地址成功
    {
        "selected": 10,
        "success": 10,
        "failed": 0,
        "records": 200
    }
    """
    args = parse_args()
    result = run_test(count=args.count, days=args.days, clear=args.clear, isolate=args.isolate)
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
