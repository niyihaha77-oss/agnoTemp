"""同一次公开运行只记录一个开始和一个最终结果。"""

import asyncio
import logging
from collections import defaultdict, deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import perf_counter, time_ns
from uuid import uuid4

import httpx
from agno.exceptions import ModelAuthenticationError, ModelProviderError
from agno.metrics import RunMetrics
from agno.models.response import ModelResponse, ModelResponseEvent
from agno.team import Team
from agno.workflow import Workflow
from openai import APITimeoutError
from openinference.instrumentation import suppress_tracing
from pydantic import ValidationError

from app.core.observability import guard_stream_tracing, log_event, request_context
from app.core.tracing import finish_span, record_detail, start_run

from .deadline import active_deadline


def _ms(seconds: float | None) -> float | None:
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
        if key == self.identity["run_id"] and isinstance(metrics, RunMetrics):
            self.ttft_ms = _ms(metrics.time_to_first_token)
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
                duration_ms=_ms(perf_counter() - started),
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
                duration_ms=_ms(duration),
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
def _observe_model(model, kwargs):
    # Agno 会把异常转成只含失败状态和原文的结果。在转换前只保留错误类别。
    stats = _active.get()
    response = kwargs.get("run_response")
    if stats is None or response is None:
        yield
        return
    messages = kwargs.get("messages", ())
    offset = len(messages)
    component = getattr(response, "agent_id", None) or getattr(response, "team_id", None)
    identity = dict(stats.identity, component_id=component, model_id=model.id)
    started = perf_counter()
    failure = None
    outcome = "error"
    try:
        yield
    except (asyncio.CancelledError, GeneratorExit):
        failure = "RUN_CANCELLED"
        outcome = "cancelled"
        raise
    except Exception as exc:
        failure = stats.errors[response.run_id] = _error_code(exc)
        raise
    finally:
        stats.collect(response)
        # Agno 将每轮模型调用的指标放在本轮新增的助手消息上。只读指标，不复制正文。
        for message in messages[offset:]:
            if message.role != model.assistant_message_role or message.from_history:
                continue
            stats.model_calls += 1
            metrics = message.metrics
            end = metrics.timer.end_time if metrics and metrics.timer else None
            metered = metrics and (metrics.input_tokens or metrics.output_tokens)
            record_detail(
                "model.finished",
                dict(
                    identity,
                    outcome="success",
                    duration_ms=_ms(metrics.duration) if metrics else None,
                    ttft_ms=_ms(metrics.time_to_first_token) if metrics else None,
                    input_tokens=metrics.input_tokens if metered else None,
                    output_tokens=metrics.output_tokens if metered else None,
                ),
                end=time_ns() - int((perf_counter() - end) * 1e9) if end else None,
            )
        # 最后一条仍是本轮助手消息时，模型已返回，执行工具中断不能多算一轮。
        completed = len(messages) > offset and messages[-1].role == model.assistant_message_role
        if failure and not completed:
            stats.model_calls += 1
            record_detail(
                "model.finished",
                dict(
                    identity,
                    # 多轮失败时 Agno 缺少最后一轮计时，不能算上前几轮和工具耗时。
                    duration_ms=_ms(perf_counter() - started) if len(messages) == offset else None,
                    outcome=outcome,
                    error_code=failure,
                ),
            )


class ObservedModel:
    """沿用 Agno 的异步执行、重试和工具循环。"""

    async def aresponse(self, *args, **kwargs):
        with _observe_model(self, kwargs):
            return await super().aresponse(*args, **kwargs)

    async def aresponse_stream(self, *args, **kwargs):
        messages = kwargs.get("messages")
        with _observe_model(self, kwargs):
            async for event in super().aresponse_stream(*args, **kwargs):
                # Agno 合并流片段时保留新计时器，但部分供应商只停止了合并前的计时器。
                if (
                    messages
                    and isinstance(event, ModelResponse)
                    and event.event == ModelResponseEvent.model_request_completed
                ):
                    metrics = messages[-1].metrics
                    if metrics and metrics.duration is None:
                        metrics.stop_timer()
                yield event

    async def arun_function_calls(self, *args, **kwargs):
        # 生成器工具返回后还要迭代，Agno 在迭代结束时才报告真实结果。
        stats = _active.get()
        pending = defaultdict(deque)
        outcome = "error"
        try:
            async for event in super().arun_function_calls(*args, **kwargs):
                if stats and isinstance(event, ModelResponse):
                    for tool in event.tool_executions or ():
                        key = (tool.tool_call_id, tool.tool_name)
                        if event.event == ModelResponseEvent.tool_call_started:
                            stats.tool_calls += 1
                            pending[key].append(perf_counter())
                        elif event.event == ModelResponseEvent.tool_call_completed and pending[key]:
                            stats.tool(
                                tool.tool_name,
                                "error" if tool.tool_call_error else "success",
                                pending[key].popleft(),
                            )
                yield event
        except (asyncio.CancelledError, GeneratorExit):
            outcome = "cancelled"
            raise
        finally:
            for (_, name), timers in pending.items():
                for started in timers:
                    stats.tool(name, outcome, started)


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
