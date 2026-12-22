"""记录请求和模型统计，不记录用户正文、Authorization 或模型输出。"""

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from hmac import compare_digest
from time import perf_counter
from uuid import uuid4

from agno.utils.log import agent_logger, team_logger, workflow_logger
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import Settings

logger = logging.getLogger("agent_service")
correlation_id = ContextVar("correlation_id", default="-")


def _redact_agno(record: logging.LogRecord) -> bool:
    # Agno 的独立处理器会直接打印模型内容、格式化参数和异常堆栈。
    record.msg = (
        f"Agno {record.module}.{record.funcName}:{record.lineno} "
        f"correlation_id={correlation_id.get()}"
    )
    record.args = ()
    record.exc_info = record.exc_text = record.stack_info = None
    return True


def configure_agno_logging() -> None:
    # 在创建 Agent 时安装，直接调用和 HTTP 服务均受保护。重复注册同一过滤器只生效一次。
    for agno_logger in (agent_logger, team_logger, workflow_logger):
        agno_logger.addFilter(_redact_agno)
    # OpenAI SDK 的 DEBUG 日志包含完整 messages 和供应商错误详情。
    sdk_logger = logging.getLogger("openai")
    sdk_logger.setLevel(max(logging.INFO, sdk_logger.getEffectiveLevel()))


def log_event(event: str, *, level: int = logging.INFO, **fields) -> None:
    data = {
        "time": datetime.now(UTC).isoformat(),
        "level": logging.getLevelName(level),
        "event": event,
        "correlation_id": correlation_id.get(),
        **fields,
    }
    logger.log(level, json.dumps(data, ensure_ascii=False))


class RequestMiddleware:
    """在最外层同时保护 AgentOS、AG-UI 与业务路由，逐条转发 SSE。"""

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.key = settings.api_key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        path = scope["path"]
        received = headers.get("x-correlation-id", "")
        request_id = received if re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", received) else uuid4().hex
        token = correlation_id.set(request_id)
        started = perf_counter()
        status = 500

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
        finally:
            log_event(
                "request",
                path=path,
                status=status,
                duration_ms=round((perf_counter() - started) * 1000, 1),
            )
            correlation_id.reset(token)
