#!/usr/bin/env bash
# Run once after cloning: tells git to use the hooks stored in this repository.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
chmod +x .githooks/pre-commit
git config core.hooksPath .githooks
echo "Git hooks enabled from .githooks/"
