"""装配 FastAPI、AgentOS 和中间件，Agent 定义集中在 registry.py。"""

import logging
from contextlib import asynccontextmanager

from agno.os import AgentOS
from agno.os.settings import AgnoAPISettings
from fastapi import Depends, FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .api import api_router, run_error_response
from .api.control import cancel_endpoint
from .api.events import PlatformAGUI
from .api.middleware import RequestMiddleware, validate_native_message
from .core.config import APP_DIR, Settings
from .core.observability import configure_agno_logging, log_event
from .core.tracing import trace_store
from .harness.deadline import RunDeadline
from .harness.execution import RunError
from .models import check_model_access
from .registry import build_registry


def _hide_unavailable_routes(app: FastAPI, agent_os: AgentOS) -> None:
    # Agno 2.5.5 无条件装配存储路由。按框架模块筛选，保留平台自定义路径和执行接口。
    disabled = set()
    if not agent_os.dbs:
        disabled.update({"session", "memory", "evals", "database", "metrics", "traces"})
    if not agent_os.knowledge_instances:
        disabled.add("knowledge")

    def available(route) -> bool:
        module = getattr(getattr(route, "endpoint", None), "__module__", "")
        if not module.startswith("agno.os.routers."):
            return True
        group = module.removeprefix("agno.os.routers.").split(".", 1)[0]
        # 下方用同路径的凭证校验入口替换仅凭 run_id 即可取消的处理器。
        if route.path.endswith("/runs/{run_id}/cancel"):
            return False
        if not agent_os.dbs and group in {"agents", "teams", "workflows"}:
            # GET 查询持久化的运行历史，同路径 POST 仍可执行。
            return not ("GET" in route.methods and "/runs" in route.path)
        return group not in disabled

    app.router.routes[:] = [route for route in app.routes if available(route)]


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
        async with trace_store(settings, has_entries=bool(registry)) as tracer:
            app.state.run_tracer = tracer
            log_event(
                "service.ready",
                entry_count=len(registry),
                port=settings.port,
                trace_enabled=tracer is not None,
                trace_sample_rate=settings.trace_sample_rate if tracer else 0,
                **fields,
            )
            try:
                yield
            finally:
                app.state.run_tracer = None
                log_event("service.stopping", **fields)

    docs = settings.profile != "prod"
    base = FastAPI(
        title="中航 Agent 平台",
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
        dependencies=[Depends(validate_native_message)] if registry else None,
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
                PlatformAGUI(prefix=entry.agui_prefix, **{entry.kind: entry.streaming})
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
        _hide_unavailable_routes(app, os)
        app.state.active_runs = {}
        for kind in sorted({entry.kind for entry in registry}):
            app.add_api_route(
                f"/{kind}s/{{entry_id}}/runs/{{run_id}}/cancel",
                cancel_endpoint(kind),
                methods=["POST"],
                status_code=202,
                name=f"cancel_{kind}_run",
            )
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
    native = {f"/{entry.kind}s/{entry.component.id}/runs": entry.component for entry in registry}
    app.add_middleware(RequestMiddleware, settings=settings, protocols=protocols, native=native)
    # 本机构建后由 FastAPI 提供调试台，镜像中静态文件由 Nginx 提供。
    home = APP_DIR.parent.parent / "frontend/dist"
    if (home / "index.html").is_file():

        @app.get("/home", include_in_schema=False)
        async def home_page():
            return RedirectResponse("/home/index.html")

        app.mount("/home", StaticFiles(directory=home, html=True), name="home")
    return app
