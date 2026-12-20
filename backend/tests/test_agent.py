import pytest
from agno.agent import Agent
from agno.run.base import RunStatus
from pydantic import ValidationError

from app.agents.brief import build_brief_agent
from app.agents.factory import validate_agent_id
from app.agents.streaming import ValidatedStreamAgent
from app.agents.triage import build_triage_agent
from app.core.config import APP_DIR
from app.domain.brief import extract_brief
from app.infrastructure.local import LocalBriefModel, LocalTriageModel
from app.infrastructure.models import build_model
from app.schemas.brief import Brief, BriefRequest
from app.schemas.triage import Triage

SAMPLE = "周五发布。待办：整理文档。TODO: verify release"


@pytest.mark.parametrize(
    ("factory", "local", "agent_id", "name", "schema"),
    [
        (build_brief_agent, LocalBriefModel, "brief", "会议简报助手", Brief),
        (build_triage_agent, LocalTriageModel, "triage", "工单分诊助手", Triage),
    ],
)
def test_factory_modes_share_contract_and_prompt(factory, local, agent_id, name, schema):
    model = local()
    normal = factory(model)
    stream = factory(model, streaming=True)
    assert normal.id == stream.id == agent_id
    assert normal.name == stream.name == name
    assert normal.model is stream.model is model
    assert normal.output_schema is stream.output_schema is schema
    assert normal.telemetry is stream.telemetry is False
    assert normal.parse_response is True and stream.parse_response is False
    assert isinstance(stream, ValidatedStreamAgent)
    assert normal.instructions == stream.instructions
    prompt = (APP_DIR / "prompts" / f"{agent_id}.md").read_text(encoding="utf-8")
    assert normal.instructions.startswith(prompt.strip())


def test_agent_ids_match_source_packages_and_portable_filenames():
    for agent_id in ("summary", "data_review", "review_v2", "output", "dist", "constructor"):
        validate_agent_id(agent_id)
    for agent_id in (
        "data-review",
        "Review",
        "2review",
        "a__b",
        "a_",
        "class",
        "con",
        "com1",
        "node_modules",
        "factory",
        "health",
        "review_test",
        "test_report",
        "summary\n",
    ):
        with pytest.raises(ValueError, match="Agent ID"):
            validate_agent_id(agent_id)


def test_factory_rejects_non_id_before_loading_a_prompt():
    from app.agents.factory import build_structured_agent

    with pytest.raises(ValueError, match="Agent ID"):
        build_structured_agent(
            LocalBriefModel(), agent_id="../private", name="无效", output_schema=Brief
        )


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


def test_request_length_counts_normalized_unicode_characters():
    body = "🚀\n" + "工" * 5998
    assert BriefRequest(text="\u3000\t" + body + "\n\u0085").text == body
    with pytest.raises(ValidationError):
        BriefRequest(text=body + "多\n")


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
