"""平台 JSON Lines 日志。请求只保留路由模板和可公开的运行元数据。"""

import asyncio
import json
import logging
import re
import tomllib
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from hmac import compare_digest
from time import perf_counter
from typing import TextIO
from uuid import uuid4

from agno.utils.log import agent_logger, team_logger, workflow_logger
from openinference.instrumentation.agno import AgnoInstrumentor
from opentelemetry.trace import Span, Tracer, get_current_span
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import APP_DIR, Settings

logger = logging.getLogger("agent_service")
CORRELATION_ID = re.compile(r"[a-zA-Z0-9._-]{1,64}")
_LOG_FIELDS = frozenset(
    "environment provider port entry_count entry_id entry_kind protocol run_id method route status "
    "outcome duration_ms input_tokens output_tokens budget_ms error_code error_type source "
    "component_id model_id model_calls ttft_ms tool_name tool_calls tool_errors "
    "step_name workflow_steps step_errors trace_enabled trace_sample_rate".split()
)
_RUN_ID = re.compile(r"[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")
with (APP_DIR.parent / "pyproject.toml").open("rb") as manifest:
    project = tomllib.load(manifest)["project"]


@dataclass(slots=True)
class RequestContext:
    correlation_id: str
    environment: str
    provider: str
    protocol: str
    tracer: Tracer | None = None
    run_span: Span | None = None


request_context = ContextVar[RequestContext | None]("request_context", default=None)


def _redact_sdk(record: logging.LogRecord) -> bool:
    # Agno 的独立处理器会直接打印模型内容、格式化参数和异常堆栈。
    record.msg = _serialize(
        "sdk.diagnostic",
        record.levelno,
        source=f"{record.name}.{record.module}.{record.funcName}:{record.lineno}",
    )
    record.args = ()
    record.exc_info = record.exc_text = record.stack_info = None
    return True


def _redact_child(record: logging.LogRecord) -> bool:
    # 传播到父处理器时不会再经过父日志器。共享处理器上的其他应用日志保持不变。
    if record.name.startswith(("agno.", "agno-team.", "agno-workflow.")):
        return _redact_sdk(record)
    return True


def configure_agno_logging(*, stream: TextIO | None = None, level: str = "INFO") -> None:
    sources = (agent_logger, team_logger, workflow_logger)
    if stream is not None:
        # 服务进程使用单行输出，避免 RichHandler 自动换行。
        handler = logging.StreamHandler(stream)
        handler.setLevel(level)
        for source in sources:
            source.handlers = [handler]
        # Uvicorn 会在应用异常退出时再次记录 ASGI 堆栈。
        logging.getLogger("uvicorn.error").addFilter(_redact_sdk)
    for source in sources:
        for handler in source.handlers:
            handler.addFilter(_redact_child)
    # 在创建 Agent 时安装，直接调用和 HTTP 服务均受保护。重复注册同一过滤器只生效一次。
    for source in (
        *sources,
        logging.getLogger("agno.os.interfaces.agui.router"),
        logging.getLogger("openai._base_client"),
    ):
        source.addFilter(_redact_sdk)
    # OpenAI SDK 的 DEBUG 日志包含完整 messages 和供应商错误详情。
    sdk_logger = logging.getLogger("openai")
    sdk_logger.setLevel(max(logging.INFO, sdk_logger.getEffectiveLevel()))


def guard_stream_tracing() -> None:
    # 1.2.9 在抑制追踪时错误 await Agno 异步生成器。只有实际流式运行受影响，
    # 仅停用已开启的进程级 Agno 自动插桩，保留宿主的 OTel Provider。
    instrumentor = AgnoInstrumentor()
    if instrumentor.is_instrumented_by_opentelemetry:
        instrumentor.uninstrument()
        log_event("tracing.agno_disabled", level=logging.WARNING)


def public_fields(fields: dict) -> dict:
    """日志和 Span 共用同一组可公开的标量。"""
    data = {}
    for key, value in fields.items():
        if key not in _LOG_FIELDS:
            continue
        if key in {"component_id", "model_id", "tool_name", "step_name"} and not (
            isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,96}", value)
        ):
            continue
        if key == "run_id" and not (isinstance(value, str) and _RUN_ID.fullmatch(value)):
            # AG-UI 的 runId 可由调用方任意指定。非 UUID 仍按协议返回，不写进日志。
            continue
        if value is None or isinstance(value, (str, int, float, bool)):
            data[key] = value
    return data


def _serialize(event: str, level: int, *, event_span: Span | None = None, **fields) -> str:
    context = request_context.get()
    data = {
        "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "level": logging.getLevelName(level),
        "event": event,
        "service": project["name"],
        "version": project["version"],
        "environment": context.environment if context else "standalone",
        **public_fields(fields),
    }
    if context:
        data["correlation_id"] = context.correlation_id
    current = event_span or (context.run_span if context else None) or get_current_span()
    span = current.get_span_context()
    if span.is_valid:
        data.update(trace_id=f"{span.trace_id:032x}", span_id=f"{span.span_id:016x}")
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def log_event(event: str, *, level: int = logging.INFO, **fields) -> None:
    if logger.isEnabledFor(level):
        logger.log(level, _serialize(event, level, **fields))


class RequestMiddleware:
    """在最外层同时保护 AgentOS、AG-UI 与业务路由，逐条转发 SSE。"""

    def __init__(self, app: ASGIApp, settings: Settings, protocols: dict[str, str]):
        self.app = app
        self.key = settings.api_key
        self.environment = settings.profile
        self.provider = settings.model_provider
        self.log_health_checks = settings.log_health_checks
        self.protocols = protocols

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        path = scope["path"]
        received = headers.get("x-correlation-id", "")
        request_id = received if CORRELATION_ID.fullmatch(received) else uuid4().hex
        token = request_context.set(
            RequestContext(
                request_id,
                self.environment,
                self.provider,
                self.protocols.get(path, "native"),
                getattr(scope["app"].state, "run_tracer", None) if "app" in scope else None,
            )
        )
        started = perf_counter()
        status = None
        failure = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["x-correlation-id"] = request_id
            elif message["type"] == "websocket.accept":
                status = 101
            await send(message)

        try:
            if (
                self.key
                and path not in {"/health", "/api/health", "/home"}
                and not path.startswith("/home/")
            ):
                auth = headers.get("authorization", "")
                if not compare_digest(
                    auth.encode(), f"Bearer {self.key.get_secret_value()}".encode()
                ):
                    if scope["type"] == "websocket":
                        status = 403
                        await send({"type": "websocket.close", "code": 1008})
                    else:
                        error = JSONResponse(
                            {"detail": "需要有效的服务访问令牌"},
                            status_code=401,
                            headers={"WWW-Authenticate": "Bearer"},
                        )
                        await error(scope, receive, send_with_id)
                    return
            await self.app(scope, receive, send_with_id)
        except (asyncio.CancelledError, Exception) as exc:
            failure = exc
            raise
        finally:
            try:
                self._log_request(scope, status, started, failure)
            finally:
                request_context.reset(token)

    def _log_request(
        self, scope: Scope, status: int | None, started: float, failure: BaseException | None
    ) -> None:
        event, level = "http.request.completed", logging.INFO
        reason = {}
        if isinstance(failure, (asyncio.CancelledError, ClientDisconnect)):
            event = "http.request.cancelled"
        elif failure is not None:
            event, level = "http.request.failed", logging.ERROR
            reason["error_type"] = type(failure).__name__
        elif status in {401, 403}:
            event, level = "auth.denied", logging.WARNING
            reason["error_code"] = "AUTH_FAILED"
        elif status is None or status >= 500:
            event, level = "http.request.failed", logging.ERROR
        elif status >= 400:
            event, level = "http.request.rejected", logging.WARNING
            if status == 422:
                reason["error_code"] = "INPUT_VALIDATION_FAILED"
        elif scope["path"] in {"/health", "/api/health"} and not self.log_health_checks:
            level = logging.DEBUG
        log_event(
            event,
            level=level,
            method=scope.get("method", "WS"),
            route=getattr(scope.get("route"), "path", "unmatched"),
            status=status,
            duration_ms=round((perf_counter() - started) * 1000, 1),
            **reason,
        )
