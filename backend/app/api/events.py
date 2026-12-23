"""Workflow 的轻量 SSE 协议。客户端按事件顺序消费，禁止回传中间产物。"""

import json

from agno.run.workflow import WorkflowRunEvent
from fastapi.responses import StreamingResponse

from app.core.contracts import TextRequest
from app.harness.execution import RunError
from app.workflows import ValidatedWorkflow


def _encode(kind: str, **fields) -> str:
    return "data: " + json.dumps({"type": kind, **fields}, ensure_ascii=False) + "\n\n"


async def _events(workflow: ValidatedWorkflow, request: TextRequest):
    yield _encode("RUN_STARTED")
    async for event in workflow.arun(
        input=request.to_agent_input(), user_id=request.biz_id, stream=True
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
                yield _encode("RUN_FINISHED")
                return
    yield _encode("RUN_ERROR", message=RunError.message)


def workflow_events(workflow: ValidatedWorkflow, request_model: type[TextRequest]):
    async def stream(request: request_model):
        return StreamingResponse(
            _events(workflow.deep_copy(), request),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    return stream
