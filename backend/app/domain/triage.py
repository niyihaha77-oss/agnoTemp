"""离线演示使用的确定性分诊规则。仅给出建议，不创建或派发真实工单。"""

from app.schemas.triage import TEAMS, Category, Triage

KEYWORDS: dict[Category, tuple[str, ...]] = {
    "账号访问": ("登录", "账号", "密码", "验证码", "权限"),
    "支付结算": ("付款", "支付", "发票", "退款", "报销"),
    "系统故障": ("宕机", "崩溃", "白屏", "报错", "不可用"),
}

ACTIONS: dict[Category, str] = {
    "账号访问": "核查统一认证服务状态及近期权限变更。",
    "支付结算": "核对脱敏的业务单号与交易状态，避免重复提交。",
    "系统故障": "按报障时段排查服务告警和近期发布记录。",
    "使用咨询": "确认操作入口和预期结果，提供对应的操作指引。",
}


def classify_ticket(text: str) -> Triage:
    category: Category = next(
        (name for name, words in KEYWORDS.items() if any(word in text for word in words)),
        "使用咨询",
    )
    if any(word in text for word in ("全公司", "全员", "全部用户", "大面积")):
        priority = "P1"
    elif any(
        word in text for word in ("无法", "失败", "超时", "报错", "不可用", "宕机", "崩溃", "白屏")
    ):
        priority = "P2"
    else:
        priority = "P3"
    steps = [ACTIONS[category]]
    if priority == "P1":
        steps.insert(0, "立即通知值班负责人，确认影响范围和恢复时间。")
    return Triage(
        category=category,
        priority=priority,
        team=TEAMS[category],
        summary=" ".join(text.split())[:120],
        next_steps=steps,
    )
