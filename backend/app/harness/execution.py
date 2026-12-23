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
from app.core.tracing import finish_span, record_detail, start_run

from .deadline import active_deadline


def milliseconds(seconds: float | None) -> float | None:
    return round(seconds * 1000, 2) if seconds is not None else None


@dataclass
class RunStats:
    identity: dict
    errors: dict[str, str] = field(default_factory=dict)
    usage: dict[str, tuple[int, int]] = field(default_factory=dict)
    model_calls: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    workflow_steps: int = 0
    step_errors: int = 0
    ttft_ms: float | None = None

    @contextmanager
    def capture(self):
        token = active_run.set(self)
        try:
            with suppress_tracing():
                yield
        finally:
            active_run.reset(token)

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
        if key == self.identity["run_id"] and isinstance(metrics, RunMetrics):
            self.ttft_ms = milliseconds(metrics.time_to_first_token)
        if (
            key
            and isinstance(metrics, RunMetrics)
            and (metrics.input_tokens or metrics.output_tokens)
        ):
            self.usage[key] = (metrics.input_tokens, metrics.output_tokens)
        for attr in ("member_responses", "step_executor_runs", "step_results", "steps"):
            for child in getattr(response, attr, None) or ():
                self.collect(child)

    def tool(self, name: str | None, outcome: str, started: float) -> None:
        self.tool_errors += int(outcome == "error")
        record_detail(
            "tool.finished",
            dict(
                self.identity,
                tool_name=name,
                outcome=outcome,
                duration_ms=milliseconds(perf_counter() - started),
            ),
        )

    def step(self, name: str | None, success: bool, duration: float | None) -> None:
        self.workflow_steps += 1
        self.step_errors += int(not success)
        record_detail(
            "workflow.step.finished",
            dict(
                self.identity,
                step_name=name,
                outcome="success" if success else "error",
                duration_ms=milliseconds(duration),
            ),
        )

    def totals(self):
        totals = {
            "input_tokens": sum(item[0] for item in self.usage.values()) if self.usage else None,
            "output_tokens": sum(item[1] for item in self.usage.values()) if self.usage else None,
            "ttft_ms": self.ttft_ms,
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "tool_errors": self.tool_errors,
        }
        if self.identity["entry_kind"] == "workflow":
            totals.update(workflow_steps=self.workflow_steps, step_errors=self.step_errors)
        return totals


active_run = ContextVar[RunStats | None]("active_run", default=None)


class RunError(Exception):
    """对外只给出固定提示，日志使用稳定的失败类别。"""

    message = "生成失败，请检查模型配置或稍后重试"

    def __init__(self, agent_id: str, code: str = "RUN_FAILED"):
        self.agent_id = agent_id
        self.code = code
        super().__init__(self.message)


def error_code(exc: Exception) -> str:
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
def observe_run(component, kwargs):
    if parent := active_run.get():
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
    span = start_run(fields)
    log_event("run.started", **fields)
    started = perf_counter()
    stats = RunStats(fields.copy())
    outcome = "error"
    try:
        yield stats
        outcome = "success"
    except (asyncio.CancelledError, GeneratorExit):
        fields["error_code"] = "RUN_CANCELLED"
        outcome = "cancelled"
        raise
    except Exception as exc:
        fields["error_code"] = error_code(exc)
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
        fields.update(
            outcome=outcome,
            duration_ms=round((perf_counter() - started) * 1000, 1),
            **stats.totals(),
        )
        finish_span(span, fields)
        log_event(
            "run.finished",
            level=logging.ERROR if outcome in {"error", "timeout"} else logging.INFO,
            **fields,
        )
