"""Contract-first data APIs for KLineAPI consumers."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.tabular import TabularResponse
from app.schemas.trade import NearestTradeDayResponse, TradeDayResponse
from app.services.contract_service import ContractService

router = APIRouter(tags=['contract'])

_SUPPORTED_FREQ = {'day', '1d'}
_SUPPORTED_ADJUST = {'none', 'qfq', 'hfq'}
_ALLOWED_FIELDS = {
    'symbol',
    'trade_date',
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
    'fq',
}
_DEFAULT_FIELDS = ['trade_date', 'symbol', 'open', 'high', 'low', 'close', 'volume', 'amount']


def _split_symbols(symbols: str | None) -> list[str]:
    if not symbols:
        return []
    return [s.strip() for s in symbols.split(',') if s.strip()]


def _parse_fields(fields: str | None) -> list[str]:
    if not fields:
        return _DEFAULT_FIELDS
    parsed = [f.strip() for f in fields.split(',') if f.strip()]
    if not parsed:
        return _DEFAULT_FIELDS
    invalid = sorted(set(parsed) - _ALLOWED_FIELDS)
    if invalid:
        raise HTTPException(status_code=422, detail=f'invalid fields: {invalid}')
    return parsed


def _validate_freq_and_adjust(freq: str, adjust: str) -> None:
    if freq not in _SUPPORTED_FREQ:
        raise HTTPException(status_code=501, detail='Not implemented: only 1d/day is supported')
    if adjust not in _SUPPORTED_ADJUST:
        raise HTTPException(status_code=422, detail='adjust must be one of: none,qfq,hfq')


@router.get('/kline/multi', response_model=TabularResponse)
def get_kline_multi(
    symbols: str = Query(..., description='股票代码列表，逗号分隔', examples=['600519,000001']),
    start: date = Query(..., examples=['2024-01-01']),
    end: date = Query(..., examples=['2024-12-31']),
    freq: str = Query('1d', description='仅支持 1d/day', examples=['1d']),
    adjust: str = Query('qfq', description='none/qfq/hfq', examples=['qfq']),
    fields: str | None = Query(None, description='字段列表，逗号分隔', examples=['trade_date,symbol,open,high,low,close,volume']),
    db: Session = Depends(get_db_session),
):
    """Return multi-symbol K-line rows in tabular format."""
    _validate_freq_and_adjust(freq=freq, adjust=adjust)
    if start > end:
        raise HTTPException(status_code=422, detail='start must be <= end')

    svc = ContractService(db)
    try:
        return svc.get_kline_multi(
            symbols=_split_symbols(symbols),
            start=start,
            end=end,
            adjust=adjust,
            fields=_parse_fields(fields),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get('/kline/by-date', response_model=TabularResponse)
def get_kline_by_date(
    date_: date = Query(..., alias='date', examples=['2024-06-03']),
    symbols: str | None = Query(None, description='股票代码列表，逗号分隔', examples=['600519,000001']),
    freq: str = Query('1d', description='仅支持 1d/day', examples=['1d']),
    adjust: str = Query('qfq', description='none/qfq/hfq', examples=['qfq']),
    fields: str | None = Query(None, description='字段列表，逗号分隔', examples=['trade_date,symbol,open,high,low,close,volume']),
    db: Session = Depends(get_db_session),
):
    """Return one-day cross-sectional K-line rows."""
    _validate_freq_and_adjust(freq=freq, adjust=adjust)

    svc = ContractService(db)
    try:
        return svc.get_kline_by_date(
            trade_date=date_,
            adjust=adjust,
            symbols=_split_symbols(symbols),
            fields=_parse_fields(fields),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post('/kline/panel', response_model=TabularResponse)
def get_kline_panel(
    payload: dict = Body(
        ...,
        description='面板查询参数',
        example={
            'symbols': ['600519', '000001'],
            'start': '2024-01-01',
            'end': '2024-12-31',
            'freq': '1d',
            'adjust': 'qfq',
            'fields': ['trade_date', 'symbol', 'open', 'high', 'low', 'close', 'volume'],
        },
    ),
    db: Session = Depends(get_db_session),
):
    """Return panel data in tabular format.

    Body fields:
    - symbols: list[str]
    - start: YYYY-MM-DD
    - end: YYYY-MM-DD
    - freq: 1d/day
    - adjust: none/qfq/hfq
    - fields: list[str] (optional)
    """
    symbols = payload.get('symbols') or []
    start_raw = payload.get('start')
    end_raw = payload.get('end')
    freq = payload.get('freq', '1d')
    adjust = payload.get('adjust', 'qfq')
    fields_raw = payload.get('fields')

    if not isinstance(symbols, list) or not all(isinstance(s, str) for s in symbols):
        raise HTTPException(status_code=422, detail='symbols must be list[str]')
    if not start_raw or not end_raw:
        raise HTTPException(status_code=422, detail='start and end are required')

    try:
        start = date.fromisoformat(start_raw)
        end = date.fromisoformat(end_raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail='start/end must be YYYY-MM-DD') from exc

    _validate_freq_and_adjust(freq=freq, adjust=adjust)
    if start > end:
        raise HTTPException(status_code=422, detail='start must be <= end')

    if fields_raw is None:
        fields = _DEFAULT_FIELDS
    elif isinstance(fields_raw, list) and all(isinstance(f, str) for f in fields_raw):
        invalid = sorted(set(fields_raw) - _ALLOWED_FIELDS)
        if invalid:
            raise HTTPException(status_code=422, detail=f'invalid fields: {invalid}')
        fields = fields_raw or _DEFAULT_FIELDS
    else:
        raise HTTPException(status_code=422, detail='fields must be list[str]')

    svc = ContractService(db)
    try:
        return svc.get_kline_panel(
            symbols=symbols,
            start=start,
            end=end,
            adjust=adjust,
            fields=fields,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get('/trade/calendar', response_model=TabularResponse)
def get_trade_calendar(
    start: date = Query(..., examples=['2024-01-01']),
    end: date = Query(..., examples=['2024-12-31']),
    db: Session = Depends(get_db_session),
):
    """Return trade calendar in tabular format."""
    if start > end:
        raise HTTPException(status_code=422, detail='start must be <= end')
    svc = ContractService(db)
    return svc.get_trade_calendar(start=start, end=end)


@router.get('/trade/is-day', response_model=TradeDayResponse)
def is_trade_day(
    date_: date = Query(..., alias='date', examples=['2024-06-03']),
    db: Session = Depends(get_db_session),
):
    """Check whether date is a trade day."""
    svc = ContractService(db)
    return TradeDayResponse(date=date_, is_trade_day=svc.is_trade_day(date_))


@router.get('/trade/next-day', response_model=NearestTradeDayResponse)
def next_trade_day(
    date_: date = Query(..., alias='date', examples=['2024-06-01']),
    db: Session = Depends(get_db_session),
):
    """Return next trade day after given date."""
    svc = ContractService(db)
    return NearestTradeDayResponse(date=date_, trade_day=svc.next_trade_day(date_))


@router.get('/trade/prev-day', response_model=NearestTradeDayResponse)
def prev_trade_day(
    date_: date = Query(..., alias='date', examples=['2024-06-03']),
    db: Session = Depends(get_db_session),
):
    """Return previous trade day before given date."""
    svc = ContractService(db)
    return NearestTradeDayResponse(date=date_, trade_day=svc.prev_trade_day(date_))


@router.get('/stocks/{symbol}')
def get_stock_info(
    symbol: str = Path(..., examples=['600519']),
    db: Session = Depends(get_db_session),
):
    """Return single stock metadata for KLineAPI stock_info call."""
    svc = ContractService(db)
    payload = svc.get_stock_info(symbol=symbol)
    if payload is None:
        raise HTTPException(status_code=404, detail='stock not found')
    return payload


@router.get('/index/kline')
def index_kline_not_implemented():
    """Reserved contract endpoint."""
    raise HTTPException(status_code=501, detail='Not implemented')


@router.get('/factor')
def factor_not_implemented():
    """Reserved contract endpoint."""
    raise HTTPException(status_code=501, detail='Not implemented')


@router.get('/finance')
def finance_not_implemented():
    """Reserved contract endpoint."""
    raise HTTPException(status_code=501, detail='Not implemented')
