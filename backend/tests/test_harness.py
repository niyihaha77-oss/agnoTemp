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
async def test_request_deadline_cancels_execution(config_root, monkeypatch, protocol):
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
                assert "RUN_FINISHED" not in response.text
            else:
                assert events[-1]["event"] == "RunError"
                assert "RunCompleted" not in response.text
        assert response.headers["x-correlation-id"]
        assert cancelled.is_set()
        assert (await client.get("/api/health")).status_code == 200
