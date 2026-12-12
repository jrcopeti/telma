#!/usr/bin/env bash
# The factory's gate runs this in each job's worktree; it must exit 0 only when the branch is good.
# Mirrors the jobs in .github/workflows/tests.yml and secret-scan.yml, and the unit tests of
# check-brain.yml; keep them in step. The `brain-template` job of check-brain.yml is left out on
# purpose: it checks out another repo over the network.
set -euo pipefail

# macOS has no `timeout`, and the vps tests call it. Expose only that one tool from Homebrew's
# GNU coreutils, so no other macOS tool is shadowed.
if ! command -v timeout >/dev/null 2>&1 && command -v gtimeout >/dev/null 2>&1; then
  shim="$(mktemp -d)"; trap 'rm -rf "$shim"' EXIT
  ln -s "$(command -v gtimeout)" "$shim/timeout"; PATH="$shim:$PATH"
fi

# Production runs Python 3.12 (newer ones warn where it does not). Use the venv made with
# `python3.12 -m venv ~/.venvs/telma-checks && ~/.venvs/telma-checks/bin/pip install pyyaml` when it exists.
[ -d "$HOME/.venvs/telma-checks/bin" ] && PATH="$HOME/.venvs/telma-checks/bin:$PATH"

need() { echo "checks: $1" >&2; exit 1; }
command -v timeout >/dev/null 2>&1 || need "no 'timeout': brew install coreutils"
command -v gitleaks >/dev/null 2>&1 || need "gitleaks is needed: brew install gitleaks"
python3 -c 'import sys; assert sys.version_info[:2] >= (3, 12)' 2>/dev/null \
  || need "Python 3.12 or newer is needed: brew install python@3.12, then make the venv named above"
python3 -c 'import yaml' 2>/dev/null || need "PyYAML is needed: make the venv named above"

python3 -m unittest vps/test_sync_brain.py
python3 -m unittest setup/test_check_brain.py
# Step 7's tests (#137). The guard keeps the gate green until that step merges; then drop it.
if [ -f setup/test_verify.py ]; then python3 -m unittest setup/test_verify.py
else echo "checks: setup/test_verify.py is not there yet, skipped" >&2; fi
bash vps/test-memory-diff.sh
bash vps/test-triage-gate.sh
bash vps/test-exfil-tripwire.sh
bash vps/test-tripwire-health.sh
bash vps/test-cron-alert.sh
python3 -m unittest vps/test_check_drift.py vps/test_check_drift_adversarial.py vps/test_deploy.py \
  vps/test_deploy_adversarial.py vps/test_deploy_adversarial2.py vps/test_deploy_adversarial3.py \
  vps/test_deploy_adversarial4.py vps/test_deploy_tags.py vps/test_adversarial_2b.py \
  vps/test_adversarial_2b_round2.py vps/test_adversarial_2b_round3.py vps/test_adversarial_2b_round4.py \
  vps/test_placeholders.py vps/test_step3b_files.py evals/test_run_refusal.py
python3 evals/decoy-brain/generate.py --check
python3 -m unittest evals/test_grade.py evals/test_tasks.py evals/test_report.py evals/test_remote.py evals/test_eval_profile.py

# No secrets or personal data: the same scan as the pre-commit hook, on the branch's commits.
gitleaks git --config .gitleaks.toml --no-banner .
