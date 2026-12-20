import logging

from agno.agent import Agent
from agno.run.agent import RunEvent

from app.core.observability import log_event


class ValidatedStreamAgent(Agent):
    """AG-UI 专用。Agno 2.5.5 自动解析结构时会把整个结果合并为单个事件。"""

    async def arun(self, **kwargs):
        completed = False
        try:
            async for event in super().arun(**kwargs):
                if event.event in (RunEvent.run_error, RunEvent.run_cancelled):
                    raise RuntimeError("生成中断")
                if event.event == RunEvent.run_completed:
                    self.output_schema.model_validate_json(event.content)
                    completed = True
                yield event
            # Agno 在流自然结束时会合成完成事件。没有经过校验的结果必须进入错误分支。
            if not completed:
                raise RuntimeError("缺少完成事件")
        except Exception as exc:
            # AG-UI 会把异常文本放到 RUN_ERROR 中。这里仅记录异常类别并返回固定消息。
            log_event(
                "stream_error", level=logging.ERROR, agent=self.id, error_type=type(exc).__name__
            )
            raise RuntimeError("生成中断或输出格式异常，请检查请求日志") from None
