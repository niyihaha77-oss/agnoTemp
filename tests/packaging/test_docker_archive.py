"""使用小型真实 TAR 验证 Docker 归档，无需守护进程或网络。"""

import gzip
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.docker_archive import check_engine, convert, verify

TAG = "registry.example:5000/demo/agent:dev"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put(archive: tarfile.TarFile, name: str, data: bytes):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    archive.addfile(info, io.BytesIO(data))


def layer(payload: bytes) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        put(archive, "app/example.txt", payload)
    return stream.getvalue()


def write_tar(path: Path, parts: dict[str, bytes]):
    with tarfile.open(path, "w") as files:
        for name, data in parts.items():
            put(files, name, data)


def read_tar(path: Path) -> dict[str, bytes]:
    with tarfile.open(path, "r:") as files:
        return {name: files.extractfile(name).read() for name in files.getnames()}


class DockerArchiveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "docker save.tar"
        self.target = Path(tmp.name) / "upload.tar"
        self.layers = [layer(b"original"), layer(b"change"), layer(b"original")]
        self.config = json.dumps(
            {
                "os": "linux",
                "architecture": "amd64",
                "created": "2026-01-01T00:00:00Z",
                "rootfs": {
                    "type": "layers",
                    "diff_ids": ["sha256:" + digest(data) for data in self.layers],
                },
            }
        ).encode()
        self.image_id = "sha256:" + digest(self.config)
        first = "blobs/sha256/" + digest(self.layers[0])
        compressed = gzip.compress(self.layers[1], mtime=0)
        second = "blobs/sha256/" + digest(compressed)
        item = {
            "Config": "blobs/sha256/" + digest(self.config),
            "RepoTags": [TAG],
            "Layers": [first, second, first],
            "LayerSources": {},
        }
        write_tar(
            self.source,
            {
                "manifest.json": json.dumps([item]).encode(),
                "oci-layout": b"{}",
                "index.json": b"{}",
                item["Config"]: self.config,
                first: self.layers[0],
                second: compressed,
            },
        )

    def make_archive(self):
        convert(self.source, self.target, TAG, self.image_id)
        return read_tar(self.target)

    def test_engine_version_boundary(self):
        for version in ("1.11.2", "v1.12.0", "20.10.24+dfsg1", "29.7.2-desktop.1"):
            with self.subTest(version=version):
                check_engine(version)
        for version in ("1.10.999", "1.11.1", "1.11.2-rc.1", "1.11", "", "Docker 29.7.2"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                check_engine(version)

    def test_exact_legacy_layout_and_ordered_layers(self):
        files = self.make_archive()
        report = verify(self.target, TAG, self.image_id)
        self.assertEqual(report["sha256"], digest(self.target.read_bytes()))
        self.assertEqual(report["verified_layers"], 3)
        self.assertEqual(report["members"], 12)
        self.assertEqual(report["layer_compression"], "gzip")
        self.assertEqual(report["image_id"], self.image_id)
        manifest = json.loads(files["manifest.json"])
        self.assertEqual(len(manifest), 1)
        item = manifest[0]
        self.assertEqual(set(item), {"Config", "RepoTags", "Layers"})
        self.assertEqual(item["RepoTags"], [TAG])
        self.assertEqual(item["Config"], digest(self.config) + ".json")
        self.assertEqual(files[item["Config"]], self.config)
        expected = {"manifest.json", "repositories", item["Config"]}
        parent = None
        for path, data in zip(item["Layers"], self.layers, strict=True):
            self.assertRegex(path, r"^[a-f0-9]{64}/layer\.tar$")
            current = path.split("/")[0]
            self.assertNotIn(path, expected)
            expected.update({path, f"{current}/VERSION", f"{current}/json"})
            self.assertEqual(gzip.decompress(files[path]), data)
            self.assertEqual(files[f"{current}/VERSION"], b"1.0")
            descriptor = json.loads(files[f"{current}/json"])
            self.assertEqual(descriptor["id"], current)
            self.assertEqual(descriptor.get("parent"), parent)
            parent = current
        self.assertEqual(set(files), expected)
        self.assertEqual(
            json.loads(files["repositories"]), {"registry.example:5000/demo/agent": {"dev": parent}}
        )

    def test_repack_is_reproducible_and_does_not_overwrite(self):
        self.make_archive()
        again = self.source.with_name("again.tar")
        convert(self.target, again, TAG, self.image_id)
        self.assertEqual(again.read_bytes(), self.target.read_bytes())
        with self.assertRaises(FileExistsError):
            convert(self.source, again, TAG, self.image_id)

    def test_mixed_oci_layout_is_not_uploadable(self):
        with self.assertRaisesRegex(ValueError, "顶层"):
            verify(self.source)

    def test_wrong_tag_image_or_corrupt_source_fails(self):
        with self.assertRaisesRegex(ValueError, "标签"):
            convert(self.source, self.target, "other:latest", self.image_id)
        with self.assertRaisesRegex(ValueError, "镜像 ID"):
            convert(self.source, self.target, TAG, "sha256:" + "0" * 64)
        files = read_tar(self.source)
        first = json.loads(files["manifest.json"])[0]["Layers"][0]
        files[first] = layer(b"changed")
        write_tar(self.source, files)
        with self.assertRaisesRegex(ValueError, "DiffID"):
            self.make_archive()

    def test_reject_inconsistent_or_multiple_images(self):
        files = read_tar(self.source)
        item = json.loads(files["manifest.json"])[0]
        for manifest in ([], [item, item], [{**item, "Layers": item["Layers"][:2]}]):
            with self.subTest(count=len(manifest)), self.assertRaises(ValueError):
                files["manifest.json"] = json.dumps(manifest).encode()
                write_tar(self.source, files)
                self.make_archive()

    def test_wrong_platform(self):
        files = read_tar(self.source)
        item = json.loads(files["manifest.json"])[0]
        config = self.config.replace(b"amd64", b"arm64")
        item["Config"] = "blobs/sha256/" + digest(config)
        files["manifest.json"] = json.dumps([item]).encode()
        files[item["Config"]] = config
        write_tar(self.source, files)
        with self.assertRaisesRegex(ValueError, "linux/amd64"):
            convert(self.source, self.target, TAG, "sha256:" + digest(config))

    def test_reject_modified_tar_contents(self):
        files = self.make_archive()
        item = json.loads(files["manifest.json"])[0]
        first, second = item["Layers"][:2]
        descriptor = second.replace("layer.tar", "json")
        altered = {
            "index.json": b"{}",
            "repositories": b"{}",
            item["Config"]: self.config + b" ",
            descriptor: json.dumps({**json.loads(files[descriptor]), "parent": "wrong"}).encode(),
            first.replace("layer.tar", "VERSION"): b"2.0",
            first: gzip.compress(layer(b"wrong content")),
            second: self.layers[1],
        }
        for name, data in altered.items():
            with self.subTest(name=name), self.assertRaises((ValueError, gzip.BadGzipFile)):
                write_tar(self.target, {**files, name: data})
                verify(self.target)

    def test_reject_duplicate_members_and_outer_gzip(self):
        files = self.make_archive()
        with tarfile.open(self.target, "a") as archive:
            put(archive, "manifest.json", files["manifest.json"])
        with self.assertRaisesRegex(ValueError, "重名"):
            verify(self.target)
        write_tar(self.target, files)
        self.target.write_bytes(gzip.compress(self.target.read_bytes()))
        with self.assertRaises(tarfile.ReadError):
            verify(self.target)
