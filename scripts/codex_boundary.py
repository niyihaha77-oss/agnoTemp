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
GIT_APPLY = re.compile(r"\bgit(?:\.exe)?[ \t]+apply[ \t]+([^\r\n;|&]+)", re.I)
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
    removed = set()

    def inspect():
        if not target:
            return
        name = relative(cwd, target)
        if updating and not source and name and policy.is_exercise_patch(name):
            # 局部编辑没有完整的差异块。合并新旧文件头，包括无正文的移动与复制。
            current = (policy.ROOT / name).read_text(encoding="utf-8-sig")
            kept = [line for line in current.splitlines() if line not in removed]
            problem = policy.exercise_problem(name, "\n".join(kept + added), partial=True)
        elif added or source or not updating:
            problem = inspect_write(cwd, target, "\n".join(added) + "\n", source)
        else:
            return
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
            removed.clear()
        elif target and line.startswith("+"):
            added.append(line[1:])
        elif target and line.startswith("-"):
            removed.add(line[1:])
    inspect()
    return problems


def shell_problems(cwd: Path, command: str) -> list[str]:
    if "*** Begin Patch" in command:
        return patch_problems(cwd, command)
    problems = []
    for apply in GIT_APPLY.finditer(command):
        args = [arg.strip("\"'") for arg in re.findall(ARG, apply[1])]
        if "--apply" not in args and {"--check", "--stat", "--numstat", "--summary"}.intersection(
            args
        ):
            continue
        for arg in args:
            if not arg.endswith("01-tests.patch"):
                continue
            name = relative(cwd, arg)
            if not name or not policy.is_exercise_patch(name):
                continue
            if any(opt.startswith(("--directory", "-p", "--unsafe-paths")) for opt in args):
                problems.append(f"{name} · 无法按原路径检查，请使用默认 git apply 参数")
                continue
            text = (policy.ROOT / name).read_text(encoding="utf-8-sig")
            if problem := policy.exercise_problem(name, text):
                problems.append(problem)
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
