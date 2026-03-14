"""Contract-first data service for KLineAPI-oriented endpoints."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.models.stock_kline_day import StockKlineDay
from app.repositories.kline_repo import KlineRepository
from app.repositories.stock_repo import StockRepository


class ContractService:
    """Provide tabular payloads for new contract APIs."""

    MAX_SYMBOLS = 2000

    def __init__(self, db: Session) -> None:
        self.kline_repo = KlineRepository(db)
        self.stock_repo = StockRepository(db)

    @staticmethod
    def map_adjust_to_fq(adjust: str) -> str:
        """Map contract adjust value to storage fq value."""
        mapping = {
            'none': '不复权',
            'qfq': '前复权',
            'hfq': '后复权',
        }
        return mapping.get(adjust, '前复权')

    @staticmethod
    def map_fq_to_adjust(fq: str) -> str:
        """Map storage fq value to contract adjust value."""
        reverse = {
            '不复权': 'none',
            '前复权': 'qfq',
            '后复权': 'hfq',
        }
        return reverse.get(fq, 'qfq')

    @staticmethod
    def _normalize_symbols(symbols: list[str]) -> list[str]:
        uniq = sorted({s.strip() for s in symbols if s and s.strip()})
        return uniq

    @staticmethod
    def _row_by_fields(row: StockKlineDay, fields: list[str]) -> list:
        vals: list = []
        for field in fields:
            val = getattr(row, field)
            if field == 'trade_date' and val is not None:
                vals.append(val.isoformat())
            elif field in {
                'open',
                'close',
                'high',
                'low',
                'volume',
                'amount',
                'amplitude',
                'pct_change',
                'change',
                'turnover_rate',
            } and val is not None:
                vals.append(float(val))
            else:
                vals.append(val)
        return vals

    def _validate_symbols(self, symbols: list[str]) -> list[str]:
        normalized = self._normalize_symbols(symbols)
        if len(normalized) > self.MAX_SYMBOLS:
            raise ValueError(f'too many symbols, max is {self.MAX_SYMBOLS}')
        return normalized

    def get_kline_multi(
        self,
        symbols: list[str],
        start: date,
        end: date,
        adjust: str,
        fields: list[str],
    ) -> dict:
        """Return multi-symbol kline data in tabular format."""
        symbols = self._validate_symbols(symbols)
        fq = self.map_adjust_to_fq(adjust)
        rows = self.kline_repo.query_multi_kline(symbols=symbols, start=start, end=end, fq=fq)
        data = [self._row_by_fields(row, fields=fields) for row in rows]
        return {
            'columns': fields,
            'data': data,
            'meta': {
                'rows': len(data),
                'symbols': len(symbols),
                'adjust': adjust,
            },
        }

    def get_kline_by_date(
        self,
        trade_date: date,
        adjust: str,
        symbols: list[str],
        fields: list[str],
    ) -> dict:
        """Return cross-sectional kline data for one date."""
        symbols = self._validate_symbols(symbols)
        fq = self.map_adjust_to_fq(adjust)
        rows = self.kline_repo.query_kline_by_date(
            trade_date=trade_date,
            fq=fq,
            symbols=symbols or None,
        )
        data = [self._row_by_fields(row, fields=fields) for row in rows]
        return {
            'columns': fields,
            'data': data,
            'meta': {
                'rows': len(data),
                'date': trade_date.isoformat(),
                'symbols': len(symbols) if symbols else None,
                'adjust': adjust,
            },
        }

    def get_kline_panel(
        self,
        symbols: list[str],
        start: date,
        end: date,
        adjust: str,
        fields: list[str],
    ) -> dict:
        """Return panel-style data, encoded as tabular rows."""
        return self.get_kline_multi(symbols=symbols, start=start, end=end, adjust=adjust, fields=fields)

    def get_trade_calendar(self, start: date, end: date) -> dict:
        """Return trade day list in tabular format."""
        days = self.kline_repo.list_trade_days(start=start, end=end)
        data = [[d.isoformat()] for d in days]
        return {
            'columns': ['trade_date'],
            'data': data,
            'meta': {
                'rows': len(data),
                'start': start.isoformat(),
                'end': end.isoformat(),
            },
        }

    def is_trade_day(self, day: date) -> bool:
        """Check whether the date is a trade day."""
        return self.kline_repo.has_trade_day(day=day)

    def next_trade_day(self, day: date) -> date | None:
        """Get next trade day."""
        return self.kline_repo.get_next_trade_day(day=day)

    def prev_trade_day(self, day: date) -> date | None:
        """Get previous trade day."""
        return self.kline_repo.get_prev_trade_day(day=day)

    def get_stock_info(self, symbol: str) -> dict | None:
        """Return one stock metadata dict for contract endpoint."""
        stock = self.stock_repo.get_by_symbol(symbol)
        if stock is None:
            return None
        return {
            'symbol': stock.symbol,
            'name': stock.name,
            'cate': stock.cate,
            'exchange': stock.exchange,
            'list_date': stock.list_date.isoformat() if stock.list_date else None,
            'delist_date': stock.delist_date.isoformat() if stock.delist_date else None,
            'status': stock.status,
        }
