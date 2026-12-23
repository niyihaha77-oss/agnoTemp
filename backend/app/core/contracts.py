"""跨入口共享的请求、清单与同源路径约束。"""

import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, field_validator

from .config import APP_DIR, StartupError

_RULES = json.loads((APP_DIR / "resources/agent_id.json").read_text(encoding="utf-8"))

EntryKind = Literal["agent", "team", "workflow"]
UserText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
user_text = TypeAdapter(UserText)


class CatalogItem(BaseModel):
    id: str
    kind: EntryKind
    name: str = Field(pattern=r"\S")
    description: str
    json_path: str
    stream_path: str
    protocol: Literal["agui", "events"]


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str
    biz_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")

    # 业务子类为 text 重新声明 Field(description=...) 时仍继承校验与 OpenAPI 输入约束。
    @field_validator("text", mode="before", json_schema_input_type=UserText)
    @classmethod
    def validate_text(cls, value: object) -> str:
        return user_text.validate_python(value)

    def to_agent_input(self) -> str:
        """仅将业务选定的字段映射为用户消息，运行参数由执行器管理。"""
        return self.text


def validate_agent_id(agent_id: str | None) -> None:
    if not isinstance(agent_id, str) or not re.fullmatch(_RULES["pattern"], agent_id):
        raise StartupError(
            "ENTRY_ID_INVALID",
            f"无效的 Agent ID · {agent_id!r}，请使用小写蛇形命名，如 data_review",
        )
    if agent_id in _RULES["reservedNames"] or any(
        part in _RULES["reservedParts"] for part in agent_id.split("_")
    ):
        raise StartupError(
            "ENTRY_ID_INVALID", f"无效的 Agent ID · {agent_id} 使用了保留名称或测试标记"
        )


def validate_agent_route(path: str) -> None:
    # 两端只注册同源固定路径。页面目录和公开健康检查不接收业务请求。
    if not isinstance(path, str) or not re.fullmatch(_RULES["routePattern"], path):
        raise StartupError(
            "ENTRY_ROUTE_CONFLICT",
            "无效的 Agent 路由，请使用独立的同源绝对路径，如 /api/data_review",
        )
