"""按配置创建离线模型、Azure OpenAI 或兼容 Chat Completions 的模型。"""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

from agno.models.azure import AzureOpenAI
from agno.models.base import Model
from agno.models.message import Message
from agno.models.openai import OpenAILike
from agno.models.response import ModelResponse
from pydantic import BaseModel

from app.core.config import Settings

# Azure 严格结构化输出不接受这些校验关键字，返回值仍按原始 Pydantic 模型校验。
_LOCAL_CONSTRAINTS = frozenset(
    "minLength maxLength pattern format minimum maximum exclusiveMinimum exclusiveMaximum "
    "multipleOf minProperties maxProperties propertyNames unevaluatedProperties "
    "minItems maxItems uniqueItems contains minContains maxContains unevaluatedItems".split()
)


def _azure_schema(schema: dict) -> dict:
    """只处理 Schema 节点，保留名称恰好为 pattern 等关键字的业务字段。"""
    result = {key: value for key, value in schema.items() if key not in _LOCAL_CONSTRAINTS}
    for key in ("properties", "$defs"):
        if key in schema:
            result[key] = {name: _azure_schema(child) for name, child in schema[key].items()}
    if isinstance(schema.get("items"), dict):
        result["items"] = _azure_schema(schema["items"])
    if "anyOf" in schema:
        result["anyOf"] = [_azure_schema(child) for child in schema["anyOf"]]
    return result


class StructuredAzureOpenAI(AzureOpenAI):
    """普通与流式请求共用供应商适配，不修改 API 文档或本地输出契约。"""

    def get_request_params(self, response_format=None, **kwargs):
        params = super().get_request_params(response_format=response_format, **kwargs)
        if isinstance(response_format, type) and issubclass(response_format, BaseModel):
            output = params["response_format"]["json_schema"]
            output["schema"] = _azure_schema(output["schema"])
        return params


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
    client_params = {
        "timeout": settings.model_timeout_seconds,
        "max_retries": settings.model_max_retries,
    }
    if settings.model_provider == "openai":
        return OpenAILike(
            id=settings.openai_model,
            base_url=str(settings.openai_base_url),
            api_key=settings.openai_api_key.get_secret_value(),
            # 兼容模型未必支持严格 Schema。Agno 将字段说明加入系统消息并请求 JSON 对象。
            supports_native_structured_outputs=False,
            temperature=settings.temperature,
            max_tokens=settings.max_tokens,
            client_params=client_params,
        )
    return StructuredAzureOpenAI(
        id=settings.azure_deployment,
        strict_output=True,
        azure_deployment=settings.azure_deployment,
        azure_endpoint=str(settings.azure_endpoint),
        api_version=settings.azure_api_version,
        api_key=settings.azure_api_key.get_secret_value(),
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        client_params=client_params,
    )
