"""统一限制一次 HTTP 执行，覆盖 AgentOS 原生路由和平台流式响应。"""

import asyncio
import json
from contextvars import ContextVar

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_MESSAGE = "运行超时，请缩短输入或调整运行预算"
active_deadline = ContextVar[tuple[asyncio.Timeout, float] | None]("active_deadline", default=None)


def expired_budget() -> float | None:
    # 同步步骤可能占住事件循环。返回时即使定时回调尚未调度，也要核对原截止时间。
    if limit := active_deadline.get():
        deadline, seconds = limit
        when = deadline.when()
        if deadline.expired() or (when is not None and asyncio.get_running_loop().time() >= when):
            return seconds
    return None


def _timeout_event(path: str) -> bytes:
    for prefix, event in (
        ("/agents/", "RunError"),
        ("/teams/", "TeamRunError"),
        ("/workflows/", "WorkflowError"),
    ):
        if path.startswith(prefix):
            key = "error" if event == "WorkflowError" else "content"
            data = json.dumps({"event": event, key: _MESSAGE})
            return f"event: {event}\ndata: {data}\n\n".encode()
    return (
        "data: "
        + json.dumps({"type": "RUN_ERROR", "code": "RUN_TIMEOUT", "message": _MESSAGE})
        + "\n\n"
    ).encode()


class RunDeadline:
    def __init__(self, app: ASGIApp, seconds: float):
        self.app = app
        self.seconds = seconds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        started = streaming = finished = False

        async def track(message: Message):
            nonlocal started, streaming, finished
            # 超时响应由下方统一发送。已经开始的非流式响应仍须发完。
            if (not started or streaming) and expired_budget() is not None:
                return
            if message["type"] == "http.response.start":
                started = True
                content_type = Headers(raw=message["headers"]).get("content-type", "")
                streaming = content_type.startswith("text/event-stream")
            elif message["type"] == "http.response.body":
                finished = not message.get("more_body", False)
            await send(message)

        deadline = asyncio.timeout(self.seconds)
        token = active_deadline.set((deadline, self.seconds))
        try:
            async with deadline:
                await self.app(scope, receive, track)
        except TimeoutError:
            if not deadline.expired():
                raise
        finally:
            timed_out = expired_budget() is not None
            active_deadline.reset(token)
        if not timed_out or finished:
            return

        if not started:
            response = JSONResponse(
                {"detail": {"code": "run_timeout", "message": _MESSAGE}},
                status_code=504,
                headers={"X-Error-Code": "RUN_TIMEOUT"},
            )
            await response(scope, receive, send)
        elif streaming:
            await send({"type": "http.response.body", "body": _timeout_event(scope["path"])})
