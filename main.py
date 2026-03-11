"""Local development entrypoint for FastAPI server.

Launches Uvicorn using environment-based host/port and hot-reload settings.
"""

import uvicorn

from app.core.config import get_settings


if __name__ == '__main__':
    settings = get_settings()
    uvicorn.run(
        'app.main:app',
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.env == 'dev',
    )
