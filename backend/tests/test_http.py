import json
import logging
from dataclasses import replace
from typing import Annotated

import httpx
import pytest
from agno.agent import Agent
from agno.models.response import ModelResponse
from agno.run.agent import RunCancelledEvent, RunCompletedEvent, RunContentEvent, RunErrorEvent
from agno.utils.log import agent_logger
from probe import ProbeModel, ProbeResult, probe_spec
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_serializer,
    model_validator,
)

from app import registry
from app.application import create_app
from app.core.config import load_settings


@pytest.fixture
async def registered_client(settings, monkeypatch):
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(),))
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


async def test_empty_registry_serves_health_and_catalog(settings, monkeypatch):
    monkeypatch.setattr(registry, "ENTRIES", ())
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "profile": "test",
            "provider": "local",
            "auth_required": False,
        }
        assert (await client.get("/api/hello")).status_code == 404
        assert (await client.get("/health")).status_code == 200
        response = await client.get("/agents")
        assert response.status_code == 200
        assert response.json() == []
        for url in ("/teams", "/workflows", "/api/v1/catalog"):
            assert (await client.get(url)).json() == []
        assert set((await client.get("/openapi.json")).json()["paths"]) == {
            "/teams",
            "/workflows",
            "/api/v1/catalog",
            "/agents",
            "/api/health",
            "/health",
        }


async def test_empty_registry_protects_catalog(config_root, monkeypatch):
    monkeypatch.setattr(registry, "ENTRIES", ())
    settings = load_settings(
        config_root, {"SPRING_PROFILES_ACTIVE": "test", "AGENT_API_KEY": "test-only"}
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        assert (await client.get("/api/health")).json()["auth_required"]
        assert (await client.get("/agents")).status_code == 401
        auth = {"Authorization": "Bearer test-only"}
        assert (await client.get("/agents", headers=auth)).json() == []
        for url in ("/teams", "/workflows", "/api/v1/catalog"):
            assert (await client.get(url)).status_code == 401
            assert (await client.get(url, headers=auth)).json() == []


async def test_api_logs_correlation_and_no_payload(registered_client, caplog, monkeypatch):
    caplog.set_level(logging.INFO, logger="agent_service")
    user_ids = []
    invoke = ProbeModel.ainvoke

    async def record_user(model, **kwargs):
        user_ids.append(kwargs["run_response"].user_id)
        return await invoke(model, **kwargs)

    monkeypatch.setattr(ProbeModel, "ainvoke", record_user)
    reply = await registered_client.post(
        "/api/probe",
        json={"text": "敏感正文：α", "biz_id": "tester"},
        headers={"X-Correlation-ID": "run-123"},
    )
    assert reply.status_code == 200
    assert reply.json() == {"value": "敏感正文：α"}
    assert reply.headers["x-correlation-id"] == "run-123"
    assert user_ids == ["tester"]
    logs = [json.loads(r.message) for r in caplog.records if r.name == "agent_service"]
    assert [entry["event"] for entry in logs] == [
        "run.started",
        "run.finished",
        "http.request.completed",
    ]
    assert "tester" not in caplog.text
    assert all("user_id" not in entry and "biz_id" not in entry for entry in logs)
    assert all(entry["correlation_id"] == "run-123" for entry in logs)
    assert all(entry["environment"] == "test" and entry["timestamp"] for entry in logs)
    assert all(entry["service"] and entry["version"] for entry in logs)
    start, finish, http = logs
    assert start["run_id"] == finish["run_id"] and finish["run_id"]
    assert (finish["entry_kind"], finish["entry_id"], finish["protocol"]) == (
        "agent",
        "probe",
        "json",
    )
    assert finish["outcome"] == "success" and finish["duration_ms"] >= 0
    assert (http["method"], http["route"], http["status"]) == (
        "POST",
        "/api/probe",
        200,
    )
    assert "敏感正文" not in caplog.text


async def test_http_validation_and_generic_failure(registered_client, monkeypatch, service_logs):
    for body in [
        {"text": " "},
        {"text": "hi", "biz_id": "a\nb"},
        {"text": "hi", "extra": 1},
    ]:
        assert (await registered_client.post("/api/probe", json=body)).status_code == 422

    async def unavailable(*args, **kwargs):
        raise TimeoutError("do not expose provider details")

    monkeypatch.setattr(ProbeModel, "ainvoke", unavailable)
    reply = await registered_client.post("/api/probe", json={"text": "测试失败处理"})
    assert reply.status_code == 502
    assert reply.json()["detail"]["code"] == "probe_failed"
    assert reply.headers["X-Error-Code"] == "MODEL_UNAVAILABLE"
    assert "provider details" not in reply.text
    [summary] = service_logs("run.finished")
    assert summary["error_code"] == "MODEL_TIMEOUT" and summary["outcome"] == "error"
    assert len(service_logs("http.request.rejected")) == 3


async def test_bearer_covers_custom_and_native_routes(
    config_root, monkeypatch, service_logs, caplog
):
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(),))
    cfg = load_settings(
        config_root, {"SPRING_PROFILES_ACTIVE": "test", "AGENT_API_KEY": "test-only"}
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(cfg)), base_url="http://test"
    ) as registered_client:
        for path in (
            "/agents",
            "/agents/probe/runs",
            "/api/probe",
            "/api/probe/agui",
            "/openapi.json",
        ):
            response = await registered_client.post(path)
            assert response.status_code == 401
            assert "test-only" not in response.text
        denied = service_logs("auth.denied")
        assert len(denied) == 5 and all(r["error_code"] == "AUTH_FAILED" for r in denied)
        assert not service_logs("run.started")
        assert (await registered_client.get("/api/health")).json()["auth_required"]
        headers = {"Authorization": "Bearer test-only"}
        assert (await registered_client.get("/agents", headers=headers)).status_code == 200
        reply = await registered_client.post("/api/probe", json={"text": "校验"}, headers=headers)
        assert reply.status_code == 200
        assert reply.json() == {"value": "校验"}
        assert "test-only" not in caplog.text


async def run_stream(registered_client):
    request = {
        "threadId": "thread-demo",
        "runId": "run-demo",
        "messages": [{"id": "m1", "role": "user", "content": "0123456789 流式片段"}],
        "state": {},
        "tools": [],
        "context": [],
        "forwardedProps": {},
    }
    response = await registered_client.post("/api/probe/agui", json=request)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


async def test_agui_stream_has_deltas_and_typed_final_content(registered_client):
    events = await run_stream(registered_client)
    assert events[0]["type"] == "RUN_STARTED"
    assert events[0]["threadId"] == "thread-demo"
    assert events[-1]["type"] == "RUN_FINISHED"
    assert events[-1]["runId"] == "run-demo"
    deltas = [e["delta"] for e in events if e["type"] == "TEXT_MESSAGE_CONTENT"]
    assert len(deltas) > 1
    assert json.loads("".join(deltas)) == {"value": "0123456789 流式片段"}


@pytest.mark.parametrize(
    ("delta", "final"),
    [
        ('["wrapped"]', '["wrapped"]'),
        ('{"value":"wrong"}', '{"value":"correct"}'),
        ("", '{"value":"missing"}'),
    ],
)
async def test_agui_checks_delivered_object(settings, monkeypatch, service_logs, delta, final):
    class Wrapped(ProbeResult):
        @model_validator(mode="before")
        @classmethod
        def wrap(cls, value):
            return {"value": value[0]} if isinstance(value, list) else value

    async def stream(*args, **kwargs):
        if delta:
            yield RunContentEvent(content=delta)
        yield RunCompletedEvent(content=final)

    monkeypatch.setattr(Agent, "arun", stream)
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(schema=Wrapped),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        events = await run_stream(client)
    assert events[-1]["type"] == "RUN_ERROR"
    assert not any(e["type"] == "RUN_FINISHED" for e in events)
    [summary] = service_logs("run.finished")
    assert (summary["outcome"], summary["error_code"]) == ("error", "OUTPUT_VALIDATION_FAILED")


async def test_agui_preserves_omitted_defaults(settings, monkeypatch):
    class WithDefault(ProbeResult):
        note: str | None = None

    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(schema=WithDefault),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        events = await run_stream(client)
    assert events[-1]["type"] == "RUN_FINISHED"
    assert json.loads("".join(e.get("delta", "") for e in events))["note"] is None


class Score(BaseModel):
    value: float


class Detail(BaseModel):
    title: str
    note: str | None = None


class Nested(BaseModel):
    child: Detail


class Trimmed(BaseModel):
    value: str

    @field_validator("value")
    @classmethod
    def trim(cls, value):
        return value.strip()


class Lowercase(BaseModel):
    value: Annotated[str, StringConstraints(to_lower=True)]


class AliasOrName(BaseModel):
    model_config = ConfigDict(validate_by_name=True)
    value: str = Field(alias="displayName")


@pytest.mark.parametrize(
    ("schema", "raw", "expected"),
    [
        (Score, '{"value":1}', {"value": 1.0}),
        (Nested, '{"child":{"title":"ok"}}', {"child": {"title": "ok", "note": None}}),
        (Trimmed, '{"value":" x "}', {"value": "x"}),
        (Lowercase, '{"value":"ABC"}', {"value": "abc"}),
        (AliasOrName, '{"value":"ok"}', {"displayName": "ok"}),
    ],
)
async def test_agui_delivers_the_normalized_object(
    settings, monkeypatch, service_logs, schema, raw, expected
):
    def invoke(*args, **kwargs):
        return ModelResponse(role="assistant", content=raw)

    monkeypatch.setattr(ProbeModel, "invoke", invoke)
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(schema=schema),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        reply = await client.post("/api/probe", json={"text": "合成输入"})
        assert reply.status_code == 200 and reply.json() == expected
        events = await run_stream(client)
    assert events[-1]["type"] == "RUN_FINISHED"
    delivered = json.loads("".join(e.get("delta", "") for e in events))
    assert json.dumps(delivered, sort_keys=True) == json.dumps(expected, sort_keys=True)
    assert [row["outcome"] for row in service_logs("run.finished")] == ["success", "success"]


@pytest.mark.parametrize("by_name", [False, True])
async def test_local_aliases_across_protocols(settings, monkeypatch, by_name):
    class Named(ProbeResult):
        model_config = ConfigDict(validate_by_name=by_name)
        value: str = Field(alias="displayName")
        count: int = Field(serialization_alias="totalCount")

    def render(self, text):
        return Named(displayName="ok", count=2)

    monkeypatch.setattr(ProbeModel, "render", render)
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(schema=Named),))
    expected = {"displayName": "ok", "totalCount": 2}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        reply = await client.post("/api/probe", json={"text": "合成输入"})
        assert reply.status_code == 200 and reply.json() == expected
        native = await client.post(
            "/agents/probe/runs", data={"message": "输入", "stream": "false"}
        )
        assert native.json()["content"] == expected
        assert (await native_stream(client))[-1]["content"] == expected
        events = await run_stream(client)
        assert events[-1]["type"] == "RUN_FINISHED"
        assert json.loads("".join(e.get("delta", "") for e in events)) == expected


async def test_agui_normalizes_the_delivered_text(settings, monkeypatch, service_logs):
    class Stripped(ProbeResult):
        model_config = ConfigDict(str_strip_whitespace=True)

    async def stream(*args, **kwargs):
        for part in ('{"value":"  A', '  B  "}'):
            yield ModelResponse(role="assistant", content=part)

    monkeypatch.setattr(ProbeModel, "ainvoke_stream", stream)
    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(schema=Stripped),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        events = await run_stream(client)
    assert events[-1]["type"] == "RUN_FINISHED"
    assert json.loads("".join(e.get("delta", "") for e in events)) == {"value": "A  B"}
    assert service_logs("run.finished")[0]["outcome"] == "success"


async def test_agui_invalid_output_ends_in_error(registered_client, monkeypatch, service_logs):
    async def invalid(*args, **kwargs):
        yield ModelResponse(role="assistant", content='{"missing":"结构不完整"}')

    monkeypatch.setattr(ProbeModel, "ainvoke_stream", invalid)
    events = await run_stream(registered_client)
    assert events[-1]["type"] == "RUN_ERROR"
    assert events[-1]["code"] == "OUTPUT_INVALID"
    assert not any(e["type"] == "RUN_FINISHED" for e in events)
    [finish] = service_logs("run.finished")
    [http] = service_logs("http.request.completed")
    assert http["status"] == 200 and http["correlation_id"] == finish["correlation_id"]
    assert (finish["protocol"], finish["outcome"]) == ("agui", "error")
    assert finish["error_code"] == "OUTPUT_VALIDATION_FAILED"
    assert finish["level"] == "ERROR"


async def test_agui_sanitizes_unexpected_provider_failure(registered_client, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise RuntimeError("provider-secret")

    monkeypatch.setattr(Agent, "arun", broken)
    events = await run_stream(registered_client)
    assert events[-1]["type"] == "RUN_ERROR"
    assert "provider-secret" not in json.dumps(events)
    assert "provider-secret" not in caplog.text


async def test_agui_never_finishes_without_a_validated_result(registered_client, monkeypatch):
    async def truncated(*args, **kwargs):
        for event in ():
            yield event

    monkeypatch.setattr(Agent, "arun", truncated)
    events = await run_stream(registered_client)
    assert events[-1]["type"] == "RUN_ERROR"
    assert all(event["type"] != "RUN_FINISHED" for event in events)


@pytest.fixture
def invalid_model(monkeypatch):
    async def invalid(*args, **kwargs):
        return ModelResponse(role="assistant", content='{"unexpected":"private-output"}')

    monkeypatch.setattr(ProbeModel, "ainvoke", invalid)


@pytest.mark.parametrize("path", ["/api/probe", "/agents/probe/runs"])
async def test_invalid_structured_output_fails_closed(registered_client, invalid_model, path):
    if path == "/api/probe":
        reply = await registered_client.post(path, json={"text": "输入"})
    else:
        reply = await registered_client.post(path, data={"message": "输入", "stream": "false"})
    assert reply.status_code == 502
    assert reply.json()["detail"]["code"] == "probe_failed"
    assert reply.headers["X-Error-Code"] == "OUTPUT_INVALID"
    assert "private-output" not in reply.text
    assert "COMPLETED" not in reply.text


@pytest.mark.parametrize(
    "invalid",
    [["wrapped"], {"another": 37}, {"value": 37}, {"value": ""}, {"value": "ok", "extra": 1}],
)
async def test_runtime_checks_the_serialized_object(settings, monkeypatch, service_logs, invalid):
    class InvalidSerializer(ProbeResult):
        @model_serializer
        def malformed(self):
            return invalid

    entry = probe_spec()

    def build(model, *, streaming=False):
        component = entry.factory(model, streaming=streaming)
        component.output_schema = InvalidSerializer
        return component

    monkeypatch.setattr(registry, "ENTRIES", (replace(entry, factory=build),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        reply = await client.post("/api/probe", json={"text": "合成输入"})
        assert reply.status_code == 502
        native = await client.post(
            "/agents/probe/runs", data={"message": "输入", "stream": "false"}
        )
        assert native.status_code == 502
        assert (await native_stream(client))[-1]["event"] == "RunError"
        assert (await run_stream(client))[-1]["type"] == "RUN_ERROR"
    assert [row["error_code"] for row in service_logs("run.finished")] == [
        "OUTPUT_VALIDATION_FAILED"
    ] * 4


async def test_non_json_numbers_do_not_log_success(settings, monkeypatch, service_logs):
    class NotFinite(ProbeResult):
        model_config = ConfigDict(ser_json_inf_nan="constants")

        @model_serializer
        def non_json(self):
            return {"value": float("inf")}

    monkeypatch.setattr(registry, "ENTRIES", (probe_spec(schema=NotFinite),))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)), base_url="http://test"
    ) as client:
        assert (await client.post("/api/probe", json={"text": "合成输入"})).status_code == 502
    [summary] = service_logs("run.finished")
    assert (summary["outcome"], summary["error_code"]) == ("error", "OUTPUT_VALIDATION_FAILED")


async def native_stream(client, **options):
    reply = await client.post("/agents/probe/runs", data={"message": "输入", **options})
    assert reply.status_code == 200
    assert reply.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[5:]) for line in reply.text.splitlines() if line.startswith("data:")]


@pytest.mark.parametrize("stream_events", ["true", "false"])
async def test_native_stream_rejects_bad_content(registered_client, invalid_model, stream_events):
    events = await native_stream(registered_client, stream_events=stream_events)
    assert events[-1]["event"] == "RunError"
    assert all(event["event"] not in {"RunContent", "RunCompleted"} for event in events)
    assert "private-output" not in json.dumps(events)
    if stream_events == "true":
        assert events[-1]["run_id"] == events[0]["run_id"]


async def test_native_stream_keeps_structured_content(registered_client):
    events = await native_stream(registered_client)
    assert events[-1]["event"] == "RunCompleted"
    assert events[-1]["content"] == {"value": "输入"}
    content = [item["content"] for item in events if item["event"] == "RunContent"]
    assert content == [{"value": "输入"}]
    compact = await native_stream(registered_client, stream_events="false")
    assert [item["event"] for item in compact] == ["RunContent"]
    assert compact[0]["content"] == {"value": "输入"}


@pytest.mark.parametrize("failure", ["truncated", "late_error", "error", "cancelled"])
async def test_native_stream_must_end_cleanly(
    registered_client, monkeypatch, failure, service_logs
):
    async def broken(*args, **kwargs):
        if failure == "late_error":
            yield RunCompletedEvent(content={"value": "结果"})
        if failure in ("error", "late_error"):
            yield RunErrorEvent(content="private-failure")
        if failure == "cancelled":
            yield RunCancelledEvent(reason="private-failure")

    monkeypatch.setattr(Agent, "arun", broken)
    events = await native_stream(registered_client)
    assert [event["event"] for event in events] == ["RunError"]
    assert "private-failure" not in json.dumps(events)
    [summary] = service_logs("run.finished")
    if failure == "cancelled":
        assert (summary["outcome"], summary["error_code"]) == (
            "cancelled",
            "RUN_CANCELLED",
        )
    else:
        assert summary["outcome"] == "error"
        assert summary["error_code"] == (
            "STREAM_INCOMPLETE" if failure == "truncated" else "RUN_FAILED"
        )


async def test_agno_warnings_never_log_model_data(registered_client, invalid_model, caplog, capsys):
    # Agno 使用独立的 RichHandler，默认不向根日志器传播。
    agent_logger.addHandler(caplog.handler)
    try:
        reply = await registered_client.post("/api/probe", json={"text": "private-input"})
        assert reply.status_code == 502
        try:
            raise ValueError("private-trace")
        except ValueError:
            agent_logger.exception("provider: %s", "private-argument")
    finally:
        agent_logger.removeHandler(caplog.handler)
    out, err = capsys.readouterr()
    logs = caplog.text + out + err
    for marker in (
        "private-input",
        "private-output",
        "private-argument",
        "private-trace",
    ):
        assert marker not in logs
    assert any(record.name == agent_logger.name for record in caplog.records)
    assert reply.headers["x-correlation-id"] in logs
