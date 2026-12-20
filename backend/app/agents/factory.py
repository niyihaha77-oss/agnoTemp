"""结构化 Agent 的公共装配逻辑。"""

import re

from agno.agent import Agent
from agno.models.base import Model
from pydantic import BaseModel

from app.core.config import APP_DIR

from .streaming import ValidatedStreamAgent


def validate_agent_id(agent_id: str | None) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", agent_id or ""):
        raise ValueError(f"无效的 Agent ID · {agent_id}")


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
