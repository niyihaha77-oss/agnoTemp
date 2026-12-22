"""在临时源码副本运行手册中的代码块，命令和写入位置由测试限定。"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.check_boundaries import authorize, scan, violation

from tests.scaffold.test_template import copy_template


class HandbookTest(unittest.TestCase):
    @staticmethod
    def blocks(chapter: str):
        return re.findall(
            r"^(?:新建|修改|在) `([^`\n]+)`[^\n]*\n\n```(?:python|ts|tsx|markdown|jsonl)\n(.*?)^```$",
            chapter,
            re.M | re.S,
        )

    def prepare_example(self, root: Path) -> tuple[str, str]:
        guide = (root / "documents/Agent开发操作手册.md").read_text(encoding="utf-8")
        chapter = guide.partition("## 后端开发\n")[2].partition("## 平台验收\n")[0]
        blocks = self.blocks(chapter)
        agent_id = re.search(r"示例 ID 为 `([a-z][a-z0-9_]*)`", guide)
        self.assertIsNotNone(agent_id, "请在手册中声明示例 ID")
        name = agent_id[1]
        first, *rest = name.split("_")
        feature = first + "".join(word.title() for word in rest)
        backend_test = f"tests/test_{name}.py"
        frontend_test = f"tests/{feature}.test.ts"
        registry = "backend/app/registry.py"
        previews = "frontend/tests/previewCases.ts"
        samples = "tests/integration/smoke.py"
        self.assertCountEqual(
            [path for path, _ in blocks],
            [
                f"backend/{backend_test}",
                f"backend/app/agents/{name}/__init__.py",
                f"backend/app/agents/{name}/prompt.md",
                f"backend/app/agents/{name}/agent.py",
                registry,
                f"frontend/{frontend_test}",
                f"frontend/src/features/{name}/index.tsx",
                previews,
                samples,
            ],
        )
        self.apply_blocks(root, dict(blocks))
        dataset = guide.partition("## 离线评测示例\n")[2].partition("## ")[0]
        match = re.findall(r"^```jsonl\n(.*?)^```$", dataset, re.M | re.S)
        self.assertEqual(len(match), 1)
        self.write_files(root, {f"tests/evals/{name}.jsonl": match[0]})
        return backend_test, frontend_test

    def prepare_composition(self, root: Path) -> None:
        guide = (root / "documents/Agent开发操作手册.md").read_text(encoding="utf-8")
        chapter = guide.partition("## 直接开发 Team 或 Workflow\n")[2].partition(
            "## 按需接入工具与技能\n"
        )[0]
        blocks = self.blocks(chapter)
        self.assertCountEqual(
            [path for path, _ in blocks],
            [
                "backend/tests/test_entries.py",
                "backend/app/teams/counts.py",
                "backend/app/workflows/clean.py",
                "backend/app/workflows/checked.py",
                "backend/app/registry.py",
                "frontend/tests/previewCases.ts",
                "tests/integration/smoke.py",
            ],
        )
        self.apply_blocks(root, dict(blocks))

    def apply_blocks(self, root: Path, files: dict[str, str]) -> None:
        registry = "backend/app/registry.py"
        previews = "frontend/tests/previewCases.ts"
        samples = "tests/integration/smoke.py"

        def insert_after(original: str, prefix: str, addition: str) -> str:
            if addition in original:
                return original
            lines = [line for line in original.splitlines() if line.startswith(prefix)]
            self.assertEqual(len(lines), 1, f"应有唯一的 {prefix} 声明")
            return original.replace(lines[0] + "\n", lines[0] + "\n" + addition, 1)

        imports, declaration = files[registry].strip().split("\n\n")
        source = (root / registry).read_text(encoding="utf-8")
        for package, anchor in (
            ("agents", "agents.factory"),
            ("teams", "teams"),
            ("workflows", "workflows"),
        ):
            lines = [
                line for line in imports.splitlines() if line.startswith(f"from app.{package}.")
            ]
            if lines:
                source = insert_after(source, f"from app.{anchor} import ", "\n".join(lines) + "\n")
        start = "ENTRIES: tuple[Definition, ...] = ("
        self.assertEqual(source.count(start), 1)
        self.assertTrue(declaration.startswith(start) and declaration.endswith(")"))
        entries = [item.strip() for item in declaration[len(start) : -1].split(",") if item.strip()]
        existing = source.partition(start)[2].partition(")")[0]
        additions = [
            item
            for item in entries
            if item not in existing.replace("\n", "").replace(" ", "").split(",")
        ]
        if additions:
            if not existing.strip():
                source = source.replace(start + existing + ")", declaration, 1)
            else:
                combined = ", ".join([existing.strip().rstrip(","), *additions])
                source = source.replace(start + existing + ")", start + combined + ")", 1)
        files[registry] = source
        for path, anchor in (
            (previews, "export const previewCases = "),
            (samples, "SAMPLES: dict[str, Sample] = {}"),
        ):
            files[path] = insert_after(
                (root / path).read_text(encoding="utf-8"), anchor, files[path]
            )
        self.write_files(root, files)

    def write_files(self, root: Path, files: dict[str, str]) -> None:
        problems = [error for path, body in files.items() if (error := violation(path, body))]
        self.assertTrue(authorize(problems, "写入手册示例副本"))
        for path, body in files.items():
            destination = root / path
            if destination.exists() and path not in {
                "backend/app/registry.py",
                "frontend/tests/previewCases.ts",
                "tests/integration/smoke.py",
            }:
                self.assertEqual(
                    destination.read_text(encoding="utf-8"),
                    body,
                    f"已存在同名文件 {path}",
                )
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(body, encoding="utf-8")
        self.assertTrue(authorize(scan(root), "运行手册示例"))

    def test_registered_example_is_not_duplicated(self):
        root = copy_template(self.enterContext(tempfile.TemporaryDirectory()))
        self.prepare_example(root)
        self.prepare_composition(root)
        targets = (
            root / "backend/app/registry.py",
            root / "frontend/tests/previewCases.ts",
            root / "tests/integration/smoke.py",
        )
        registered = [path.read_bytes() for path in targets]
        self.prepare_example(root)
        self.prepare_composition(root)
        self.assertEqual([path.read_bytes() for path in targets], registered)

    def test_agent_from_handbook(self):
        root = copy_template(self.enterContext(tempfile.TemporaryDirectory()))
        backend_test, frontend_test = self.prepare_example(root)
        self.prepare_composition(root)
        npm = shutil.which("npm")
        self.assertIsNotNone(npm, "请先安装 Node.js 和 npm")
        frontend = root / "frontend"
        for args in (
            ["ci", "--no-audit", "--no-fund"],
            ["run", "typecheck:tests"],
            ["test", "--", frontend_test, "tests/agents.test.ts"],
            ["run", "build"],
        ):
            subprocess.run([npm, *args], cwd=frontend, check=True, timeout=300)
        pytest = [sys.executable, "-X", "utf8", "-m", "pytest", "-q"]
        subprocess.run(
            [*pytest, backend_test, "tests/test_entries.py", "tests/test_ui_assets.py"],
            cwd=root / "backend",
            check=True,
            timeout=180,
        )
