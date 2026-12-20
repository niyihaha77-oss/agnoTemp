"""声明 Agent 与业务请求的对应关系，一次装配三种调用入口。"""

from collections.abc import Callable
from dataclasses import dataclass

from agno.agent import Agent
from pydantic import BaseModel

from app.core.config import Settings
from app.infrastructure.local import LocalBriefModel, LocalModel, LocalTriageModel
from app.infrastructure.models import build_model
from app.schemas.brief import BriefRequest
from app.schemas.common import TextRequest
from app.schemas.triage import TriageRequest

from .brief import build_brief_agent
from .factory import validate_agent_id, validate_agent_route
from .triage import build_triage_agent


@dataclass(frozen=True)
class AgentSpec:
    factory: Callable[..., Agent]
    local_type: type[LocalModel]
    request: type[TextRequest]
    description: str
    json_path: str | None = None
    agui_prefix: str | None = None
    operation: str | None = None


AGENTS = (
    AgentSpec(
        build_brief_agent,
        LocalBriefModel,
        BriefRequest,
        "将一段会议记录整理成标题、摘要和行动项。",
        json_path="/api/briefs",
        agui_prefix="",
        operation="create_brief",
    ),
    AgentSpec(
        build_triage_agent,
        LocalTriageModel,
        TriageRequest,
        "建议工单分类、优先级、处理组及下一步，不执行真实派单。",
        operation="classify",
    ),
)


@dataclass(frozen=True)
class RegisteredAgent:
    spec: AgentSpec
    agent: Agent
    streaming: Agent
    json_path: str
    agui_prefix: str


def build_registry(settings: Settings) -> list[RegisteredAgent]:
    result = []
    ids = set()
    routes = set()
    for spec in AGENTS:
        model = build_model(settings, spec.local_type)
        agent = spec.factory(model)
        streaming = spec.factory(model, streaming=True)
        validate_agent_id(agent.id)
        if agent.id in ids:
            raise ValueError(f"重复的 Agent ID · {agent.id}")
        ids.add(agent.id)
        schema = agent.output_schema
        if not isinstance(schema, type) or not issubclass(schema, BaseModel):
            raise ValueError(f"{agent.id} 需要 Pydantic 输出类型")
        if streaming.id != agent.id or streaming.output_schema is not schema:
            raise ValueError(f"{agent.id} 的普通与流式 Agent 必须使用相同的 ID 和输出类型")
        path = f"/api/{agent.id}"
        json_path = path if spec.json_path is None else spec.json_path
        prefix = path if spec.agui_prefix is None else spec.agui_prefix
        for route in (json_path, f"{prefix}/agui", f"{prefix}/status"):
            validate_agent_route(route)
            if route in routes:
                raise ValueError(f"重复的 Agent 路由 · {route}")
            routes.add(route)
        result.append(RegisteredAgent(spec, agent, streaming, json_path, prefix))
    return result
