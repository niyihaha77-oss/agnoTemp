"""使用 Agno Workflow 组合代码、Agent、Team 和原生控制流。"""

from collections.abc import Callable
from dataclasses import dataclass

from app.core.config import Settings
from app.core.contracts import TextRequest

from .runner import ValidatedWorkflow

__all__ = ["ValidatedWorkflow", "WorkflowSpec"]


@dataclass(frozen=True)
class WorkflowSpec:
    factory: Callable[[Settings], ValidatedWorkflow]
    request: type[TextRequest]
    description: str
    json_path: str | None = None
    operation: str | None = None
