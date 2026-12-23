import pytest
from agno.agent import Agent
from agno.run.base import RunStatus
from probe import ProbeModel, ProbeRequest, ProbeResult, probe_spec
from pydantic import ValidationError

from app.agents import factory
from app.agents.factory import build_structured_agent
from app.agents.runner import ValidatedStreamAgent
from app.core.config import StartupError
from app.core.contracts import validate_agent_id
from app.models import build_model


def test_factory_modes_share_contract_and_prompt(tmp_path, monkeypatch):
    folder = tmp_path / "agents/probe"
    folder.mkdir(parents=True)
    prompt = "仅输出结构化数据。"
    (folder / "prompt.md").write_text(prompt, encoding="utf-8")
    monkeypatch.setattr(factory, "APP_DIR", tmp_path)
    model = ProbeModel()

    def build(streaming=False):
        return build_structured_agent(
            model, agent_id="probe", name="协议探针", output_schema=ProbeResult, streaming=streaming
        )

    normal = build()
    stream = build(streaming=True)
    assert normal.id == stream.id == "probe"
    assert normal.name == stream.name == "协议探针"
    assert normal.model is stream.model is model
    assert normal.output_schema is stream.output_schema is ProbeResult
    assert normal.telemetry is stream.telemetry is False
    assert normal.parse_response is True and stream.parse_response is False
    assert isinstance(stream, ValidatedStreamAgent)
    assert normal.instructions == stream.instructions == prompt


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
        "runner",
        "health",
        "secret",
        "secrets",
        "credentials",
        "review_test",
        "test_report",
        "summary\n",
    ):
        with pytest.raises(ValueError, match="Agent ID"):
            validate_agent_id(agent_id)


def test_missing_prompt_has_a_specific_startup_code(tmp_path, monkeypatch):
    monkeypatch.setattr(factory, "APP_DIR", tmp_path)
    with pytest.raises(StartupError) as error:
        build_structured_agent(
            ProbeModel(), agent_id="probe", name="协议探针", output_schema=ProbeResult
        )
    assert error.value.code == "ENTRY_PROMPT_INVALID"


def test_factory_rejects_non_id_before_loading_a_prompt():
    with pytest.raises(ValueError, match="Agent ID"):
        build_structured_agent(
            ProbeModel(), agent_id="../private", name="无效", output_schema=ProbeResult
        )


def test_model_requires_an_explicit_local_implementation(settings):
    with pytest.raises(TypeError, match="local_type"):
        build_model(settings)
    assert isinstance(build_model(settings, ProbeModel), ProbeModel)
    assert build_model(settings, ProbeModel) is not build_model(settings, ProbeModel)


@pytest.mark.parametrize("text", [" ", "", "x" * 6001])
def test_request_constraints(text):
    with pytest.raises(ValidationError):
        ProbeRequest(text=text)


def test_request_length_counts_normalized_unicode_characters():
    body = "🚀\n" + "工" * 5998
    assert ProbeRequest(text="\u3000\t" + body + "\n\u0085").text == body
    with pytest.raises(ValidationError):
        ProbeRequest(text=body + "多\n")


async def test_real_agno_agent_returns_structured_data_without_history():
    agent = probe_spec().factory(ProbeModel())
    assert isinstance(agent, Agent)
    assert agent.telemetry is False
    first = await agent.arun("输入甲", user_id="team-a")
    second = await agent.arun("输入乙", user_id="team-b")
    assert first.status == second.status == RunStatus.completed
    assert isinstance(first.content, ProbeResult)
    assert first.content.value == "输入甲"
    assert second.content.value == "输入乙"
