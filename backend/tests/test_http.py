import json
import logging

import httpx
from agno.models.response import ModelResponse

from app.agents import registry
from app.agents.brief import build_brief_agent
from app.application import create_app
from app.core.config import load_settings
from app.infrastructure.local import LocalBriefModel


async def test_health_agent_registration_and_docs(client):
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "profile": "test",
        "provider": "local",
        "auth_required": False,
    }
    assert (await client.get("/health")).status_code == 200
    assert {"brief", "triage"} <= {agent["id"] for agent in (await client.get("/agents")).json()}
    paths = (await client.get("/openapi.json")).json()["paths"]
    assert {"/agui", "/agents/{agent_id}/runs", "/api/briefs"} <= paths.keys()


async def test_no_builtin_hello_route(settings, monkeypatch):
    # 只检查平台内置路径，业务可以自行注册名为 hello 的 Agent。
    brief = next(spec for spec in registry.AGENTS if spec.factory is build_brief_agent)
    monkeypatch.setattr(registry, "AGENTS", (brief,))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        assert (await client.get("/api/hello")).status_code == 404
        paths = (await client.get("/openapi.json")).json()["paths"]
        assert "/api/hello" not in paths


async def test_api_logs_correlation_and_no_payload(client, caplog):
    caplog.set_level(logging.INFO, logger="agent_service")
    reply = await client.post(
        "/api/briefs",
        json={"text": "本次会议。待办：整理文档", "biz_id": "tester"},
        headers={"X-Correlation-ID": "run-123"},
    )
    assert reply.status_code == 200
    assert reply.json() == {"title": "本次会议", "summary": "本次会议", "actions": ["整理文档"]}
    assert reply.headers["x-correlation-id"] == "run-123"
    logs = [json.loads(r.message) for r in caplog.records if r.name == "agent_service"]
    assert [entry["event"] for entry in logs] == ["model", "request"]
    assert logs[0]["user_id"] == "tester"
    assert all(entry["correlation_id"] == "run-123" for entry in logs)
    assert "整理文档" not in caplog.text


async def test_http_validation_and_generic_failure(client, monkeypatch):
    for body in [{"text": " "}, {"text": "hi", "biz_id": "a\nb"}, {"text": "hi", "extra": 1}]:
        assert (await client.post("/api/briefs", json=body)).status_code == 422

    async def unavailable(*args, **kwargs):
        raise TimeoutError("do not expose provider details")

    monkeypatch.setattr(LocalBriefModel, "ainvoke", unavailable)
    reply = await client.post("/api/briefs", json={"text": "测试失败处理"})
    assert reply.status_code == 502
    assert reply.json()["detail"]["code"] == "brief_failed"
    assert "provider details" not in reply.text


async def test_bearer_covers_custom_and_native_routes(config_root):
    cfg = load_settings(
        config_root, {"SPRING_PROFILES_ACTIVE": "test", "AGENT_API_KEY": "test-only"}
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(cfg)), base_url="http://test"
    ) as client:
        for path in ("/agents", "/api/briefs", "/agui", "/openapi.json"):
            response = await client.post(path)
            assert response.status_code == 401
            assert "test-only" not in response.text
        assert (await client.get("/api/health")).json()["auth_required"]
        headers = {"Authorization": "Bearer test-only"}
        assert (await client.get("/agents", headers=headers)).status_code == 200


async def run_stream(client):
    request = {
        "threadId": "thread-demo",
        "runId": "run-demo",
        "messages": [{"id": "m1", "role": "user", "content": "周一开会。待办：发邀请。"}],
        "state": {},
        "tools": [],
        "context": [],
        "forwardedProps": {},
    }
    response = await client.post("/agui", json=request)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


async def test_agui_stream_has_deltas_and_typed_final_content(client):
    events = await run_stream(client)
    assert events[0]["type"] == "RUN_STARTED"
    assert events[0]["threadId"] == "thread-demo"
    assert events[-1]["type"] == "RUN_FINISHED"
    assert events[-1]["runId"] == "run-demo"
    deltas = [e["delta"] for e in events if e["type"] == "TEXT_MESSAGE_CONTENT"]
    assert len(deltas) > 1
    assert json.loads("".join(deltas)) == {
        "title": "周一开会",
        "summary": "周一开会",
        "actions": ["发邀请"],
    }


async def test_agui_invalid_output_ends_in_error(client, monkeypatch):
    async def invalid(*args, **kwargs):
        yield ModelResponse(role="assistant", content='{"title":"结构不完整"}')

    monkeypatch.setattr(LocalBriefModel, "ainvoke_stream", invalid)
    events = await run_stream(client)
    assert events[-1]["type"] == "RUN_ERROR"
    assert not any(e["type"] == "RUN_FINISHED" for e in events)
