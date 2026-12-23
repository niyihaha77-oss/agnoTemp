"""公开入口复用 Agno 的 AG-UI 转换器，步骤流只传进度与最终对象。"""

import json

from ag_ui.core import EventType, RunAgentInput, RunErrorEvent
from ag_ui.encoder import EventEncoder
from agno.os.interfaces.agui import AGUI
from agno.os.interfaces.agui.router import run_agent, run_team
from agno.run.workflow import WorkflowRunEvent
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.core.contracts import TextRequest
from app.harness.execution import RunError
from app.workflows import ValidatedWorkflow

from .control import ActiveRun, begin_run


class PlatformAGUI(AGUI):
    def get_router(self) -> APIRouter:
        router = APIRouter(prefix=self.prefix, tags=self.tags)
        encoder = EventEncoder()

        @router.post("/agui")
        async def run_agent_agui(run_input: RunAgentInput, request: Request):
            # 2.5.5 会将 forwardedProps.user_id 作为运行身份，平台不接受客户端指定。
            if run_input.forwarded_props:
                raise HTTPException(422, "此入口不接受 forwardedProps 扩展参数")
            run = begin_run(request, self.agent or self.team, run_input.run_id)
            run_input.run_id = run.run_id
            source = (
                run_agent(self.agent, run_input) if self.agent else run_team(self.team, run_input)
            )

            async def stream():
                async for event in source:
                    if event.type == EventType.RUN_ERROR:
                        event = RunErrorEvent(
                            type=EventType.RUN_ERROR,
                            code=run.error_code or "RUN_FAILED",
                            message=RunError.message,
                        )
                    yield encoder.encode(event)

            return StreamingResponse(
                stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
            )

        @router.get("/status")
        async def get_status():
            return {"status": "available"}

        return router


def _encode(kind: str, **fields) -> str:
    return "data: " + json.dumps({"type": kind, **fields}, ensure_ascii=False) + "\n\n"


async def _events(run: ActiveRun, request: TextRequest):
    yield _encode("RUN_STARTED", runId=run.run_id)
    async for event in run.component.arun(
        input=request.to_agent_input(), user_id=request.biz_id, stream=True, run_id=run.run_id
    ):
        match event.event:
            case WorkflowRunEvent.step_started:
                yield _encode("STEP_STARTED", stepName=event.step_name)
            case WorkflowRunEvent.step_completed:
                yield _encode("STEP_FINISHED", stepName=event.step_name)
            case WorkflowRunEvent.workflow_completed:
                yield _encode(
                    "TEXT_MESSAGE_CONTENT", delta=json.dumps(event.content, ensure_ascii=False)
                )
                yield _encode("RUN_FINISHED", runId=run.run_id)
                return
    yield _encode("RUN_ERROR", code=run.error_code or "RUN_FAILED", message=RunError.message)


def workflow_events(workflow: ValidatedWorkflow, request_model: type[TextRequest]):
    async def stream(request: request_model, http: Request):
        run = begin_run(http, workflow.deep_copy())
        return StreamingResponse(
            _events(run, request),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return stream
