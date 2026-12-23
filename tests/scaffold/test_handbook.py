"""在临时源码副本运行手册中的代码块，命令和写入位置由测试限定。"""

import ast
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.check_boundaries import ROOT, authorize, scan, violation
from tests.scaffold.test_template import copy_template


class HandbookTest(unittest.TestCase):
    @staticmethod
    def blocks(chapter: str):
        return re.findall(
            r"^(?:新建|修改|在) `([^`\n]+)`[^\n]*\n\n```(?:python|ts|tsx|markdown|jsonl)\n(.*?)^```$",
            chapter,
            re.M | re.S,
        )

    def handbook_copy(self, project: Path = ROOT) -> Path:
        """只在临时副本重建练习。业务分支可修改同名实现、用例和登记数据。"""
        guide = (project / "documents/Agent开发操作手册.md").read_text(encoding="utf-8")
        omit = set(re.findall(r"新建 `((?:backend|frontend|tests/evals)/[\w./-]+)`", guide))
        # 仅排除与练习同名的两种组件入口。其他页面仍会被现有源码和测试引用。
        omit |= {
            path.removesuffix("/index.tsx") + ".feature.tsx"
            for path in omit
            if path.startswith("frontend/src/features/") and path.endswith("/index.tsx")
        }
        root = copy_template(
            self.enterContext(tempfile.TemporaryDirectory()), source_root=project, exclude=omit
        )

        # 保留平台装配代码。业务导入和多行 ENTRIES 按 Python 语句边界处理。
        registry = "backend/app/registry.py"
        source = (root / registry).read_text(encoding="utf-8")
        lines = source.splitlines(keepends=True)
        for node in reversed(ast.parse(source).body):
            if isinstance(node, ast.ImportFrom):
                module = (node.module or "").removeprefix("app.")
                if module.startswith(("agents.", "teams.", "workflows.")) and module not in {
                    "agents.factory",
                    "agents.runner",
                    "teams.factory",
                    "workflows.runner",
                }:
                    del lines[node.lineno - 1 : node.end_lineno]
            elif isinstance(node, ast.AnnAssign | ast.Assign):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id == "ENTRIES" for t in targets):
                    lines[node.lineno - 1 : node.end_lineno] = [
                        "ENTRIES: tuple[Definition, ...] = ()\n"
                    ]
        samples = "tests/integration/smoke.py"
        content = (root / samples).read_text(encoding="utf-8")
        start = content.index("\nSAMPLES") + 1
        end = content.index("def same_json(", start)
        empty = content[:start] + "SAMPLES: dict[str, Sample] = {}\n\n\n" + content[end:]
        self.write_files(root, {registry: "".join(lines), samples: empty})
        return root

    def prepare_example(self, root: Path, *, backend_only=False, extended=False) -> tuple[str, str]:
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
        checkpoint = f"uv run --locked pytest -q {backend_test} tests/test_registry.py"
        backend, command, _ = chapter.partition(checkpoint)
        self.assertTrue(command, "后端注册后需复验接口与注册清单")
        before = dict(self.blocks(backend))
        self.assertIn(samples, before.keys(), "运行注册表测试前应先添加平台验收样例")
        self.assertIn(registry, before)
        if backend_only:
            self.apply_blocks(root, before)
            return backend_test, frontend_test
        files = dict(blocks)
        if extended:
            chapter = guide.partition("## 扩展 JSON 请求字段\n")[2].partition("## ")[0]
            tests, implementation = re.findall(r"^```python\n(.*?)^```$", chapter, re.M | re.S)
            files[f"backend/{backend_test}"] += "\n\n" + tests
            agent = f"backend/app/agents/{name}/agent.py"
            base, declaration, _ = files[agent].partition(f"{name.upper()} = AgentSpec(")
            self.assertTrue(declaration)
            files[agent] = (
                base.replace(
                    "from dataclasses import dataclass\n",
                    "from dataclasses import dataclass\nfrom typing import Literal\n",
                )
                + implementation
            )
        self.apply_blocks(root, files)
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
        files[samples] = insert_after(
            (root / samples).read_text(encoding="utf-8"),
            "SAMPLES: dict[str, Sample] = {}",
            files[samples],
        )
        if previews in files:
            # Map.set 覆盖同名练习数据，保留其他定制组件的验收样例。
            content = (root / previews).read_text(encoding="utf-8")
            addition = files[previews]
            files[previews] = (
                content if addition in content else content.rstrip() + "\n\n" + addition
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
        root = self.handbook_copy()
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

    def test_handbook_is_independent_of_an_extended_project(self):
        project = self.handbook_copy()
        backend_test, _ = self.prepare_example(project, extended=True)
        self.prepare_composition(project)
        samples = "tests/integration/smoke.py"
        content = (project / samples).read_text(encoding="utf-8")
        self.write_files(
            project, {samples: content.replace("SAMPLES: dict[str, Sample] = {}", "SAMPLES = {}")}
        )
        target = Path("backend") / backend_test
        original = (project / target).read_bytes()
        exercise = self.handbook_copy(project)
        self.prepare_example(exercise)
        self.prepare_composition(exercise)
        self.assertNotEqual((exercise / target).read_bytes(), original)
        self.assertEqual((project / target).read_bytes(), original)
        subprocess.run(
            [
                sys.executable,
                "-X",
                "utf8",
                "-m",
                "pytest",
                "-q",
                backend_test,
                "tests/test_registry.py::test_project_catalog_matches_acceptance_ids",
            ],
            cwd=project / "backend",
            check=True,
            timeout=180,
        )

    def test_agent_from_handbook(self):
        root = self.handbook_copy()
        pytest = [sys.executable, "-X", "utf8", "-m", "pytest", "-q"]
        backend_test, _ = self.prepare_example(root, backend_only=True)
        subprocess.run(
            [*pytest, backend_test, "tests/test_registry.py"],
            cwd=root / "backend",
            check=True,
            timeout=180,
        )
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
        subprocess.run(
            [*pytest, backend_test, "tests/test_entries.py", "tests/test_ui_assets.py"],
            cwd=root / "backend",
            check=True,
            timeout=180,
        )
