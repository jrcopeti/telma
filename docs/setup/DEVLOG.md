# Devlog: setup

## Branches

| Branch | Step | State |
|---|---|---|
| `docs/setup-plan` | 1 | merged |
| `docs/setup-plan-no-fork` | plan change: no fork, step 2b | PR to open |

## 2026-11-27: design

- Designed in a grill session, from the README's Quick Start promise of a `SETUP.md` and the course
  kit's module 8 guide as the template. The owner's calls are the Decisions in the plan.
- The owner first ran Telma in a Lima VM on the local machine, so a local target was added beside
  the VPS: Lima on a Mac, and a Linux box.
- An existing brain was narrowed to one made from `brain-template`, because Telma's skills, sandbox
  mounts and sync-brain all depend on its layout. That gave `check-brain.py`.
- `deploy.py` pushes `deploy/<date>-<n>` tags to `origin`, so a plain clone can't update: the fork
  became the default.
- The owner chose the VPS over a new Lima VM for the acceptance run. The real Telma already is
  `agent` there, so the user became a Step 0 value (`{{HOME}}`), and the timezone joined it.
- Prices were dropped from the guide on the owner's call: they depend on the model and change.
- `/code-review` on the first draft found `/home/agent` in 22 files, not two, and the `agent:agent`
  owner column, so `{{HOME}}` was a bigger change than planned, and it touches `SOUL.md`. A fixed
  `agent` was weighed: the local machine had 4.6 GB free (Colima and Docker Desktop VMs hold most
  of the disk), too little for a Lima test. The owner kept the configurable user because the
  module 8 guide creates `agent` too, so a course student already has one. Step 3 split into 3a to
  3c, `{{AGENT_NAME}}` (default Telma) joined `SOUL.md`'s change, and a clash check (step 8) went
  before the run.
- The same review found that `check-drift.py` expects ticket-bay-bot's install (step 2 now covers a
  Telma-only host), that `deploy.py` already reads `drift.HOST`, and docs missing from the table.
  No `vps/` file holds a Discord ID, so the IDs stay in Hermes's `.env`.

## 2026-11-30: no fork

- The owner asked for a setup without a fork. The fork was there because `deploy.py` pushes its tags
  to `origin`; it also can't be private, since GitHub keeps a fork of a public repo public, so the
  user's tags and changes would be public.
- Weighed: a plain clone with a host record, a private copy made with `gh` (no code change, but a
  GitHub repo per user), tags kept only in the clone (lost with the clone), and an installer on the
  host (a redesign). The owner chose the plain clone, with the repo still tracking every deploy and
  the host keeping a root-owned copy in `/var/lib/telma/<user>/deploys.jsonl` that brings lost
  records back. Root-owned because Telma runs as the agent user, so a log in her home could be
  rewritten by a prompt-injected Telma.
- A user's model chain moves to the values file through `{{KEY:default}}` placeholders, so the repo
  keeps showing the owner's chain. The private copy stays as an aside for users who change code.
- `/code-review` on the draft found that a plain clone's `origin` is the owner's repo: `deploy.py`
  would read the owner's `deployed`, and the user's local `deploy/*` tags would clash with the
  owner's on `git pull`. A `PUSH_TAGS=no` switch didn't fix that. The record moved to
  `refs/telma/` by default, which a pull never touches; `DEPLOY_TAGS=origin` keeps pushed tags for
  the owner. Telling a plain clone apart by `origin`'s URL was weighed and dropped: the owner's
  clone has the same `origin`.
- The same review: a model value in the owner's values file would change her model with no eval,
  so the checks refuse one for `agent` on `agents-vps`; model IDs hold colons, so the key ends at
  the first one; the private copy pushes only `main` and updates from `upstream`; the log's folders
  are root's too, and refs come back only on commits reachable from `origin/main`.
- Added step 2b; steps 3a, 3b, 7 and 9 changed. Step 2's branch needs no change and merges after this.
