"""Cron scheduler entrypoint.

Registers and runs periodic synchronization jobs for stock list and K-line data.
"""

from __future__ import annotations

import logging
from datetime import datetime

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED, JobExecutionEvent
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.sync_service import SyncService
from collector.stock_collector import StockCollector

settings = get_settings()
logger = logging.getLogger(__name__)
# 调度时间来源说明：
# 1) 优先读取 .env 中 TIMEZONE / CRON_* 配置；
# 2) 如果 .env 未配置，则回退到 app/core/config.py 中的默认值；
# 3) 调度器只消费 settings，不在这里硬编码具体执行时间。


COUNTDOWN_REPORTER_JOB_ID = 'countdown_reporter'


def _cron(expr: str) -> CronTrigger:
    """Parse five-field cron expression to APScheduler trigger.

    Args:
        expr: Cron expression in ``minute hour day month weekday`` format.

    Returns:
        APScheduler ``CronTrigger`` object.
    """
    # 配置中使用标准 5 段 cron 语法：分 时 日 月 周。
    minute, hour, day, month, weekday = expr.split()
    return CronTrigger(
        minute=minute,
        hour=hour,
        day=day,
        month=month,
        day_of_week=weekday,
        timezone=settings.timezone,
    )


def _format_seconds(seconds: float | int) -> str:
    """格式化秒数为易读倒计时文本。"""
    sec = max(0, int(seconds))
    hours, rem = divmod(sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f'{hours}h {minutes:02d}m {secs:02d}s'
    return f'{minutes:02d}m {secs:02d}s'


def _build_kline_progress_logger(task_name: str):
    """构建 K 线任务进度日志回调。"""
    last_logged_percent = -1

    def _callback(payload: dict) -> None:
        nonlocal last_logged_percent
        total = int(payload.get('total', 0) or 0)
        processed = int(payload.get('processed', 0) or 0)
        success = int(payload.get('success', 0) or 0)
        failed = int(payload.get('failed', 0) or 0)
        records = int(payload.get('records', 0) or 0)
        symbol = payload.get('symbol')
        err = payload.get('error')
        done = bool(payload.get('done'))
        aborted = bool(payload.get('aborted'))

        if total <= 0:
            if done:
                logger.info('[%s] 无可同步标的，任务结束', task_name)
            return

        percent = int(processed * 100 / total)
        should_log = False
        if done or err:
            should_log = True
        elif processed in (1, total):
            should_log = True
        elif percent >= last_logged_percent + 5:
            should_log = True

        if not should_log:
            return

        if err:
            logger.warning(
                '[%s] 进度 %s/%s (%s%%) success=%s failed=%s records=%s symbol=%s error=%s',
                task_name,
                processed,
                total,
                percent,
                success,
                failed,
                records,
                symbol,
                err,
            )
        else:
            logger.info(
                '[%s] 进度 %s/%s (%s%%) success=%s failed=%s records=%s last_symbol=%s',
                task_name,
                processed,
                total,
                percent,
                success,
                failed,
                records,
                symbol,
            )

        last_logged_percent = max(last_logged_percent, percent)

        if done:
            logger.info(
                '[%s] 同步完成 total=%s processed=%s success=%s failed=%s records=%s aborted=%s',
                task_name,
                total,
                processed,
                success,
                failed,
                records,
                aborted,
            )

    return _callback


def _build_stock_list_progress_logger(task_name: str):
    """构建股票列表任务进度日志回调。"""
    last_logged_percent = -1

    def _callback(payload: dict) -> None:
        nonlocal last_logged_percent
        total = int(payload.get('total', 0) or 0)
        processed = int(payload.get('processed', 0) or 0)
        inserted = int(payload.get('inserted', 0) or 0)
        updated = int(payload.get('updated', 0) or 0)
        invalid = int(payload.get('invalid', 0) or 0)
        delisted = int(payload.get('delisted', 0) or 0)
        symbol = payload.get('symbol')
        done = bool(payload.get('done'))

        if total <= 0:
            if done:
                logger.info('[%s] 股票列表为空，任务结束', task_name)
            return

        percent = int(processed * 100 / total)
        should_log = done or processed in (1, total) or percent >= last_logged_percent + 10
        if not should_log:
            return

        logger.info(
            '[%s] 进度 %s/%s (%s%%) inserted=%s updated=%s invalid=%s delisted=%s last_symbol=%s',
            task_name,
            processed,
            total,
            percent,
            inserted,
            updated,
            invalid,
            delisted,
            symbol,
        )
        last_logged_percent = max(last_logged_percent, percent)

    return _callback


def _register_next_run_countdown(
    scheduler: BlockingScheduler,
    exclude_job_ids: set[str] | None = None,
) -> None:
    """输出每个任务到下次触发的倒计时。"""
    excluded = exclude_job_ids or set()
    now = datetime.now(scheduler.timezone)
    for job in scheduler.get_jobs():
        if job.id in excluded:
            continue
        # APScheduler 在 start() 前可能还未给 Job 注入 next_run_time 属性。
        # 这里用 getattr 兼容“tentative job”阶段，避免启动前直接报错。
        next_run = getattr(job, 'next_run_time', None)
        if next_run is None:
            logger.info('[%s] 未启用或无下次触发时间', job.id)
            continue
        remain = (next_run - now).total_seconds()
        logger.info(
            '[%s] 下次触发时间: %s (倒计时 %s)',
            job.id,
            next_run.strftime('%Y-%m-%d %H:%M:%S %Z'),
            _format_seconds(remain),
        )


def _build_job_listener(scheduler: BlockingScheduler):
    """构建任务事件监听器：输出执行结果并刷新倒计时。"""

    def _listener(event: JobExecutionEvent) -> None:
        if event.code == EVENT_JOB_EXECUTED and event.job_id != COUNTDOWN_REPORTER_JOB_ID:
            # 首次注册后等待任务真正进入运行态，再输出可用的 next_run_time。
            # 这样可避免 start() 前因 tentative job 显示“无下次触发时间”。
            _register_next_run_countdown(scheduler, exclude_job_ids={COUNTDOWN_REPORTER_JOB_ID})
        if event.job_id == COUNTDOWN_REPORTER_JOB_ID:
            return
        if event.exception:
            logger.error('[%s] 执行失败: %s', event.job_id, event.exception)
        else:
            logger.info('[%s] 执行完成', event.job_id)
        _register_next_run_countdown(scheduler, exclude_job_ids={COUNTDOWN_REPORTER_JOB_ID})

    return _listener


def _emit_countdown_tick(scheduler: BlockingScheduler) -> None:
    """供 interval job 调用的顶层函数，避免使用不可序列化的 lambda。"""
    _register_next_run_countdown(scheduler, exclude_job_ids={COUNTDOWN_REPORTER_JOB_ID})


def run_sync_stock_list() -> None:
    """Execute stock-list synchronization job once."""
    # 为本次任务执行创建独立的数据库会话。
    db = SessionLocal()
    try:
        service = SyncService(db)
        stocks = StockCollector().fetch_stock_list()
        callback = _build_stock_list_progress_logger('sync_stock_list')
        service.sync_stock_list(stocks=stocks, progress_callback=callback)
    finally:
        # 无论成功与否都关闭会话，避免连接泄漏。
        db.close()


def run_sync_kline_full() -> None:
    """Execute full K-line synchronization job once."""
    # 为本次任务执行创建独立的数据库会话。
    db = SessionLocal()
    try:
        service = SyncService(db)
        callback = _build_kline_progress_logger('sync_kline_full')
        service.sync_kline_full(progress_callback=callback)
    finally:
        # 无论成功与否都关闭会话，避免连接泄漏。
        db.close()


def run_sync_kline_increment() -> None:
    """Execute incremental K-line synchronization job once."""
    # 为本次任务执行创建独立的数据库会话。
    db = SessionLocal()
    try:
        service = SyncService(db)
        callback = _build_kline_progress_logger('sync_kline_increment')
        service.sync_kline_increment(progress_callback=callback)
    finally:
        # 无论成功与否都关闭会话，避免连接泄漏。
        db.close()


def start_scheduler() -> None:
    """Start blocking scheduler and register all default jobs."""
    # 使用 TIMEZONE（默认 Asia/Shanghai）解释 cron 表达式。
    scheduler = BlockingScheduler(timezone=settings.timezone)

    # 定时刷新股票列表，时间由 CRON_STOCK_LIST_SYNC 决定。
    scheduler.add_job(run_sync_stock_list, _cron(settings.cron_stock_list_sync), id='sync_stock_list')

    # 执行历史 K 线全量回补/修复，时间由 CRON_FULL_SYNC 决定。
    scheduler.add_job(run_sync_kline_full, _cron(settings.cron_full_sync), id='sync_kline_full')

    # 执行最新 K 线增量同步，时间由 CRON_INCREMENT_SYNC 决定。
    scheduler.add_job(run_sync_kline_increment, _cron(settings.cron_increment_sync), id='sync_kline_increment')

    # 每分钟刷新一次下一次同步倒计时。
    scheduler.add_job(
        _emit_countdown_tick,
        'interval',
        minutes=1,
        args=[scheduler],
        id=COUNTDOWN_REPORTER_JOB_ID,
        coalesce=True,
        max_instances=1,
    )

    scheduler.add_listener(_build_job_listener(scheduler), EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    # BlockingScheduler 会阻塞主线程并持续调度任务。
    scheduler.start()


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
    )
    start_scheduler()
