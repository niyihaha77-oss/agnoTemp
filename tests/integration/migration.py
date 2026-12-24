"""对照迁移前后的稳定资源和 multipart 声明。仅从本机 local 服务读取。"""

import hashlib
import json
import re
from urllib.error import HTTPError

from scripts.check_boundaries import ROOT

from .smoke import local_service


def upload_forms(document: dict) -> dict:
    """只取文件表单契约，解析 FastAPI 为请求体生成的本地引用。"""
    forms = {}
    schemas = document.get("components", {}).get("schemas", {})
    for path, operations in document["paths"].items():
        for method in ("post", "put", "patch"):
            body = operations.get(method, {}).get("requestBody", {})
            content = body.get("content", {}).get("multipart/form-data")
            if content is None:
                continue
            schema = content["schema"]
            if "$ref" in schema:
                schema = schemas[schema["$ref"].removeprefix("#/components/schemas/")]
            forms[method + " " + path] = [body.get("required", False), schema]
    if not forms:
        raise RuntimeError("未发现 multipart 接口，请检查当前版本的路由和 OpenAPI")
    return forms


def fingerprint(request, paths: list[str], uploads: bool) -> dict:
    records = {}
    for index, path in enumerate(paths, 1):
        if not path.startswith("/") or path.startswith("//") or "?" in path or "#" in path:
            raise RuntimeError(f"第 {index} 项只允许本机固定路径，不能包含查询参数或片段")
        try:
            response = request(path)
        except HTTPError as exc:
            exc.close()
            raise RuntimeError(f"第 {index} 项返回 HTTP {exc.code}，请核对路径与挂载") from None
        with response:
            if response.status != 200:
                raise RuntimeError(f"第 {index} 项没有返回完整资源")
            digest = hashlib.sha256()
            length = 0
            while chunk := response.read(64 * 1024):
                digest.update(chunk)
                length += len(chunk)
            if not length:
                raise RuntimeError(f"第 {index} 项返回了空内容")
            declared = response.headers.get("Content-Length")
            if declared is not None and declared != str(length):
                raise RuntimeError(f"第 {index} 项下载不完整，实际长度与声明不符")
            records[f"资源 {index}"] = {
                "path_sha256": hashlib.sha256(path.encode()).hexdigest(),
                "type": response.headers.get_content_type(),
                "bytes": length,
                "sha256": digest.hexdigest(),
            }
    if uploads:
        with request("/openapi.json") as response:
            try:
                forms = upload_forms(json.load(response))
            except (ValueError, KeyError, TypeError, AttributeError):
                raise RuntimeError("无法解析 multipart 的 OpenAPI 声明") from None
        canonical = json.dumps(forms, sort_keys=True, separators=(",", ":"))
        records["multipart"] = {
            "count": len(forms),
            "sha256": hashlib.sha256(canonical.encode()).hexdigest(),
        }
    return records


def verify_migration(port: int, name: str, paths: list[str], uploads: bool, *, record: bool):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise RuntimeError("基线名称应以字母或数字开头，只使用字母、数字、横线和下划线")
    if not paths and not uploads:
        raise RuntimeError("请用 --get 指定稳定资源，或用 --uploads 检查 multipart 表单")
    target = ROOT / "dist" / f"{name}.migration.json"
    request, _, _ = local_service(port)
    current = fingerprint(request, paths, uploads)
    if record:
        target.parent.mkdir(exist_ok=True)
        try:
            with target.open("x", encoding="utf-8") as file:
                json.dump(current, file, indent=2, ensure_ascii=False)
        except FileExistsError:
            raise RuntimeError("基线已存在，请改用新名称或用 --compare 核对原基线") from None
        print(f"已记录 {len(current)} 项 · dist/{target.name}")
        return
    try:
        baseline = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError("无法读取基线，请先在旧版本使用 --record") from None
    if not isinstance(baseline, dict) or current.keys() != baseline.keys():
        raise RuntimeError("验收项目与基线不同，请核对 --get 和 --uploads")
    for key, value in current.items():
        if value != baseline[key]:
            raise RuntimeError(f"{key} 与迁移前不一致，请核对卷、下载内容或上传契约")
    print(f"通过 · {len(current)} 项与迁移前一致 · 交付物可用性需单独验证")
