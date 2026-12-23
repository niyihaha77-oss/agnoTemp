"""验证通过真实 HTTP 装配的运行时控制，不使用外部模型。"""

import asyncio
import json

import httpx
import pytest
from probe import ProbeModel, probe_spec

from app import registry
from app.application import create_app
from app.core.config import load_settings
from app.harness.deadline import RunDeadline


async def test_default_run_uses_no_deadline_but_validates_output(settings, monkeypatch):
    assert settings.run_timeout_seconds is None
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(),))
    app = create_app(settings)
    assert all(m.cls is not RunDeadline for m in app.user_middleware)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        reply = await client.post("/agents/probe/runs", data={"message": "运行", "stream": "true"})
        assert '"RunCompleted"' in reply.text
        assert (await client.post("/api/probe", json={"text": ""})).status_code == 422


@pytest.mark.parametrize("protocol", ["json", "agui", "native"])
async def test_request_deadline_cancels_execution(config_root, monkeypatch, protocol, service_logs):
    cancelled = asyncio.Event()

    async def stalled(*args, **kwargs):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    async def stalled_stream(*args, **kwargs):
        yield await stalled()

    monkeypatch.setattr(ProbeModel, "ainvoke", stalled)
    monkeypatch.setattr(ProbeModel, "ainvoke_stream", stalled_stream)
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(),))
    settings = load_settings(config_root, {"AGENT_RUN_TIMEOUT_SECONDS": "0.15"})
    assert settings.run_timeout_seconds == 0.15
    app = create_app(settings)
    async with (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
        asyncio.timeout(5),
    ):
        if protocol == "json":
            response = await client.post("/api/probe", json={"text": "合成输入"})
            assert response.status_code == 504
            assert response.json()["detail"]["code"] == "run_timeout"
            assert response.headers["X-Error-Code"] == "RUN_TIMEOUT"
        else:
            if protocol == "agui":
                response = await client.post(
                    "/api/probe/agui",
                    json={
                        "threadId": "thread",
                        "runId": "run",
                        "messages": [{"id": "m", "role": "user", "content": "合成输入"}],
                        "state": {},
                        "tools": [],
                        "context": [],
                        "forwardedProps": {},
                    },
                )
            else:
                response = await client.post(
                    "/agents/probe/runs", data={"message": "合成输入", "stream": "true"}
                )
            assert response.status_code == 200
            events = [
                json.loads(row[5:]) for row in response.text.splitlines() if row.startswith("data:")
            ]
            if protocol == "agui":
                assert events[-1]["type"] == "RUN_ERROR"
                assert events[-1]["code"] == "RUN_TIMEOUT"
                assert "RUN_FINISHED" not in response.text
            else:
                assert events[-1]["event"] == "RunError"
                assert "RunCompleted" not in response.text
        assert response.headers["x-correlation-id"]
        assert cancelled.is_set()
        [summary] = service_logs("run.finished")
        assert summary["outcome"] == "timeout"
        assert summary["model_calls"] == 1
        assert summary["error_code"] == "RUN_TIMEOUT"
        assert summary["protocol"] == protocol
        assert summary["correlation_id"] == response.headers["x-correlation-id"]
        assert summary["budget_ms"] == 150
        assert (await client.get("/api/health")).status_code == 200


async def test_client_cancellation_is_not_a_deadline_or_server_error(
    settings, monkeypatch, service_logs
):
    entered = asyncio.Event()

    async def stalled(*args, **kwargs):
        entered.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(ProbeModel, "ainvoke", stalled)
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(),))
    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(settings)),
            base_url="http://test",
        ) as client,
        asyncio.timeout(5),
    ):
        task = asyncio.create_task(client.post("/api/probe", json={"text": "合成输入"}))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await client.get("/api/v1/catalog")).status_code == 200
    [summary] = service_logs("run.finished")
    assert (summary["outcome"], summary["error_code"]) == ("cancelled", "RUN_CANCELLED")
    assert summary["model_calls"] == 1
    [cancelled] = service_logs("http.request.cancelled")
    assert cancelled["status"] is None
    assert cancelled["correlation_id"] == summary["correlation_id"]
    assert not service_logs("http.request.failed")
    assert service_logs("http.request.completed")[0]["correlation_id"] != summary["correlation_id"]
