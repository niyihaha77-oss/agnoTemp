import json
from dataclasses import replace
from itertools import count

import httpx
import pytest

from app.agents import registry
from app.agents.brief import build_brief_agent
from app.application import create_app
from app.infrastructure.local import LocalBriefModel
from app.schemas.brief import BriefRequest


@pytest.fixture
def registration(settings):
    entries = registry.build_registry(settings)
    ids = {entry.agent.id for entry in entries}
    routes = {entry.json_path for entry in entries}
    for entry in entries:
        routes.update((f"{entry.agui_prefix}/agui", f"{entry.agui_prefix}/status"))
    for number in count(1):
        agent_id = f"probe{number}"
        path = f"/api/{agent_id}"
        if agent_id not in ids and routes.isdisjoint((path, path + "/agui", path + "/status")):
            break

    def factory(model, *, streaming=False):
        agent = build_brief_agent(model, streaming=streaming)
        agent.id = agent_id
        return agent

    return agent_id, registry.AgentSpec(factory, LocalBriefModel, BriefRequest, "生成纪要")


async def test_one_definition_registers_json_native_and_stream(settings, monkeypatch, registration):
    agent_id, extra = registration
    path = f"/api/{agent_id}"
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert agent_id in {item["id"] for item in (await client.get("/agents")).json()}
        paths = (await client.get("/openapi.json")).json()["paths"]
        operation = paths[path]["post"]
        assert operation["description"] == "生成纪要"
        request = operation["requestBody"]["content"]["application/json"]["schema"]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        assert request["$ref"].endswith("/BriefRequest")
        assert response["$ref"].endswith("/Brief")
        assert (await client.post(path, json={"text": " "})).status_code == 422
        text = "周五发布。待办：整理文档"
        expected = {"title": "周五发布", "summary": "周五发布", "actions": ["整理文档"]}
        assert (await client.post(path, json={"text": text})).json() == expected
        form = {"message": text, "stream": "false"}
        native = await client.post(f"/agents/{agent_id}/runs", data=form)
        assert native.json()["content"] == expected
        stream = await client.post(
            path + "/agui",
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
    ("changes", "reason"),
    [
        ({"factory": build_brief_agent}, "重复.*brief"),
        ({"json_path": "/api/briefs"}, "重复.*/api/briefs"),
        ({"agui_prefix": ""}, "重复.*/agui"),
    ],
)
def test_ambiguous_registrations_fail_at_startup(
    settings, monkeypatch, registration, changes, reason
):
    _, spec = registration
    extra = replace(spec, **changes)
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    with pytest.raises(ValueError, match=reason):
        create_app(settings)


@pytest.mark.parametrize(
    "changes",
    [
        {"json_path": ""},
        {"json_path": "/home"},
        {"json_path": "/home/review"},
        {"json_path": "/health"},
        {"json_path": "/api/health"},
        {"json_path": "/api/../home/review"},
        {"json_path": "/business/review?source=app"},
        {"agui_prefix": "/home"},
        {"agui_prefix": "business/review"},
        {"agui_prefix": "/business/review/"},
        {"agui_prefix": "//other.example"},
    ],
)
def test_unusable_routes_are_rejected(settings, monkeypatch, registration, changes):
    _, spec = registration
    monkeypatch.setattr(registry, "AGENTS", (replace(spec, **changes),))
    with pytest.raises(ValueError, match="Agent 路由"):
        registry.build_registry(settings)


def test_custom_routes_allow_distinct_prefixes(settings, monkeypatch, registration):
    _, spec = registration
    custom = replace(spec, json_path="/homework/review", agui_prefix="/business/v1.1")
    monkeypatch.setattr(registry, "AGENTS", (custom,))
    paths = create_app(settings).openapi()["paths"]
    assert "post" in paths["/homework/review"]
    assert "post" in paths["/business/v1.1/agui"]


def test_inconsistent_stream_id_is_rejected(settings, monkeypatch, registration):
    agent_id, spec = registration

    def inconsistent(model, *, streaming=False):
        if streaming:
            return build_brief_agent(model, streaming=True)
        return spec.factory(model)

    extra = replace(spec, factory=inconsistent)
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    with pytest.raises(ValueError, match=f"{agent_id}.*流式"):
        create_app(settings)
