from time import perf_counter

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.core.config import Settings
from app.core.contracts import CatalogItem
from app.core.observability import log_event
from app.harness.outputs import RunError
from app.registry import Entry

from .events import workflow_events


async def run_error_response(_: Request, exc: RunError) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": {"code": f"{exc.agent_id}_failed", "message": str(exc)}},
    )


def _handler(entry: Entry):
    # 为每个入口绑定独立的请求类型，保留 FastAPI 的输入校验和 OpenAPI 示例。
    request_model = entry.spec.request

    async def run(request: request_model):
        component = entry.component.deep_copy()
        started = perf_counter()
        result = await component.arun(input=request.to_agent_input(), user_id=request.biz_id)
        metrics = result.metrics
        log_event(
            "model",
            agent=component.id,
            user_id=request.biz_id,
            duration_ms=round((perf_counter() - started) * 1000, 1),
            input_tokens=getattr(metrics, "input_tokens", None),
            output_tokens=getattr(metrics, "output_tokens", None),
        )
        return result.content

    return run


def api_router(settings: Settings, registry: list[Entry]) -> APIRouter:
    router = APIRouter(tags=["平台"])
    items = [entry.catalog_item() for entry in registry]

    @router.get("/api/health")
    async def health():
        """返回服务状态、环境、模型提供方及鉴权要求。"""
        return {
            "status": "ok",
            "profile": settings.profile,
            "provider": settings.model_provider,
            "auth_required": settings.api_key is not None,
        }

    @router.get("/api/v1/catalog")
    async def catalog() -> list[CatalogItem]:
        """按注册顺序返回调试台所需的公开入口，不暴露内部模型与凭据。"""
        return items

    for entry in registry:
        router.add_api_route(
            entry.json_path,
            _handler(entry),
            methods=["POST"],
            name=entry.spec.operation or f"run_{entry.component.id}",
            description=entry.spec.description,
            response_model=entry.component.output_schema,
        )

        if entry.kind == "workflow":
            router.add_api_route(
                entry.stream_path,
                workflow_events(entry.component, entry.spec.request),
                methods=["POST"],
                name=f"stream_{entry.component.id}",
                response_class=StreamingResponse,
                responses={200: {"content": {"text/event-stream": {}}}},
            )

    return router
