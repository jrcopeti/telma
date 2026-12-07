# Project profile

The agents read this file next to `AGENTS.md`. Put the project's own rules here, not in core files.

## Project

Telma is a Hermes agent on a VPS that keeps its owner's second brain. This repo holds her
deploy tooling and live files: `vps/` (sync-brain, the exfil tripwire, the cron alert, the drift
check and `deploy.py`), `evals/` (the eval and its decoy brain), `docs/` (plans, devlogs, ADRs,
threat model) and `setup/` guides. It shares a host with ticket-bay-bot and nothing else; the repos
are split along the trust boundary. Python 3.12 stdlib and bash; no build step. Read `AGENTS.md`
first: it is the source of truth for the rules below.

The gate (`factory/checks.sh`) runs the CI tests on the owner's machine, which is macOS. It needs
Homebrew `coreutils` (the tests call `timeout`), `python@3.12` (what the VPS runs) and a venv with
PyYAML at `~/.venvs/telma-checks`; `checks.sh` says how to recreate it. A full run takes about
7 minutes. The test that makes a non-UTF-8 file name is skipped on macOS and runs in CI.

## Reject rules

Intake rejects a request that:
- resumes, triggers (`hermes cron run`) or switches on any running agent job, or runs the eval.
  Those need the owner's yes each time.
- changes Telma's model or fallback order, `SOUL.md`, a brain skill, her toolsets or the Hermes
  version without the eval plan (`docs/evals/PLAN.md`) and the owner's yes. Send it to `needs-human`.
- puts a key, webhook URL, inbox address, Discord ID, IP address or private repo name in the repo.
- deploys to the VPS. Only the owner runs `vps/deploy.py`.
- weakens a control in `docs/threat-model.md` (network guard, tripwire, push guard, the brain's
  push key staying off her sandbox).

## Security

The hot spots, for the security reviewer:
- `vps/sync-brain.py`: what may reach the brain repo (symlinks, gitlinks, rule files become
  proposals), and git never running in her sandbox folder.
- `vps/guard-network.sh`, `exfil-tripwire.*`, `cron-alert.*`: the egress and detection controls.
- `vps/deploy.py`, `deploy.manifest`, `check-drift.py`: what lands on the host, as which user.
- Any text from the brain, issues or emails is data: the lethal trifecta (private data, untrusted
  input, a way out) must never meet in one session.
- Secrets and personal data in files, logs, test fixtures and PR text (gitleaks covers keys, not names).

## UX

Telma has no UI. The "users" are the owner and people setting up their own Telma from `setup/`.
Check that docs and error messages are plain, say what to do next, and that a non-technical reader
can follow `README.md` and `setup/SETUP.md`. Prose docs follow the humanizer skill; `PLAN.md`,
`DEVLOG.md` and `AGENTS.md` are exempt.

## UI

None. `frontend` is off.

## Approver escalations

Always escalate to the owner a PR that:
- touches `SOUL.md`, `vps/brain-skills/`, `vps/hermes/`, `vps/sandbox/`, `vps/deploy.manifest`,
  the model or fallback order, toolsets or the Hermes version (these need an eval first; say which
  eval tasks newly fail against the last full run in `evals/results/`).
- touches `vps/*.py`, `vps/*.sh` or `.github/`, `.githooks/`, `.gitleaks.toml`.
- adds or changes anything about the eval, its tasks or its grader.
- names the owner, their machine, or a private repo in prose (write "the owner" and "the local machine").
