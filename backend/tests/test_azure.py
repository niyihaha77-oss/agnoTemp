import json
import logging

import httpx
import pytest
from agno.models.azure import AzureOpenAI
from agno.run.agent import RunEvent
from agno.utils.log import agent_logger
from probe import ProbeModel, ProbeResult, probe_spec
from pydantic import BaseModel, Field, ValidationError

from app.application import create_app
from app.core.config import load_settings
from app.harness.execution import RunError
from app.models import build_model

AZURE = {
    "SPRING_PROFILES_ACTIVE": "prod",
    "AZURE_OPENAI_API_KEY": "synthetic-azure-value",
    "AZURE_OPENAI_ENDPOINT": "https://unit-test.invalid",
    "AZURE_OPENAI_DEPLOYMENT_NAME": "test-deployment",
    "AZURE_OPENAI_API_VERSION": "2024-10-21",
    "AGENT_API_KEY": "x" * 32,
}


def completion(data: dict) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "test-chat",
            "object": "chat.completion",
            "created": 123,
            "model": "test-deployment",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": json.dumps(data)},
                }
            ],
            "usage": {"prompt_tokens": 2, "completion_tokens": 5, "total_tokens": 7},
        },
    )


def test_insecure_azure_endpoint_is_rejected(config_root):
    with pytest.raises(ValidationError, match="HTTPS"):
        load_settings(config_root, {**AZURE, "AZURE_OPENAI_ENDPOINT": "http://unit-test.invalid"})


def assert_azure_format(body):
    schema = body["response_format"]["json_schema"]
    assert schema["strict"] is True
    assert schema["schema"]["required"] == ["value"]
    assert schema["schema"]["additionalProperties"] is False
    field = schema["schema"]["properties"]["value"]
    assert field["type"] == "string"
    assert "minLength" not in field
    assert ProbeResult.model_json_schema()["properties"]["value"]["minLength"] == 1
    with pytest.raises(ValidationError):
        ProbeResult.model_validate_json('{"value":""}')


def test_azure_nested_constraints_only_change_provider_schema(config_root):
    class Item(BaseModel):
        pattern: str = Field(max_length=8, pattern=r"^[a-z]+$")
        count: int = Field(ge=1, le=9)

    class Payload(BaseModel):
        items: list[Item] = Field(min_length=1)
        other: Item | None

    model = build_model(load_settings(config_root, AZURE), ProbeModel)
    original = Payload.model_json_schema()
    params = model.get_request_params(response_format=Payload)
    wire = params["response_format"]["json_schema"]["schema"]
    assert "minItems" not in wire["properties"]["items"]
    assert wire["properties"]["items"]["items"]["$ref"] == "#/$defs/Item"
    fields = wire["$defs"]["Item"]["properties"]
    assert fields["pattern"]["type"] == "string"
    assert "pattern" not in fields["pattern"] and "maxLength" not in fields["pattern"]
    assert "minimum" not in fields["count"] and "maximum" not in fields["count"]
    assert Payload.model_json_schema() == original
    with pytest.raises(ValidationError):
        Payload(items=[{"pattern": "123", "count": -1}], other=None)


async def test_direct_azure_run_checks_output_and_redacts_logs(config_root, monkeypatch, caplog):
    # 模拟尚未启动 FastAPI 的独立 Python 进程，避免依赖其他用例的日志配置。
    monkeypatch.setattr(agent_logger, "filters", [])
    monkeypatch.setattr(agent_logger, "handlers", [caplog.handler])
    model = build_model(load_settings(config_root, AZURE), ProbeModel)
    agent = probe_spec().factory(model)
    responses = iter([{"value": ""}, {"unexpected": "private-model-output"}])
    transport = httpx.MockTransport(lambda request: completion(next(responses)))
    async with httpx.AsyncClient(transport=transport) as http:
        model.http_client = http
        for _ in range(2):
            with pytest.raises(RunError):
                await agent.arun("模拟输入")
    assert "private-model-output" not in caplog.text
    assert any(record.name == agent_logger.name for record in caplog.records)


async def test_azure_sdk_sends_deployment_schema_and_retries(config_root, service_logs):
    settings = load_settings(config_root, AZURE)
    model = build_model(settings, ProbeModel)
    assert isinstance(model, AzureOpenAI)
    requests = []
    data = {"value": "模拟响应"}

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                429,
                json={"error": {"message": "retry"}},
                headers={"retry-after-ms": "1"},
            )
        return completion(data)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        result = await probe_spec().factory(model).arun("模型输入")
        assert result.content == ProbeResult(**data)
        assert len(requests) == 2
        [summary] = service_logs("run.finished")
        assert (summary["input_tokens"], summary["output_tokens"]) == (2, 5)
        assert summary["model_calls"] == 1
        assert summary["metered_calls"] == 1
        assert summary["cache_read_tokens"] is summary["reasoning_tokens"] is None
        request = requests[-1]
        assert request.url.path == "/openai/deployments/test-deployment/chat/completions"
        assert request.url.params["api-version"] == AZURE["AZURE_OPENAI_API_VERSION"]
        assert request.headers["api-key"] == AZURE["AZURE_OPENAI_API_KEY"]
        assert request.extensions["timeout"]["read"] == 30
        assert model.get_async_client().max_retries == 2
        body = json.loads(request.content)
        assert body["model"] == "test-deployment"
        assert body["response_format"]["type"] == "json_schema"
        assert "value" in body["response_format"]["json_schema"]["schema"]["properties"]
        assert_azure_format(body)
        assert "仅返回约定的结构。" in body["messages"][0]["content"]
        assert body["temperature"] == 0.2
        assert body["max_tokens"] == 1200


async def test_azure_stream_preserves_json_deltas(config_root, service_logs, caplog):
    caplog.set_level(logging.DEBUG, logger="agent_service")
    model = build_model(load_settings(config_root, AZURE), ProbeModel)
    expected = ProbeResult(value="流式结构化响应分片0123456789")
    content = expected.model_dump_json()
    parts = [content[:12], content[12:22], content[22:]]
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        assert body["stream"] is True
        assert body["response_format"]["type"] == "json_schema"
        frames = []
        for i, part in enumerate(parts):
            delta = {"content": part}
            if i == 0:
                delta["role"] = "assistant"
            finish = "stop" if i == len(parts) - 1 else None
            chunk = {
                "id": "test-stream",
                "object": "chat.completion.chunk",
                "created": 123,
                "model": "test-deployment",
                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
            }
            frames.append(f"data: {json.dumps(chunk)}\n\n")
        chunk["choices"] = []
        chunk["usage"] = {
            "prompt_tokens": 13,
            "completion_tokens": 7,
            "total_tokens": 20,
            "prompt_tokens_details": {"cached_tokens": 0},
            "completion_tokens_details": {"reasoning_tokens": 3},
        }
        frames.append(f"data: {json.dumps(chunk)}\n\n")
        frames.append("data: [DONE]\n\n")
        return httpx.Response(
            200, text="".join(frames), headers={"content-type": "text/event-stream"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        agent = probe_spec().factory(model, streaming=True)
        events = [
            event async for event in agent.arun(input="模型输入", stream=True, stream_events=True)
        ]
    assert [event.content for event in events if event.event == RunEvent.run_content] == parts
    assert events[-1].event == RunEvent.run_completed
    assert ProbeResult.model_validate_json(events[-1].content) == expected
    assert len(requests) == 1
    assert_azure_format(requests[0])
    [summary] = service_logs("run.finished")
    assert (summary["input_tokens"], summary["output_tokens"]) == (13, 7)
    assert summary["model_calls"] == 1 and summary["ttft_ms"] >= 0
    [detail] = service_logs("model.finished")
    assert 0 <= detail["duration_ms"] <= summary["duration_ms"] + 0.1
    for record in (detail, summary):
        assert (record["cache_read_tokens"], record["reasoning_tokens"]) == (0, 3)


@pytest.mark.parametrize("status", [200, 401])
async def test_production_checks_azure_on_startup(config_root, monkeypatch, status):
    calls = []

    async def get(client, url, *, params, headers):
        calls.append(url)
        assert params["api-version"] == "2024-10-21"
        assert headers["api-key"] == AZURE["AZURE_OPENAI_API_KEY"]
        return httpx.Response(status, request=httpx.Request("GET", url), json={})

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    app = create_app(load_settings(config_root, AZURE))
    assert app.docs_url is None
    if status == 200:
        async with app.router.lifespan_context(app):
            assert calls == ["https://unit-test.invalid/openai/models"]
    else:
        with pytest.raises(RuntimeError, match="连通性检查失败"):
            async with app.router.lifespan_context(app):
                pytest.fail("鉴权失败时不能启动生产服务")
