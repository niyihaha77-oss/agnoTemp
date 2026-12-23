"""按入口核对人工编写的 JSONL 用例，不从被测实现生成预期结果。"""

import json
import re
from pathlib import Path
from time import perf_counter

from tests.integration.smoke import local_service, same_json


def _cases(root: Path, entry_id: str) -> list[dict]:
    rules_path = Path(__file__).resolve().parents[2] / "backend/app/resources/agent_id.json"
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    if (
        not re.fullmatch(rules["pattern"], entry_id)
        or entry_id in rules["reservedNames"]
        or any(part in rules["reservedParts"] for part in entry_id.split("_"))
    ):
        raise RuntimeError("入口 ID 无效")
    path = root / f"{entry_id}.jsonl"
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"请先提供 tests/evals/{path.name}")
    rows = []
    ids = set()
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            raise RuntimeError(f"{path.name} 第 {number} 行不是有效 JSON") from None
        if (
            not isinstance(row, dict)
            or row.keys() != {"id", "input", "expected"}
            or not isinstance(row["id"], str)
            or not re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", row["id"])
            or row["id"] in ids
            or not isinstance(row["input"], dict)
            or not isinstance(row["expected"], dict)
        ):
            raise RuntimeError(f"{path.name} 第 {number} 行字段无效或 ID 重复")
        ids.add(row["id"])
        rows.append(row)
    if not rows:
        raise RuntimeError(f"{path.name} 缺少评测用例")
    return rows


def evaluate(port: int, entry_id: str, root: Path = Path(__file__).parent) -> None:
    cases = _cases(root, entry_id)
    request, entries, _ = local_service(port)
    if entry_id not in entries:
        raise RuntimeError(f"未注册入口 {entry_id}")
    path = entries[entry_id]["json_path"]
    failed = []
    for case in cases:
        started = perf_counter()
        with request(path, case["input"]) as response:
            result = json.load(response)
        elapsed = (perf_counter() - started) * 1000
        ok = same_json(result, case["expected"])
        if not ok:
            failed.append(case["id"])
        print(f"{case['id']} · {'通过' if ok else '失败'} · {elapsed:.1f} ms")
    if failed:
        raise RuntimeError("评测失败 · " + ", ".join(failed))
