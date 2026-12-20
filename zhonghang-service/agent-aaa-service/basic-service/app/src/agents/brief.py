from agno.agent import Agent
from agno.models.base import Model
from agno.run.agent import RunEvent
from pydantic import ValidationError

from ..config import APP_DIR
from ..schemas import Brief


class StreamingBriefAgent(Agent):
    """AG-UI 专用。Agno 2.5.5 自动解析结构时会把整个结果合并为单个事件。"""

    async def arun(self, **kwargs):
        async for event in super().arun(**kwargs):
            if event.event in (RunEvent.run_error, RunEvent.run_cancelled):
                raise RuntimeError("简报生成中断，请重试")
            if event.event == RunEvent.run_completed:
                try:
                    Brief.model_validate_json(event.content)
                except ValidationError:
                    raise ValueError("简报格式校验失败") from None
            yield event


def build_brief_agent(model: Model, *, streaming: bool = False) -> Agent:
    agent_class = StreamingBriefAgent if streaming else Agent
    return agent_class(
        id="brief",
        name="会议简报助手",
        model=model,
        instructions=(APP_DIR / "prompts" / "brief.md").read_text(encoding="utf-8"),
        output_schema=Brief,
        parse_response=not streaming,
        telemetry=False,
    )
