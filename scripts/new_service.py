"""从仓库中的基线服务创建可单独启动的开发副本。只复制源码和样例配置。"""

import argparse
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ROOT / "zhonghang-service"
TEMPLATE = SERVICES / "agent-aaa-service"
# 不递归复制项目目录，避免带入 .env、虚拟环境、日志和本机归档。
FILES = (
    "Dockerfile",
    ".dockerignore",
    "build_.sh",
    "entrypoint.sh",
    "basic-service/.python-version",
    "basic-service/pyproject.toml",
    "basic-service/uv.lock",
    "basic-service/requirements.txt",
    "basic-service/app/main.py",
    "basic-service/app/src/**/*.py",
    "basic-service/app/config/*.env.example",
    "basic-service/app/resources/application*.yml",
    "basic-service/app/prompts/**/*.md",
    "basic-service/tests/**/*.py",
    "web/app/**/*.html",
    "web/app/**/*.css",
    "web/app/**/*.js",
    "web/nginx/nginx.conf",
)


def create_service(slug: str) -> Path:
    if len(slug) > 40 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", slug):
        raise ValueError("名称应在 40 字符以内，以小写字母开头，单词间可用短横线")
    service = SERVICES / f"agent-{slug}-service"
    sources = [file for pattern in FILES for file in TEMPLATE.glob(pattern)]
    for file in sources:
        if file.is_symlink() or not file.resolve().is_relative_to(TEMPLATE):
            raise ValueError(f"模板包含非本地文件 {file.name}")
    service.mkdir(exist_ok=False)
    for file in sources:
        target = service / file.relative_to(TEMPLATE)
        target.parent.mkdir(parents=True, exist_ok=True)
        if file.name == "build_.sh":
            text = file.read_text(encoding="utf-8").replace(TEMPLATE.name, service.name)
        elif file.name in {"pyproject.toml", "uv.lock"}:
            text = file.read_text(encoding="utf-8").replace("zhonghang-agent-starter", service.name)
        elif file.name == "application.py":
            text = file.read_text(encoding="utf-8").replace("zhonghang-starter", service.name)
        else:
            shutil.copy(file, target)
            continue
        target.write_text(text, encoding="utf-8", newline="\n")
        if target.suffix == ".sh":
            shutil.copymode(file, target)
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    compose = compose.replace(f"./zhonghang-service/{TEMPLATE.name}", ".")
    (service / "compose.yaml").write_text(compose, encoding="utf-8", newline="\n")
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
