import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.new_service import ROOT, create_service, sources


class TemplateTest(unittest.TestCase):
    def test_bad_slug(self):
        for value in ("", "Team", "../outside", "a--b", "x" * 41):
            with self.subTest(value=value), self.assertRaises(ValueError):
                create_service(value)

    def test_boundary_declined_before_writing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with (
                patch("scripts.new_service.sources", return_value=[]),
                patch("scripts.new_service.check_boundaries.scan", return_value=["violation"]),
                patch(
                    "scripts.new_service.check_boundaries.authorize", return_value=False
                ) as prompt,
                self.assertRaisesRegex(ValueError, "未创建服务"),
            ):
                create_service("review", root)
            prompt.assert_called_once_with(["violation"], "生成 services/agent-review-service/")
            self.assertEqual(list(root.iterdir()), [])

    def test_standalone_copy_omits_local_data_and_rejects_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for source in sources(ROOT):
                copy = root / source.relative_to(ROOT)
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(source, copy)
            private = [
                "backend/app/config/dev.env",
                "backend/.venv/ignore.py",
                "frontend/.env.local",
                "frontend/node_modules/package/index.ts",
                "frontend/dist/index.js",
                "deploy/private.key",
                "services/unrelated/README.md",
            ]
            for name in private:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test-only", encoding="utf-8")
            service = create_service("data-check", root)
            for name in private:
                self.assertFalse((service / name).exists(), name)
            for name in (
                "backend/app/agents/triage.py",
                "backend/app/config/prod.env.example",
                "frontend/src/features/triage/index.tsx",
                "frontend/.env.example",
                "deploy/entrypoint.sh",
                "build_.sh",
                "scripts/docker_archive.py",
                "scripts/check_boundaries.py",
                "scripts/codex_boundary.py",
                ".codex/hooks.json",
                ".githooks/pre-commit",
                "tests/__main__.py",
                "tests/integration/smoke.py",
                "tests/packaging/test_build.py",
                "tests/governance/test_boundaries.py",
                "tests/scaffold/test_template.py",
                "backend/tests/conftest.py",
                "frontend/tests/vitest.config.ts",
                "frontend/tests/tsconfig.json",
                "tests/README.md",
                "documents/Docker打包准则.md",
                "compose.yaml",
                "documents/Agent开发操作手册.md",
            ):
                self.assertTrue((service / name).is_file(), name)
            self.assertFalse((service / "scripts/tests").exists())
            self.assertFalse((service / "scripts/smoke.py").exists())
            for name in ("package.json", "package-lock.json"):
                info = json.loads((service / "frontend" / name).read_text(encoding="utf-8"))
                self.assertEqual(info["name"], "agent-data-check-service-ui")
            self.assertIn(
                'id="agent-data-check-service"',
                (service / "backend/app/application.py").read_text(encoding="utf-8"),
            )
            build = (service / "build_.sh").read_text(encoding="utf-8")
            self.assertIn("image=agent-data-check-service:latest", build)
            self.assertIn("archive=agent-data-check-service.tar", build)
            with self.assertRaises(FileExistsError):
                create_service("data-check", root)
