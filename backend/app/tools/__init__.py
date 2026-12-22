"""每个组件单独声明允许使用的工具函数。"""

from collections.abc import Callable, Sequence

from agno.tools.function import Function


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
    return list(tools) or None
