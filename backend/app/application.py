"""装配 FastAPI、AgentOS 和中间件，Agent 定义集中在 agents/registry.py。"""

from contextlib import asynccontextmanager

import httpx
from agno.os import AgentOS
from agno.os.interfaces.agui import AGUI
from agno.os.settings import AgnoAPISettings
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .agents.registry import build_registry
from .agents.runner import RunError
from .api import api_router, run_error_response
from .core.config import APP_DIR, Settings
from .core.observability import RequestMiddleware


async def check_model_access(settings: Settings) -> None:
    """生产启动时验证资源连通性和鉴权，不发送推理请求。"""
    if settings.model_provider == "openai":
        url = f"{str(settings.openai_base_url).rstrip('/')}/models"
        headers = {"Authorization": f"Bearer {settings.openai_api_key.get_secret_value()}"}
        params = None
    else:
        url = f"{str(settings.azure_endpoint).rstrip('/')}/openai/models"
        headers = {"api-key": settings.azure_api_key.get_secret_value()}
        params = {"api-version": settings.azure_api_version}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
        except httpx.HTTPError:
            raise RuntimeError(
                f"{settings.model_provider} 连通性检查失败，请核对网络、资源和权限"
            ) from None


def create_app(settings: Settings) -> FastAPI:
    registry = build_registry(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.profile == "prod":
            await check_model_access(settings)
        yield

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
            agents=[entry.agent for entry in registry],
            interfaces=[
                AGUI(agent=entry.streaming, prefix=entry.agui_prefix) for entry in registry
            ],
            base_app=base,
            on_route_conflict="error",
            settings=AgnoAPISettings(env=settings.profile, docs_enabled=docs, os_security_key=None),
            telemetry=False,
        )
        app = os.get_app()
    else:
        # Agno 2.5.5 要求至少提供一个运行组件或数据库。空项目只开放平台接口。
        app = base

        @app.get("/agents")
        async def list_agents() -> list[dict]:
            return []

        @app.get("/health")
        async def health():
            return {"status": "ok"}

    app.add_middleware(RequestMiddleware, settings=settings)
    # 本机构建后由 FastAPI 提供调试台，镜像中静态文件由 Nginx 提供。
    home = APP_DIR.parent.parent / "frontend/dist"
    if (home / "index.html").is_file():

        @app.get("/home", include_in_schema=False)
        async def home_page():
            return RedirectResponse("/home/index.html")

        app.mount("/home", StaticFiles(directory=home, html=True), name="home")
    return app
