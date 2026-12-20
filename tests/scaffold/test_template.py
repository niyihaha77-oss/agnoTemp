import json
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.new_service import ROOT, create_service, sources

RESOURCES = (
    "backend/app/resources/knowledge.json",
    "backend/app/resources/tags.yaml",
    "backend/app/resources/knowledge/labels.yml",
    "backend/app/resources/knowledge/zh/terms.json",
)

LOCAL_ONLY = (
    "documents/archive/notes.md",
    "documents/archive/drafts/outline.txt",
    ".codex/config.toml",
    ".codex/local/state.json",
    ".githooks/pre-push",
    "services/agent-sample-service/backend/app/application.py",
    "services/agent-data-review-service/.github/workflows/boundaries.yml",
    "services/tmp-export/agent-data-review-service/README.md",
    "cache/download.bin",
    "build/output.bin",
    "dist/release.sha256",
    "logs/server.txt",
    "pids/server.pid",
    "output/result.json",
    "coverage/index.html",
    "backend/build/lib/app.py",
    "backend/dist/package.whl",
    "backend/htmlcov/index.html",
    "backend/app/resources/.private.json",
    "backend/app/resources/.cache/data.yaml",
    "backend/app/resources/knowledge/rules.local.yml",
    "backend/app/resources/knowledge/credentials.json",
    "backend/app/resources/secrets/token.yaml",
    "backend/app/resources/application.env.yml",
    "frontend/dist/index.html",
    "frontend/coverage/index.html",
)


def copy_template(tmp: str) -> Path:
    root = Path(tmp).resolve()
    for source in sources(ROOT):
        copy = root / source.relative_to(ROOT)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, copy)
    return root


class TemplateTest(unittest.TestCase):
    def test_bad_slug(self):
        for value in ("", "Team", "../outside", "a--b", "x" * 41):
            with self.subTest(value=value), self.assertRaises(ValueError):
                create_service(value)

    def test_service_guides_match_its_own_archive_and_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_template(tmp)
            for slug in ("data-review", "support"):
                service = create_service(slug, root)
                name = f"agent-{slug}-service"
                for doc in (
                    "README.md",
                    "README.en.md",
                    "documents/Agent开发操作手册.md",
                    "documents/Docker打包准则.md",
                ):
                    text = (service / doc).read_text(encoding="utf-8")
                    with self.subTest(service=name, doc=doc):
                        self.assertNotIn("zhouyuanxinand/agnoTemp", text)
                        self.assertNotIn("agno-starter.tar", text)
                        self.assertNotIn("agno-starter:latest", text)
                        self.assertIn(f"dist/{name}.tar", text)
                        if doc.startswith("documents/"):
                            self.assertIn(f"{name}:latest", text)
                readme = (service / "README.md").read_text(encoding="utf-8")
                self.assertIn(f"# {name}\n", readme)
                self.assertIn(f"\n{name}/\n", readme)
                self.assertIn("git init -b main", readme)
                self.assertIn(
                    "git update-index --chmod=+x .githooks/pre-commit build_.sh deploy/entrypoint.sh",
                    readme,
                )
                self.assertFalse((service / ".git").exists())
                # 独立服务有自己的 AgentOS ID，练习补丁不能依赖脚手架的固定 ID。
                example = service / "examples/summary/02-implementation.patch"
                self.assertNotIn('id="zhonghang-starter"', example.read_text(encoding="utf-8"))
                root = service

    def test_service_identity_is_independent_of_the_template_package_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_template(tmp)
            project = root / "backend/pyproject.toml"
            original = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["name"]
            for path, replacement in (
                (project, "name='Custom_Python.Package'"),
                (root / "backend/uv.lock", 'name = "custom-python-package"'),
            ):
                text = path.read_text(encoding="utf-8").replace(f'name = "{original}"', replacement)
                path.write_text(text, encoding="utf-8")

            service = create_service("claims", root)
            self.assertIn(
                'id="agent-claims-service"',
                (service / "backend/app/application.py").read_text(encoding="utf-8"),
            )
            build = (service / "build_.sh").read_text(encoding="utf-8")
            self.assertIn("image=agent-claims-service:latest", build)
            self.assertIn("archive=agent-claims-service.tar", build)
            guide = (service / "documents/Docker打包准则.md").read_text(encoding="utf-8")
            self.assertIn("dist/agent-claims-service.tar", guide)
            self.assertIn("agent-claims-service:latest", guide)
            metadata = tomllib.loads(
                (service / "backend/pyproject.toml").read_text(encoding="utf-8")
            )
            self.assertEqual(metadata["project"]["name"], "agent-claims-service")
            lock = tomllib.loads((service / "backend/uv.lock").read_text(encoding="utf-8"))
            projects = [p["name"] for p in lock["package"] if p["source"].get("virtual") == "."]
            self.assertEqual(projects, ["agent-claims-service"])

    def test_second_copy_only_renames_service_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = create_service("base", copy_template(tmp))
            application = seed / "backend/app/application.py"
            source = application.read_text(encoding="utf-8")
            source = source.replace('        id="agent-base-service",\n', "")
            source = source.replace("        agents=[", '        id="custom-os",\n        agents=[')
            application.write_text(source + '\n# Other(id="custom-os")\n', encoding="utf-8")
            for path in (seed / "frontend/package.json", seed / "frontend/package-lock.json"):
                package = json.loads(path.read_text(encoding="utf-8"))
                package["author"] = {"name": package["name"]}
                path.write_text(json.dumps(package, separators=(",", ":")), encoding="utf-8")

            service = create_service("support", seed)
            app = (service / "backend/app/application.py").read_text(encoding="utf-8")
            self.assertIn('id="agent-support-service"', app)
            self.assertIn('# Other(id="custom-os")', app)
            for name in ("package.json", "package-lock.json"):
                data = json.loads((service / "frontend" / name).read_text(encoding="utf-8"))
                self.assertEqual(data["name"], "agent-support-service-ui")
                self.assertEqual(data["author"]["name"], "agent-base-service-ui")
                if name == "package-lock.json":
                    self.assertEqual(data["packages"][""]["name"], "agent-support-service-ui")

    def test_archive_and_tag_follow_the_actual_build_declarations(self):
        with tempfile.TemporaryDirectory() as tmp:
            seed = create_service("base", copy_template(tmp))
            for path in (seed / "build_.sh", *seed.glob("*.md"), *seed.glob("documents/*.md")):
                text = path.read_text(encoding="utf-8")
                text = text.replace("agent-base-service:latest", "ops-image:latest")
                text = text.replace("agent-base-service.tar", "internal-bundle.tar")
                path.write_text(text, encoding="utf-8")
            service = create_service("claims", seed)
            build = (service / "build_.sh").read_text(encoding="utf-8")
            self.assertIn("image=agent-claims-service:latest", build)
            self.assertIn("archive=agent-claims-service.tar", build)
            guide = (service / "documents/Docker打包准则.md").read_text(encoding="utf-8")
            self.assertIn("dist/agent-claims-service.tar.sha256", guide)
            self.assertIn("agent-claims-service:latest", guide)
            self.assertNotIn("internal-bundle.tar", guide)
            self.assertNotIn("ops-image:latest", guide)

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

    @unittest.skipUnless(shutil.which("git"), "需要 Git 检查忽略规则")
    def test_git_ignores_local_files_but_keeps_team_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(ROOT / ".gitignore", root)
            subprocess.run(["git", "init", "--quiet"], cwd=root, check=True, timeout=10)
            paths = [
                *LOCAL_ONLY,
                *RESOURCES,
                ".codex/hooks.json",
                ".githooks/pre-commit",
                "documents/README.md",
                "backend/app/services/runs.py",
                "backend/app/cache/client.py",
                "frontend/src/cache/model.ts",
                "backend/app/target/resolver.py",
                "backend/app/wandb/client.py",
                "frontend/src/output_lora/view.ts",
                "frontend/src/unsloth_compiled_cache/info.ts",
            ]
            for name in ("output", "logs", "pids", "build", "dist", "coverage", "htmlcov"):
                paths.extend(
                    (
                        f"backend/app/agents/{name}.py",
                        f"backend/app/domain/{name}/rules.py",
                        f"frontend/src/features/{name}/index.tsx",
                        f"frontend/src/features/{name}/contract.ts",
                    )
                )
            # 只验证项目的规则，避免开发机的全局忽略清单影响结果。
            result = subprocess.run(
                ["git", "-c", "core.excludesFile=", "check-ignore", "--no-index", "--", *paths],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            )
            self.assertCountEqual(result.stdout.splitlines(), LOCAL_ONLY)

    def test_standalone_copy_omits_local_data_and_rejects_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_template(tmp)
            private = [
                *LOCAL_ONLY,
                "backend/app/config/dev.env",
                "backend/.venv/ignore.py",
                "frontend/.env.local",
                "frontend/node_modules/package/index.ts",
                "frontend/dist/index.js",
                "deploy/private.key",
                "backend/app/resources/raw.txt",
                "services/unrelated/README.md",
            ]
            for name in (*private, *RESOURCES):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("{}" if name in RESOURCES else "test-only", encoding="utf-8")
            service = create_service("data-check", root)
            self.assertFalse((service / "documents/archive").exists())
            for name in private:
                self.assertFalse((service / name).exists(), name)
            for name in RESOURCES:
                self.assertEqual((service / name).read_bytes(), (root / name).read_bytes(), name)
            for name in (
                "README.md",
                "README.en.md",
                "AGENTS.md",
                "backend/app/agents/triage.py",
                "backend/app/agents/factory.py",
                "backend/app/agents/registry.py",
                "backend/app/core/profile.py",
                "backend/app/domain/triage_rules.py",
                "backend/app/resources/agent_id.json",
                "backend/app/resources/triage.json",
                "backend/app/config/prod.env.example",
                "frontend/src/features/triage/index.tsx",
                "frontend/.env.example",
                "deploy/entrypoint.sh",
                "build_.sh",
                "scripts/docker_archive.py",
                "scripts/check_boundaries.py",
                "scripts/check_env.py",
                "scripts/codex_boundary.py",
                ".codex/hooks.json",
                ".githooks/pre-commit",
                ".github/workflows/boundaries.yml",
                "tests/__main__.py",
                "tests/integration/smoke.py",
                "tests/integration/test_smoke.py",
                "tests/packaging/test_build.py",
                "tests/governance/test_boundaries.py",
                "tests/scaffold/test_template.py",
                "tests/scaffold/test_environment.py",
                "backend/tests/conftest.py",
                "backend/tests/test_registry.py",
                "backend/tests/pytest.ini",
                "backend/tests/.coveragerc",
                "frontend/tests/vitest.config.ts",
                "frontend/tests/tsconfig.json",
                "frontend/tests/agents.test.ts",
                "frontend/tests/liveService.ts",
                "frontend/tests/Workbench.live.test.tsx",
                "frontend/tests/Workbench.deployed.test.ts",
                "tests/README.md",
                "documents/Docker打包准则.md",
                "compose.yaml",
                "documents/Agent开发操作手册.md",
                "documents/从零开发文档摘要Agent.md",
                "examples/summary/01-tests.patch",
                "examples/summary/02-implementation.patch",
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
