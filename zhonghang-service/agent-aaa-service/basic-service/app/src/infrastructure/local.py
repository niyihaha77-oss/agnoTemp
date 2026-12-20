"""无需网络的教学模型，仅用于跑通简报示例，不具备语言推理能力。"""

import re
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

from agno.models.base import Model
from agno.models.message import Message
from agno.models.response import ModelResponse

from ..schemas import Brief


def extract_brief(text: str) -> Brief:
    parts = [s.strip() for s in re.split(r"[。；;\n]+", text) if s.strip()]
    actions, notes = [], []
    for part in parts:
        match = re.match(r"(?:待办|行动项|TODO)\s*[:：]\s*(.+)", part, re.IGNORECASE)
        if match:
            actions.append(match[1].strip())
        else:
            notes.append(part)
    summary = "。".join(notes or actions) or "暂无可整理内容"
    return Brief(title=summary[:24], summary=summary[:300], actions=actions)


@dataclass
class LocalBriefModel(Model):
    id: str = "local-brief"
    name: str = "Local Brief"
    provider: str = "local"
    supports_native_structured_outputs: bool = True

    def invoke(self, messages: list[Message], **kwargs) -> ModelResponse:
        text = next((m.get_content_string() for m in reversed(messages) if m.role == "user"), "")
        return ModelResponse(role="assistant", content=extract_brief(text).model_dump_json())

    async def ainvoke(self, **kwargs) -> ModelResponse:
        return self.invoke(**kwargs)

    def invoke_stream(self, **kwargs) -> Iterator[ModelResponse]:
        result = self.invoke(**kwargs).content
        for offset in range(0, len(result), 16):
            yield ModelResponse(role="assistant", content=result[offset : offset + 16])

    async def ainvoke_stream(self, **kwargs) -> AsyncIterator[ModelResponse]:
        for chunk in self.invoke_stream(**kwargs):
            yield chunk

    # 本地模型直接生成 Agno 原生响应，无需转换供应商字段。
    def _parse_provider_response(self, response: ModelResponse, **kwargs) -> ModelResponse:
        return response

    def _parse_provider_response_delta(self, response: ModelResponse) -> ModelResponse:
        return response
