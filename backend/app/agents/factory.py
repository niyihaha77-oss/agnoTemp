"""结构化 Agent 的公共装配逻辑。"""

import json
import re

from agno.agent import Agent
from agno.models.base import Model
from pydantic import BaseModel

from app.core.config import APP_DIR

from .streaming import ValidatedStreamAgent

_RULES = json.loads((APP_DIR / "resources/agent_id.json").read_text(encoding="utf-8"))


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
    extra_instructions: str = "",
) -> Agent:
    validate_agent_id(agent_id)
    prompt = (APP_DIR / "prompts" / f"{agent_id}.md").read_text(encoding="utf-8")
    if extra_instructions:
        prompt = f"{prompt.rstrip()}\n\n{extra_instructions}"
    agent_class = ValidatedStreamAgent if streaming else Agent
    return agent_class(
        id=agent_id,
        name=name,
        model=model,
        instructions=prompt,
        output_schema=output_schema,
        parse_response=not streaming,
        telemetry=False,
    )
