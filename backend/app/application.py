"""装配 FastAPI、AgentOS 和中间件，Agent 定义集中在 registry.py。"""

import logging
from contextlib import asynccontextmanager

from agno.os import AgentOS
from agno.os.interfaces.agui import AGUI
from agno.os.settings import AgnoAPISettings
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .api import api_router, run_error_response
from .core.config import APP_DIR, Settings
from .core.observability import RequestMiddleware, configure_agno_logging, log_event
from .harness.deadline import RunDeadline
from .harness.outputs import RunError
from .models import check_model_access
from .registry import build_registry


def create_app(settings: Settings) -> FastAPI:
    configure_agno_logging()
    registry = build_registry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        fields = {"environment": settings.profile, "provider": settings.model_provider}
        log_event("service.starting", **fields)
        try:
            if settings.profile == "prod":
                await check_model_access(settings)
        except Exception:
            log_event(
                "service.start_failed",
                level=logging.ERROR,
                error_code="MODEL_PROBE_FAILED",
                **fields,
            )
            raise
        log_event("service.ready", entry_count=len(registry), port=settings.port, **fields)
        try:
            yield
        finally:
            log_event("service.stopping", **fields)

    docs = settings.profile != "prod"
    base = FastAPI(
        title="中航 Agent 平台",
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
        lifespan=lifespan,
    )
    base.add_exception_handler(RunError, run_error_response)
    base.include_router(api_router(settings, registry))
    if registry:
        os = AgentOS(
            id="zhonghang-starter",
            name="中航 Agent 平台",
            agents=[entry.component for entry in registry if entry.kind == "agent"],
            teams=[entry.component for entry in registry if entry.kind == "team"],
            workflows=[entry.component for entry in registry if entry.kind == "workflow"],
            interfaces=[
                AGUI(prefix=entry.agui_prefix, **{entry.kind: entry.streaming})
                for entry in registry
                if entry.streaming is not None
            ],
            base_app=base,
            on_route_conflict="error",
            settings=AgnoAPISettings(env=settings.profile, docs_enabled=docs, os_security_key=None),
            telemetry=False,
            tracing=False,
        )
        app = os.get_app()
    else:
        # Agno 2.5.5 要求至少提供一个运行组件或数据库。空项目只开放平台接口。
        app = base

        @app.get("/agents")
        @app.get("/teams")
        @app.get("/workflows")
        async def empty_catalog() -> list[dict]:
            return []

        @app.get("/health")
        async def health():
            return {"status": "ok"}

    if settings.run_timeout_seconds is not None:
        app.add_middleware(RunDeadline, seconds=settings.run_timeout_seconds)
    protocols = {entry.json_path: "json" for entry in registry}
    protocols.update({entry.stream_path: entry.catalog_item().protocol for entry in registry})
    app.add_middleware(RequestMiddleware, settings=settings, protocols=protocols)
    # 本机构建后由 FastAPI 提供调试台，镜像中静态文件由 Nginx 提供。
    home = APP_DIR.parent.parent / "frontend/dist"
    if (home / "index.html").is_file():

        @app.get("/home", include_in_schema=False)
        async def home_page():
            return RedirectResponse("/home/index.html")

        app.mount("/home", StaticFiles(directory=home, html=True), name="home")
    return app
