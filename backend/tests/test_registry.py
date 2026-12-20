import json

import httpx
import pytest

from app.agents import registry
from app.agents.brief import build_brief_agent
from app.application import create_app
from app.infrastructure.local import LocalBriefModel
from app.schemas.brief import BriefRequest


def minutes(model, *, streaming=False):
    agent = build_brief_agent(model, streaming=streaming)
    agent.id = "minutes"
    return agent


async def test_one_definition_registers_json_native_and_stream(settings, monkeypatch):
    extra = registry.AgentSpec(minutes, LocalBriefModel, BriefRequest, "生成纪要")
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert "minutes" in {item["id"] for item in (await client.get("/agents")).json()}
        paths = (await client.get("/openapi.json")).json()["paths"]
        operation = paths["/api/minutes"]["post"]
        assert operation["description"] == "生成纪要"
        request = operation["requestBody"]["content"]["application/json"]["schema"]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        assert request["$ref"].endswith("/BriefRequest")
        assert response["$ref"].endswith("/Brief")
        assert (await client.post("/api/minutes", json={"text": " "})).status_code == 422
        text = "周五发布。待办：整理文档"
        expected = {"title": "周五发布", "summary": "周五发布", "actions": ["整理文档"]}
        assert (await client.post("/api/minutes", json={"text": text})).json() == expected
        form = {"message": text, "stream": "false"}
        native = await client.post("/agents/minutes/runs", data=form)
        assert native.json()["content"] == expected
        stream = await client.post(
            "/api/minutes/agui",
            json={
                "threadId": "thread",
                "runId": "run",
                "messages": [{"id": "message", "role": "user", "content": text}],
                "state": {},
                "tools": [],
                "context": [],
                "forwardedProps": {},
            },
        )
        events = [json.loads(s[5:]) for s in stream.text.splitlines() if s.startswith("data:")]
        assert events[-1]["type"] == "RUN_FINISHED"
        assert not any(e["type"] == "RUN_ERROR" for e in events)
        assert json.loads("".join(e.get("delta", "") for e in events)) == expected


@pytest.mark.parametrize(
    ("extra", "reason"),
    [
        (registry.AGENTS[0], "重复.*brief"),
        (
            registry.AgentSpec(minutes, LocalBriefModel, BriefRequest, "", json_path="/api/briefs"),
            "重复.*/api/briefs",
        ),
        (
            registry.AgentSpec(minutes, LocalBriefModel, BriefRequest, "", agui_prefix=""),
            "重复.*/agui",
        ),
    ],
)
def test_ambiguous_registrations_fail_at_startup(settings, monkeypatch, extra, reason):
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    with pytest.raises(ValueError, match=reason):
        create_app(settings)


def test_inconsistent_stream_id_is_rejected(settings, monkeypatch):
    def inconsistent(model, *, streaming=False):
        if streaming:
            return build_brief_agent(model, streaming=True)
        return minutes(model)

    extra = registry.AgentSpec(inconsistent, LocalBriefModel, BriefRequest, "生成纪要")
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    with pytest.raises(ValueError, match="minutes.*流式"):
        create_app(settings)
