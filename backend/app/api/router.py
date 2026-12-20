from agno.agent import Agent
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.config import Settings
from app.schemas.brief import Brief, BriefRequest
from app.schemas.common import TextRequest
from app.schemas.triage import Triage, TriageRequest
from app.services.runs import RunError, run_structured


async def _run[T: BaseModel](agent: Agent, request: TextRequest, schema: type[T]) -> T:
    try:
        return await run_structured(agent, request, schema)
    except RunError as exc:
        raise HTTPException(
            status_code=502, detail={"code": f"{agent.id}_failed", "message": str(exc)}
        ) from None


def api_router(settings: Settings, brief: Agent, triage: Agent) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["示例服务"])

    @router.get("/health")
    async def health():
        """存活探针。agent 保留旧版默认 ID，完整列表由 AgentOS 的 /agents 提供。"""
        return {
            "status": "ok",
            "profile": settings.profile,
            "provider": settings.model_provider,
            "agent": brief.id,
            "auth_required": settings.api_key is not None,
        }

    @router.get("/hello")
    async def hello():
        return {"message": "Hello World from Agno!"}

    @router.post("/briefs")
    async def create_brief(request: BriefRequest) -> Brief:
        """将一段会议记录整理成标题、摘要和行动项。"""
        return await _run(brief, request, Brief)

    @router.post("/triage")
    async def classify(request: TriageRequest) -> Triage:
        """建议工单分类、优先级、处理组及下一步，不执行真实派单。"""
        return await _run(triage, request, Triage)

    return router
