import json

import pytest
from agno.agent import Agent
from agno.run.base import RunStatus
from pydantic import ValidationError

from app.agents.triage import build_triage_agent
from app.core.config import APP_DIR
from app.domain.triage import classify_ticket
from app.domain.triage_rules import parse_rules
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


def test_rules_reach_schema_local_model_and_prompt():
    rules = json.loads((APP_DIR / "resources/triage.json").read_text(encoding="utf-8"))
    assert Triage.model_json_schema()["properties"]["category"]["enum"] == list(rules)
    prompt = build_triage_agent(LocalTriageModel()).instructions
    for category, rule in rules.items():
        assert category in prompt and rule["team"] in prompt and rule["action"] in prompt
        for keyword in rule["keywords"] or ["如何更换字号？"]:
            decision = classify_ticket(keyword)
            assert decision.category == category and decision.team == rule["team"]
            assert decision.next_steps[-1] == rule["action"]
        assert all(keyword in prompt for keyword in rule["keywords"])
    assert classify_ticket("报销系统登录失败").category == "账号访问"


@pytest.mark.parametrize(
    "change",
    [{"category": "不存在"}, {"category": "使用咨询", "team": "身份与权限组"}],
)
def test_classification_must_belong_to_rule_table(change):
    with pytest.raises(ValidationError):
        Triage.model_validate({**classify_ticket("无法登录").model_dump(), **change})


def test_rules_reject_ambiguous_defaults_duplicate_keys_and_invalid_values():
    fallback = {"team": "服务台", "keywords": [], "action": "确认操作入口"}
    rule = {**fallback, "keywords": ["登录"]}
    for data in (
        {},
        {"登录": rule},
        {"其他": fallback, "登录": rule},
        {"其他": fallback, "咨询": fallback},
        {"其他": {**fallback, "team": " "}},
        {"其他": {**fallback, "action": ""}},
        {"其他": {**fallback, "extra": True}},
        {"登录": {**rule, "keywords": [""]}, "其他": fallback},
    ):
        with pytest.raises(ValueError):
            parse_rules(json.dumps(data))
    with pytest.raises(ValueError, match="重复"):
        parse_rules('{"其他": {}, "其他": {}}')
