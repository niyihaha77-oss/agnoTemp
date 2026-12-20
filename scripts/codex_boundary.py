"""Codex PreToolUse · 在补丁或常见直接写入落盘之前检查测试边界。"""

import json
import re
import sys
from pathlib import Path

if __package__:
    from . import check_boundaries as policy
else:
    import check_boundaries as policy

HEADER = re.compile(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+)$")
# 只解析字面量目标，绝不运行传入的命令，也不将命令或代码写入日志。
ARG = r"""(?:"[^"\r\n]+"|'[^'\r\n]+'|[^\s|;()<>,"']+)"""
WRITE = re.compile(
    rf"(?:\b(?:Set-Content|Add-Content|Out-File|New-Item|tee|touch)\s+"
    rf"(?:(?:-LiteralPath|-Path|-FilePath|-a)\s+)?|>>?\s*|"
    rf"\b(?:WriteAllText|WriteAllLines|AppendAllText)\s*\(\s*)(?P<path>{ARG})",
    re.I,
)
PATH_WRITE = re.compile(rf"\bPath\(\s*(?P<path>{ARG})\s*\)\.write_(?:text|bytes)\s*\(", re.I)
TRANSFER = re.compile(
    rf"\b(?:cp|mv|Copy-Item|Move-Item)\s+(?:(?:-LiteralPath|-Path|-r|-R)\s+)?"
    rf"(?P<src>{ARG})\s+(?:-Destination\s+)?(?P<path>{ARG})",
    re.I,
)


def relative(cwd: Path, raw: str) -> str | None:
    raw = raw.strip().strip("\"'").replace("\\", "/")
    path = (cwd / raw).resolve()
    if not path.is_relative_to(policy.ROOT):
        return None
    return path.relative_to(policy.ROOT).as_posix()


def inspect_write(cwd: Path, target: str, content: str, source: str = "") -> str | None:
    name = relative(cwd, target)
    if not name or policy.is_test_root(name + "/"):
        return None
    if source:
        origin = relative(cwd, source)
        if origin and policy.is_test_root(origin + "/"):
            return f"{origin} → {name} · 将测试移出测试目录"
    return policy.violation(name, content)


def patch_problems(cwd: Path, command: str) -> list[str]:
    problems = []
    target = source = ""
    updating = False
    added = []
    removed_targets = set()

    def inspect():
        if target and (added or source or removed_targets):
            name = relative(cwd, target)
            content = "\n".join(added)
            if updating and not source and name and policy.is_exercise_patch(name):
                # 局部修改通常不重复补丁的目标行。保留未删除的目标，再检查新增内容。
                current = (policy.ROOT / name).read_text(encoding="utf-8-sig")
                kept = [
                    line
                    for line in current.splitlines()
                    if line.startswith("+++ ") and line not in removed_targets
                ]
                content = "\n".join(kept + added)
            problem = inspect_write(cwd, target, content, source)
            if problem:
                problems.append(problem)

    for line in command.splitlines():
        if header := HEADER.match(line):
            operation, name = header.groups()
            if operation == "Move to":
                source, target = target, name
                continue
            inspect()
            target = "" if operation == "Delete File" else name
            updating = operation == "Update File"
            source, added = "", []
            removed_targets.clear()
        elif target and line.startswith("+"):
            added.append(line[1:])
        elif target and line.startswith("-+++ "):
            removed_targets.add(line[1:])
    inspect()
    return problems


def shell_problems(cwd: Path, command: str) -> list[str]:
    if "*** Begin Patch" in command:
        return patch_problems(cwd, command)
    problems = []
    for transfer in TRANSFER.finditer(command):
        if problem := inspect_write(cwd, transfer["path"], "", transfer["src"]):
            problems.append(problem)
    # 除 here-doc 之外，还识别 echo / -Value 等形式的单行代码。
    fragments = "\n".join(re.split(r"""['"\r\n]""", command))
    for pattern in (WRITE, PATH_WRITE):
        for write in pattern.finditer(command):
            path = write["path"]
            issue = inspect_write(cwd, path, command) or inspect_write(cwd, path, fragments)
            if issue:
                problems.append(issue)
    return list(dict.fromkeys(problems))


def decision(event: dict) -> dict:
    if event["hook_event_name"] != "PreToolUse":
        raise ValueError("无效事件")
    command = event["tool_input"]["command"]
    cwd = Path(event["cwd"])
    handlers = {"apply_patch": patch_problems, "Bash": shell_problems}
    problems = handlers[event["tool_name"]](cwd, command)
    if policy.authorize(problems, "写入或移动项目文件"):
        # 不覆盖 Codex 自身的权限判定。
        return {}
    return deny("未获得本次越界许可，请改用对应测试目录。\n" + "\n".join(problems))


def deny(message: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": message,
        }
    }


if __name__ == "__main__":
    try:
        result = decision(json.load(sys.stdin))
    except Exception as error:
        result = deny(f"测试边界检查失败，已阻止写入 · {type(error).__name__}")
    print(json.dumps(result))
