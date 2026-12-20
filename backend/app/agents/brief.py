from agno.agent import Agent
from agno.models.base import Model

from app.core.config import APP_DIR
from app.schemas.brief import Brief

from .streaming import ValidatedStreamAgent


def build_brief_agent(model: Model, *, streaming: bool = False) -> Agent:
    agent_class = ValidatedStreamAgent if streaming else Agent
    return agent_class(
        id="brief",
        name="会议简报助手",
        model=model,
        instructions=(APP_DIR / "prompts" / "brief.md").read_text(encoding="utf-8"),
        output_schema=Brief,
        parse_response=not streaming,
        telemetry=False,
    )
