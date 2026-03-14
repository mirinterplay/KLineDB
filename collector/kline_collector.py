"""K-line collector.

Converts provider K-line payloads into normalized row dictionaries suitable for
repository upsert.
"""

from app.core.config import get_settings
from collector.jvq_client import JVQClient
from collector.parsers import parse_kline_row

settings = get_settings()


class KlineCollector:
    """Collector for stock K-line data.

    Args:
        client: Optional provider client instance.
    """

    def __init__(self, client: JVQClient | None = None) -> None:
        self.client = client or JVQClient()

    def fetch_kline_rows(
        self,
        symbol: str,
        cate: str = 'stock',
        fq: str | None = None,
        kline_type: str | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        """Fetch and parse K-line rows for one stock.

        Args:
            symbol: Stock symbol.
            cate: Security category.
            fq: Adjustment type. Uses default when ``None``.
            kline_type: K-line type. Uses default when ``None``.
            limit: Request window. Uses incremental default when ``None``.

        Returns:
            Parsed row dictionaries for database upsert.
        """
        fq = fq or settings.default_fq
        kline_type = kline_type or settings.default_type
        limit = limit or settings.increment_limit

        resp = self.client.kline(code=symbol, cate=cate, fq=fq, kline_type=kline_type, limit=limit)
        data = resp.get('data', {})
        items = data.get('list', [])
        rows = [parse_kline_row(symbol=symbol, fq=fq, row=row) for row in items]
        return rows
