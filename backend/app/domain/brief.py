import re

from app.schemas.brief import Brief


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
