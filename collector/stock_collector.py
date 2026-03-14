"""Stock universe collector.

Fetches stock list payload used for IPO and delisting reconciliation.
"""

import logging

from collector.jvq_client import JVQClient

logger = logging.getLogger(__name__)


class StockCollector:
    """Collector for stock list snapshots.

    Args:
        client: Optional provider client instance.
    """

    def __init__(self, client: JVQClient | None = None) -> None:
        self.client = client or JVQClient()

    def fetch_stock_list(self) -> list[dict]:
        """Fetch stock universe from provider industry interface.

        Returns:
            Normalized stock dictionaries including symbol, name and industry.
        """
        response = self.client.industry()
        data = response.get('data', {})
        rows = data.get('list', [])

        if not isinstance(rows, list):
            logger.warning('Invalid industry data.list payload: %r', rows)
            return []

        stocks: list[dict] = []
        invalid_rows = 0
        for index, row in enumerate(rows):
            if not isinstance(row, (list, tuple)):
                invalid_rows += 1
                logger.warning('Invalid stock row at index=%s: %r', index, row)
                continue

            if len(row) < 2:
                invalid_rows += 1
                logger.warning('Short stock row at index=%s: %r', index, row)
                continue

            symbol = str(row[0]).strip()
            name = str(row[1]).strip()
            industry = str(row[2]).strip() if len(row) > 2 else ''
            float_shares = str(row[3]).strip() if len(row) > 3 else ''
            if not symbol:
                invalid_rows += 1
                logger.warning('Empty-symbol stock row at index=%s: %r', index, row)
                continue

            stocks.append(
                {
                    'symbol': symbol,
                    'name': name,
                    'cate': 'stock',
                    'exchange': _guess_exchange(symbol),
                    'remark': f'industry={industry};float_shares={float_shares}',
                }
            )

        if invalid_rows > 0:
            logger.warning('Stock list normalization skipped %s invalid rows.', invalid_rows)

        return stocks


def _guess_exchange(symbol: str) -> str | None:
    """Infer exchange from Chinese A-share symbol prefix.

    Args:
        symbol: Stock symbol.

    Returns:
        ``SH`` for Shanghai symbols, ``SZ`` for Shenzhen symbols, else ``None``.
    """
    if symbol.startswith(('600', '601', '603', '605', '688', '689', '900')):
        return 'SH'
    if symbol.startswith(('000', '001', '002', '003', '300', '301', '200')):
        return 'SZ'
    return None
