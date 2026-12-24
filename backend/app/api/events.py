"""公开入口复用 Agno 的 AG-UI 转换器，步骤流只传进度与最终对象。"""

import json
import re
from typing import Annotated

from ag_ui.core import EventType, RunAgentInput, RunErrorEvent
from agno.os.interfaces.agui import AGUI
from agno.os.interfaces.agui.router import run_agent, run_team
from agno.run.workflow import WorkflowRunEvent
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse

from app.core.contracts import TextRequest
from app.harness.execution import RunError
from app.workflows import ValidatedWorkflow

from .control import begin_run
from .middleware import checked_text


def _validate_messages(run_input: RunAgentInput) -> None:
    users = [message for message in run_input.messages if message.role == "user"]
    if not users:
        raise HTTPException(422, "缺少用户正文")
    for message in users:
        content = message.content
        if isinstance(content, list):
            if any(part.type != "text" for part in content):
                raise HTTPException(422, "此入口仅接受文本消息")
            content = "".join(part.text for part in content)
        message.content = checked_text(content)


class PlatformAGUI(AGUI):
    def get_router(self) -> APIRouter:
        router = APIRouter(prefix=self.prefix, tags=self.tags)

        # 在发送响应头前校验请求并登记运行。FastAPI 负责 SSE 分帧、空闲心跳和断开清理。
        async def prepare(run_input: RunAgentInput, request: Request):
            if not run_input.run_id.strip() or not run_input.thread_id.strip():
                raise HTTPException(422, "runId 和 threadId 不能为空")
            # 2.5.5 会将 forwardedProps.user_id 作为运行身份，平台不接受客户端指定。
            if run_input.forwarded_props:
                raise HTTPException(422, "此入口不接受 forwardedProps 扩展参数")
            # Agno 2.5.5 会忽略恢复指令并重新执行消息。必须在登记运行前拒绝。
            if run_input.resume or (run_input.model_extra or {}).get("background"):
                raise HTTPException(422, "此入口仅支持前台运行，不支持后台执行或断点恢复")
            _validate_messages(run_input)
            run = begin_run(request, self.agent or self.team, run_input.run_id)
            source = (
                run_agent(self.agent, run_input) if self.agent else run_team(self.team, run_input)
            )

            return run, source

        @router.post("/agui", response_class=EventSourceResponse)
        async def run_agent_agui(prepared: Annotated[tuple, Depends(prepare)]):
            run, source = prepared
            async for event in source:
                if event.type == EventType.RUN_ERROR:
                    event = RunErrorEvent(
                        type=EventType.RUN_ERROR,
                        code=run.error_code or "RUN_FAILED",
                        message=RunError.message,
                    )
                yield event.model_dump(mode="json", by_alias=True)

        @router.get("/status")
        async def get_status():
            return {"status": "available"}

        return router


def workflow_events(workflow: ValidatedWorkflow, request_model: type[TextRequest]):
    async def prepare(request: request_model, http: Request):
        run = begin_run(http, workflow.deep_copy())
        return run, run.component.arun(
            input=request.to_agent_input(), user_id=request.biz_id, stream=True, run_id=run.run_id
        )

    async def stream(prepared: Annotated[tuple, Depends(prepare)]):
        run, source = prepared
        yield {"type": "RUN_STARTED", "runId": run.run_id}
        async for event in source:
            match event.event:
                case WorkflowRunEvent.step_started | WorkflowRunEvent.step_completed:
                    name = event.step_name or ""
                    if not name.strip() or not re.fullmatch(r"[\w.: -]{1,96}", name):
                        name = "未显示步骤名"
                    started = event.event == WorkflowRunEvent.step_started
                    yield {
                        "type": "STEP_STARTED" if started else "STEP_FINISHED",
                        "stepId": event.step_id,
                        "stepName": name,
                    }
                case WorkflowRunEvent.workflow_completed:
                    yield {
                        "type": "TEXT_MESSAGE_CONTENT",
                        "delta": json.dumps(event.content, ensure_ascii=False),
                    }
                    yield {"type": "RUN_FINISHED", "runId": run.run_id}
                    return
        yield {
            "type": "RUN_ERROR",
            "code": run.error_code or "RUN_FAILED",
            "message": RunError.message,
        }

    return stream
