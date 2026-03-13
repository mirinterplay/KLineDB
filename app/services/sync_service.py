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
        total: Total number of planned stock codes.
        processed: Number of processed stock codes.
        success: Number of successful stock tasks.
        failed: Number of failed stock tasks.
        records: Total affected K-line rows.
        failed_codes: Failed stock codes.
        aborted: Whether synchronization stopped early due to repeated failures.
    """

    total: int
    processed: int
    success: int
    failed: int
    records: int
    failed_codes: list[str]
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
        codes = self.stock_repo.list_active_codes()
        logger.info('sync_kline_full start: active_codes=%s', len(codes))
        return self._sync_codes(
            task_name=task_name,
            codes=codes,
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
        codes = self.stock_repo.list_active_codes()
        logger.info('sync_kline_increment start: active_codes=%s', len(codes))
        return self._sync_codes(
            task_name=task_name,
            codes=codes,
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

    def _sync_codes(
        self,
        task_name: str,
        codes: list[str],
        limit: int,
        incremental: bool = False,
        progress_callback: ProgressCallback | None = None,
    ) -> SyncSummary:
        """Synchronize K-line data for a list of stock codes.

        Args:
            task_name: Task name used in log records.
            codes: Stock codes to synchronize.
            limit: Request window passed to data provider.
            incremental: Whether to filter rows newer than local max date.
            progress_callback: Optional callback for incremental progress updates.

        Returns:
            Aggregate synchronization summary.
        """
        if not codes:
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
                            'code': None,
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
                failed_codes=[],
                aborted=False,
            )

        run_id = uuid4().hex
        total = len(codes)
        success = 0
        failed = 0
        records = 0
        failed_codes: list[str] = []
        failure_streak = 0
        failure_streak_limit = max(10, settings.max_workers * 3)
        aborted = False
        latest_map: dict[str, date | None] = {}

        def emit_progress(code: str | None, error: str | None, done: bool = False) -> None:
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
                        'code': code,
                        'error': error,
                        'aborted': aborted,
                        'done': done,
                    }
                )
            except Exception:  # noqa: BLE001
                logger.exception('progress callback failed: task=%s run_id=%s', task_name, run_id)

        emit_progress(code=None, error=None, done=False)

        if incremental:
            for code in codes:
                latest_map[code] = self.kline_repo.get_latest_trade_date(code, fq=settings.default_fq)

        def do_one(code: str) -> tuple[str, list[dict], str | None]:
            """Fetch and filter rows for one stock code.

            Args:
                code: Stock code.

            Returns:
                Tuple of stock code, candidate row list, and optional error text.
            """
            try:
                rows = self.collector.fetch_kline_rows(
                    code=code,
                    cate='stock',
                    fq=settings.default_fq,
                    kline_type=settings.default_type,
                    limit=limit,
                )

                latest = latest_map.get(code)
                if latest:
                    rows = [row for row in rows if row['trade_date'] > latest]

                return code, rows, None
            except Exception as exc:  # noqa: BLE001
                return code, [], str(exc)

        with ThreadPoolExecutor(max_workers=settings.max_workers) as pool:
            code_iter = iter(codes)
            futures: dict = {}

            def submit_next() -> bool:
                if aborted:
                    return False
                try:
                    next_code = next(code_iter)
                except StopIteration:
                    return False
                futures[pool.submit(do_one, next_code)] = next_code
                return True

            while len(futures) < max(1, settings.max_workers) and submit_next():
                pass

            while futures:
                done, _ = wait(set(futures.keys()), return_when=FIRST_COMPLETED)
                for future in done:
                    code, rows, err = future.result()
                    futures.pop(future, None)

                    if err:
                        failed += 1
                        failed_codes.append(code)
                        failure_streak += 1
                        log = self.log_repo.create(
                            task_name=task_name,
                            run_id=run_id,
                            code=code,
                            status='running',
                        )
                        self.log_repo.finish(log, status='failed', msg=err, records=0)

                        if failure_streak >= failure_streak_limit and not aborted:
                            aborted = True
                            logger.error(
                                'sync task aborted by failure streak: task=%s streak=%s limit=%s',
                                task_name,
                                failure_streak,
                                failure_streak_limit,
                            )
                    else:
                        failure_streak = 0
                        written = self.kline_repo.upsert_batch(rows)
                        success += 1
                        records += written
                        log = self.log_repo.create(
                            task_name=task_name,
                            run_id=run_id,
                            code=code,
                            status='running',
                        )
                        self.log_repo.finish(log, status='success', records=written)

                    self.db.commit()
                    emit_progress(code=code, error=err)

                    if not aborted:
                        submit_next()

        processed = success + failed
        logger.info(
            'sync task finished: task=%s total=%s processed=%s success=%s failed=%s records=%s aborted=%s failed_codes=%s',
            task_name,
            total,
            processed,
            success,
            failed,
            records,
            aborted,
            failed_codes,
        )
        emit_progress(code=None, error=None, done=True)
        return SyncSummary(
            total=total,
            processed=processed,
            success=success,
            failed=failed,
            records=records,
            failed_codes=failed_codes,
            aborted=aborted,
        )

    def sync_stock_list(
        self,
        stocks: list[dict],
        task_name: str = 'sync_stock_list',
        progress_callback: ProgressCallback | None = None,
    ) -> dict:
        """Synchronize stock master list and mark delisted stocks.

        Args:
            stocks: Raw stock list payload from provider.
            task_name: Task name used in log records.
            progress_callback: Optional callback for incremental progress updates.

        Returns:
            Dictionary with inserted, updated, and delisted counts.
        """
        run_id = uuid4().hex
        seen_codes: set[str] = set()
        inserted = 0
        updated = 0
        invalid = 0
        total = len(stocks)

        def emit_progress(processed: int, code: str | None, done: bool = False) -> None:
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
                        'code': code,
                        'done': done,
                    }
                )
            except Exception:  # noqa: BLE001
                logger.exception('progress callback failed: task=%s run_id=%s', task_name, run_id)

        emit_progress(processed=0, code=None, done=False)

        for index, item in enumerate(stocks, start=1):
            code = str(item.get('code', '')).strip()
            if not code:
                invalid += 1
                emit_progress(processed=index, code=None)
                continue

            seen_codes.add(code)
            existed = self.stock_repo.get_by_code(code)
            self.stock_repo.upsert(
                code=code,
                name=str(item.get('name', '')).strip(),
                cate=str(item.get('cate', 'stock')).strip() or 'stock',
                exchange=item.get('exchange'),
                list_date=_parse_date(item.get('list_date')),
                delist_date=_parse_date(item.get('delist_date')),
                status=1,
                remark=item.get('remark'),
            )
            if existed is None:
                inserted += 1
            else:
                updated += 1

            emit_progress(processed=index, code=code)

        delisted = self.stock_repo.mark_delisted_codes(seen_codes)
        log = self.log_repo.create(task_name=task_name, run_id=run_id, status='running')
        self.log_repo.finish(
            log,
            status='success',
            records=inserted + updated + delisted,
            msg=f'inserted={inserted},updated={updated},delisted={delisted}',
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
                        'code': None,
                        'done': True,
                    }
                )
            except Exception:  # noqa: BLE001
                logger.exception('progress callback failed: task=%s run_id=%s', task_name, run_id)

        return {
            'inserted': inserted,
            'updated': updated,
            'delisted': delisted,
        }


def _parse_date(value: str | None) -> date | None:
    """Parse an ISO date string.

    Args:
        value: Date string in ``YYYY-MM-DD`` format.

    Returns:
        Parsed ``date`` value, or ``None`` if input is empty/invalid.
    """
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
