from agno.models.azure import AzureOpenAI
from pydantic import BaseModel

from app.harness.execution import ObservedModel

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


class StructuredAzureOpenAI(ObservedModel, AzureOpenAI):
    """普通与流式请求共用供应商适配，不修改 API 文档或本地输出契约。"""

    def get_request_params(self, response_format=None, **kwargs):
        params = super().get_request_params(response_format=response_format, **kwargs)
        if isinstance(response_format, type) and issubclass(response_format, BaseModel):
            output = params["response_format"]["json_schema"]
            output["schema"] = _azure_schema(output["schema"])
        return params
