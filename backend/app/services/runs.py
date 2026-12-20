import logging
from time import perf_counter

from agno.agent import Agent
from agno.exceptions import ModelProviderError
from agno.run.base import RunStatus
from pydantic import BaseModel, ValidationError

from app.core.observability import log_event
from app.schemas.common import TextRequest


class RunError(Exception):
    """允许向调用者展示的失败摘要。"""


async def run_structured[T: BaseModel](agent: Agent, request: TextRequest, schema: type[T]) -> T:
    started = perf_counter()
    try:
        result = await agent.arun(request.text, user_id=request.biz_id)
        if result.status != RunStatus.completed:
            raise RunError("模型调用未完成")
        output = schema.model_validate(result.content)
    except (ValidationError, ModelProviderError, TimeoutError, RunError) as exc:
        log_event("model_error", level=logging.ERROR, agent=agent.id, error_type=type(exc).__name__)
        raise RunError("生成失败，请检查模型配置或稍后重试") from None
    log_event(
        "model",
        agent=agent.id,
        user_id=request.biz_id,
        duration_ms=round((perf_counter() - started) * 1000, 1),
        input_tokens=getattr(result.metrics, "input_tokens", None),
        output_tokens=getattr(result.metrics, "output_tokens", None),
    )
    return output
