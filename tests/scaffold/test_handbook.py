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
    def prepare_example(self, root: Path) -> tuple[str, str]:
        guide = (root / "documents/Agent开发操作手册.md").read_text(encoding="utf-8")
        chapter = guide.partition("## 后端开发\n")[2].partition("## 平台验收\n")[0]
        blocks = re.findall(
            r"^(?:新建|修改|在) `([^`\n]+)`[^\n]*\n\n```(?:python|ts|tsx|markdown)\n(.*?)^```$",
            chapter,
            re.M | re.S,
        )
        agent_id = re.search(r"示例 ID 为 `([a-z][a-z0-9_]*)`", guide)
        self.assertIsNotNone(agent_id, "请在手册中声明示例 ID")
        name = agent_id[1]
        first, *rest = name.split("_")
        feature = first + "".join(word.title() for word in rest)
        backend_test = f"tests/test_{name}.py"
        frontend_test = f"tests/{feature}.test.ts"
        registry = "backend/app/agents/registry.py"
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
        files = dict(blocks)

        def insert_after(path: str, prefix: str, addition: str) -> str:
            original = (root / path).read_text(encoding="utf-8")
            if addition in original:
                return original
            lines = [line for line in original.splitlines() if line.startswith(prefix)]
            self.assertEqual(len(lines), 1, f"{path} 应有唯一的 {prefix} 声明")
            return original.replace(lines[0] + "\n", lines[0] + "\n" + addition, 1)

        # 保留已有 Agent。对空项目使用手册的完整声明。
        imports, declaration = files[registry].strip().split("\n\n")
        source = insert_after(registry, "from .factory import ", imports + "\n")
        start = "AGENTS: tuple[AgentSpec, ...] = ("
        self.assertEqual(source.count(start), 1)
        self.assertTrue(declaration.startswith(start) and declaration.endswith(",)"))
        symbol = declaration.removeprefix(start).removesuffix(",)")
        registered = source.partition(start)[2].partition(")")[0]
        if symbol not in (item.strip() for item in registered.split(",")):
            source = source.replace(start, declaration[:-1], 1)
        files[registry] = source
        files[previews] = insert_after(previews, "export const previewCases = ", files[previews])
        files[samples] = insert_after(samples, "SAMPLES: dict[str, Sample] = {}", files[samples])

        problems = [error for path, body in files.items() if (error := violation(path, body))]
        self.assertTrue(authorize(problems, "写入手册示例副本"))
        for path, body in files.items():
            destination = root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(body, encoding="utf-8")
        self.assertTrue(authorize(scan(root), "运行手册示例"))
        return backend_test, frontend_test

    def test_registered_example_is_not_duplicated(self):
        root = copy_template(self.enterContext(tempfile.TemporaryDirectory()))
        self.prepare_example(root)
        targets = (
            root / "backend/app/agents/registry.py",
            root / "frontend/tests/previewCases.ts",
            root / "tests/integration/smoke.py",
        )
        registered = [path.read_bytes() for path in targets]
        self.prepare_example(root)
        self.assertEqual([path.read_bytes() for path in targets], registered)

    def test_agent_from_handbook(self):
        root = copy_template(self.enterContext(tempfile.TemporaryDirectory()))
        backend_test, frontend_test = self.prepare_example(root)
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
            [*pytest, backend_test, "tests/test_ui_assets.py"],
            cwd=root / "backend",
            check=True,
            timeout=180,
        )
