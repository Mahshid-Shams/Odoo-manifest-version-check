#!/usr/bin/env python3
"""Fail when an Odoo module changes without a version bump in its manifest.

Two modes share the same rules:

  --staged           compare the staged changes with HEAD (pre-commit hook)
  --range BASE..HEAD compare every commit in the range with its parent (CI)

Only the Python standard library and git are needed.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import re
import subprocess
import sys
from pathlib import PurePosixPath

MANIFEST = "__manifest__.py"

# <Odoo series>.<major>.<minor>.<patch>, for example 19.0.1.0.0
VERSION_RE = re.compile(r"[0-9]+\.0\.[0-9]+\.[0-9]+\.[0-9]+")

# Documentation changes do not need a new module version.
DEFAULT_IGNORES = ("README*", "*.md")


class ManifestError(Exception):
    """The manifest cannot be read or has no usable version."""


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="surrogateescape",
    )
    return result.stdout


def split_paths(output: str) -> list[str]:
    return [path for path in output.split("\0") if path]


def find_modules(tree: str) -> set[str]:
    """Return every directory in the tree that contains a manifest."""
    paths = split_paths(git("ls-tree", "-r", "-z", "--name-only", "--full-tree", tree))
    return {
        str(PurePosixPath(path).parent)
        for path in paths
        if PurePosixPath(path).name == MANIFEST
    }


def owning_module(path: str, modules: set[str]) -> str | None:
    """Return the closest parent directory that is a module."""
    for parent in PurePosixPath(path).parents:
        if str(parent) in modules:
            return str(parent)
    return None


def is_ignored(path: str, patterns: list[str]) -> bool:
    name = PurePosixPath(path).name
    return any(
        fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(path, pattern)
        for pattern in patterns
    )


def read_version(tree: str, module: str) -> str:
    """Read the version without executing the manifest."""
    path = MANIFEST if module == "." else f"{module}/{MANIFEST}"
    source = git("show", f"{tree}:{path}")
    try:
        manifest = ast.literal_eval(source.strip())
    except (ValueError, SyntaxError) as error:
        raise ManifestError("the manifest is not a valid Python dictionary") from error
    if not isinstance(manifest, dict):
        raise ManifestError("the manifest is not a valid Python dictionary")

    version = manifest.get("version")
    if version is None:
        raise ManifestError("the manifest has no 'version' key")
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise ManifestError(
            f"version {version!r} is not in the form 19.0.1.0.0"
        )
    return version


def as_numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def compare_trees(old: str, new: str, ignores: list[str]) -> list[str]:
    """Return one error message for each module that breaks the rules."""
    # --no-renames reports a moved file in both its old and new module.
    changed = split_paths(
        git("diff-tree", "-r", "-z", "--name-only", "--no-renames", old, new)
    )
    old_modules = find_modules(old)
    new_modules = find_modules(new)

    touched = {
        owning_module(path, new_modules)
        for path in changed
        if not is_ignored(path, ignores)
    }

    errors = []
    for module in sorted(name for name in touched if name is not None):
        try:
            new_version = read_version(new, module)
        except ManifestError as error:
            errors.append(f"{module}: {error}")
            continue

        if module not in old_modules:
            continue  # A new module only needs a valid version.

        try:
            old_version = read_version(old, module)
        except ManifestError:
            continue  # The old manifest was broken and this change repairs it.

        if new_version == old_version:
            errors.append(f"{module}: files changed but version is still {new_version}")
        elif as_numbers(new_version) < as_numbers(old_version):
            errors.append(
                f"{module}: version went down from {old_version} to {new_version}"
            )
    return errors


def empty_tree() -> str:
    return git("hash-object", "-t", "tree", "/dev/null").strip()


def check_staged(ignores: list[str]) -> list[str]:
    has_head = (
        subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", "HEAD"], capture_output=True
        ).returncode
        == 0
    )
    old = "HEAD" if has_head else empty_tree()
    # write-tree turns the index into a tree, so unstaged edits are not counted.
    return compare_trees(old, git("write-tree").strip(), ignores)


def check_range(commit_range: str, ignores: list[str]) -> tuple[int, list[str]]:
    lines = git(
        "rev-list", "--reverse", "--no-merges", "--parents", commit_range, "--"
    ).splitlines()
    errors = []
    for line in lines:
        commit, *parents = line.split()
        old = parents[0] if parents else empty_tree()
        subject = git("show", "-s", "--format=%h %s", commit).strip()
        commit_errors = compare_trees(old, commit, ignores)
        print(f"{'FAIL' if commit_errors else 'PASS'}  {subject}")
        for error in commit_errors:
            print(f"      {error}")
        errors.extend(commit_errors)
    return len(lines), errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="check staged changes")
    mode.add_argument("--range", metavar="BASE..HEAD", help="check each commit")
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="PATTERN",
        help="extra file pattern that needs no version bump (repeatable)",
    )
    args = parser.parse_args()
    if args.range is not None and ".." not in args.range:
        parser.error("--range must look like BASE..HEAD")
    ignores = [*DEFAULT_IGNORES, *args.ignore]

    try:
        if args.staged:
            errors = check_staged(ignores)
            for error in errors:
                print(f"FAIL  {error}")
        else:
            count, errors = check_range(args.range, ignores)
            print(f"\nChecked {count} commit(s), found {len(errors)} problem(s).")
    except subprocess.CalledProcessError as error:
        print(f"git failed: {error.stderr.strip()}", file=sys.stderr)
        return 2

    if errors:
        print(f"Raise 'version' in {MANIFEST} in the same commit as the change.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
