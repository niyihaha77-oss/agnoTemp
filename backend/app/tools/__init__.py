"""每个组件单独声明允许使用的工具函数。"""

from collections.abc import Callable, Sequence
from functools import wraps
from inspect import isasyncgenfunction, iscoroutinefunction, signature
from typing import get_type_hints

from agno.agent import Agent
from agno.team import Team
from agno.tools.function import Function
from pydantic import TypeAdapter


def _checked_tool(tool: Callable | Function) -> Callable | Function:
    # Agno 2.5.5 跳过异步生成器及注入 Agent/Team 的函数校验。
    # 只补这些函数的业务参数，保留 SDK 注入的对象、审批标志和调用方式。
    fn = tool.entrypoint if isinstance(tool, Function) else tool
    if fn is None:
        return tool
    sig = signature(fn)
    hints = get_type_hints(fn, include_extras=True)
    injected = {"agent", "team"} & sig.parameters.keys()
    injected.update(
        name
        for name, hint in hints.items()
        if name in sig.parameters and isinstance(hint, type) and issubclass(hint, (Agent, Team))
    )
    if not isasyncgenfunction(fn) and not injected:
        return tool
    injected.update(("run_context", "fc", "images", "videos", "audios", "files"))
    checks = {
        key: TypeAdapter(hints[key])
        for key in sig.parameters
        if key in hints and key not in injected
    }
    if not checks:
        return tool

    @wraps(fn)
    def invoke(*args, **kwargs):
        bound = sig.bind(*args, **kwargs)
        for key, check in checks.items():
            if key in bound.arguments:
                bound.arguments[key] = check.validate_python(bound.arguments[key])
        return fn(*bound.args, **bound.kwargs)

    if isasyncgenfunction(fn):

        @wraps(fn)
        async def checked(*args, **kwargs):
            async for item in invoke(*args, **kwargs):
                yield item

    elif iscoroutinefunction(fn):

        @wraps(fn)
        async def checked(*args, **kwargs):
            return await invoke(*args, **kwargs)

    else:
        checked = invoke
    if isinstance(tool, Function):
        bound_tool = tool.model_copy()
        bound_tool.entrypoint = checked
        return bound_tool
    return checked


def bind_tools(tools: Sequence[Callable | Function], limit: int) -> list | None:
    if type(limit) is not int or limit < 1:
        raise ValueError("tool_call_limit 必须是正整数")
    names = {
        "get_skill_instructions",
        "delegate_task_to_member",
        "delegate_task_to_members",
    }
    for tool in tools:
        if isinstance(tool, Function):
            name = tool.name
        elif callable(tool):
            name = getattr(tool, "__name__", None)
        else:
            name = None
        if not name or name == "<lambda>" or name in names:
            raise ValueError("工具必须有名字，且不能与内置或其他工具重复")
        names.add(name)
    return [_checked_tool(tool) for tool in tools] or None
