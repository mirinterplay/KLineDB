"""jvQuant provider client wrapper.

Wraps jvQuant calls and normalizes provider errors into Python exceptions.
"""

import json
import logging
import os
import time
from typing import Any

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

try:
    import jvQuant
except Exception:  # pragma: no cover - runtime dependency optional in local dev
    jvQuant = None


class JVQClient:
    """Thin client wrapper around jvQuant SQL client."""

    def __init__(self) -> None:
        """Initialize jvQuant SQL client instance.

        Raises:
            RuntimeError: If jvQuant package is not available.
        """
        if jvQuant is None:
            raise RuntimeError('jvQuant is not installed. Please install provider package first.')

        log_level = getattr(logging, settings.jvq_log_level.upper(), logging.INFO)
        sql = jvQuant.sql_client
        self.client = sql.Construct(settings.jvq_token, log_level)

    def kline(
        self,
        code: str,
        cate: str = 'stock',
        fq: str = '前复权',
        kline_type: str = 'day',
        limit: int = 60,
        retries: int = 2,
        retry_delay: float = 0.5,
    ) -> dict[str, Any]:
        """Request K-line data from provider.

        Args:
            code: Stock code.
            cate: Security category.
            fq: Adjustment type.
            kline_type: K-line type.
            limit: Number of rows requested.
            retries: Retry attempts when provider request fails.
            retry_delay: Base delay seconds between retries.

        Returns:
            Provider response dictionary.

        Raises:
            RuntimeError: If provider returns non-zero code.

        ```
        {"code":0,"cnt":8,"message":"",
         "data":{"code":"600519","name":"贵州茅台","type":"day","count":2,"fq":"前复权",
                "fields":["日期","开盘","收盘","最高","最低","成交量","成交额","振幅","涨跌幅","涨跌额","换手率"],
                "list":[
                    ["2026-03-11","1402.99","1400","1405.99","1398.02","24457","3425363892","0.57","-0.13","-1.88","0.2"],
                    ["2026-03-10","1404.9","1401.88","1409.49","1398","24626","3457808916","0.82","0.35","4.88","0.2"]
                    ]
                }
        }
        ```
        """
        attempts = max(1, retries)
        delay = max(0.0, retry_delay)
        last_exc: Exception | None = None

        for attempt in range(1, attempts + 1):
            try:
                response = self.client.kline(code, cate, fq, kline_type, limit)
                if not isinstance(response, dict):
                    raise RuntimeError(
                        f'Unexpected kline response type: {type(response).__name__}, '
                        f'raw={self._preview_payload(response)}'
                    )

                resp_code = response.get('code')
                resp_msg = str(response.get('message', '')).strip()
                if resp_code != 0:
                    extra = ''
                    if resp_code is None and not resp_msg:
                        extra = f', raw={self._preview_payload(response)}'
                    raise RuntimeError(
                        f'jvQuant kline failed: code={resp_code}, msg={resp_msg}{extra}'
                    )
                return response
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    'jvQuant kline attempt %s/%s failed: code=%s, cate=%s, fq=%s, type=%s, limit=%s, err=%s',
                    attempt,
                    attempts,
                    code,
                    cate,
                    fq,
                    kline_type,
                    limit,
                    self._format_exception(exc),
                )
                if attempt < attempts and delay > 0:
                    time.sleep(delay * attempt)

        raise RuntimeError(
            f'jvQuant kline failed after {attempts} attempts for code={code}: {self._format_exception(last_exc)}'
        ) from last_exc

    def industry(self, retries: int = 3, retry_delay: float = 1.0) -> dict[str, Any]:
        """Request stock universe and industry snapshot from provider.

        Args:
            retries: Retry attempts when provider request fails.
            retry_delay: Base delay seconds between retries.

        Returns:
            Provider response dictionary whose ``data`` contains ``fields`` and ``list``.

        Raises:
            RuntimeError: If provider has no ``industry`` method or request fails.

        ```
        {"code":0,"cnt":10,"message":"",
         "data":{
            "count":5193,"fields":["股票代码","股票简称","所属行业","流通股数"],
            "list":[
                    ["000001","平安银行","银行Ⅱ","19405600653"],["000002","万科Ａ","房地产开发","9716399629"],
                    ["688981","中芯国际","半导体","1999562549"],["689009","九号公司-WD","摩托车及其他","555657672"]
                    ]
                }
        }
        ```
        """
        if not hasattr(self.client, 'industry'):
            raise RuntimeError('Current jvQuant client has no industry method.')

        attempts = max(1, retries)
        delay = max(0.0, retry_delay)
        last_exc: Exception | None = None

        for attempt in range(1, attempts + 1):
            try:
                response = self.client.industry()
                if not isinstance(response, dict):
                    raise RuntimeError(f'Unexpected industry response type: {type(response).__name__}')

                if response.get('code') != 0:
                    raise RuntimeError(
                        f"jvQuant industry failed: code={response.get('code')}, msg={response.get('message', '')}"
                    )
                return response
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    'jvQuant industry attempt %s/%s failed: %s',
                    attempt,
                    attempts,
                    self._format_exception(exc),
                )
                if attempt < attempts and delay > 0:
                    time.sleep(delay * attempt)

        raise RuntimeError(
            f'jvQuant industry failed after {attempts} attempts: {self._format_exception(last_exc)}'
        ) from last_exc

    @staticmethod
    def _format_exception(exc: Exception | None) -> str:
        """Format provider exception to human-readable message."""
        if exc is None:
            return 'unknown error'

        message = str(exc).strip() or exc.__class__.__name__
        if 'Expecting value: line 1 column 1 (char 0)' in message:
            return f'{message} (provider may have returned empty/non-JSON payload)'
        return message

    @staticmethod
    def _preview_payload(payload: Any, max_len: int = 240) -> str:
        """Render a compact payload preview for diagnostics."""
        try:
            text = json.dumps(payload, ensure_ascii=False)
        except Exception:  # noqa: BLE001
            text = repr(payload)

        if len(text) > max_len:
            return text[:max_len] + '...'
        return text


def _main() -> None:
    """Run a local connectivity test for jvQuant K-line request.

    Environment Variables:
        JVQ_TEST_CODE: Optional stock code for test query. Defaults to ``600519``.
    """
    test_code = os.getenv('JVQ_TEST_CODE', '600519')
    client = JVQClient()
    response = client.kline(
        code=test_code,
        cate='stock',
        fq='前复权',
        kline_type='day',
        limit=2,
    )
    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    _main()
