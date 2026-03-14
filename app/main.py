"""FastAPI query application assembly.

Registers query routers and initializes database schema on application startup.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes.contract_api import router as contract_router
from app.api.routes.kline_api import router as kline_router
from app.api.routes.stock_api import router as stock_router
from app.core.config import get_settings
from app.db.init_db import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run startup/shutdown lifecycle hooks.

    Yields:
        Control back to FastAPI runtime after startup initialization.
    """
    init_db()
    yield


app = FastAPI(title=f'{settings.app_name} Query API', lifespan=lifespan)
app.include_router(kline_router)
app.include_router(stock_router)
app.include_router(contract_router)


@app.get('/healthz')
def healthz():
    """Return application health status.

    Returns:
        Service health indicator.
    """
    return {'status': 'ok'}
