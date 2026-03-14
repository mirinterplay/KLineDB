"""Parsing helpers for provider payloads."""

from datetime import datetime
from decimal import Decimal, InvalidOperation


def _to_decimal(value: str | int | float | None, default: str = '0') -> Decimal:
    """Safely convert primitive value to ``Decimal``.

    Args:
        value: Input value from provider payload.
        default: Fallback decimal string when conversion fails.

    Returns:
        Parsed ``Decimal`` value.
    """
    if value is None:
        return Decimal(default)
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return Decimal(default)


def parse_kline_row(symbol: str, fq: str, row: list[str]) -> dict:
    """Parse one raw K-line row into internal dictionary.

    Args:
        symbol: Stock symbol.
        fq: Adjustment type.
        row: Raw provider row in fixed order.

    Returns:
        Dictionary formatted for ``stock_kline_day`` upsert.
    """
    # [日期,开盘,收盘,最高,最低,成交量,成交额,振幅,涨跌幅,涨跌额,换手率]
    trade_date = datetime.strptime(row[0], '%Y-%m-%d').date()
    return {
        'symbol': symbol,
        'trade_date': trade_date,
        'fq': fq,
        'open': _to_decimal(row[1]),
        'close': _to_decimal(row[2]),
        'high': _to_decimal(row[3]),
        'low': _to_decimal(row[4]),
        'volume': _to_decimal(row[5]),
        'amount': _to_decimal(row[6]),
        'amplitude': _to_decimal(row[7]),
        'pct_change': _to_decimal(row[8]),
        'change': _to_decimal(row[9]),
        'turnover_rate': _to_decimal(row[10]),
    }
