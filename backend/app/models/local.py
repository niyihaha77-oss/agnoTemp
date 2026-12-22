from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

from agno.models.base import Model
from agno.models.message import Message
from agno.models.response import ModelResponse
from pydantic import BaseModel

from app.harness.execution import ObservedModel


@dataclass
class LocalModel(ObservedModel, Model):
    provider: str = "local"
    supports_native_structured_outputs: bool = True

    def render(self, text: str) -> BaseModel:
        raise NotImplementedError

    def invoke(self, messages: list[Message], **kwargs) -> ModelResponse:
        text = next((m.get_content_string() for m in reversed(messages) if m.role == "user"), "")
        return ModelResponse(role="assistant", content=self.render(text).model_dump_json())

    async def ainvoke(self, **kwargs) -> ModelResponse:
        # 与云模型适配一致，每轮单独计时，不估算本地 Token 用量。
        message = kwargs.get("assistant_message")
        if message is None:
            return self.invoke(**kwargs)
        message.metrics.start_timer()
        try:
            return self.invoke(**kwargs)
        finally:
            message.metrics.stop_timer()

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
