import json

import httpx
import pytest
from agno.models.azure import AzureOpenAI
from agno.run.agent import RunEvent
from pydantic import ValidationError

from app.agents.brief import build_brief_agent
from app.agents.triage import build_triage_agent
from app.application import create_app
from app.core.config import load_settings
from app.domain.triage_rules import RULES
from app.infrastructure.local import LocalBriefModel, LocalTriageModel
from app.infrastructure.models import build_model
from app.schemas.brief import Brief
from app.schemas.triage import Triage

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


async def test_azure_sdk_sends_deployment_schema_and_retries(config_root):
    settings = load_settings(config_root, AZURE)
    model = build_model(settings, LocalBriefModel)
    assert isinstance(model, AzureOpenAI)
    requests = []
    data = {"title": "发布", "summary": "已完成", "actions": []}

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                429, json={"error": {"message": "retry"}}, headers={"retry-after-ms": "1"}
            )
        return completion(data)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        result = await build_brief_agent(model).arun("发布已完成")
        assert result.content == Brief(**data)
        assert len(requests) == 2
        request = requests[-1]
        assert request.url.path == "/openai/deployments/test-deployment/chat/completions"
        assert request.url.params["api-version"] == AZURE["AZURE_OPENAI_API_VERSION"]
        assert request.headers["api-key"] == AZURE["AZURE_OPENAI_API_KEY"]
        assert request.extensions["timeout"]["read"] == 30
        assert model.get_async_client().max_retries == 2
        body = json.loads(request.content)
        assert body["model"] == "test-deployment"
        assert body["response_format"]["type"] == "json_schema"
        assert body["temperature"] == 0.2
        assert body["max_tokens"] == 1200


async def test_azure_receives_triage_rules_and_category_enum(config_root):
    model = build_model(load_settings(config_root, AZURE), LocalTriageModel)
    ticket = Triage(
        category="账号访问",
        team="身份与权限组",
        priority="P2",
        summary="登录失败",
        next_steps=["查看认证服务状态"],
    )
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return completion(ticket.model_dump())

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        result = await build_triage_agent(model).arun("登录失败")
    assert result.content == ticket
    (body,) = requests
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["category"]["enum"] == list(RULES)
    prompt = body["messages"][0]["content"]
    for category, rule in RULES.items():
        assert category in prompt and rule.team in prompt and rule.action in prompt


async def test_azure_stream_preserves_json_deltas(config_root):
    model = build_model(load_settings(config_root, AZURE), LocalBriefModel)
    expected = Brief(title="发布", summary="周三发布", actions=["发公告"])
    content = expected.model_dump_json()
    parts = [content[:12], content[12:22], content[22:]]

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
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
        frames.append("data: [DONE]\n\n")
        return httpx.Response(
            200, text="".join(frames), headers={"content-type": "text/event-stream"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        model.http_client = http
        agent = build_brief_agent(model, streaming=True)
        events = [
            event
            async for event in agent.arun(
                input="周三发布。待办：发公告", stream=True, stream_events=True
            )
        ]
    assert [event.content for event in events if event.event == RunEvent.run_content] == parts
    assert events[-1].event == RunEvent.run_completed
    assert Brief.model_validate_json(events[-1].content) == expected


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
