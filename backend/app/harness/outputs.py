"""校验公共入口和 Agno 组合调用的最终输出，屏蔽上游错误正文。"""

from dataclasses import fields

from agno.run.agent import RunOutput
from agno.run.base import RunStatus
from agno.run.team import TeamRunOutput

from .execution import RunError, observe_run

# Agno 原生响应默认还包含消息历史、工具结果、模型详情和成员的中间产物。
# 使用同一 SDK 类型返回公开字段，保留原生序列化和嵌套执行需要的标识。
_PUBLIC_FIELDS = frozenset(
    "event status created_at run_id parent_run_id session_id workflow_id workflow_name "
    "workflow_run_id step_id parent_step_id step_name step_index agent_id agent_name "
    "team_id team_name content content_type metrics".split()
)


def public_output[T](result: T) -> T:
    return type(result)(
        **{
            field.name: getattr(result, field.name)
            for field in fields(result)
            if field.init and field.name in _PUBLIC_FIELDS
        }
    )


def require_completed(component_id: str, status: RunStatus) -> None:
    if status == RunStatus.cancelled:
        raise RunError(component_id, "RUN_CANCELLED")
    if status != RunStatus.completed:
        raise RunError(component_id)


def validated_object(component, content, *, from_json=False):
    schema = component.output_schema
    result = schema.model_validate_json(content) if from_json else schema.model_validate(content)
    # 自定义序列化器的实际返回类型可能与声明的 JSON Schema 不同。
    try:
        serialized = result.model_dump(mode="json", by_alias=True)
    except ValueError:
        raise RunError(component.id, "OUTPUT_VALIDATION_FAILED") from None
    if not isinstance(serialized, dict):
        raise RunError(component.id, "OUTPUT_VALIDATION_FAILED")
    return result


def _check_event(component, event, completed) -> None:
    family = component.event_family
    if event.event == family.run_cancelled:
        raise RunError(component.id, "RUN_CANCELLED")
    if completed is not None or event.event == family.run_error:
        raise RunError(component.id)


class StructuredRun:
    """与 Agent、Team 共用，子类声明对应的原生事件族。"""

    def arun(self, *args, stream=False, **kwargs):
        kwargs["output_schema"] = self.output_schema
        if stream:
            return self._native_stream(*args, **kwargs)
        return self._checked_run(*args, **kwargs)

    def _checked_output(self, result):
        require_completed(self.id, result.status)
        # 解析失败时 Agno 有可能仍返回 COMPLETED 和原始字符串。
        result.content = validated_object(self, result.content)
        return public_output(result)

    async def _checked_run(self, *args, **kwargs):
        try:
            with observe_run(self, kwargs) as run:
                return self._checked_output(await run.result(super().arun, *args, **kwargs))
        except Exception:
            raise RunError(self.id) from None

    async def _native_stream(self, *args, stream_events=False, **kwargs):
        family = self.event_family
        # Agno 编排器通过该参数取回完整输出，HTTP 表单可能传入同名字符串。
        nested = kwargs.get("yield_run_output") is True
        kwargs["yield_run_output"] = nested
        completed = output = None
        run_id = kwargs.get("run_id")
        try:
            with observe_run(self, kwargs) as run:
                async for event in run.events(super().arun, *args, stream_events=True, **kwargs):
                    if nested and isinstance(event, RunOutput | TeamRunOutput):
                        output = self._checked_output(event)
                        continue
                    run_id = run_id or event.run_id
                    _check_event(self, event, completed)
                    # 成员和工具原文不作为当前入口的返回值。
                    if event.event not in (
                        family.run_started,
                        family.run_content,
                        family.run_completed,
                    ):
                        continue
                    if event.event in (family.run_content, family.run_completed):
                        event.content = validated_object(self, event.content)
                    if event.event == family.run_completed:
                        completed = event
                        continue
                    if stream_events or event.event == family.run_content:
                        yield public_output(event)
                if completed is None or (nested and output is None):
                    raise RunError(self.id, "STREAM_INCOMPLETE")
                last = public_output(completed) if stream_events else None
            if stream_events:
                yield last
            if nested:
                yield output
        except Exception:
            if nested:
                raise RunError(self.id) from None
            yield self.error_event(
                run_id=run_id, content=RunError.message, **{self.id_field: self.id}
            )


class StructuredStream:
    """AG-UI 只传递主输出的文本片段。完成事件须通过最终契约且上游正常结束。"""

    async def arun(self, **kwargs):
        family = self.event_family
        completed = None
        kwargs.pop("stream", None)
        kwargs.update(stream_events=True, output_schema=self.output_schema)
        try:
            with observe_run(self, kwargs) as run:
                # AG-UI 将注册的组件保存在路由闭包中，每次执行单独复制其运行状态。
                component = self.deep_copy()
                async for event in run.events(super(StructuredStream, component).arun, **kwargs):
                    _check_event(self, event, completed)
                    if event.event == family.run_completed:
                        validated_object(self, event.content, from_json=True)
                        completed = event
                    elif event.event in (family.run_started, family.run_content):
                        yield public_output(event)
                if completed is None:
                    raise RunError(self.id, "STREAM_INCOMPLETE")
                result = public_output(completed)
            yield result
        except Exception:
            # AG-UI 会把异常消息放进 RUN_ERROR，禁止返回供应商原文。
            raise RuntimeError("生成中断或输出格式异常，请检查请求日志") from None
