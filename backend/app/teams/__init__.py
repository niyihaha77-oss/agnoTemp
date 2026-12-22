"""显式绑定 Team 的成员、模型、输出和协作方式。"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from agno.agent import Agent
from agno.models.base import Model
from agno.run.team import RunErrorEvent, TeamRunEvent
from agno.team import Team
from agno.team.mode import TeamMode
from agno.tools.function import Function
from pydantic import BaseModel

from app.core.contracts import TextRequest, validate_agent_id
from app.core.observability import configure_agno_logging
from app.harness.outputs import StructuredRun, StructuredStream
from app.tools import bind_tools


@dataclass(frozen=True)
class TeamSpec:
    factory: Callable[..., Team]
    request: type[TextRequest]
    description: str
    json_path: str | None = None
    agui_prefix: str | None = None
    operation: str | None = None


class ValidatedTeam(StructuredRun, Team):
    event_family = TeamRunEvent
    error_event = RunErrorEvent
    id_field = "team_id"


class ValidatedStreamTeam(StructuredStream, Team):
    event_family = TeamRunEvent


def build_structured_team(
    model: Model,
    *,
    team_id: str,
    name: str,
    members: list[Agent | Team],
    output_schema: type[BaseModel],
    instructions: str | None = None,
    tools: Sequence[Callable | Function] = (),
    tool_call_limit: int = 8,
    mode: TeamMode = TeamMode.coordinate,
    streaming: bool = False,
) -> Team:
    configure_agno_logging()
    validate_agent_id(team_id)
    if not members:
        raise ValueError(f"{team_id} 必须配置团队成员")
    team_class = ValidatedStreamTeam if streaming else ValidatedTeam
    return team_class(
        id=team_id,
        name=name,
        model=model,
        mode=mode,
        members=members,
        instructions=instructions,
        tools=bind_tools(tools, tool_call_limit),
        tool_call_limit=tool_call_limit,
        output_schema=output_schema,
        parse_response=not streaming,
        show_members_responses=False,
        telemetry=False,
    )
