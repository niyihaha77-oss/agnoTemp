from pydantic import BaseModel, ConfigDict, Field, field_validator


class BriefRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(
        min_length=1, max_length=6000, examples=["周三发布。待办：小李补充部署文档。"]
    )
    biz_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    title: str
    summary: str
    actions: list[str]

    @field_validator("title", "summary")
    @classmethod
    def non_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("标题和摘要不能为空")
        return value

    @field_validator("actions")
    @classmethod
    def valid_actions(cls, value: list[str]) -> list[str]:
        if any(not action for action in value):
            raise ValueError("行动项不能为空")
        return value
