"""Local development entrypoint for FastAPI synchronization server.

Launches Uvicorn using environment-based host with a dedicated sync API port.
"""

import uvicorn

from app.core.config import get_settings


if __name__ == '__main__':
    settings = get_settings()
    uvicorn.run(
        'app.main_sync:app',
        host=settings.api_host,
        port=settings.sync_api_port,
        reload=settings.env == 'dev',
    )
