import logging
from time import perf_counter

from agno.agent import Agent
from agno.exceptions import ModelProviderError
from agno.run.base import RunStatus
from pydantic import ValidationError

from ..observability import log_event
from ..schemas import Brief, BriefRequest


class BriefError(Exception):
    """可对外报告的模型调用失败。"""


async def create_brief(agent: Agent, request: BriefRequest) -> Brief:
    started = perf_counter()
    try:
        result = await agent.arun(request.text, user_id=request.biz_id)
        if result.status != RunStatus.completed:
            raise BriefError("模型调用未完成")
        brief = Brief.model_validate(result.content)
    except (ValidationError, ModelProviderError, TimeoutError, BriefError) as exc:
        log_event("model_error", level=logging.ERROR, error_type=type(exc).__name__)
        raise BriefError("简报生成失败，请检查模型配置或稍后重试") from None
    log_event(
        "model",
        agent=agent.id,
        user_id=request.biz_id,
        duration_ms=round((perf_counter() - started) * 1000, 1),
        input_tokens=getattr(result.metrics, "input_tokens", None),
        output_tokens=getattr(result.metrics, "output_tokens", None),
    )
    return brief
