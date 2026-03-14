"""Service layer for synchronization workflows.

Implements full/incremental K-line sync and stock-list reconciliation, including
execution logging and new/delisted stock handling.
"""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import logging
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories.kline_repo import KlineRepository
from app.repositories.log_repo import SyncLogRepository
from app.repositories.stock_repo import StockRepository
from collector.kline_collector import KlineCollector

settings = get_settings()
logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], None]


@dataclass
class SyncSummary:
    """Synchronization result summary.

    Attributes:
        total: Total number of planned stock symbols.
        processed: Number of processed stock symbols.
        success: Number of successful stock tasks.
        failed: Number of failed stock tasks.
        records: Total affected K-line rows.
        failed_symbols: Failed stock symbols.
        aborted: Whether synchronization stopped early due to repeated failures.
    """

    total: int
    processed: int
    success: int
    failed: int
    records: int
    failed_symbols: list[str]
    aborted: bool


class SyncService:
    """Application service for synchronization tasks.

    Args:
        db: SQLAlchemy session.
        collector: Optional K-line collector implementation.
    """

    def __init__(self, db: Session, collector: KlineCollector | None = None) -> None:
        self.db = db
        self.collector = collector or KlineCollector()
        self.stock_repo = StockRepository(db)
        self.kline_repo = KlineRepository(db)
        self.log_repo = SyncLogRepository(db)

    def sync_kline_full(
        self,
        task_name: str = 'sync_kline_full',
        progress_callback: ProgressCallback | None = None,
    ) -> SyncSummary:
        """Run full historical K-line synchronization.

        Args:
            task_name: Task name used in log records.
            progress_callback: Optional callback for incremental progress updates.

        Returns:
            Aggregate synchronization summary.
        """
        symbols = self.stock_repo.list_active_symbols()
        logger.info('sync_kline_full start: active_symbols=%s', len(symbols))
        return self._sync_symbols(
            task_name=task_name,
            symbols=symbols,
            limit=settings.full_sync_limit,
            progress_callback=progress_callback,
        )

    def sync_kline_increment(
        self,
        task_name: str = 'sync_kline_increment',
        progress_callback: ProgressCallback | None = None,
    ) -> SyncSummary:
        """Run incremental K-line synchronization.

        Args:
            task_name: Task name used in log records.
            progress_callback: Optional callback for incremental progress updates.

        Returns:
            Aggregate synchronization summary.
        """
        symbols = self.stock_repo.list_active_symbols()
        logger.info('sync_kline_increment start: active_symbols=%s', len(symbols))
        return self._sync_symbols(
            task_name=task_name,
            symbols=symbols,
            limit=settings.increment_limit,
            incremental=True,
            progress_callback=progress_callback,
        )

    def clear_test_data(
        self,
        clear_stock_basic: bool = True,
        clear_kline: bool = True,
        clear_logs: bool = True,
        clear_tasks: bool = False,
    ) -> dict[str, int]:
        """Clear tables for test purpose.

        Args:
            clear_stock_basic: Whether to delete ``stock_basic`` data.
            clear_kline: Whether to delete ``stock_kline_day`` data.
            clear_logs: Whether to delete ``data_sync_log`` data.
            clear_tasks: Whether to delete ``sync_task_config`` data.

        Returns:
            Deleted row counts by table name.
        """
        deleted = {
            'stock_basic': 0,
            'stock_kline_day': 0,
            'data_sync_log': 0,
            'sync_task_config': 0,
        }

        if clear_kline:
            result = self.db.execute(text('DELETE FROM stock_kline_day'))
            deleted['stock_kline_day'] = result.rowcount or 0

        if clear_stock_basic:
            result = self.db.execute(text('DELETE FROM stock_basic'))
            deleted['stock_basic'] = result.rowcount or 0

        if clear_logs:
            result = self.db.execute(text('DELETE FROM data_sync_log'))
            deleted['data_sync_log'] = result.rowcount or 0

        if clear_tasks:
            result = self.db.execute(text('DELETE FROM sync_task_config'))
            deleted['sync_task_config'] = result.rowcount or 0

        self.db.commit()
        return deleted

    def _sync_symbols(
        self,
        task_name: str,
        symbols: list[str],
        limit: int,
        incremental: bool = False,
        progress_callback: ProgressCallback | None = None,
    ) -> SyncSummary:
        """Synchronize K-line data for a list of stock symbols.

        Args:
            task_name: Task name used in log records.
            symbols: Stock symbols to synchronize.
            limit: Request window passed to data provider.
            incremental: Whether to filter rows newer than local max date.
            progress_callback: Optional callback for incremental progress updates.

        Returns:
            Aggregate synchronization summary.
        """
        if not symbols:
            if progress_callback is not None:
                try:
                    progress_callback(
                        {
                            'task_name': task_name,
                            'run_id': '',
                            'total': 0,
                            'processed': 0,
                            'success': 0,
                            'failed': 0,
                            'records': 0,
                            'symbol': None,
                            'error': None,
                            'aborted': False,
                            'done': True,
                        }
                    )
                except Exception:  # noqa: BLE001
                    logger.exception('progress callback failed: task=%s', task_name)
            return SyncSummary(
                total=0,
                processed=0,
                success=0,
                failed=0,
                records=0,
                failed_symbols=[],
                aborted=False,
            )

        run_id = uuid4().hex
        total = len(symbols)
        success = 0
        failed = 0
        records = 0
        failed_symbols: list[str] = []
        failure_streak = 0
        failure_streak_limit = max(10, settings.max_workers * 3)
        aborted = False
        latest_map: dict[str, date | None] = {}

        def emit_progress(symbol: str | None, error: str | None, done: bool = False) -> None:
            if progress_callback is None:
                return
            try:
                progress_callback(
                    {
                        'task_name': task_name,
                        'run_id': run_id,
                        'total': total,
                        'processed': success + failed,
                        'success': success,
                        'failed': failed,
                        'records': records,
                        'symbol': symbol,
                        'error': error,
                        'aborted': aborted,
                        'done': done,
                    }
                )
            except Exception:  # noqa: BLE001
                logger.exception('progress callback failed: task=%s run_id=%s', task_name, run_id)

        emit_progress(symbol=None, error=None, done=False)

        if incremental:
            for symbol in symbols:
                latest_map[symbol] = self.kline_repo.get_latest_trade_date(symbol, fq=settings.default_fq)

        def do_one(symbol: str) -> tuple[str, list[dict], str | None]:
            """Fetch and filter rows for one stock symbol.

            Args:
                symbol: Stock symbol.

            Returns:
                Tuple of stock symbol, candidate row list, and optional error text.
            """
            try:
                rows = self.collector.fetch_kline_rows(
                    symbol=symbol,
                    cate='stock',
                    fq=settings.default_fq,
                    kline_type=settings.default_type,
                    limit=limit,
                )
                if incremental:
                    latest = latest_map.get(symbol)
                    if latest is not None:
                        rows = [r for r in rows if r.get('trade_date') and r['trade_date'] > latest]
                return symbol, rows, None
            except Exception as exc:  # noqa: BLE001
                return symbol, [], str(exc)

        max_workers = max(1, min(settings.max_workers, total))

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            it = iter(symbols)
            futures = {}

            for _ in range(max_workers):
                try:
                    symbol = next(it)
                except StopIteration:
                    break
                future = executor.submit(do_one, symbol)
                futures[future] = symbol

            while futures:
                done_set, _ = wait(set(futures.keys()), return_when=FIRST_COMPLETED)

                for future in done_set:
                    symbol = futures.pop(future)

                    try:
                        result_symbol, rows, err = future.result()
                    except Exception as exc:  # noqa: BLE001
                        result_symbol = symbol
                        rows = []
                        err = str(exc)

                    if err:
                        failed += 1
                        failed_symbols.append(result_symbol)
                        failure_streak += 1
                        log = self.log_repo.create(
                            task_name=task_name,
                            run_id=run_id,
                            symbol=result_symbol,
                            status='failed',
                            msg=err,
                            records=0,
                        )
                        self.log_repo.finish(log, status='failed', msg=err, records=0)
                        self.db.commit()
                    else:
                        affected = self.kline_repo.upsert_batch(rows)
                        success += 1
                        records += affected
                        failure_streak = 0
                        log = self.log_repo.create(
                            task_name=task_name,
                            run_id=run_id,
                            symbol=result_symbol,
                            status='success',
                            msg=None,
                            records=affected,
                        )
                        self.log_repo.finish(log, status='success', msg=None, records=affected)
                        self.db.commit()

                    emit_progress(symbol=result_symbol, error=err)

                    if failure_streak >= failure_streak_limit:
                        aborted = True
                        futures.clear()
                        break

                    try:
                        next_symbol = next(it)
                        next_future = executor.submit(do_one, next_symbol)
                        futures[next_future] = next_symbol
                    except StopIteration:
                        pass

                if aborted:
                    break

        emit_progress(symbol=None, error=None, done=True)
        return SyncSummary(
            total=total,
            processed=success + failed,
            success=success,
            failed=failed,
            records=records,
            failed_symbols=failed_symbols,
            aborted=aborted,
        )

    def sync_stock_list(
        self,
        stocks: list[dict],
        task_name: str = 'sync_stock_list',
        progress_callback: ProgressCallback | None = None,
    ) -> dict:
        """Synchronize stock basic list and mark delisted symbols.

        Args:
            stocks: Provider stock metadata list.
            task_name: Task name used in log records.
            progress_callback: Optional callback for incremental progress updates.

        Returns:
            Summary dict with inserted/updated/invalid/delisted counts.
        """
        run_id = uuid4().hex
        inserted = 0
        updated = 0
        invalid = 0
        seen_symbols: set[str] = set()

        total = len(stocks)

        def emit_progress(processed: int, symbol: str | None, done: bool = False) -> None:
            if progress_callback is None:
                return
            try:
                progress_callback(
                    {
                        'task_name': task_name,
                        'run_id': run_id,
                        'total': total,
                        'processed': processed,
                        'inserted': inserted,
                        'updated': updated,
                        'invalid': invalid,
                        'delisted': 0,
                        'symbol': symbol,
                        'done': done,
                    }
                )
            except Exception:  # noqa: BLE001
                logger.exception('progress callback failed: task=%s run_id=%s', task_name, run_id)

        emit_progress(processed=0, symbol=None, done=False)

        for index, item in enumerate(stocks, start=1):
            symbol = str(item.get('symbol') or item.get('code', '')).strip()
            if not symbol:
                invalid += 1
                emit_progress(processed=index, symbol=None)
                continue

            seen_symbols.add(symbol)
            existed = self.stock_repo.get_by_symbol(symbol)
            self.stock_repo.upsert(
                symbol=symbol,
                name=str(item.get('name', '')).strip(),
                cate=str(item.get('cate', 'stock')).strip() or 'stock',
                exchange=item.get('exchange'),
                list_date=item.get('list_date'),
                delist_date=item.get('delist_date'),
                status=1,
                remark=item.get('remark'),
            )

            if existed is None:
                inserted += 1
            else:
                updated += 1

            emit_progress(processed=index, symbol=symbol)

        delisted = self.stock_repo.mark_delisted_symbols(seen_symbols)

        summary = {
            'inserted': inserted,
            'updated': updated,
            'invalid': invalid,
            'delisted': delisted,
            'total': total,
        }

        log = self.log_repo.create(
            task_name=task_name,
            run_id=run_id,
            status='success',
            symbol=None,
            msg=None,
            records=inserted + updated,
        )
        self.log_repo.finish(
            log,
            status='success',
            msg=(
                f'inserted={inserted}, updated={updated}, '
                f'invalid={invalid}, delisted={delisted}'
            ),
            records=inserted + updated,
        )

        self.db.commit()

        if progress_callback is not None:
            try:
                progress_callback(
                    {
                        'task_name': task_name,
                        'run_id': run_id,
                        'total': total,
                        'processed': total,
                        'inserted': inserted,
                        'updated': updated,
                        'invalid': invalid,
                        'delisted': delisted,
                        'symbol': None,
                        'done': True,
                    }
                )
            except Exception:  # noqa: BLE001
                logger.exception('progress callback failed: task=%s run_id=%s', task_name, run_id)

        return summary
