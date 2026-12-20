"""从 backend 目录执行 uv run --locked python -m app.main。"""

import logging

import uvicorn

from app.application import create_app
from app.core.config import load_settings
from app.core.observability import log_event

settings = load_settings()
logging.basicConfig(level=settings.log_level, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log_event("settings", profile=settings.profile, provider=settings.model_provider)
app = create_app(settings)

if __name__ == "__main__":
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
