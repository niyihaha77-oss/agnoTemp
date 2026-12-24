"""用隔离配置验证 OpenAI 兼容的 Chat Completions 协议。"""

import json
import logging
from shutil import copytree

import httpx
import pytest
import yaml
from agno.run.agent import RunEvent
from probe import ProbeModel, ProbeResult, probe_spec
from pydantic import ValidationError

from app.application import create_app
from app.core.config import load_settings
from app.harness.execution import RunError
from app.models import build_model

COMPATIBLE = {
    "base_url": "https://unit-test.invalid/compatible-mode/v1/",
    "model": "chat-model",
    "api_key": "synthetic-compatible-value",
}


@pytest.fixture
def compatible_config(config_root, tmp_path):
    copytree(config_root / "resources", tmp_path / "resources")
    folder = tmp_path / "config"
    folder.mkdir()

    def load(options=COMPATIBLE, **env):
        profile = env.get("SPRING_PROFILES_ACTIVE", "dev")
        (folder / f"{profile}.openai.local.yml").write_text(
            yaml.safe_dump(options), encoding="utf-8"
        )
        return load_settings(tmp_path, env)

    return load


@pytest.mark.parametrize("field", ["api_key", "model", "base_url"])
def test_compatible_requires_explicit_settings(compatible_config, field):
    with pytest.raises(ValidationError, match=field) as info:
        compatible_config(
            {**COMPATIBLE, field: " "},
            DASHSCOPE_API_KEY="unrelated",
            OPENAI_API_KEY="other",
        )
    assert COMPATIBLE["api_key"] not in str(info.value)


@pytest.mark.parametrize(
    "url",
    [
        "http://unit-test.invalid/v1",
        "https://user:password@unit-test.invalid/v1",
        "https://unit-test.invalid/v1?key=private",
        "https://unit-test.invalid/v1#fragment",
        "https://unit-test.invalid/v1/chat/completions/",
    ],
)
def test_compatible_rejects_unsafe_or_complete_urls(compatible_config, url):
    with pytest.raises(ValidationError, match="base_url"):
        compatible_config({**COMPATIBLE, "base_url": url})


def test_compatible_needs_a_separate_service_token(compatible_config):
    with pytest.raises(ValidationError, match="AGENT_API_KEY"):
        compatible_config(AGENT_API_KEY=COMPATIBLE["api_key"])


async def test_compatible_health_does_not_call_the_provider(compatible_config, monkeypatch):
    async def unexpected(*args, **kwargs):
        pytest.fail("开发环境禁止启动探测")

    monkeypatch.setattr(httpx.AsyncClient, "get", unexpected)
    settings = compatible_config()
    assert COMPATIBLE["api_key"] not in repr(settings) + settings.model_dump_json()
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        health = await client.request("GET", "/api/health")
        assert health.json() == {
            "status": "ok",
            "provider": "openai",
            "profile": "dev",
            "auth_required": False,
        }


@pytest.mark.parametrize("status", [200, 401])
async def test_compatible_production_probes_models(
    compatible_config, monkeypatch, status, service_logs
):
    env = {"SPRING_PROFILES_ACTIVE": "prod"}
    with pytest.raises(ValidationError, match="AGENT_API_KEY"):
        compatible_config(**env)
    calls = []

    async def get(client, url, *, headers, params=None):
        calls.append(url)
        assert not params
        assert headers == {"Authorization": f"Bearer {COMPATIBLE['api_key']}"}
        return httpx.Response(status, request=httpx.Request("GET", url), json={"data": []})

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    app = create_app(compatible_config(**env, AGENT_API_KEY="x" * 32))
    assert app.docs_url is None
    if status == 200:
        async with app.router.lifespan_context(app):
            pass
    else:
        with pytest.raises(RuntimeError, match="连通性检查失败"):
            async with app.router.lifespan_context(app):
                pytest.fail("鉴权失败时不能启动生产服务")
    assert calls == [COMPATIBLE["base_url"] + "models"]
    if status == 401:
        [failed] = service_logs("service.start_failed")
        assert failed["error_code"] == "MODEL_PROBE_FAILED"
        assert failed["level"] == "ERROR"
        assert not service_logs("service.ready")
    else:
        assert service_logs("service.ready")[0]["provider"] == "openai"


@pytest.mark.parametrize(
    ("streaming", "usage"),
    [
        (False, (11, 4, 5, 2)),
        (False, (7, None, 0, None)),
        (False, (0, 0, None, None)),
        (True, None),
    ],
)
async def test_compatible_chat_sdk(compatible_config, streaming, usage, service_logs, caplog):
    caplog.set_level(logging.DEBUG, logger="agent_service")
    model = build_model(compatible_config(), ProbeModel)
    requests = []
    expected = ProbeResult(value="结构化分片")
    content = expected.model_dump_json()
    parts = [content[:10], content[10:]]

    def respond(request):
        requests.append(request)
        base = {"id": "chat", "model": "chat-model", "created": 123}
        if not streaming:
            message = {"role": "assistant", "content": content}
            choice = {"index": 0, "message": message, "finish_reason": "stop"}
            inputs, outputs, cached, reasoning = usage
            base["usage"] = {
                "prompt_tokens": inputs,
                "completion_tokens": outputs,
                "total_tokens": (inputs or 0) + (outputs or 0),
                "prompt_tokens_details": {"cached_tokens": cached},
                "completion_tokens_details": {"reasoning_tokens": reasoning},
            }
            return httpx.Response(
                200, json={**base, "object": "chat.completion", "choices": [choice]}
            )
        frames = []
        for i, part in enumerate(parts):
            delta = {"content": part}
            choice = {
                "index": 0,
                "delta": delta,
                "finish_reason": "stop" if i else None,
            }
            chunk = {**base, "object": "chat.completion.chunk", "choices": [choice]}
            frames.append(f"data: {json.dumps(chunk)}\n\n")
        return httpx.Response(
            200,
            text="".join(frames) + "data: [DONE]\n\n",
            headers={"content-type": "text/event-stream"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        agent = probe_spec().factory(model, streaming=streaming)
        if streaming:
            events = [
                event async for event in agent.arun(input="输入", stream=True, stream_events=True)
            ]
            assert [e.content for e in events if e.event == RunEvent.run_content] == parts
            assert events[-1].event == RunEvent.run_completed
            assert ProbeResult.model_validate_json(events[-1].content) == expected
        else:
            assert (await agent.arun("输入")).content == expected
        assert model.get_async_client().max_retries == 2
    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == COMPATIBLE["base_url"] + "chat/completions"
    assert request.headers["authorization"] == f"Bearer {COMPATIBLE['api_key']}"
    assert "api-key" not in request.headers
    assert request.extensions["timeout"]["read"] == 30
    body = json.loads(request.content)
    assert body["model"] == COMPATIBLE["model"]
    assert body.get("stream", False) is streaming
    assert body["response_format"] == {"type": "json_object"}
    system = body["messages"][0]
    assert system["role"] == "system"
    assert "json" in system["content"].lower() and "value" in system["content"]
    assert body["temperature"] == 0.2
    assert body["max_tokens"] == 1200
    [summary] = service_logs("run.finished")
    [detail] = service_logs("model.finished")
    assert summary["model_calls"] == 1
    assert summary["metered_calls"] == int(usage is not None and None not in usage[:2])
    for record in (detail, summary):
        values = tuple(
            record[key]
            for key in ("input_tokens", "output_tokens", "cache_read_tokens", "reasoning_tokens")
        )
        assert values == (usage or (None,) * 4)


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (200, "OUTPUT_VALIDATION_FAILED"),
        (401, "MODEL_AUTH_FAILED"),
        (429, "MODEL_RATE_LIMITED"),
    ],
)
async def test_compatible_rejects_invalid_results_and_redacts_logs(
    compatible_config, caplog, status, code, service_logs
):
    caplog.set_level(logging.DEBUG, logger="openai")
    model = build_model(compatible_config(), ProbeModel)
    private = "private-response"

    def respond(request):
        if status != 200:
            return httpx.Response(status, json={"error": {"message": private}})
        message = {"role": "assistant", "content": json.dumps({"wrong": private})}
        return httpx.Response(
            200,
            json={
                "id": "chat",
                "object": "chat.completion",
                "created": 123,
                "model": "chat-model",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        with pytest.raises(RunError) as info:
            await probe_spec().factory(model).arun("private-sdk-input")
    assert "private-sdk-input" not in caplog.text
    assert private not in str(info.value) + caplog.text
    assert COMPATIBLE["api_key"] not in str(info.value) + caplog.text
    [summary] = service_logs("run.finished")
    assert summary["outcome"] == "error" and summary["error_code"] == code
