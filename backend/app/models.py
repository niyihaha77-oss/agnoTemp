"""按配置创建 Azure 模型或业务包提供的离线模型。"""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

from agno.models.azure import AzureOpenAI
from agno.models.base import Model
from agno.models.message import Message
from agno.models.response import ModelResponse
from pydantic import BaseModel

from app.core.config import Settings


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


def build_model(settings: Settings, local_type: type[LocalModel]) -> Model:
    if settings.model_provider == "local":
        return local_type()
    return AzureOpenAI(
        id=settings.azure_deployment,
        azure_deployment=settings.azure_deployment,
        azure_endpoint=str(settings.azure_endpoint),
        api_version=settings.azure_api_version,
        api_key=settings.azure_api_key.get_secret_value(),
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        client_params={
            "timeout": settings.model_timeout_seconds,
            "max_retries": settings.model_max_retries,
        },
    )
