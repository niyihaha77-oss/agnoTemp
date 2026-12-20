from agno.agent import Agent
from agno.models.base import Model

from app.core.config import APP_DIR
from app.schemas.triage import Triage

from .streaming import ValidatedStreamAgent


def build_triage_agent(model: Model, *, streaming: bool = False) -> Agent:
    agent_class = ValidatedStreamAgent if streaming else Agent
    return agent_class(
        id="triage",
        name="工单分诊助手",
        model=model,
        instructions=(APP_DIR / "prompts" / "triage.md").read_text(encoding="utf-8"),
        output_schema=Triage,
        parse_response=not streaming,
        telemetry=False,
    )
