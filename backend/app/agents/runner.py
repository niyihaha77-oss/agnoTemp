import logging
from time import perf_counter

from agno.agent import Agent
from agno.run.agent import RunErrorEvent, RunEvent, RunOutput
from agno.run.base import RunStatus
from pydantic import BaseModel, ConfigDict, Field

from app.core.observability import log_event


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=6000)
    biz_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")

    def to_agent_input(self) -> str:
        """仅将业务选定的字段映射为用户消息，运行参数由执行器管理。"""
        return self.text


class RunError(Exception):
    """允许向调用者展示的失败摘要。"""

    message = "生成失败，请检查模型配置或稍后重试"

    def __init__(self, agent_id: str):
        self.agent_id = agent_id
        super().__init__(self.message)


class ValidatedAgent(Agent):
    """业务 JSON 与 AgentOS 原生调用共用的结构化执行入口。"""

    def arun(self, *args, stream=False, **kwargs):
        # 原生表单可传额外参数，输出契约始终由注册的业务包决定。
        kwargs["output_schema"] = self.output_schema
        if stream:
            return self._native_stream(*args, **kwargs)
        return self._checked_run(*args, **kwargs)

    async def _checked_run(self, *args, **kwargs) -> RunOutput:
        try:
            result = await super().arun(*args, stream=False, **kwargs)
            if result.status != RunStatus.completed:
                raise RunError(self.id)
            # Agno 解析失败时可能仍返回 COMPLETED 和原始字符串。
            result.content = self.output_schema.model_validate(result.content)
            return result
        except Exception as exc:
            log_event(
                "model_error", level=logging.ERROR, agent=self.id, error_type=type(exc).__name__
            )
            raise RunError(self.id) from None

    async def _native_stream(self, *args, stream_events=False, **kwargs):
        # parse_response=True 时 RunContent 已是整个对象，不能先发出再校验。
        kwargs["yield_run_output"] = False
        completed = None
        run_id = kwargs.get("run_id")
        try:
            async for event in super().arun(*args, stream=True, stream_events=True, **kwargs):
                run_id = run_id or event.run_id
                if completed is not None:
                    raise RunError(self.id)
                if event.event in (RunEvent.run_error, RunEvent.run_cancelled):
                    raise RunError(self.id)
                if event.event in (RunEvent.run_content, RunEvent.run_completed):
                    event.content = self.output_schema.model_validate(event.content)
                if event.event == RunEvent.run_completed:
                    # 等上游正常结束后再发完成事件，避免先报成功又报错。
                    completed = event
                    continue
                if stream_events or event.event == RunEvent.run_content:
                    yield event
            if completed is None:
                raise RunError(self.id)
            if stream_events:
                yield completed
        except Exception as exc:
            log_event(
                "stream_error", level=logging.ERROR, agent=self.id, error_type=type(exc).__name__
            )
            yield RunErrorEvent(agent_id=self.id, run_id=run_id, content=RunError.message)


async def run_structured(agent: ValidatedAgent, request: TextRequest) -> BaseModel:
    started = perf_counter()
    result = await agent.arun(request.to_agent_input(), user_id=request.biz_id)
    log_event(
        "model",
        agent=agent.id,
        user_id=request.biz_id,
        duration_ms=round((perf_counter() - started) * 1000, 1),
        input_tokens=getattr(result.metrics, "input_tokens", None),
        output_tokens=getattr(result.metrics, "output_tokens", None),
    )
    return result.content
