"""用临时 docker 替身验证构建脚本的失败语义，不触碰真实镜像和归档。"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def find_bash() -> str | None:
    if os.name == "nt":
        git = shutil.which("git")
        if git:
            bash = Path(git).parents[1] / "bin/bash.exe"
            if bash.is_file():
                return str(bash)
        return None
    return shutil.which("bash")


BASH = find_bash()
DOCKER = """#!/bin/bash
set -eu
echo "$1" >> calls
case "$1" in
    build)
        if [[ "$FAIL" == build ]]; then exit 13; fi
        ;;
    save)
        test "$2" = -o
        echo 'new archive' > "$3"
        if [[ "$FAIL" == save ]]; then exit 14; fi
        ;;
    *) exit 15 ;;
esac
"""


@unittest.skipUnless(BASH, "需要 Bash，Windows 可使用 Git Bash")
class BuildTest(unittest.TestCase):
    def run_script(self, stage: str, expected: int, calls: list[str]):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            project = work / "project with spaces"
            project.mkdir()
            script = project / "build_.sh"
            shutil.copy(ROOT / "build_.sh", script)
            # 服务副本可能使用不同的归档名。
            name = next(
                line.removeprefix("archive=")
                for line in script.read_text(encoding="utf-8").splitlines()
                if line.startswith("archive=")
            )
            archive = project / name
            archive.write_text("previous archive", encoding="utf-8")
            fake = work / "bin/docker"
            fake.parent.mkdir()
            fake.write_text(DOCKER, encoding="utf-8", newline="\n")
            fake.chmod(0o755)
            completed = subprocess.run(
                [
                    BASH,
                    "--noprofile",
                    "--norc",
                    "-c",
                    'export PATH="$PWD/bin:$PATH"; '
                    '[[ "$(command -v docker)" == "$PWD/bin/docker" ]] || exit 99; '
                    'bash "project with spaces/build_.sh"',
                ],
                cwd=work,
                env={**os.environ, "FAIL": stage},
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(completed.returncode, expected, completed.stderr)
            self.assertEqual((project / "calls").read_text().splitlines(), calls)
            self.assertEqual(
                archive.read_text(encoding="utf-8").strip(),
                "previous archive" if stage else "new archive",
            )
            self.assertEqual(list(project.glob(f".{name}.*")), [])

    def test_build_failure_skips_save(self):
        self.run_script("build", 13, ["build"])

    def test_save_failure_preserves_archive(self):
        self.run_script("save", 14, ["build", "save"])

    def test_success_replaces_archive(self):
        self.run_script("", 0, ["build", "save"])
