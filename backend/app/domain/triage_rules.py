"""工单分类按文件顺序匹配。唯一的兜底规则放在末尾。"""

import json
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, TypeAdapter

from app.core.config import APP_DIR

Text = Annotated[str, StringConstraints(pattern=r"^\S(?:.*\S)?$")]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    team: Text
    keywords: list[Text]
    action: Text


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("工单规则存在重复分类或字段")
    return result


def parse_rules(text: str) -> dict[str, Rule]:
    data = json.loads(text, object_pairs_hook=_unique_keys)
    rules = TypeAdapter(dict[Text, Rule]).validate_python(data)
    defaults = [name for name, rule in rules.items() if not rule.keywords]
    if not rules or defaults != [next(reversed(rules))]:
        raise ValueError("仅最后一个工单分类可以且必须使用空关键词列表")
    return rules


RULES = parse_rules((APP_DIR / "resources/triage.json").read_text(encoding="utf-8"))
