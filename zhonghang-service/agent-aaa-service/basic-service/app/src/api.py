from agno.agent import Agent
from fastapi import APIRouter, HTTPException

from .config import Settings
from .schemas import Brief, BriefRequest
from .services.brief import BriefError, create_brief


def api_router(settings: Settings, agent: Agent) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["示例服务"])

    @router.get("/health")
    async def health():
        """本地存活探针，不调用模型。"""
        return {
            "status": "ok",
            "profile": settings.profile,
            "provider": settings.model_provider,
            "agent": agent.id,
            "auth_required": settings.api_key is not None,
        }

    @router.get("/hello")
    async def hello():
        return {"message": "Hello World from Agno!"}

    @router.post("/briefs")
    async def brief(request: BriefRequest) -> Brief:
        """将一段会议记录整理成标题、摘要和行动项。"""
        try:
            return await create_brief(agent, request)
        except BriefError as exc:
            raise HTTPException(
                status_code=502, detail={"code": "brief_failed", "message": str(exc)}
            ) from None

    return router
