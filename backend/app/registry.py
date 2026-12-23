"""显式发布平台入口，组件内部的成员和步骤不自动注册。"""

from dataclasses import dataclass

from pydantic import BaseModel

from app.agents.factory import AgentSpec
from app.agents.runner import ValidatedAgent, ValidatedStreamAgent
from app.core.config import Settings, StartupError
from app.core.contracts import (
    CatalogItem,
    EntryKind,
    TextRequest,
    validate_agent_id,
    validate_agent_route,
)
from app.models import build_model
from app.teams import TeamSpec, ValidatedStreamTeam, ValidatedTeam
from app.workflows import ValidatedWorkflow, WorkflowSpec

type Definition = AgentSpec | TeamSpec | WorkflowSpec

# 只登记允许从平台直接调用的入口。
ENTRIES: tuple[Definition, ...] = ()


@dataclass(frozen=True)
class Entry:
    spec: Definition
    kind: EntryKind
    component: ValidatedAgent | ValidatedTeam | ValidatedWorkflow
    streaming: ValidatedStreamAgent | ValidatedStreamTeam | None
    json_path: str
    agui_prefix: str | None

    @property
    def stream_path(self) -> str:
        return f"{self.json_path}/events" if self.kind == "workflow" else f"{self.agui_prefix}/agui"

    def catalog_item(self) -> CatalogItem:
        return CatalogItem(
            id=self.component.id,
            kind=self.kind,
            name=self.component.name or self.component.id,
            description=self.spec.description,
            json_path=self.json_path,
            stream_path=self.stream_path,
            protocol="events" if self.kind == "workflow" else "agui",
        )


def _assemble(spec: Definition, settings: Settings) -> Entry:
    if isinstance(spec, WorkflowSpec):
        flow = spec.factory(settings)
        if not isinstance(flow, ValidatedWorkflow):
            raise ValueError("工作流请使用 ValidatedWorkflow 校验结果")
        flow.validate_public_steps()
        path = f"/api/{flow.id}" if spec.json_path is None else spec.json_path
        return Entry(spec, "workflow", flow, None, path, None)
    if isinstance(spec, AgentSpec):
        kind = "agent"
        context = build_model(settings, spec.local_type)
        normal_type, stream_type = ValidatedAgent, ValidatedStreamAgent
    elif isinstance(spec, TeamSpec):
        kind = "team"
        context = settings
        normal_type, stream_type = ValidatedTeam, ValidatedStreamTeam
    else:
        raise ValueError("未知的入口类型")
    component = spec.factory(context)
    stream = spec.factory(context, streaming=True)
    if stream.id != component.id or stream.output_schema is not component.output_schema:
        raise StartupError(
            "ENTRY_OUTPUT_INVALID", f"{component.id} 的普通与流式入口必须使用相同的 ID 和输出类型"
        )
    if not (
        isinstance(component, normal_type)
        and component.parse_response
        and isinstance(stream, stream_type)
        and not stream.parse_response
    ):
        raise ValueError(f"{component.id} 请用 build_structured_{kind} 装配两种输出校验入口")
    path = f"/api/{component.id}"
    return Entry(
        spec,
        kind,
        component,
        stream,
        path if spec.json_path is None else spec.json_path,
        path if spec.agui_prefix is None else spec.agui_prefix,
    )


def _object_output(schema: type[BaseModel]) -> bool:
    # 递归模型的根节点可能引用对象，也可能引用数组。只解析根引用，不展开递归字段。
    document = schema.model_json_schema(mode="serialization")
    root = document
    seen = set()
    while "$ref" in root:
        ref = root["$ref"]
        if not ref.startswith("#/$defs/") or ref in seen:
            return False
        seen.add(ref)
        root = document.get("$defs", {}).get(ref.removeprefix("#/$defs/"), {})
    return root.get("type") == "object"


def build_registry(settings: Settings) -> list[Entry]:
    result = []
    ids = set()
    routes = set()
    for spec in ENTRIES:
        entry = _assemble(spec, settings)
        component = entry.component
        validate_agent_id(component.id)
        if component.id in ids:
            raise StartupError("ENTRY_DUPLICATE_ID", f"重复的入口 ID · {component.id}")
        ids.add(component.id)
        request = spec.request
        if not isinstance(request, type) or not issubclass(request, TextRequest):
            raise ValueError(f"{component.id} 的 JSON 请求类型必须继承 TextRequest")
        if (
            request.model_fields.keys() - TextRequest.model_fields.keys()
            and request.to_agent_input is TextRequest.to_agent_input
        ):
            raise StartupError(
                "ENTRY_INPUT_MAPPING_MISSING",
                f"{component.id} 新增请求字段后请实现 to_agent_input() 映射",
            )
        schema = component.output_schema
        if not isinstance(schema, type) or not issubclass(schema, BaseModel):
            raise StartupError("ENTRY_OUTPUT_INVALID", f"{component.id} 需要 Pydantic 输出类型")
        if not _object_output(schema):
            raise StartupError("ENTRY_OUTPUT_INVALID", f"{component.id} 的输出必须是 JSON 对象")
        paths = [entry.json_path, entry.stream_path]
        if entry.agui_prefix is not None:
            paths.append(f"{entry.agui_prefix}/status")
        for route in paths:
            validate_agent_route(route)
            if route in routes:
                raise StartupError("ENTRY_ROUTE_CONFLICT", f"重复的入口路由 · {route}")
            routes.add(route)
        result.append(entry)
    return result
