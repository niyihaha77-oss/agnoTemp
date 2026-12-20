"""模拟外部工具的只读版本响应，不安装软件或连到真实 Docker 引擎。"""

import io
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


class EnvironmentTest(unittest.TestCase):
    def run_checks(self, *args, python="3.13.4", missing="", **overrides):
        from scripts import check_env

        versions = {
            "git": "git version 2.45.2.windows.1",
            "uv": "uv 0.11.25",
            "node": "v22.22.2",
            "npm": "10.9.8",
            "docker": "29.7.2 linux",
            "compose": "v2.24.0-desktop.1",
            **overrides,
        }

        def execute(cmd, **kwargs):
            tool = Path(cmd[0]).stem
            if tool == "docker" and cmd[1] == "compose":
                tool = "compose"
            self.assertTrue("--version" in cmd or "version" in cmd)
            self.assertGreater(kwargs["timeout"], 0)
            text = versions[tool]
            if isinstance(text, Exception):
                raise text
            return subprocess.CompletedProcess(cmd, 0, stdout=text, stderr="")

        report = io.StringIO()
        with (
            patch("platform.python_version", return_value=python),
            patch("shutil.which", side_effect=lambda name: None if name == missing else name),
            patch("subprocess.run", side_effect=execute),
            redirect_stdout(report),
        ):
            status = check_env.main(list(args))
        return status, report.getvalue()

    def test_supported_versions_and_windows_git(self):
        for node in ("v22.22.2", "v24.15.0"):
            with self.subTest(node=node):
                status, report = self.run_checks("--require-docker", node=node)
                self.assertEqual(status, 0, report)
                for tool in ("Git", "uv", "Python", "Node.js", "npm", "Docker", "Compose"):
                    self.assertIn(tool, report)

    def test_node_must_match_a_supported_stable_release(self):
        for node in ("v22.22.1", "v23.5.0", "v24.14.9", "v25.0.0", "v22.22.2-rc.1", "unknown"):
            with self.subTest(node=node):
                status, report = self.run_checks(node=node)
                self.assertEqual(status, 1, report)
                self.assertIn("[失败] Node.js", report)

    def test_collects_all_failures_without_echoing_command_output(self):
        status, report = self.run_checks(
            git="git version 2.35.9",
            missing="uv",
            python="3.14.0",
            npm=subprocess.TimeoutExpired("sensitive command", 10),
        )
        self.assertEqual(status, 1)
        for tool in ("Git", "uv", "Python", "npm"):
            self.assertIn("[失败] " + tool, report)
        self.assertNotIn("sensitive", report)
        self.assertIn("Compose", report)

    def test_container_requirements_are_optional_for_local_development(self):
        for change in (
            {"missing": "docker"},
            {"docker": "1.11.1 linux"},
            {"docker": "29.0.0 windows"},
            {"docker": subprocess.TimeoutExpired("docker", 10)},
            {"compose": "v2.23.9"},
        ):
            with self.subTest(change=change):
                status, report = self.run_checks(**change)
                self.assertEqual(status, 0)
                self.assertIn("[可选]", report)
                status, report = self.run_checks("--require-docker", **change)
                self.assertEqual(status, 1)
                self.assertIn("[失败]", report)
