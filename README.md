# Odoo Manifest Version Check

[![Tests](https://github.com/Mahshid-Shams/Odoo-manifest-version-check/actions/workflows/tests.yml/badge.svg)](https://github.com/Mahshid-Shams/Odoo-manifest-version-check/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white)
![Git](https://img.shields.io/badge/Git_hooks-F05032?logo=git&logoColor=white)
![Bash](https://img.shields.io/badge/Bash-4EAA25?logo=gnubash&logoColor=white)

A CI check and git hook that stop an Odoo module from changing without a new version in its `__manifest__.py`.

This is a clean, generic rebuild of a task from my DevOps internship. It uses no company code, data or infrastructure details. The modules in `addons/` are small examples written for this repository.

## The problem

Odoo runs a module's migration scripts only when its version goes up, and the version is how a team knows what is deployed. A forgotten bump is easy to miss in code review, so this project checks it automatically.

## How it works

```mermaid
flowchart LR
    DEV[Developer] --> HOOK{pre-commit hook}
    HOOK -->|Version missing| FIX[Commit blocked]
    HOOK -->|OK| PR[Pull request]
    PR --> CI{GitHub Actions}
    CI -->|One bad commit| FAIL[Check fails]
    CI -->|All commits OK| PASS[Check passes]

    S[check_manifest_versions.py] -.-> HOOK
    S -.-> CI
```

| Part | Role |
|---|---|
| `scripts/check_manifest_versions.py` | All the rules, in one place |
| `.githooks/pre-commit` | Quick feedback on staged changes. Can be skipped with `--no-verify` |
| `.github/workflows/manifest-version-check.yml` | The real gate. Checks every commit in a pull request |

## Rules

| Change in a commit | Result |
|---|---|
| Module files changed and version raised | Pass |
| Module files changed, same version | Fail |
| Version lowered | Fail |
| Version missing or not like `19.0.1.0.0` | Fail |
| New module with a valid version | Pass |
| Module deleted | Pass |
| Only `README*` or `*.md` files changed | Pass |
| Files outside any module changed | Pass |

## Try it

You need Linux or WSL2, git, Bash and Python 3.10 or newer. Odoo is not needed.

```bash
git clone https://github.com/Mahshid-Shams/Odoo-manifest-version-check.git
cd Odoo-manifest-version-check
bash scripts/demo.sh
```

The demo makes three commits in a temporary repository. Commit B forgets the bump, and commit C adds it too late:

```text
PASS  e4cb77d A: change model and bump version
FAIL  8dd641d B: change model, forget the bump
      addons/demo_library: files changed but version is still 19.0.1.0.1
PASS  7175775 C: bump version too late

Checked 3 commit(s), found 1 problem(s).
```

## Usage

Enable the hook once after cloning, because git does not turn on hooks from a repository by itself:

```bash
bash scripts/setup-hooks.sh
```

Run the check by hand:

```bash
# Staged changes
python3 scripts/check_manifest_versions.py --staged

# Every commit on this branch
python3 scripts/check_manifest_versions.py --range origin/main..HEAD

# Also ignore translation files
python3 scripts/check_manifest_versions.py --staged --ignore "*.po"
```

Exit codes: `0` passed, `1` version problem, `2` git error.

To block merging when the check fails, make it a required status check in the repository's branch protection settings.

## Design decisions

**Each commit is compared with its parent.** Comparing only the start and end of a pull request would hide a bad commit behind a later bump. Here, every commit has to be correct by itself.

**The hook and CI share one script.** Two copies of the rules would slowly become different, and a commit could pass locally but fail in CI.

**Manifests are parsed, not executed.** The script uses `ast.literal_eval`, so code placed in a manifest never runs.

**Versions are compared as numbers.** As text, `19.0.1.0.10` would sort before `19.0.1.0.9`.

**No dependencies.** The script needs only git and the Python standard library.

## Tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

The tests build temporary git repositories and run the real script against them, including the hook blocking a commit.

## Limitations

- Merge commits are skipped, so a change made while resolving a conflict is not checked.
- Squash merging creates a new commit on `main`. Only the original pull request commits are checked.
- With `git commit --amend`, the hook compares against the commit being amended and may ask for another bump. CI still gives the correct result.

## License

MIT
