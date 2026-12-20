import pytest
from agno.agent import Agent
from agno.run.base import RunStatus
from pydantic import ValidationError

from app.agents.brief import build_brief_agent
from app.infrastructure.local import LocalBriefModel, LocalTriageModel, extract_brief
from app.infrastructure.models import build_model
from app.schemas.brief import Brief, BriefRequest

SAMPLE = "周五发布。待办：整理文档。TODO: verify release"


def test_model_requires_an_explicit_local_implementation(settings):
    with pytest.raises(TypeError, match="local_type"):
        build_model(settings)
    assert isinstance(build_model(settings, LocalBriefModel), LocalBriefModel)
    assert isinstance(build_model(settings, LocalTriageModel), LocalTriageModel)


def test_local_extracts_only_explicit_actions():
    assert extract_brief(SAMPLE) == Brief(
        title="周五发布", summary="周五发布", actions=["整理文档", "verify release"]
    )
    assert extract_brief("没有待办事项。").actions == []
    assert extract_brief("行动项：小周周四提交报告").summary == "小周周四提交报告"


@pytest.mark.parametrize("text", [" ", "", "x" * 6001])
def test_request_constraints(text):
    with pytest.raises(ValidationError):
        BriefRequest(text=text)


def test_typed_output_rejects_bad_actions():
    with pytest.raises(ValidationError):
        Brief(title="例会", summary="周五发布", actions=["  "])


async def test_real_agno_agent_returns_structured_data_without_history():
    agent = build_brief_agent(LocalBriefModel())
    assert isinstance(agent, Agent)
    assert agent.telemetry is False
    first = await agent.arun(SAMPLE, user_id="team-a")
    second = await agent.arun("没有后续任务", user_id="team-b")
    assert first.status == RunStatus.completed
    assert isinstance(first.content, Brief)
    assert first.content.actions == ["整理文档", "verify release"]
    assert second.content.actions == []
