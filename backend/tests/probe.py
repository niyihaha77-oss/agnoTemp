"""只在测试进程中注册的协议探针。"""

import json
from dataclasses import dataclass

import httpx
from agno.agent import Agent
from agno.metrics import MessageMetrics
from agno.models.response import ModelResponse
from agno.team.mode import TeamMode
from agno.workflow import StepInput, StepOutput
from pydantic import BaseModel, ConfigDict, Field

from app import registry
from app.agents.factory import AgentSpec, build_structured_agent
from app.application import create_app
from app.core.contracts import TextRequest
from app.models import LocalModel
from app.teams import TeamSpec, build_structured_team
from app.workflows import ValidatedWorkflow, WorkflowSpec


class ProbeRequest(TextRequest):
    pass


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: str = Field(min_length=1)


@dataclass
class ProbeModel(LocalModel):
    id: str = "probe-model"
    name: str = "Probe Model"

    def render(self, text: str) -> ProbeResult:
        return ProbeResult(value=text)


def probe_spec(agent_id: str = "probe", *, schema: type[BaseModel] = ProbeResult) -> AgentSpec:
    def factory(model, *, streaming=False):
        return build_structured_agent(
            model,
            agent_id=agent_id,
            name="协议探针",
            output_schema=schema,
            streaming=streaming,
            instructions="仅返回约定的结构。",
        )

    return AgentSpec(factory, ProbeModel, ProbeRequest, "验证调用协议")


def make_group(settings, *, streaming=False, schema=ProbeResult):
    members = [Agent(id="internal", model=ProbeModel(), telemetry=False)]
    return build_structured_team(
        ProbeModel(),
        team_id="group",
        name="协作探针",
        members=members,
        output_schema=schema,
        streaming=streaming,
    )


GROUP = TeamSpec(make_group, ProbeRequest, "验证团队")


def finish(step_input: StepInput) -> StepOutput:
    return StepOutput(content=ProbeResult(value=str(step_input.input)))


def workflow(*steps):
    def make(settings):
        return ValidatedWorkflow(
            id="pipe", name="流程探针", output_schema=ProbeResult, steps=list(steps)
        )

    return WorkflowSpec(make, ProbeRequest, "验证工作流")


def connect(settings, monkeypatch, *entries):
    monkeypatch.setattr(registry, "ENTRIES", entries)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    )


def events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(row[5:]) for row in response.text.splitlines() if row.startswith("data:")]


def agui(text, *, run_id="run", thread_id="thread"):
    return {
        "threadId": thread_id,
        "runId": run_id,
        "messages": [{"id": "m", "role": "user", "content": text}],
        "state": {},
        "tools": [],
        "context": [],
        "forwardedProps": {},
    }


def tool_team(lookup, calls: list[str]) -> TeamSpec:
    """协调器委派一次。两个成员各申请两次查询，但各自只能执行一次。"""

    class Caller(ProbeModel):
        def invoke(self, messages, **kwargs):
            calls.append(self.id)
            usage = MessageMetrics(input_tokens=2, output_tokens=1, total_tokens=3)
            turn = sum(m.role == "tool" for m in messages)
            leader = self.id == "leader"
            if turn >= (1 if leader else 2):
                return ModelResponse(
                    role="assistant", content='{"value":"finished"}', response_usage=usage
                )
            call = {
                "id": f"call-{turn}",
                "type": "function",
                "function": {
                    "name": "delegate_task_to_members" if leader else "lookup",
                    "arguments": '{"task":"private-task"}' if leader else '{"value":"private-arg"}',
                },
            }
            return ModelResponse(role="assistant", tool_calls=[call], response_usage=usage)

    def factory(settings, *, streaming=False):
        members = [
            build_structured_agent(
                Caller(id=key),
                agent_id=key,
                name=key,
                instructions="查询一次。",
                output_schema=ProbeResult,
                tools=(lookup,),
                tool_call_limit=1,
            )
            for key in ("reader_a", "reader_b")
        ]
        return build_structured_team(
            Caller(id="leader"),
            team_id="group",
            name="协作探针",
            members=members,
            output_schema=ProbeResult,
            mode=TeamMode.broadcast,
            tool_call_limit=1,
            streaming=streaming,
        )

    return TeamSpec(factory, ProbeRequest, "验证并行委派与同名工具")
