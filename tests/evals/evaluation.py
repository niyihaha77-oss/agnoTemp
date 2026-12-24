"""按入口核对人工编写的 JSONL 用例，不从被测实现生成预期结果。"""

import json
import re
from collections.abc import Callable
from pathlib import Path
from statistics import median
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


def evaluate(
    port: int,
    entry_id: str,
    root: Path = Path(__file__).parent,
    *,
    verify_delivery: Callable[[Callable, str, dict], bool | None] | None = None,
) -> None:
    """逐条比对 JSON。项目测试可再用本机请求、用例 ID 和结果核验最终交付。"""
    cases = _cases(root, entry_id)
    request, entries, _ = local_service(port)
    if entry_id not in entries:
        raise RuntimeError(f"未注册入口 {entry_id}")
    path = entries[entry_id]["json_path"]
    not_passed = []
    unverified = 0
    passed_ms = []
    batch_start = perf_counter()
    for case in cases:
        started = perf_counter()
        with request(path, case["input"]) as response:
            result = json.load(response)
        stage = "JSON"
        accepted = same_json(result, case["expected"])
        if accepted and verify_delivery is not None:
            stage = "交付"
            try:
                accepted = verify_delivery(request, case["id"], result)
            except Exception as exc:
                # 使用方的异常可能包含文件内容或私有地址。结果未知时停止，不重发任务。
                raise RuntimeError(f"{case['id']} · 交付检查异常 · {type(exc).__name__}") from None
        finished = perf_counter()
        elapsed = (finished - started) * 1000
        if accepted is True:
            passed_ms.append(elapsed)
            status = "通过"
        else:
            not_passed.append(case["id"])
            status = "失败" if accepted is False else "未验证"
            if accepted is not False:
                unverified += 1
        print(f"{case['id']} · {stage}{status} · {elapsed:.1f} ms")
    scope = "仅 JSON" if verify_delivery is None else "JSON 与交付"
    total_ms = (finished - batch_start) * 1000
    latency = f"{median(passed_ms):.1f} ms" if passed_ms else "无"
    print(
        f"{scope} · 通过 {len(passed_ms)}/{len(cases)} · 失败 {len(not_passed) - unverified}"
        f" · 未验证 {unverified} · 批次 {total_ms:.1f} ms · 通过用例中位数 {latency}"
    )
    if not_passed:
        raise RuntimeError("评测失败 · " + ", ".join(not_passed))
