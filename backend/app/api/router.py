from agno.agent import Agent
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.agents.registry import RegisteredAgent
from app.core.config import Settings
from app.schemas.common import TextRequest
from app.services.runs import RunError, run_structured


async def _run[T: BaseModel](agent: Agent, request: TextRequest, schema: type[T]) -> T:
    try:
        return await run_structured(agent, request, schema)
    except RunError as exc:
        raise HTTPException(
            status_code=502, detail={"code": f"{agent.id}_failed", "message": str(exc)}
        ) from None


def _handler(entry: RegisteredAgent):
    # 为每个入口绑定独立的请求类型，保留 FastAPI 的输入校验和 OpenAPI 示例。
    request_model = entry.spec.request

    async def run(request: request_model):
        return await _run(entry.agent, request, entry.agent.output_schema)

    return run


def api_router(settings: Settings, registry: list[RegisteredAgent]) -> APIRouter:
    router = APIRouter(tags=["示例服务"])

    @router.get("/api/health")
    async def health():
        """返回服务状态、环境、模型提供方及鉴权要求。"""
        return {
            "status": "ok",
            "profile": settings.profile,
            "provider": settings.model_provider,
            "auth_required": settings.api_key is not None,
        }

    for entry in registry:
        router.add_api_route(
            entry.json_path,
            _handler(entry),
            methods=["POST"],
            name=entry.spec.operation or f"run_{entry.agent.id}",
            description=entry.spec.description,
            response_model=entry.agent.output_schema,
        )

    return router
