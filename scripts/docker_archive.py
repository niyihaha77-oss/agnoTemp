"""将单镜像 docker save 转成平台要求的 legacy Docker archive，并离线核验。"""

import argparse
import gzip
import hashlib
import io
import json
import re
import tarfile
import tempfile
import zlib
from pathlib import Path

MIN_ENGINE = (1, 11, 2)
CHUNK = 1024 * 1024
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
GZIP = b"\x1f\x8b"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check_engine(version: str) -> None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:[-+~.][\w.+~-]+)?", version)
    require(match is not None, "无法识别 Docker 服务端版本")
    release = tuple(map(int, match.groups()))
    prerelease = re.search(r"[-.~](?:rc|alpha|beta|pre)", version, re.IGNORECASE)
    require(
        release > MIN_ENGINE or (release == MIN_ENGINE and not prerelease),
        "Docker 服务端版本须为 1.11.2 或以上",
    )


def member(archive: tarfile.TarFile, name: str):
    info = archive.getmember(name)
    require(info.isfile(), f"{name} 必须是普通文件")
    return archive.extractfile(info)


def read(archive: tarfile.TarFile, name: str) -> bytes:
    with member(archive, name) as stream:
        return stream.read()


def add(archive: tarfile.TarFile, name: str, data: bytes | dict | list) -> None:
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def metadata(archive: tarfile.TarFile, tag: str | None, image_id: str | None):
    names = archive.getnames()
    require(len(names) == len(set(names)), "归档内存在重名文件")
    manifest = json.loads(read(archive, "manifest.json"))
    require(isinstance(manifest, list) and len(manifest) == 1, "归档必须只包含一个镜像")
    item = manifest[0]
    tags = item["RepoTags"]
    require(
        isinstance(tags, list) and len(tags) == 1 and isinstance(tags[0], str),
        "归档必须只包含一个仓库标签",
    )
    repo, _, version = tags[0].rpartition(":")
    require(bool(repo and version and "/" not in version and "@" not in tags[0]), "缺少有效标签")
    require(tag is None or tags == [tag], "镜像标签与构建目标不一致")
    config_data = read(archive, item["Config"])
    digest = hashlib.sha256(config_data).hexdigest()
    require(
        item["Config"] in (f"{digest}.json", f"blobs/sha256/{digest}"),
        "镜像配置的文件名与内容摘要不一致",
    )
    require(image_id is None or image_id == f"sha256:{digest}", "镜像 ID 与构建结果不一致")
    config = json.loads(config_data)
    require((config["os"], config["architecture"]) == ("linux", "amd64"), "需要 linux/amd64 镜像")
    diffs = config["rootfs"]["diff_ids"]
    layers = item["Layers"]
    require(
        config["rootfs"]["type"] == "layers"
        and isinstance(diffs, list)
        and isinstance(layers, list)
        and len(diffs) == len(layers) > 0
        and all(DIGEST.fullmatch(diff) for diff in diffs),
        "镜像层数量或 DiffID 无效",
    )
    return item, config_data, digest, config, repo, version


def layer_ids(diffs: list[str]) -> list[str]:
    ids = []
    for diff in diffs:
        layer_id = diff.removeprefix("sha256:")
        # 相同内容可能出现在多个位置。为重复层分配独立目录，保留完整的父层关系。
        if layer_id in ids:
            layer_id = hashlib.sha256(f"{ids[-1]} {diff}".encode()).hexdigest()
        require(layer_id not in ids, "镜像层目录冲突")
        ids.append(layer_id)
    return ids


def hash_layer(source, diff: str, target=None) -> None:
    digest = hashlib.sha256()
    while block := source.read(CHUNK):
        digest.update(block)
        if target is not None:
            target.write(block)
    require(f"sha256:{digest.hexdigest()}" == diff, f"镜像层内容与 DiffID 不符 {diff}")


def convert(source: Path, destination: Path, tag: str, image_id: str) -> None:
    """只写入新的暂存文件。逐层压缩，避免把整个镜像载入内存。"""
    with tarfile.open(source, "r:") as original:
        item, data, digest, config, repo, version = metadata(original, tag, image_id)
        diffs = config["rootfs"]["diff_ids"]
        ids = layer_ids(diffs)
        manifest = {
            "Config": f"{digest}.json",
            "RepoTags": [tag],
            "Layers": [f"{layer}/layer.tar" for layer in ids],
        }
        with tarfile.open(destination, "x:", format=tarfile.USTAR_FORMAT) as output:
            add(output, "manifest.json", [manifest])
            add(output, "repositories", {repo: {version: ids[-1]}})
            add(output, manifest["Config"], data)
            parent = None
            for path, diff, layer in zip(item["Layers"], diffs, ids, strict=True):
                with (
                    member(original, path) as raw,
                    tempfile.TemporaryFile(dir=destination.parent) as tmp,
                ):
                    magic = raw.read(4)
                    raw.seek(0)
                    require(magic != b"\x28\xb5\x2f\xfd", "源层为 zstd，请使用原始或 gzip 镜像层")
                    stream = gzip.GzipFile(fileobj=raw) if magic.startswith(GZIP) else raw
                    with (
                        stream,
                        gzip.GzipFile(
                            filename="", fileobj=tmp, mode="wb", compresslevel=6, mtime=0
                        ) as compressed,
                    ):
                        hash_layer(stream, diff, compressed)
                    info = tarfile.TarInfo(f"{layer}/layer.tar")
                    info.size = tmp.tell()
                    tmp.seek(0)
                    output.addfile(info, tmp)
                legacy = {"id": layer, "created": config["created"], "container_config": {}}
                if parent:
                    legacy["parent"] = parent
                add(output, f"{layer}/json", legacy)
                add(output, f"{layer}/VERSION", b"1.0")
                parent = layer


def verify(path: Path, tag: str | None = None, image_id: str | None = None) -> dict:
    """重新打开归档并校验路径、层内容与标签，不依赖 Docker 守护进程。"""
    with tarfile.open(path, "r:") as archive:
        item, _, digest, config, repo, version = metadata(archive, tag, image_id)
        require(item["Config"] == f"{digest}.json", "legacy 镜像配置必须位于归档顶层")
        require(set(item) == {"Config", "RepoTags", "Layers"}, "manifest.json 存在额外字段")
        expected = {"manifest.json", "repositories", item["Config"]}
        parent = None
        for name, diff in zip(item["Layers"], config["rootfs"]["diff_ids"], strict=True):
            require(bool(re.fullmatch(r"[a-f0-9]{64}/layer\.tar", name)), "镜像层路径无效")
            layer = name.split("/")[0]
            require(name not in expected, "镜像层目录重复")
            expected.update((name, f"{layer}/json", f"{layer}/VERSION"))
            require(read(archive, f"{layer}/VERSION") == b"1.0", "镜像层 VERSION 错误")
            legacy = json.loads(read(archive, f"{layer}/json"))
            require(legacy["id"] == layer and legacy.get("parent") == parent, "镜像父层链错误")
            with member(archive, name) as raw:
                require(raw.read(2) == GZIP, "镜像层必须采用 gzip 压缩")
                raw.seek(0)
                with gzip.GzipFile(fileobj=raw, mode="rb") as stream:
                    hash_layer(stream, diff)
            parent = layer
        require(set(archive.getnames()) == expected, "归档含有多余文件或 OCI 目录")
        require(
            json.loads(read(archive, "repositories")) == {repo: {version: parent}},
            "repositories 与标签或顶层镜像层不一致",
        )
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "format": "docker-archive-legacy",
        "file": path.name,
        "image_id": f"sha256:{digest}",
        "tag": item["RepoTags"][0],
        "platform": "linux/amd64",
        "members": len(expected),
        "layer_compression": "gzip",
        "verified_layers": len(item["Layers"]),
        "validation": "passed",
        "bytes": path.stat().st_size,
        "sha256": checksum,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check-engine").add_argument("version")
    package = commands.add_parser("convert", help="从 docker save 转为平台归档")
    package.add_argument("source", type=Path)
    package.add_argument("--engine-version", required=True)
    check = commands.add_parser("verify", help="离线检查已生成的 legacy TAR")
    for command in (package, check):
        command.add_argument("archive", type=Path)
        command.add_argument("--tag", required=command is package)
        command.add_argument("--image-id", required=command is package)
    args = parser.parse_args()
    if args.action == "check-engine":
        check_engine(args.version)
        return
    if args.action == "convert":
        check_engine(args.engine_version)
        convert(args.source, args.archive, args.tag, args.image_id)
    report = verify(args.archive, args.tag, args.image_id)
    if args.action == "convert":
        report["docker_server"] = args.engine_version
        with Path(str(args.archive) + ".sha256").open("x", encoding="utf-8", newline="\n") as out:
            out.write(f"{report['sha256']}  {args.archive.name}\n")
        with Path(str(args.archive) + ".verification.json").open(
            "x", encoding="utf-8", newline="\n"
        ) as out:
            out.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        EOFError,
        KeyError,
        TypeError,
        ValueError,
        tarfile.TarError,
        zlib.error,
    ) as error:
        raise SystemExit(f"Docker 归档校验失败 · {error}") from None
