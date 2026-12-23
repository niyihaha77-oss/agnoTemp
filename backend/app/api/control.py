"""公开入口的正文校验、运行登记与单次取消。"""

import asyncio
import re
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from uuid import uuid4

from agno.agent import Agent
from agno.team import Team
from agno.workflow import Workflow
from fastapi import HTTPException, Request, Response
from pydantic import ValidationError
from starlette.requests import HTTPConnection

from app.core.contracts import TextRequest
from app.core.observability import RUN_ID, log_event, request_context


@dataclass(slots=True)
class ActiveRun:
    run_id: str
    component: Agent | Team | Workflow
    key_digest: bytes | None
    task: asyncio.Task | None = None
    cancelling: bool = False
    running: bool = False
    error_code: str | None = None
    cancel_signal: object = field(default_factory=object)


def checked_text(content: object) -> str:
    """原生表单和 AG-UI 共用正文约束，业务扩展字段只由各自的 JSON 请求模型处理。"""
    try:
        return TextRequest.model_validate({"text": content}).text
    except ValidationError:
        raise HTTPException(422, "请检查正文是否为空或超过允许长度") from None


async def validate_native_message(request: HTTPConnection) -> None:
    # 只检查中间件登记的原生运行。FastAPI 已解析并缓存表单，不重复读取上传流。
    context = request_context.get()
    if isinstance(request, Request) and context and context.protocol == "native" and context.run:
        checked_text((await request.form()).get("message"))


def _key(request: Request) -> bytes | None:
    keys = request.headers.getlist("x-run-key")
    if len(keys) == 1 and re.fullmatch("[0-9a-f]{64}", keys[0]):
        return sha256(keys[0].encode()).digest()
    return None


def begin_run(request: Request, component, agui_id: str | None = None) -> ActiveRun:
    context = request_context.get()
    ids = request.headers.getlist("x-run-id")
    key = _key(request)
    if ids or "x-run-key" in request.headers:
        if (
            len(ids) != 1
            or not RUN_ID.fullmatch(ids[0])
            or (agui_id is not None and agui_id != ids[0])
            or ids[0] == context.correlation_id
            or sha256(ids[0].encode()).digest() == context.bearer_digest
            or not key
            or key == context.bearer_digest
        ):
            raise HTTPException(422, "运行标识或控制凭证无效")
    run_id = ids[0] if ids else agui_id or uuid4().hex
    active = request.app.state.active_runs
    if run_id in active:
        raise HTTPException(409, "运行标识正在使用")
    run = ActiveRun(run_id, component, key)
    active[run_id] = context.run = run
    return run


def cancel_endpoint(kind: str):
    component_type = {"agent": Agent, "team": Team, "workflow": Workflow}[kind]

    async def cancel(request: Request, entry_id: str, run_id: str):
        run = request.app.state.active_runs.get(run_id)
        key = _key(request)
        if (
            not run
            or not run.running
            or not key
            or not run.key_digest
            or not compare_digest(run.key_digest, key)
            or run.component.id != entry_id
            or not isinstance(run.component, component_type)
        ):
            # 不向其他调用方透露运行是否存在，也不预先登记取消意图。
            raise HTTPException(404, "没有可取消的运行")
        if not run.cancelling:
            run.cancelling = True
            try:
                await run.component.acancel_run(run_id=run_id)
            except Exception:
                run.cancelling = False
                raise
            # Agno 在执行检查点处理取消，同时唤醒正在等待模型或工具的协程。
            if run.task is not None:
                run.task.cancel(run.cancel_signal)
            log_event("run.cancel_requested", entry_kind=kind, entry_id=entry_id, run_id=run_id)
        return Response(status_code=202)

    return cancel
