"""Agent 原生调用和 AG-UI 调用分别适配对应的输出协议。"""

from agno.agent import Agent
from agno.run.agent import RunErrorEvent, RunEvent

from app.harness.outputs import StructuredRun, StructuredStream


class ValidatedAgent(StructuredRun, Agent):
    event_family = RunEvent
    error_event = RunErrorEvent
    id_field = "agent_id"


class ValidatedStreamAgent(StructuredStream, Agent):
    event_family = RunEvent
