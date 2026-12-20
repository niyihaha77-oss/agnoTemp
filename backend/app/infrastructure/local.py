"""无需网络的教学模型，仅用于跑通示例，不具备语言推理能力。"""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

from agno.models.base import Model
from agno.models.message import Message
from agno.models.response import ModelResponse
from pydantic import BaseModel

from app.domain.brief import extract_brief
from app.domain.triage import classify_ticket
from app.schemas.brief import Brief
from app.schemas.triage import Triage


@dataclass
class LocalModel(Model):
    provider: str = "local"
    supports_native_structured_outputs: bool = True

    def render(self, text: str) -> BaseModel:
        raise NotImplementedError

    def invoke(self, messages: list[Message], **kwargs) -> ModelResponse:
        text = next((m.get_content_string() for m in reversed(messages) if m.role == "user"), "")
        return ModelResponse(role="assistant", content=self.render(text).model_dump_json())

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


@dataclass
class LocalBriefModel(LocalModel):
    id: str = "local-brief"
    name: str = "Local Brief"

    def render(self, text: str) -> Brief:
        return extract_brief(text)


@dataclass
class LocalTriageModel(LocalModel):
    id: str = "local-triage"
    name: str = "Local Triage"

    def render(self, text: str) -> Triage:
        return classify_ticket(text)
