import json
from dataclasses import replace
from typing import Literal

import httpx
import pytest
from agno.agent import Agent
from probe import probe_spec

from app.agents import registry
from app.agents.runner import TextRequest
from app.application import create_app


@pytest.fixture
def registration(monkeypatch):
    monkeypatch.setattr(registry, "AGENTS", (probe_spec("other"),))
    return "probe", probe_spec()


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
        assert operation["description"] == "验证调用协议"
        request = operation["requestBody"]["content"]["application/json"]["schema"]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        assert request["$ref"].endswith("/ProbeRequest")
        assert response["$ref"].endswith("/ProbeResult")
        assert (await client.post(path, json={"text": " "})).status_code == 422
        text = "协议探针输入内容"
        expected = {"value": "协议探针输入内容"}
        assert (await client.post(path, json={"text": text})).json() == expected
        form = {"message": text, "stream": "false"}
        native = await client.post(f"/agents/{agent_id}/runs", data=form)
        assert native.status_code == 200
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
        assert stream.status_code == 200
        assert events[0]["type"] == "RUN_STARTED"
        assert events[-1]["type"] == "RUN_FINISHED"
        assert not any(e["type"] == "RUN_ERROR" for e in events)
        assert json.loads("".join(e.get("delta", "") for e in events)) == expected


async def test_custom_json_maps_validated_fields_to_agent_input(
    settings, monkeypatch, registration
):
    class ChoiceRequest(TextRequest):
        part: Literal["first", "last"]

        def to_agent_input(self) -> str:
            return self.model_dump_json(include={"part", "text"})

    _, spec = registration
    monkeypatch.setattr(registry, "AGENTS", (replace(spec, request=ChoiceRequest),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        body = {"text": "  甲  乙  ", "biz_id": "unshared"}
        for part in ("first", "last"):
            reply = await client.post("/api/probe", json={**body, "part": part})
            assert reply.status_code == 200
            assert json.loads(reply.json()["value"]) == {"text": "甲  乙", "part": part}
        invalid = await client.post("/api/probe", json={**body, "part": "other"})
        assert invalid.status_code == 422
        native = await client.post("/agents/probe/runs", data={"message": "甲", "stream": "false"})
        assert native.json()["content"] == {"value": "甲"}


def test_registration_rejects_unmapped_fields(settings, monkeypatch, registration):
    class UnmappedRequest(TextRequest):
        part: str

    _, spec = registration
    monkeypatch.setattr(registry, "AGENTS", (replace(spec, request=UnmappedRequest),))
    with pytest.raises(ValueError, match="probe.*to_agent_input"):
        create_app(settings)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"factory": probe_spec("other").factory}, "重复.*other"),
        ({"json_path": "/api/other"}, "重复.*/api/other"),
        ({"agui_prefix": "/api/other"}, "重复.*/agui"),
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
            return probe_spec("different").factory(model, streaming=True)
        return spec.factory(model)

    extra = replace(spec, factory=inconsistent)
    monkeypatch.setattr(registry, "AGENTS", (*registry.AGENTS, extra))
    with pytest.raises(ValueError, match=f"{agent_id}.*流式"):
        create_app(settings)


@pytest.mark.parametrize("unguarded_stream", [False, True])
def test_registration_rejects_an_unguarded_entry(
    settings, monkeypatch, registration, unguarded_stream
):
    _, spec = registration

    def unguarded(model, *, streaming=False):
        agent = spec.factory(model, streaming=streaming)
        if streaming == unguarded_stream:
            return Agent(
                id=agent.id, model=model, output_schema=agent.output_schema, telemetry=False
            )
        return agent

    monkeypatch.setattr(registry, "AGENTS", (replace(spec, factory=unguarded),))
    with pytest.raises(ValueError, match="build_structured_agent"):
        create_app(settings)
