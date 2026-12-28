"""Each test builds a small temporary git repository and runs the real script."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_manifest_versions.py"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


class Repo:
    def __init__(self, path):
        self.path = path
        self.git("init", "-q")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "core.hooksPath", "/dev/null")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.path, env=ENV, check=True,
            capture_output=True, text=True,
        ).stdout.strip()

    def write(self, path, text):
        target = self.path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def version(self, version, module="sale_demo"):
        self.write(f"{module}/__manifest__.py", repr({"name": module, "version": version}))

    def commit(self, message="change"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def check(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.path, env=ENV,
            capture_output=True, text=True,
        )


@pytest.fixture
def repo(tmp_path):
    repo = Repo(tmp_path)
    repo.version("19.0.1.0.0")
    repo.write("sale_demo/models.py", "a = 1\n")
    repo.base = repo.commit("base")
    return repo


def check_range(repo):
    return repo.check("--range", f"{repo.base}..HEAD")


def test_change_with_bump_passes(repo):
    repo.write("sale_demo/models.py", "a = 2\n")
    repo.version("19.0.1.0.1")
    repo.commit()
    assert check_range(repo).returncode == 0


def test_change_without_bump_fails(repo):
    repo.write("sale_demo/models.py", "a = 2\n")
    repo.commit()
    result = check_range(repo)
    assert result.returncode == 1
    assert "version is still 19.0.1.0.0" in result.stdout


def test_later_bump_does_not_repair_earlier_commit(repo):
    repo.write("sale_demo/models.py", "a = 2\n")
    repo.commit("forgot the bump")
    repo.version("19.0.1.0.1")
    repo.commit("late bump")
    result = check_range(repo)
    assert result.returncode == 1
    assert "found 1 problem(s)" in result.stdout


def test_lower_version_fails(repo):
    repo.version("19.0.0.9.0")
    repo.commit()
    assert "went down" in check_range(repo).stdout


def test_versions_are_compared_as_numbers(repo):
    repo.version("19.0.1.0.9")
    repo.base = repo.commit()
    repo.version("19.0.1.0.10")
    repo.commit()
    assert check_range(repo).returncode == 0


@pytest.mark.parametrize("version", ["1.0", "19.0.1.0", "19.0.1.0.x", None, 19.0])
def test_invalid_version_fails(repo, version):
    repo.version(version)
    repo.commit()
    assert check_range(repo).returncode == 1


def test_manifest_code_is_never_executed(repo):
    repo.write("sale_demo/__manifest__.py", "open('executed', 'w')")
    repo.commit()
    assert check_range(repo).returncode == 1
    assert not (repo.path / "executed").exists()


def test_only_the_changed_module_needs_a_bump(repo):
    repo.version("19.0.1.0.0", module="stock_demo")
    repo.base = repo.commit()
    repo.write("sale_demo/models.py", "a = 2\n")
    repo.version("19.0.1.0.1")
    repo.commit()
    assert check_range(repo).returncode == 0


def test_moving_a_file_affects_both_modules(repo):
    repo.version("19.0.1.0.0", module="stock_demo")
    repo.base = repo.commit()
    repo.git("mv", "sale_demo/models.py", "stock_demo/models.py")
    repo.commit()
    assert "found 2 problem(s)" in check_range(repo).stdout


def test_new_and_deleted_modules_pass(repo):
    repo.version("19.0.1.0.0", module="new_demo")
    repo.commit()
    repo.git("rm", "-rq", "sale_demo")
    repo.commit()
    assert check_range(repo).returncode == 0


def test_documentation_and_outside_files_are_ignored(repo):
    repo.write("sale_demo/README.md", "docs")
    repo.write("Makefile", "all:")
    repo.commit()
    assert check_range(repo).returncode == 0


def test_extra_ignore_pattern(repo):
    repo.write("sale_demo/i18n/it.po", "x")
    repo.commit()
    assert check_range(repo).returncode == 1
    result = repo.check("--range", f"{repo.base}..HEAD", "--ignore", "*.po")
    assert result.returncode == 0


def test_staged_mode_counts_only_staged_changes(repo):
    repo.write("sale_demo/models.py", "a = 2\n")
    repo.git("add", "-A")
    repo.version("19.0.1.0.1")  # Bumped on disk but not staged.
    assert repo.check("--staged").returncode == 1
    repo.git("add", "-A")
    assert repo.check("--staged").returncode == 0


def test_staged_mode_works_before_the_first_commit(tmp_path):
    repo = Repo(tmp_path)
    repo.version("19.0.1.0.0")
    repo.git("add", "-A")
    assert repo.check("--staged").returncode == 0


def test_unknown_commit_is_an_error_not_a_pass(repo):
    assert repo.check("--range", "missing..HEAD").returncode == 2


def test_hook_blocks_a_commit(repo):
    for name in ("scripts/check_manifest_versions.py", "scripts/setup-hooks.sh",
                 ".githooks/pre-commit"):
        repo.write(name, (ROOT / name).read_text())
    repo.commit()
    subprocess.run(["bash", "scripts/setup-hooks.sh"], cwd=repo.path, env=ENV, check=True)

    repo.write("sale_demo/models.py", "a = 2\n")
    with pytest.raises(subprocess.CalledProcessError):
        repo.commit()
    repo.version("19.0.1.0.1")
    repo.commit()
