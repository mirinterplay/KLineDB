"""FastAPI synchronization application assembly.

Registers synchronization routers and initializes database schema on startup.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.db.init_db import init_db
from app.sync_api.routes.sync_api import router as sync_router

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run startup/shutdown lifecycle hooks.

    Yields:
        Control back to FastAPI runtime after startup initialization.
    """
    init_db()
    yield


app = FastAPI(title=f'{settings.app_name} Sync API', lifespan=lifespan)
app.include_router(sync_router)


@app.get('/healthz')
def healthz():
    """Return application health status.

    Returns:
        Service health indicator.
    """
    return {'status': 'ok'}
