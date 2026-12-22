import json
from pathlib import Path

import pytest
from agno.models.response import ModelResponse
from probe import ProbeModel, ProbeResult

from app.agents.factory import build_structured_agent
from app.skills import load_skills


def build(model=None, **options):
    return build_structured_agent(
        model or ProbeModel(),
        agent_id="caps",
        name="能力验证",
        output_schema=ProbeResult,
        instructions="按约定返回结果。",
        **options,
    )


def test_default_does_not_mount_tools_or_skills():
    agent = build()
    assert not agent.tools
    assert agent.skills is None


async def test_agno_calls_only_the_explicit_function():
    calls = []

    def transform(value: str) -> str:
        """返回处理后的内容。"""
        calls.append(value)
        return value.upper()

    class Chooser(ProbeModel):
        async def ainvoke(self, **kwargs):
            result = next((msg for msg in kwargs["messages"] if msg.role == "tool"), None)
            if result:
                return ModelResponse(
                    role="assistant",
                    content=ProbeResult(value=result.content).model_dump_json(),
                )
            return ModelResponse(
                role="assistant",
                tool_calls=[
                    {
                        "id": "r1",
                        "type": "function",
                        "function": {
                            "name": "transform",
                            "arguments": '{"value":"abc"}',
                        },
                    }
                ],
            )

    agent = build(Chooser(), tools=(transform,), tool_call_limit=2)
    assert agent.tool_call_limit == 2
    assert (await agent.arun("工具")).content.value == "ABC"
    assert calls == ["abc"]
    with pytest.raises(ValueError, match="重复"):
        build(tools=(transform, transform))


@pytest.mark.parametrize("limit", [0, -1, True, 0.5])
def test_bad_limit_rejected_at_assembly(limit):
    with pytest.raises(ValueError, match="tool_call_limit"):
        build(tool_call_limit=limit)


def write_skill(root: Path, name: str):
    directory = root / name
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: 只读说明\n---\n\n按约定处理输入。",
        encoding="utf-8",
    )


def test_skill_list_is_explicit_and_instruction_only(tmp_path, monkeypatch):
    from app import skills

    monkeypatch.setattr(skills, "ROOT", tmp_path)
    write_skill(tmp_path, "allowed")
    write_skill(tmp_path, "hidden")
    agent = build(skill_names=("allowed",))
    loaded = agent.skills
    assert loaded.get_skill_names() == ["allowed"]
    hint = loaded.get_system_prompt_snippet()
    assert "allowed" in hint and "hidden" not in hint and "按约定" not in hint
    assert [tool.name for tool in loaded.get_tools()] == ["get_skill_instructions"]
    read = loaded.get_tools()[0].entrypoint
    assert "按约定" in json.loads(read("allowed"))["instructions"]
    assert "error" in json.loads(read("hidden"))
    for names in (
        ("allowed", "allowed"),
        ("../allowed",),
        ("missing",),
        (".",),
        ("a/b",),
    ):
        with pytest.raises(ValueError):
            load_skills(names)
    (tmp_path / "allowed/scripts").mkdir()
    with pytest.raises(ValueError, match="SKILL.md"):
        load_skills(("allowed",))
