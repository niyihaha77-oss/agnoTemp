from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.domain.triage_rules import RULES

from .common import TextRequest

# 让 OpenAPI 与模型的 JSON Schema 自动包含所有合法分类。
Category = Literal[*RULES]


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
        if self.team != RULES[self.category].team:
            raise ValueError("建议处理组与工单分类不匹配")
        if not self.summary or not (1 <= len(self.next_steps) <= 3) or not all(self.next_steps):
            raise ValueError("分诊结果需要摘要和一到三条有效建议")
        return self
