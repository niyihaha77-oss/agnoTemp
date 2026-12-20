"""离线演示使用的确定性分诊规则。仅给出建议，不创建或派发真实工单。"""

from app.schemas.triage import Triage

from .triage_rules import RULES


def classify_ticket(text: str) -> Triage:
    category, rule = next(
        (name, rule)
        for name, rule in RULES.items()
        if not rule.keywords or any(word in text for word in rule.keywords)
    )
    if any(word in text for word in ("全公司", "全员", "全部用户", "大面积")):
        priority = "P1"
    elif any(
        word in text for word in ("无法", "失败", "超时", "报错", "不可用", "宕机", "崩溃", "白屏")
    ):
        priority = "P2"
    else:
        priority = "P3"
    steps = [rule.action]
    if priority == "P1":
        steps.insert(0, "立即通知值班负责人，确认影响范围和恢复时间。")
    return Triage(
        category=category,
        priority=priority,
        team=rule.team,
        summary=" ".join(text.split())[:120],
        next_steps=steps,
    )
