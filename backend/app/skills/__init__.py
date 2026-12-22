"""仅装载组件明确点名的 Agno 技能，不开放文件遍历和脚本执行。"""

import re
from collections.abc import Sequence
from pathlib import Path

from agno.skills import LocalSkills, Skills
from agno.tools.function import Function

ROOT = Path(__file__).resolve().parent


class InstructionSkills(Skills):
    def get_tools(self) -> list[Function]:
        return [tool for tool in super().get_tools() if tool.name == "get_skill_instructions"]

    def get_system_prompt_snippet(self) -> str:
        items = [f"- {s.name}: {s.description}" for s in self.get_all_skills()]
        return "按需调用 get_skill_instructions(skill_name) 读取下列技能。\n" + "\n".join(items)


def load_skills(names: Sequence[str]) -> InstructionSkills | None:
    if not names:
        return None
    if isinstance(names, str) or len(set(names)) != len(names):
        raise ValueError("技能名应为无重复的序列")
    loaders = []
    for name in names:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError("技能名只能使用小写字母、数字和短横线")
        folder = ROOT / name
        path = folder / "SKILL.md"
        if (
            not path.is_file()
            or path.resolve() != path
            or {item.name for item in folder.iterdir()} != {"SKILL.md"}
        ):
            raise ValueError(f"{name} 技能目录只允许包含 SKILL.md")
        loaders.append(LocalSkills(path=str(folder), validate=True))
    skills = InstructionSkills(loaders=loaders)
    if skills.get_skill_names() != list(names):
        raise ValueError("技能加载失败，请核对 SKILL.md")
    return skills
