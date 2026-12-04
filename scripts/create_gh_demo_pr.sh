#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_NAME=""
VISIBILITY="private"
DRY_RUN=0

usage() {
  cat <<'USAGE'
Usage: scripts/create_gh_demo_pr.sh [--repo OWNER/NAME] [--public] [--dry-run]

Creates a private GitHub demo repository by default, pushes this reviewer project
on main, creates a branch with a seeded token-expiration bug, and opens a PR.
--dry-run builds the same two local commits in a temporary directory without
creating a GitHub repository or PR.
USAGE
}

fail() {
  printf 'Error: %s\n' "$1" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --repo)
      (($# >= 2)) || fail "--repo needs OWNER/NAME"
      REPO_NAME="$2"
      shift 2
      ;;
    --public)
      VISIBILITY="public"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      fail "unknown option: $1"
      ;;
  esac
done

if [[ -n "$REPO_NAME" && ! "$REPO_NAME" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  fail "repository must be OWNER/NAME"
fi

command -v git >/dev/null 2>&1 || fail "git is required"
command -v rsync >/dev/null 2>&1 || fail "rsync is required"
if ((DRY_RUN == 0)); then
  command -v gh >/dev/null 2>&1 || fail "GitHub CLI (gh) is required"
  gh auth status || fail "sign in with 'gh auth login' first"
  if [[ -z "$REPO_NAME" ]]; then
    REPO_NAME="groundwork-pr-reviewer-demo-$(date +%Y%m%d-%H%M%S)"
  fi
  if gh repo view "$REPO_NAME" >/dev/null 2>&1; then
    fail "repository already exists: $REPO_NAME (choose a new name; nothing was changed)"
  fi
fi

DEMO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/groundwork-gh-demo.XXXXXX")"
cleanup() {
  status=$?
  if ((status == 0)); then
    rm -rf "$DEMO_DIR"
  else
    printf 'Temporary checkout retained for recovery: %s\n' "$DEMO_DIR" >&2
  fi
}
trap cleanup EXIT

rsync -a \
  --exclude='.git/' \
  --exclude='.venv/' \
  --exclude='__pycache__/' \
  --exclude='*.pyc' \
  --exclude='evaluation/latest_ai_results.json' \
  "$PROJECT_ROOT/" "$DEMO_DIR/"

mkdir -p "$DEMO_DIR/demo_app"
cat > "$DEMO_DIR/demo_app/session.py" <<'PY'
def is_token_valid(token):
    if token is None:
        return False
    if token.expired:
        return False
    return True
PY
cat > "$DEMO_DIR/demo_app/test_session.py" <<'PY'
from types import SimpleNamespace

from demo_app.session import is_token_valid


def test_expired_token_is_rejected():
    assert not is_token_valid(SimpleNamespace(expired=True))
PY
cat >> "$DEMO_DIR/README.md" <<'README'

## GitHub reviewer demo

This repository includes a small token-validation example. The demo PR inserts an
early success return before the expiration check; the reviewer should flag that
changed line and explain that expired tokens may be accepted. The test file gives
repository context; the reviewer workflow does not execute pull request code.
README

if ((DRY_RUN == 1)); then
  git -C "$DEMO_DIR" init --initial-branch=main >/dev/null
  git -C "$DEMO_DIR" config user.name "Groundwork Demo"
  git -C "$DEMO_DIR" config user.email "groundwork-demo@example.invalid"
else
  GH_LOGIN="$(gh api user --jq .login)"
  GH_USER_ID="$(gh api user --jq .id)"
  git -C "$DEMO_DIR" init --initial-branch=main >/dev/null
  git -C "$DEMO_DIR" config user.name "$GH_LOGIN"
  git -C "$DEMO_DIR" config user.email "${GH_USER_ID}+${GH_LOGIN}@users.noreply.github.com"
fi

git -C "$DEMO_DIR" add -A
git -C "$DEMO_DIR" commit -m "Add Groundwork reviewer and token demo"

if ((DRY_RUN == 0)); then
  VISIBILITY_FLAG="--private"
  [[ "$VISIBILITY" == "public" ]] && VISIBILITY_FLAG="--public"
  gh repo create "$REPO_NAME" "$VISIBILITY_FLAG" \
    --description "Private demo repository for testing the Groundwork AI PR reviewer" \
    --source "$DEMO_DIR" --remote origin --push
  printf 'Created GitHub repository: %s\n' "$REPO_NAME"
fi

BRANCH="demo/seeded-token-expiration-bug"
git -C "$DEMO_DIR" switch -c "$BRANCH" >/dev/null
python3 - "$DEMO_DIR/demo_app/session.py" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
source = path.read_text()
old = "    if token.expired:\n"
if source.count(old) != 1:
    raise SystemExit("Could not find the expected demo insertion point")
path.write_text(source.replace(old, "    return True\n" + old, 1))
PY
git -C "$DEMO_DIR" add demo_app/session.py
git -C "$DEMO_DIR" commit -m "Add early return before token expiration check"

echo "Demo PR branch diff:"
git -C "$DEMO_DIR" --no-pager diff main...HEAD -- demo_app/session.py

if ((DRY_RUN == 1)); then
  printf '\nDry run complete. No GitHub repository or pull request was created.\n'
  exit 0
fi

git -C "$DEMO_DIR" push --set-upstream origin "$BRANCH"
PR_URL="$(gh pr create \
  --repo "$REPO_NAME" \
  --base main \
  --head "$BRANCH" \
  --title "Test Groundwork: catch expired-token bypass" \
  --body "This demo intentionally returns success before checking token expiration. Groundwork should cite the added early-return line and explain the behavior. No merge is intended.")"
printf '\nCreated pull request: %s\n' "$PR_URL"

SECRET_NAMES="$(gh secret list --repo "$REPO_NAME" --json name --jq '.[].name' 2>/dev/null || true)"
if ! printf '%s\n' "$SECRET_NAMES" | grep -Fxq 'OPENAI_API_KEY'; then
  cat <<'NOTICE'
OPENAI_API_KEY is not listed as a repository Actions secret. The PR exists, but
its reviewer workflow will fail closed until you add that secret in GitHub:
Settings → Secrets and variables → Actions → New repository secret.
Then rerun the failed Groundwork workflow for this pull request.
The script never reads or uploads your OpenAI API key.
NOTICE
fi
