#!/usr/bin/env bash
# Shows the per-commit check in a temporary repository.
# Commit B forgets the version bump and commit C adds it too late.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

cp -r "$root/addons" "$work/"
cd "$work"
git init -q
git config user.name "Demo"
git config user.email "demo@example.com"
git config core.hooksPath /dev/null

manifest="addons/demo_library/__manifest__.py"
model="addons/demo_library/models/library_book.py"
save() { git add -A && git commit -q -m "$1"; }
set_version() { sed -i "s/\"version\": \".*\"/\"version\": \"$1\"/" "$manifest"; }

save "Initial modules"
base="$(git rev-parse HEAD)"

echo "# change A" >> "$model"
set_version 19.0.1.0.1
save "A: change model and bump version"

echo "# change B" >> "$model"
save "B: change model, forget the bump"

set_version 19.0.1.0.2
save "C: bump version too late"

if python3 "$root/scripts/check_manifest_versions.py" --range "$base..HEAD"; then
    echo "The check should have failed on commit B." >&2
    exit 1
fi
