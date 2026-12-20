import pytest
from agno.agent import Agent
from agno.run.base import RunStatus
from pydantic import ValidationError

from app.agents.triage import build_triage_agent
from app.domain.triage import classify_ticket
from app.infrastructure.local import LocalTriageModel
from app.schemas.triage import Triage, TriageRequest


@pytest.mark.parametrize(
    ("text", "category", "priority", "team"),
    [
        ("全公司用户无法登录审批系统，提示验证码失效。", "账号访问", "P1", "身份与权限组"),
        ("报销付款失败", "支付结算", "P2", "财务系统组"),
        ("打开工作台白屏", "系统故障", "P2", "平台运维组"),
        ("在哪里修改字号？", "使用咨询", "P3", "服务台"),
    ],
)
def test_classification(text, category, priority, team):
    result = classify_ticket(text)
    assert (result.category, result.priority, result.team) == (category, priority, team)
    assert result.summary == text
    assert len(result.next_steps) == (2 if priority == "P1" else 1)


@pytest.mark.parametrize("text", [" ", "", "超" * 6001])
def test_bad_input(text):
    with pytest.raises(ValidationError):
        TriageRequest(text=text)


@pytest.mark.parametrize(
    "change",
    [{"team": "服务台"}, {"priority": "P0"}, {"next_steps": []}, {"next_steps": ["  "]}],
)
def test_reject_unsafe_output(change):
    payload = classify_ticket("无法登录").model_dump()
    with pytest.raises(ValidationError):
        Triage.model_validate({**payload, **change})


async def test_real_agno_triage_returns_validated_result():
    agent = build_triage_agent(LocalTriageModel())
    assert isinstance(agent, Agent)
    assert agent.id == "triage"
    assert agent.telemetry is False
    result = await agent.arun("全员无法登录", user_id="it-test")
    assert result.status == RunStatus.completed
    assert isinstance(result.content, Triage)
    assert result.content == classify_ticket("全员无法登录")
