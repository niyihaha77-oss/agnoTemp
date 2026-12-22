"""结构化 Agent 的公共装配逻辑。"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from agno.agent import Agent
from agno.models.base import Model
from pydantic import BaseModel

from app.core.config import APP_DIR
from app.core.observability import configure_agno_logging
from app.models import LocalModel

from .runner import TextRequest, ValidatedAgent
from .streaming import ValidatedStreamAgent

_RULES = json.loads((APP_DIR / "resources/agent_id.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class AgentSpec:
    factory: Callable[..., Agent]
    local_type: type[LocalModel]
    request: type[TextRequest]
    description: str
    json_path: str | None = None
    agui_prefix: str | None = None
    operation: str | None = None


def validate_agent_id(agent_id: str | None) -> None:
    if not isinstance(agent_id, str) or not re.fullmatch(_RULES["pattern"], agent_id):
        raise ValueError(f"无效的 Agent ID · {agent_id!r}，请使用小写蛇形命名，如 data_review")
    if agent_id in _RULES["reservedNames"] or any(
        part in _RULES["reservedParts"] for part in agent_id.split("_")
    ):
        raise ValueError(f"无效的 Agent ID · {agent_id} 使用了保留名称或测试标记")


def validate_agent_route(path: str) -> None:
    # 两端只注册同源固定路径。页面目录和公开健康检查不接收业务请求。
    if not isinstance(path, str) or not re.fullmatch(_RULES["routePattern"], path):
        raise ValueError("无效的 Agent 路由，请使用独立的同源绝对路径，如 /api/data_review")


def build_structured_agent(
    model: Model,
    *,
    agent_id: str,
    name: str,
    output_schema: type[BaseModel],
    streaming: bool = False,
    instructions: str | None = None,
) -> Agent:
    configure_agno_logging()
    validate_agent_id(agent_id)
    if instructions is None:
        instructions = (APP_DIR / "agents" / agent_id / "prompt.md").read_text(encoding="utf-8")
    if not instructions.strip():
        raise ValueError(f"{agent_id} 的提示词不能为空")
    agent_class = ValidatedStreamAgent if streaming else ValidatedAgent
    return agent_class(
        id=agent_id,
        name=name,
        model=model,
        instructions=instructions,
        output_schema=output_schema,
        parse_response=not streaming,
        telemetry=False,
    )
