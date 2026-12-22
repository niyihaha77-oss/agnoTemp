from dataclasses import dataclass
from time import perf_counter

from agno.run.workflow import WorkflowErrorEvent, WorkflowRunEvent
from agno.workflow import Workflow
from pydantic import BaseModel

from app.core.contracts import validate_agent_id
from app.core.observability import configure_agno_logging
from app.harness.execution import RunStats, observe_run
from app.harness.outputs import RunError, public_output, require_completed


def _failed(steps) -> bool:
    return any(not step.success or _failed(step.steps) for step in steps or ())


def _record_steps(run: RunStats, steps) -> None:
    # 非流式只有最终步骤树，组合节点不重复计入。纯函数可能没有计时指标。
    for step in steps or ():
        if step.steps:
            _record_steps(run, step.steps)
        else:
            run.step(step.step_name, step.success, step.metrics.duration if step.metrics else None)


@dataclass(init=False)
class ValidatedWorkflow(Workflow):
    """同步请求与流都校验最终输出，步骤只公开名称和进度。"""

    # AgentOS 通过 dataclasses.fields 复制公开工作流，输出契约须随每个请求传递。
    output_schema: type[BaseModel]

    def __init__(self, *, id: str, name: str, steps: list, output_schema: type[BaseModel]):
        configure_agno_logging()
        validate_agent_id(id)
        if not steps:
            raise ValueError(f"{id} 需要至少一个步骤")
        self.output_schema = output_schema
        super().__init__(
            id=id, name=name, steps=steps, stream_executor_events=False, telemetry=False
        )

    def arun(self, *args, stream=False, **kwargs):
        # 公开入口只接受前台调用，避免后台任务绕过结果校验。
        kwargs.update(background=False, stream_events=True)
        if stream:
            return self._events(*args, **kwargs)
        return self._result(*args, **kwargs)

    def _checked(self, result):
        if _failed(result.step_results):
            raise RunError(self.id, "WORKFLOW_STEP_FAILED")
        if isinstance(result.content, str):
            result.content = self.output_schema.model_validate_json(result.content)
        else:
            result.content = self.output_schema.model_validate(result.content)
        return public_output(result)

    async def _result(self, *args, **kwargs):
        try:
            with observe_run(self, kwargs) as run:
                result = await run.result(super().arun, *args, **kwargs)
                _record_steps(run, result.step_results)
                require_completed(self.id, result.status)
                return self._checked(result)
        except Exception:
            raise RunError(self.id) from None

    async def _events(self, *args, **kwargs):
        run_id = kwargs.get("run_id")
        completed = None
        started = {}
        try:
            with observe_run(self, kwargs) as run:
                async for event in run.events(super().arun, *args, **kwargs):
                    run_id = run_id or event.run_id
                    if completed is not None:
                        raise RunError(self.id)
                    match event.event:
                        case WorkflowRunEvent.workflow_started:
                            yield event
                        case WorkflowRunEvent.step_started:
                            started[event.step_index, event.step_name] = perf_counter()
                            yield event
                        case WorkflowRunEvent.step_completed:
                            start = started.pop((event.step_index, event.step_name), None)
                            failed = event.step_response and _failed([event.step_response])
                            run.step(
                                event.step_name,
                                not failed,
                                perf_counter() - start if start else None,
                            )
                            if failed:
                                raise RunError(self.id, "WORKFLOW_STEP_FAILED")
                            progress = public_output(event)
                            progress.content = None
                            yield progress
                        case WorkflowRunEvent.workflow_completed:
                            completed = self._checked(event)
                        case WorkflowRunEvent.workflow_cancelled:
                            raise RunError(self.id, "RUN_CANCELLED")
                        case (
                            WorkflowRunEvent.step_error
                            | WorkflowRunEvent.step_paused
                            | WorkflowRunEvent.router_paused
                        ):
                            run.step(getattr(event, "step_name", None), False, None)
                            raise RunError(self.id, "WORKFLOW_STEP_FAILED")
                        case WorkflowRunEvent.workflow_error:
                            raise RunError(self.id)
                if completed is None:
                    raise RunError(self.id, "STREAM_INCOMPLETE")
            yield completed
        except Exception:
            yield WorkflowErrorEvent(workflow_id=self.id, run_id=run_id, error=RunError.message)
