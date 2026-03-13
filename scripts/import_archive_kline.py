"""Import archived yearly JSON snapshots into daily K-line table.

The script borrows the parsing idea from user-provided snippet:
- Read ``data/<year>/<code>.json``
- Aggregate intraday rows to daily OHLCV
- Upsert into ``stock_kline_day``
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from app.db.session import SessionLocal
from app.repositories.kline_repo import KlineRepository
from app.repositories.stock_repo import StockRepository


@dataclass
class ImportStats:
    """Summary for archive import run."""

    total_codes: int
    processed_codes: int
    years: list[str]
    files_found: int
    files_missing: int
    read_days: int
    skipped_days: int
    upsert_rows: int
    errors: int


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description='Import archived K-line JSON files into MySQL')
    parser.add_argument(
        '--data-root',
        type=Path,
        default=Path(__file__).resolve().parents[1] / 'data',
        help='Archive root directory. Default: <repo>/data',
    )
    parser.add_argument(
        '--years',
        type=str,
        default='',
        help='Comma-separated years, e.g. 2019,2020,2021. Empty means auto-detect from data-root.',
    )
    parser.add_argument(
        '--codes-file',
        type=Path,
        default=None,
        help='Optional text file: one stock code per line. If omitted, use stock_basic active codes.',
    )
    parser.add_argument('--start-index', type=int, default=0, help='Start index of code list (inclusive)')
    parser.add_argument('--end-index', type=int, default=-1, help='End index of code list (exclusive), -1 means end')
    parser.add_argument('--batch-size', type=int, default=2000, help='Upsert batch size')
    parser.add_argument('--fq', type=str, default='前复权', help='FQ value for imported rows')
    parser.add_argument('--dry-run', action='store_true', help='Parse only, do not write DB')
    parser.add_argument('--progress-step', type=int, default=20, help='Log every N codes')
    return parser.parse_args()


def parse_trade_date(raw: object) -> date | None:
    """Parse trade date from supported raw types."""
    if isinstance(raw, str):
        text = raw.strip().replace('/', '-')
        if len(text) >= 10:
            text = text[:10]
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None

    if isinstance(raw, (int, float)):
        text = str(int(raw))
        if len(text) == 8 and text.isdigit():
            try:
                return date(int(text[:4]), int(text[4:6]), int(text[6:8]))
            except ValueError:
                return None

    return None


def parse_one_day(payload: object, default_code: str, fq: str) -> dict | None:
    """Convert one day payload into one daily K-line row."""
    if not isinstance(payload, list) or len(payload) < 2:
        return None

    head = payload[0]
    if not isinstance(head, (list, tuple)) or len(head) < 2:
        return None

    code = str(head[0]).strip() or default_code
    trade_date = parse_trade_date(head[1])
    if trade_date is None:
        return None

    prices: list[float] = []
    volumes: list[float] = []
    for row in payload[1:]:
        if not isinstance(row, (list, tuple)) or not row:
            continue
        try:
            price = float(row[0])
            volume = float(row[-1])
        except (TypeError, ValueError):
            continue
        prices.append(price)
        volumes.append(volume)

    if not prices:
        return None

    open_ = prices[0]
    high_ = max(prices)
    low_ = min(prices)
    close_ = prices[-1]
    volume_ = sum(volumes)

    # 档案数据只给到分时价格/量，这里其余字段按 0 回填。
    return {
        'code': code,
        'trade_date': trade_date,
        'fq': fq,
        'open': open_,
        'close': close_,
        'high': high_,
        'low': low_,
        'volume': volume_,
        'amount': 0,
        'amplitude': 0,
        'pct_change': 0,
        'change': 0,
        'turnover_rate': 0,
    }


def detect_years(data_root: Path, years_arg: str) -> list[str]:
    """Resolve target years from CLI or filesystem."""
    if years_arg.strip():
        years = [x.strip() for x in years_arg.split(',') if x.strip()]
        return sorted(dict.fromkeys(years))

    years: list[str] = []
    if data_root.exists():
        for entry in data_root.iterdir():
            if entry.is_dir() and entry.name.isdigit():
                years.append(entry.name)
    return sorted(years)


def load_codes(db, data_root: Path, years: list[str], codes_file: Path | None) -> list[str]:
    """Load codes from file, stock_basic, or archive files as fallback."""
    if codes_file is not None:
        return [line.strip() for line in codes_file.read_text(encoding='utf-8').splitlines() if line.strip()]

    codes = StockRepository(db).list_active_codes()
    if codes:
        return codes

    # Fallback: discover codes from archive file names.
    discovered: set[str] = set()
    for year in years:
        year_dir = data_root / year
        if not year_dir.exists():
            continue
        for file in year_dir.glob('*.json'):
            discovered.add(file.stem)

    return sorted(discovered)


def import_archives(args: argparse.Namespace) -> ImportStats:
    """Import archive files by code/year."""
    db = SessionLocal()
    try:
        years = detect_years(args.data_root, args.years)
        if not years:
            raise RuntimeError(f'No year directories found under: {args.data_root}')

        codes = load_codes(db, args.data_root, years, args.codes_file)
        if not codes:
            raise RuntimeError('No stock codes found from codes-file/stock_basic/archive files.')

        start = max(0, args.start_index)
        end = len(codes) if args.end_index < 0 else min(len(codes), args.end_index)
        target_codes = codes[start:end]

        repo = KlineRepository(db)
        stats = ImportStats(
            total_codes=len(target_codes),
            processed_codes=0,
            years=years,
            files_found=0,
            files_missing=0,
            read_days=0,
            skipped_days=0,
            upsert_rows=0,
            errors=0,
        )

        if not target_codes:
            return stats

        for idx, code in enumerate(target_codes, start=1):
            pending_rows: list[dict] = []

            for year in years:
                file_path = args.data_root / year / f'{code}.json'
                if not file_path.exists():
                    stats.files_missing += 1
                    continue

                stats.files_found += 1

                try:
                    with file_path.open(encoding='utf-8') as f:
                        payload = json.load(f)
                except Exception as exc:  # noqa: BLE001
                    stats.errors += 1
                    print(f'[WARN] read failed: code={code} year={year} file={file_path} err={exc}')
                    continue

                if not isinstance(payload, dict):
                    stats.errors += 1
                    print(f'[WARN] invalid json root: code={code} year={year} file={file_path}')
                    continue

                for day_payload in payload.values():
                    stats.read_days += 1
                    row = parse_one_day(day_payload, default_code=code, fq=args.fq)
                    if row is None:
                        stats.skipped_days += 1
                        continue

                    pending_rows.append(row)
                    if len(pending_rows) >= args.batch_size:
                        if args.dry_run:
                            stats.upsert_rows += len(pending_rows)
                        else:
                            stats.upsert_rows += repo.upsert_batch(pending_rows)
                            db.commit()
                        pending_rows.clear()

            if pending_rows:
                if args.dry_run:
                    stats.upsert_rows += len(pending_rows)
                else:
                    stats.upsert_rows += repo.upsert_batch(pending_rows)
                    db.commit()

            stats.processed_codes += 1
            if idx % max(1, args.progress_step) == 0 or idx == len(target_codes):
                print(
                    '[INFO] progress '
                    f'{idx}/{len(target_codes)} '
                    f'upsert_rows={stats.upsert_rows} '
                    f'read_days={stats.read_days} '
                    f'skipped_days={stats.skipped_days} '
                    f'errors={stats.errors}'
                )

        return stats
    finally:
        db.close()


def main() -> None:
    """CLI entrypoint."""
    args = parse_args()
    stats = import_archives(args)
    print(json.dumps(asdict(stats), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
