from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from .common import TextRequest

Category = Literal["账号访问", "支付结算", "系统故障", "使用咨询"]
TEAMS: dict[Category, str] = {
    "账号访问": "身份与权限组",
    "支付结算": "财务系统组",
    "系统故障": "平台运维组",
    "使用咨询": "服务台",
}


class TriageRequest(TextRequest):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"text": "全公司用户无法登录审批系统，提示验证码失效。"}]}
    )


class Triage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    category: Category
    priority: Literal["P1", "P2", "P3"]
    team: str
    summary: str
    next_steps: list[str]

    @model_validator(mode="after")
    def validate_decision(self) -> Self:
        if self.team != TEAMS[self.category]:
            raise ValueError("建议处理组与工单分类不匹配")
        if not self.summary or not (1 <= len(self.next_steps) <= 3) or not all(self.next_steps):
            raise ValueError("分诊结果需要摘要和一到三条有效建议")
        return self
