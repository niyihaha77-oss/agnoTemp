"""从项目配置读取版本要求。只执行版本查询，不安装工具、不读取凭据。"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.core.profile import select_profile
from scripts.docker_archive import check_engine

ROOT = Path(__file__).resolve().parents[1]


def version(command: tuple[str, ...]) -> str:
    if not command:
        return platform.python_version()
    tool, *args = command
    executable = shutil.which("npm.cmd" if tool == "npm" and sys.platform == "win32" else tool)
    if not executable:
        raise ValueError(f"找不到 {tool}")
    try:
        result = subprocess.run(
            [executable, *args],
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("查询超时") from None
    except OSError:
        raise ValueError("无法执行版本查询") from None
    if result.returncode:
        raise ValueError("版本查询失败")
    return result.stdout.strip()


def numbers(text: str) -> tuple[int, ...]:
    match = re.search(r"\b[vV]?(\d+)\.(\d+)\.(\d+)", text)
    if not match:
        raise ValueError("无法识别版本")
    return tuple(map(int, match.groups()))


def check_node(output: str, requirement: str) -> None:
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", output):
        raise ValueError("需要稳定版 Node.js")
    release = numbers(output)
    # package.json 使用多个主版本的 ^x.y.z 并集，按各主版本分别比较。
    for spec in requirement.split("||"):
        if not re.fullmatch(r"\^[1-9]\d*\.\d+\.\d+", spec.strip()):
            raise ValueError("无法识别 engines.node")
        minimum = numbers(spec)
        if release[0] == minimum[0] and release >= minimum:
            return
    raise ValueError(output)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-docker", action="store_true", help="部署时要求引擎与 Compose 可用"
    )
    args = parser.parse_args(argv)
    python = (ROOT / "backend/.python-version").read_text(encoding="utf-8").strip()
    node = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))["engines"][
        "node"
    ]
    checks = [
        ("Git", ("git", "--version"), "安装 Git 2.36 或更高版本"),
        ("uv", ("uv", "--version"), "安装 uv 并加入 PATH"),
        ("Python", (), f"用 uv python install {python} 安装并选用 Python {python}.x"),
        ("Node.js", ("node", "--version"), f"切换到 package.json 要求的 {node}"),
        ("npm", ("npm", "--version"), "检查 Node.js 附带的 npm 和 PATH"),
        (
            "Docker",
            ("docker", "version", "--format", "{{.Server.Version}} {{.Server.Os}}"),
            "启动 Docker 并切换到 Linux 容器",
        ),
        ("Compose", ("docker", "compose", "version", "--short"), "安装 Compose 2.24.0 或更高版本"),
    ]
    failed = False
    try:
        profile = select_profile(os.environ)
    except ValueError as exc:
        print(f"[失败] 环境选择 · {exc}")
        failed = True
    else:
        print(f"[通过] SPRING_PROFILES_ACTIVE={profile}")
    for name, command, hint in checks:
        optional = name in {"Docker", "Compose"} and not args.require_docker
        try:
            output = version(command)
            release = numbers(output)
            display = ".".join(map(str, release))
            if name == "Git" and release < (2, 36, 0):
                raise ValueError(display)
            if name == "Python" and not display.startswith(python + "."):
                raise ValueError(display)
            if name == "Node.js":
                check_node(output, node)
            if name == "Docker":
                server, _, system = output.partition(" ")
                check_engine(server)
                if system != "linux":
                    raise ValueError("未检测到 Linux 引擎")
                display += " linux"
            if name == "Compose" and release < (2, 24, 0):
                raise ValueError(display)
        except ValueError as exc:
            print(f"[{'可选' if optional else '失败'}] {name} · {exc} · {hint}")
            failed |= not optional
        else:
            print(f"[通过] {name} {display}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
