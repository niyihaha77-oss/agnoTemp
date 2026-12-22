"""声明 Agent 与业务请求的对应关系，一次装配三种调用入口。"""

from dataclasses import dataclass

from pydantic import BaseModel

from app.core.config import Settings
from app.models import build_model

from .factory import AgentSpec, validate_agent_id, validate_agent_route
from .runner import TextRequest, ValidatedAgent
from .streaming import ValidatedStreamAgent

# 每个业务包导出一个 AgentSpec，再在此显式注册。
AGENTS: tuple[AgentSpec, ...] = ()


@dataclass(frozen=True)
class RegisteredAgent:
    spec: AgentSpec
    agent: ValidatedAgent
    streaming: ValidatedStreamAgent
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
        request = spec.request
        if not isinstance(request, type) or not issubclass(request, TextRequest):
            raise ValueError(f"{agent.id} 的 JSON 请求类型必须继承 TextRequest")
        if (
            request.model_fields.keys() - TextRequest.model_fields.keys()
            and request.to_agent_input is TextRequest.to_agent_input
        ):
            raise ValueError(f"{agent.id} 新增请求字段后请实现 to_agent_input() 映射")
        schema = agent.output_schema
        if not isinstance(schema, type) or not issubclass(schema, BaseModel):
            raise ValueError(f"{agent.id} 需要 Pydantic 输出类型")
        if streaming.id != agent.id or streaming.output_schema is not schema:
            raise ValueError(f"{agent.id} 的普通与流式 Agent 必须使用相同的 ID 和输出类型")
        if not (
            isinstance(agent, ValidatedAgent)
            and agent.parse_response
            and isinstance(streaming, ValidatedStreamAgent)
            and not streaming.parse_response
        ):
            raise ValueError(f"{agent.id} 请用 build_structured_agent 装配两种输出校验入口")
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
