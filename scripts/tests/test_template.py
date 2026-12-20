import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.new_service import ROOT, create_service, sources


class TemplateTest(unittest.TestCase):
    def test_bad_slug(self):
        for value in ("", "Team", "../outside", "a--b", "x" * 41):
            with self.subTest(value=value), self.assertRaises(ValueError):
                create_service(value)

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
                "compose.yaml",
                "documents/Agent开发操作手册.md",
            ):
                self.assertTrue((service / name).is_file(), name)
            for name in ("package.json", "package-lock.json"):
                info = json.loads((service / "frontend" / name).read_text(encoding="utf-8"))
                self.assertEqual(info["name"], "agent-data-check-service-ui")
            self.assertIn(
                'id="agent-data-check-service"',
                (service / "backend/app/application.py").read_text(encoding="utf-8"),
            )
            with self.assertRaises(FileExistsError):
                create_service("data-check", root)
