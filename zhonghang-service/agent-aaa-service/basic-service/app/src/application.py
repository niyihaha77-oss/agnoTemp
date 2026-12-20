"""服务装配入口。新增 Agent 时在这里注册，工厂与规则分别放在 agents/、prompts/。"""

from contextlib import asynccontextmanager

import httpx
from agno.os import AgentOS
from agno.os.interfaces.agui import AGUI
from agno.os.settings import AgnoAPISettings
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .agents.brief import build_brief_agent
from .api import api_router
from .config import APP_DIR, Settings
from .infrastructure.models import build_model
from .observability import RequestMiddleware


async def check_azure(settings: Settings) -> None:
    """生产启动时验证资源连通性和鉴权，不发送推理请求。"""
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            response = await client.get(
                f"{str(settings.azure_endpoint).rstrip('/')}/openai/models",
                params={"api-version": settings.azure_api_version},
                headers={"api-key": settings.azure_api_key.get_secret_value()},
            )
            response.raise_for_status()
        except httpx.HTTPError:
            raise RuntimeError("Azure OpenAI 连通性检查失败，请核对网络、资源和权限") from None


def create_app(settings: Settings) -> FastAPI:
    model = build_model(settings)
    brief = build_brief_agent(model)
    stream = build_brief_agent(model, streaming=True)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.profile == "prod":
            await check_azure(settings)
        yield

    docs = settings.profile != "prod"
    base = FastAPI(
        title="中航 Agent 平台",
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
        lifespan=lifespan,
    )
    base.include_router(api_router(settings, brief))
    os = AgentOS(
        id="zhonghang-starter",
        name="中航 Agent 平台",
        agents=[brief],
        interfaces=[AGUI(agent=stream)],
        base_app=base,
        on_route_conflict="error",
        settings=AgnoAPISettings(env=settings.profile, docs_enabled=docs, os_security_key=None),
        telemetry=False,
    )
    app = os.get_app()
    app.add_middleware(RequestMiddleware, settings=settings)
    # 开发时由 FastAPI 提供示例页。镜像中静态文件由 Nginx 直接提供。
    home = APP_DIR.parent.parent / "web/app/home"
    if home.is_dir():

        @app.get("/home", include_in_schema=False)
        async def home_page():
            return RedirectResponse("/home/index.html")

        app.mount("/home", StaticFiles(directory=home, html=True), name="home")
    return app
