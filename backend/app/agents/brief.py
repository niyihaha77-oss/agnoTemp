from agno.agent import Agent
from agno.models.base import Model

from app.schemas.brief import Brief

from .factory import build_structured_agent


def build_brief_agent(model: Model, *, streaming: bool = False) -> Agent:
    return build_structured_agent(
        model, agent_id="brief", name="会议简报助手", output_schema=Brief, streaming=streaming
    )
