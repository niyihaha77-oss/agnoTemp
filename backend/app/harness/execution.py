"""同一次公开运行只记录一个开始和一个最终结果。"""

import asyncio
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import perf_counter
from uuid import uuid4

import httpx
from agno.exceptions import ModelAuthenticationError, ModelProviderError
from agno.metrics import RunMetrics
from agno.team import Team
from agno.workflow import Workflow
from openai import APITimeoutError
from openinference.instrumentation import suppress_tracing
from pydantic import ValidationError

from app.core.observability import guard_stream_tracing, log_event, request_context

from .deadline import active_deadline


@dataclass
class RunStats:
    errors: dict[str, str] = field(default_factory=dict)
    usage: dict[str, tuple[int, int]] = field(default_factory=dict)

    @contextmanager
    def capture(self):
        token = _active.set(self)
        try:
            with suppress_tracing():
                yield
        finally:
            _active.reset(token)

    async def result(self, invoke, *args, **kwargs):
        with self.capture():
            result = await invoke(*args, stream=False, **kwargs)
        self.collect(result)
        return result

    async def events(self, invoke, *args, **kwargs):
        guard_stream_tracing()
        # 只在消费上游时绑定上下文。跨任务关闭异步生成器不能复用上次 yield 的令牌。
        with self.capture():
            source = aiter(invoke(*args, stream=True, **kwargs))
        end = object()
        try:
            while True:
                with self.capture():
                    event = await anext(source, end)
                if event is end:
                    return
                if hasattr(event, "metrics") or hasattr(event, "step_results"):
                    self.collect(event)
                yield event
        finally:
            if hasattr(source, "aclose"):
                with self.capture():
                    await source.aclose()

    def collect(self, response) -> None:
        # Agno 已按每个 Agent 或 Team 主控的 run_id 累计模型轮次。
        # 同一运行可能同时出现在成员列表、流完成事件和工作流步骤里。
        metrics = getattr(response, "metrics", None)
        key = getattr(response, "run_id", None) or getattr(response, "step_run_id", None)
        if (
            key
            and isinstance(metrics, RunMetrics)
            and (metrics.input_tokens or metrics.output_tokens)
        ):
            self.usage[key] = (metrics.input_tokens, metrics.output_tokens)
        for attr in ("member_responses", "step_executor_runs", "step_results", "steps"):
            for child in getattr(response, attr, None) or ():
                self.collect(child)

    def totals(self):
        if not self.usage:
            return {"input_tokens": None, "output_tokens": None}
        return {
            "input_tokens": sum(item[0] for item in self.usage.values()),
            "output_tokens": sum(item[1] for item in self.usage.values()),
        }


_active = ContextVar[RunStats | None]("active_run", default=None)


class RunError(Exception):
    """对外只给出固定提示，日志使用稳定的失败类别。"""

    message = "生成失败，请检查模型配置或稍后重试"

    def __init__(self, agent_id: str, code: str = "RUN_FAILED"):
        self.agent_id = agent_id
        self.code = code
        super().__init__(self.message)


def _error_code(exc: Exception) -> str:
    if isinstance(exc, RunError):
        return exc.code
    if isinstance(exc, ValidationError):
        return "OUTPUT_VALIDATION_FAILED"
    if isinstance(exc, ModelAuthenticationError):
        return "MODEL_AUTH_FAILED"
    timeouts = (TimeoutError, httpx.TimeoutException, APITimeoutError)
    if isinstance(exc, timeouts) or isinstance(exc.__cause__, timeouts):
        return "MODEL_TIMEOUT"
    if isinstance(exc, ModelProviderError):
        return {
            401: "MODEL_AUTH_FAILED",
            403: "MODEL_AUTH_FAILED",
            408: "MODEL_TIMEOUT",
            429: "MODEL_RATE_LIMITED",
            504: "MODEL_TIMEOUT",
        }.get(exc.status_code, "MODEL_UNAVAILABLE")
    return "INTERNAL_ERROR"


@contextmanager
def _observe_model(response):
    # Agno 会把异常转成只含失败状态和原文的结果。在转换前只保留错误类别。
    stats = _active.get()
    try:
        yield
    except Exception as exc:
        if stats is not None and response is not None:
            stats.errors[response.run_id] = _error_code(exc)
        raise
    finally:
        if stats is not None and response is not None:
            stats.collect(response)


class ObservedModel:
    """沿用 Agno 的异步执行、重试和工具循环。"""

    async def aresponse(self, *args, **kwargs):
        with _observe_model(kwargs.get("run_response")):
            return await super().aresponse(*args, **kwargs)

    async def aresponse_stream(self, *args, **kwargs):
        with _observe_model(kwargs.get("run_response")):
            async for event in super().aresponse_stream(*args, **kwargs):
                yield event


@contextmanager
def observe_run(component, kwargs):
    if parent := _active.get():
        yield parent
        return

    context = request_context.get()
    run_id = kwargs.get("run_id") or str(uuid4())
    kwargs["run_id"] = run_id
    fields = {
        "entry_kind": (
            "workflow"
            if isinstance(component, Workflow)
            else "team" if isinstance(component, Team) else "agent"
        ),
        "entry_id": component.id,
        "protocol": context.protocol if context else "python",
        "run_id": run_id,
    }
    if context:
        fields["provider"] = context.provider
    log_event("run.started", **fields)
    started = perf_counter()
    stats = RunStats()
    outcome = "error"
    try:
        yield stats
        outcome = "success"
    except (asyncio.CancelledError, GeneratorExit):
        fields["error_code"] = "RUN_CANCELLED"
        outcome = "cancelled"
        raise
    except Exception as exc:
        fields["error_code"] = _error_code(exc)
        if fields["error_code"] == "RUN_FAILED":
            fields["error_code"] = stats.errors.get(run_id, "RUN_FAILED")
        fields["error_type"] = type(exc).__name__
        if fields["error_code"] == "RUN_CANCELLED":
            outcome = "cancelled"
        raise
    finally:
        deadline = active_deadline.get()
        if deadline and deadline[0].expired():
            outcome = "timeout"
            fields.update(error_code="RUN_TIMEOUT", budget_ms=round(deadline[1] * 1000))
        log_event(
            "run.finished",
            level=logging.ERROR if outcome in {"error", "timeout"} else logging.INFO,
            outcome=outcome,
            duration_ms=round((perf_counter() - started) * 1000, 1),
            **stats.totals(),
            **fields,
        )
