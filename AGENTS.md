# Telma

Telma, a Hermes agent on a VPS that keeps its owner's second brain. She shares the host
with ticket-bay-bot (jrcopeti/ticket-bay-bot); the repos are split along the same
trust boundary as the agents.

- **Running agents:** ask the owner before resuming, triggering (`hermes cron run`) or switching on
  any job, every time. After an interrupted command, check what partly ran before saying nothing
  ran: remote commands keep running.
- **Eval before a change:** before changing Telma's model or fallback order, `SOUL.md`, a brain
  skill, her toolsets or the Hermes version, run the eval (`docs/evals/PLAN.md`; `--repo-soul` for `SOUL.md`) with the owner's
  yes. A task that newly fails against the last full run (`evals/results/`) blocks the change.
  Tasks that already failed there don't block it, but say which ones still fail. The owner can waive
  the eval for one `SOUL.md` deploy with `deploy.py --skip-eval` (`docs/deploy/PLAN.md`);
  only the owner decides that, and nothing else is waivable.
- **Software factory:** `factory/` and `.claude/` hold the installed software-factory
  (`factory/installed.json` has the version). Settings are in `factory/config.json`, the project's
  rules in `factory/project.md`, the gate in `factory/checks.sh`. Only the owner edits `config.json`
  and `checks.sh`. Running it (`/factory run`) needs the owner's yes, like any agent job.
- **Hermes docs:** Context7 library `/nousresearch/hermes-agent` (architecture: `/cclank/hermes-wiki`).
  The running source on the VPS wins when they differ.
- **Hook setup, once per clone:** `git config core.hooksPath .githooks`. The pre-commit hook runs
  gitleaks on staged changes; CI runs it on the full history.
- **Host scripts and the gate:** Python 3.12 (production's version), standard library and bash, no
  build step. `vps/deploy.py`, `vps/check-drift.py` and `evals/run.py` import PyYAML, so put
  `~/.venvs/telma-checks/bin` first on `PATH`; without it they fail with `No module named 'yaml'`.
  The gate (`factory/checks.sh`) runs on the owner's macOS machine and does that itself; it needs
  Homebrew `coreutils` (the tests call `timeout`) and `python@3.12`, and says how to recreate the
  venv. A full run takes about 7 minutes. The test that makes a non-UTF-8 file name is skipped on
  macOS and runs in CI. Optional: direnv with `PATH_add "$HOME/.venvs/telma-checks/bin"` in a local
  `.envrc` (add it to `.git/info/exclude`; it names a path on your machine) does the `PATH` for you
  in the repo.
- **No secrets or personal data:** no keys, webhook URLs, inbox address, Discord IDs, IP addresses,
  private repo names.
- **Brain inbox:** recent Telma decisions not yet triaged are in `~/brain/inbox/`.
