"""创建包含完整前后端和部署文件的独立服务副本，只复制源文件和配置样例。"""

import argparse
import json
import re
import shutil
import tempfile
import tomllib
from fnmatch import fnmatchcase
from pathlib import Path

if __package__:
    from . import check_boundaries
else:
    import check_boundaries

ROOT = Path(__file__).resolve().parents[1]
# 文档和钩子逐个列出，避免把本机资料或个人配置带入新项目。
FILES = (
    "AGENTS.md",
    "README.md",
    "README.en.md",
    ".dockerignore",
    ".gitattributes",
    ".gitignore",
    ".codex/hooks.json",
    ".githooks/pre-commit",
    ".github/workflows/boundaries.yml",
    "Dockerfile",
    "compose.yaml",
    "build_.sh",
    "deploy/entrypoint.sh",
    "deploy/nginx.conf",
    "backend/AGENTS.md",
    "backend/README.md",
    "backend/.python-version",
    "backend/pyproject.toml",
    "backend/uv.lock",
    "backend/requirements.txt",
    "backend/app/**/*.py",
    "backend/app/config/*.env.example",
    "backend/app/resources/application.yml",
    "backend/app/resources/application-dev.yml",
    "backend/app/resources/application-test.yml",
    "backend/app/resources/application-prod.yml",
    "backend/app/resources/agent_id.json",
    "backend/app/resources/triage.json",
    "backend/app/prompts/**/*.md",
    "backend/tests/**/*.py",
    "backend/tests/pytest.ini",
    "backend/tests/.coveragerc",
    "frontend/AGENTS.md",
    "frontend/README.md",
    "frontend/.nvmrc",
    "frontend/.env.example",
    "frontend/index.html",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/tsconfig.json",
    "frontend/vite.config.ts",
    "frontend/src/**/*.ts",
    "frontend/src/**/*.tsx",
    "frontend/src/**/*.css",
    "frontend/tests/**/*.ts",
    "frontend/tests/**/*.tsx",
    "frontend/tests/tsconfig.json",
    "tests/README.md",
    "tests/**/*.py",
    "documents/README.md",
    "documents/Agent开发操作手册.md",
    "documents/从零开发文档摘要Agent.md",
    "documents/Docker打包准则.md",
    "examples/triage/*.patch",
    "examples/summary/01-tests.patch",
    "examples/summary/02-implementation.patch",
    "scripts/new_service.py",
    "scripts/check_env.py",
    "scripts/check_boundaries.py",
    "scripts/codex_boundary.py",
    "scripts/docker_archive.py",
)

LOCAL_RESOURCE_NAMES = (
    ".*",
    "*.env*",
    "*.local.*",
    "credentials.*",
    "secret.*",
    "secrets.*",
    "secrets",
    "node_modules",
    "__pycache__",
)


def sources(root: Path) -> list[Path]:
    candidates = set()
    for pattern in FILES:
        files = list(root.glob(pattern))
        if not files:
            raise ValueError(f"缺少模板文件 {pattern}")
        candidates.update(files)
    resources = root / "backend/app/resources"
    for pattern in ("*.json", "*.yaml", "*.yml"):
        candidates.update(resources.rglob(pattern, case_sensitive=True))

    result = []
    for path in sorted(candidates):
        if path.is_relative_to(resources) and any(
            fnmatchcase(part, pattern)
            for part in path.relative_to(resources).parts
            for pattern in LOCAL_RESOURCE_NAMES
        ):
            continue
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError(f"模板包含非本地文件 {path.name}")
        result.append(path)
    return result


def service_guide(path: str, text: str, image: str, name: str) -> str:
    """生成服务自己的交付命令，保留提示词和业务示例的原文。"""
    text = text.replace(f"{image}.tar", f"{name}.tar").replace(f"{image}:latest", f"{name}:latest")
    if path == "README.md":
        start = text.index("### 获取源码\n")
        end = text.index("<details>\n", start)
        setup = """### 获取源码

此目录已包含独立服务的全部源码，可直接启动和构建。首次建库按下方步骤操作。
已有独立仓库时，使用团队提供的地址克隆并跳过初始化。

"""
        text = text[:start] + setup + text[end:]
        text = re.sub(r"(?m)^(```text\n)[^\n/]+/\n", rf"\g<1>{name}/\n", text, count=1)
    if path in {"README.md", "README.en.md", "AGENTS.md"}:
        title = f"{name} 协作规范" if path == "AGENTS.md" else name
        text = f"# {title}\n" + text.split("\n", 1)[1]
    return text


def create_service(slug: str, root: Path = ROOT) -> Path:
    if len(slug) > 40 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", slug):
        raise ValueError("名称应在 40 字符以内，以小写字母开头，单词间可用短横线")
    root = root.resolve()
    services = root / "services"
    name = f"agent-{slug}-service"
    service = services / name
    if services.resolve() != services or services.is_symlink():
        raise ValueError("services 必须是项目内的普通目录")
    if service.exists() or service.is_symlink():
        raise FileExistsError(service)
    files = sources(root)
    problems = check_boundaries.scan(root)
    if not check_boundaries.authorize(problems, f"生成 services/{name}/"):
        raise ValueError("测试越界未获本次许可，未创建服务")
    backend = tomllib.loads((root / "backend/pyproject.toml").read_text(encoding="utf-8"))
    frontend = json.loads((root / "frontend/package.json").read_text(encoding="utf-8"))
    original = backend["project"]["name"]
    agent_id = "zhonghang-starter" if original == "zhonghang-agent-starter" else original
    image = "agno-starter" if original == "zhonghang-agent-starter" else original
    changes = {
        "backend/pyproject.toml": (f'name = "{original}"', f'name = "{name}"'),
        "backend/uv.lock": (f'name = "{original}"', f'name = "{name}"'),
        "backend/app/application.py": (f'id="{agent_id}"', f'id="{name}"'),
        "frontend/package.json": (f'"name": "{frontend["name"]}"', f'"name": "{name}-ui"'),
        "frontend/package-lock.json": (f'"name": "{frontend["name"]}"', f'"name": "{name}-ui"'),
        "build_.sh": (image, name),
    }
    services.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=services) as staging:
        folder = Path(staging) / name
        for file in files:
            relative = file.relative_to(root)
            output = folder / relative
            output.parent.mkdir(exist_ok=True, parents=True)
            path = relative.as_posix()
            edit = changes.get(path)
            guide = path in {"README.md", "README.en.md", "AGENTS.md"} or path.startswith(
                "documents/"
            )
            if edit is None and not guide:
                shutil.copy(file, output)
            else:
                text = file.read_text(encoding="utf-8")
                if guide:
                    text = service_guide(path, text, image, name)
                else:
                    text = text.replace(*edit)
                output.write_text(text, encoding="utf-8", newline="\n")
                shutil.copymode(file, output)
        folder.rename(service)
    return service


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", help="例如 review 或 data-review")
    args = parser.parse_args()
    try:
        path = create_service(args.slug)
    except FileExistsError:
        parser.error("目标服务已存在，未覆盖任何文件")
    except ValueError as exc:
        parser.error(str(exc))
    print(f"已创建 {path}\n进入该目录后运行 docker compose up --build")
