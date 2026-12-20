from agno.agent import Agent
from agno.models.base import Model

from app.domain.triage_rules import RULES
from app.schemas.triage import Triage

from .factory import build_structured_agent


def build_triage_agent(model: Model, *, streaming: bool = False) -> Agent:
    instructions = "\n".join(
        f"- {'、'.join(rule.keywords) or '其他问题'}归入「{name}」，"
        f"处理组为「{rule.team}」。{rule.action}"
        for name, rule in RULES.items()
    )
    return build_structured_agent(
        model,
        agent_id="triage",
        name="工单分诊助手",
        output_schema=Triage,
        streaming=streaming,
        extra_instructions=instructions,
    )
