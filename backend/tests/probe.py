"""只在测试进程中注册的协议探针。"""

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from app.agents.factory import AgentSpec, build_structured_agent
from app.core.contracts import TextRequest
from app.models import LocalModel


class ProbeRequest(TextRequest):
    pass


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: str = Field(min_length=1)


@dataclass
class ProbeModel(LocalModel):
    id: str = "probe-model"
    name: str = "Probe Model"

    def render(self, text: str) -> ProbeResult:
        return ProbeResult(value=text)


def probe_spec(agent_id: str = "probe", *, schema: type[BaseModel] = ProbeResult) -> AgentSpec:
    def factory(model, *, streaming=False):
        return build_structured_agent(
            model,
            agent_id=agent_id,
            name="协议探针",
            output_schema=schema,
            streaming=streaming,
            instructions="仅返回约定的结构。",
        )

    return AgentSpec(factory, ProbeModel, ProbeRequest, "验证调用协议")
