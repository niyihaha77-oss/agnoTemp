import json

import httpx
import pytest
from agno.agent import Agent
from agno.models.response import ModelResponse

from app.application import create_app
from app.core.config import load_settings
from app.domain.triage import classify_ticket
from app.infrastructure.local import LocalTriageModel

TICKET = "全公司用户无法登录审批系统，提示验证码失效。"


def agui_body():
    return {
        "threadId": "thread-demo",
        "runId": "it-run",
        "messages": [{"id": "m1", "role": "user", "content": TICKET}],
        "state": {},
        "tools": [],
        "context": [],
        "forwardedProps": {},
    }


async def test_triage_registered_http_native_and_stream(client):
    assert {"triage", "brief"} <= {a["id"] for a in (await client.get("/agents")).json()}
    assert {"/api/triage", "/api/triage/agui"} <= (await client.get("/openapi.json")).json()[
        "paths"
    ].keys()
    reply = await client.post(
        "/api/triage",
        json={"text": TICKET, "biz_id": "ticket-123"},
        headers={"X-Correlation-ID": "it-test"},
    )
    assert reply.status_code == 200
    assert reply.headers["x-correlation-id"] == "it-test"
    assert reply.json() == classify_ticket(TICKET).model_dump()
    native = await client.post("/agents/triage/runs", data={"message": TICKET, "stream": "false"})
    assert native.status_code == 200
    assert native.json()["content"] == reply.json()
    stream = await client.post("/api/triage/agui", json=agui_body())
    assert stream.status_code == 200
    assert stream.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[5:]) for line in stream.text.splitlines() if line.startswith("data:")]
    assert events[0]["type"] == "RUN_STARTED"
    assert events[-1]["type"] == "RUN_FINISHED"
    assert events[-1]["runId"] == "it-run"
    deltas = [event["delta"] for event in events if event["type"] == "TEXT_MESSAGE_CONTENT"]
    assert len(deltas) > 1
    assert json.loads("".join(deltas)) == reply.json()


@pytest.mark.parametrize("data", [{"text": " "}, {"text": "问题", "extra": 1}])
async def test_request_validation(client, data):
    assert (await client.post("/api/triage", json=data)).status_code == 422


async def test_errors_do_not_leak_or_finish(client, monkeypatch):
    async def timeout(*args, **kwargs):
        raise TimeoutError("provider-secret")

    async def invalid(*args, **kwargs):
        yield ModelResponse(role="assistant", content='{"priority":"P4"}')

    monkeypatch.setattr(LocalTriageModel, "ainvoke", timeout)
    reply = await client.post("/api/triage", json={"text": TICKET})
    assert reply.status_code == 502
    assert reply.json()["detail"]["code"] == "triage_failed"
    assert "provider-secret" not in reply.text
    monkeypatch.setattr(LocalTriageModel, "ainvoke_stream", invalid)
    stream = await client.post("/api/triage/agui", json=agui_body())
    events = [json.loads(line[5:]) for line in stream.text.splitlines() if line.startswith("data:")]
    assert events[-1]["type"] == "RUN_ERROR"
    assert all(event["type"] != "RUN_FINISHED" for event in events)


async def test_auth_is_shared(config_root):
    cfg = load_settings(
        config_root, {"SPRING_PROFILES_ACTIVE": "test", "AGENT_API_KEY": "test-only"}
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(cfg)), base_url="http://test"
    ) as client:
        for path in ("/api/triage", "/api/triage/agui", "/agents/triage/runs"):
            assert (await client.post(path)).status_code == 401
        headers = {"Authorization": "Bearer test-only"}
        reply = await client.post("/api/triage", json={"text": TICKET}, headers=headers)
        assert reply.status_code == 200
        assert reply.json()["priority"] == "P1"


async def test_agui_sanitizes_unexpected_provider_failure(client, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise RuntimeError("provider-secret")

    monkeypatch.setattr(Agent, "arun", broken)
    response = await client.post("/api/triage/agui", json=agui_body())
    events = [
        json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")
    ]
    assert events[-1]["type"] == "RUN_ERROR"
    assert "provider-secret" not in response.text
    assert "provider-secret" not in caplog.text


async def test_agui_never_finishes_without_a_validated_result(client, monkeypatch):
    async def truncated(*args, **kwargs):
        for event in ():
            yield event

    monkeypatch.setattr(Agent, "arun", truncated)
    response = await client.post("/api/triage/agui", json=agui_body())
    events = [
        json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")
    ]
    assert events[-1]["type"] == "RUN_ERROR"
    assert all(event["type"] != "RUN_FINISHED" for event in events)
