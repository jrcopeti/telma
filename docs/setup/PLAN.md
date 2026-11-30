# Setup: a SETUP.md that a user's coding agent follows to set up their own Telma

**Goal:** a user hands `setup/SETUP.md` to their coding agent (Claude Code, Codex, Cursor), which sets
up their own Telma on their own host, keeping their own brain, and stops at each ☝️ step where it
needs them. The user clones the repo; no fork and no GitHub repo of their own. The guide follows
the m8 guide: a Doctor Agent brief, Step 0 decisions with defaults, a **Done when** check per step,
☝️ stops, secrets typed only in the user's own terminal, and a Traps section.

**Done when:** a fresh agent with no context from this work has run `setup/SETUP.md` end to end as a
new user on the VPS, Verify passes (with `check-drift.py` clean), the README's Quick Start links the
guide, and the guide carries a "Last verified" date.

**Status:** step 2 in progress; the plan dropped the fork on 2026-11-30. The history is in the
[devlog](DEVLOG.md).

## Decisions

- **The user gets their own Telma** with their own brain, Discord server and OpenRouter key; Telma
  only, no ticket-bay-bot and no shared host (owner, 2026-11-27).
- **Three targets, and only Step 1 forks:** a VPS (the default), a Lima VM on a Mac, or a Linux box.
  After Step 1 every step is the same, run through the access Step 0 chose (`ssh`, `limactl shell`
  with scripts on stdin, or local `sudo -iu`). Windows/WSL 2 is one line, untested; Hermes straight
  on macOS is out (no systemd or rootless Docker).
- **`vps/` stays the single source** of every file the setup installs. `setup/` holds only the
  guide, `check-brain.py` and `answers.example`.
- **Five values are filled in on copy and on check:** `{{OWNER_NAME}}`, `{{AGENT_NAME}}` (default
  `Telma`), `{{USER}}` and `{{HOME}}` (default `agent`, `/home/agent`), and `{{TIMEZONE}}`. They come
  from the private values file in the clone's git directory, which also holds the optional model
  values and `DEPLOY_TAGS`. Files are byte-for-byte the tested ones
  after that substitution, and for the owner every filled file is what is live today. The repo, its
  docs and scripts keep the name Telma.
- **The user is never an existing one.** m8 creates `agent` too, so an user already has one running Hermes; Step 1 stops and asks for another name if the user exists.
- **Laptop-side scripts read the host and user from `TELMA_HOST` and `TELMA_USER`** (defaults
  `agents-vps`, `agent`), read once in `check-drift.py`, which `deploy.py` and `evals/` reuse.
- **The Discord IDs stay out of the repo.** They live only in Hermes's `.env`; the guide sets them.
- **The brain comes from `brain-template`:** new (the default) or an existing one made from it.
  Telma depends on its layout: her skills live in its `skills/`, the sandbox mounts its rule files,
  and sync-brain pushes only its folders. Notes from another tool: start a fresh brain and drop them
  into `inbox/`; no migration tool.
- **`setup/check-brain.py` checks that contract** (the mounted paths, the four skills, the folders
  sync-brain pushes) in Step 0 and again in Verify, and lists what is missing.
- **The agent refuses to go on while the brain repo is public.** The deploy key with write access is
  a ☝️ step.
- **The model: the agent asks which chain the user wants.** The default is the tested chain in
  `config.overrides.yaml`. A different chain is allowed: the agent says it is untested (the
  injection results differ by model) and goes on with it. No free-only option.
- **A different chain goes in the values file, not the repo.** The three model lines in
  `config.overrides.yaml` become placeholders with a default, `{{MODEL:<tested model>}}`,
  `{{FALLBACK_1:…}}` and `{{FALLBACK_2:…}}`: a value in the file wins, else the default is used. The
  key ends at the first colon, since model IDs hold colons (`…:free`). The repo still shows the
  owner's chain. `check-drift.py` and `deploy.py` refuse a model value for the owner's Telma
  (`agent` on `agents-vps`), so the owner's model changes only in git, through the eval.
- **No prices anywhere in the guide:** they depend on the model and change (owner, 2026-11-27).
- **The eval is optional,** described for users who want it, run on their own OpenRouter key, and
  only on their yes. It is recommended when they chose an untested chain or Hermes version.
- **The user clones `jrcopeti/telma`; no fork** (owner, 2026-11-30). A fork of a public repo can't
  be private, so a fork would make the user's tags and changes public. `deploy.py`'s "main as
  pushed" check stays: a plain clone's `origin/main` is upstream's. Updating is `git pull`, then
  `deploy.py`.
- **A private copy is the aside for users who change code.** `gh repo create --private`, push only
  `main` to it (not a mirror, which would carry the owner's tags), and add `jrcopeti/telma` as
  `upstream`. Updating there is `git fetch upstream`, a merge, then `deploy.py`.
- **The repo still tracks every deploy, in the user's own refs.** By default `deploy.py` keeps its
  record in `refs/telma/deployed` and `refs/telma/deploy/<date>-<n>`, never reads or fetches
  `origin`'s tags for it, and never pushes. Refs outside `refs/tags` never clash with the owner's
  tags on a `git pull`, so a plain clone needs no setting. `DEPLOY_TAGS=origin` in the values file
  keeps today's behaviour, `deployed` and `deploy/<date>-<n>` tags pushed to `origin`, for the owner
  and for a private copy; a failed push still stops the run there. `check-drift.py` reads
  `deployed` from whichever place the setting names.
- **The host keeps a copy of the record:** one JSON line per deploy (the tag, the commit, the files,
  whether the eval ran or was skipped) in `/var/lib/telma/<user>/deploys.jsonl`. The file is root's
  with mode 644, and `/var/lib/telma/` and `/var/lib/telma/<user>/` are root's with mode 755, so the
  agent user, and a prompt-injected Telma, can read the log but not change it. `deploy.py` brings
  back missing refs from it, only on commits reachable from `origin/main`, so a lost clone or a new
  laptop keeps the history. Keyed by user, so `telma-test` and `agent` stay apart.
- **Discord only.** The guide says other platforms exist in Hermes but this setup covers only
  Discord: the hooks post through Discord webhooks. `#alerts` is a channel her bot can't read.
- **Every safety piece is set up,** no hardening switch, except **the canary, which is optional**
  (it needs an outside service).
- **Hermes is pinned** in `vps/hermes/VERSION`, which `check-drift.py` compares with the host. A
  newer version is allowed and flagged untested, as a model change is.
- **The acceptance run is on the VPS, as a new user `telma-test`,** deleted afterwards, with its own
  Discord server and `#alerts`. The local machine has no room for a Lima VM. The run skips Step 1b
  (the machine is already locked); the VPS and Lima branches of Step 1 are written from the owner's
  own runs. The test agent touches nothing of `agent`'s or `ticket-bay-bot`'s, and the owner
  approves each job switch-on.

## Steps

Each step is one branch and one PR. Steps 2 to 4 change the drift check and deploy for the owner's
Telma too; each ends with `check-drift.py` clean against the live host and nothing to deploy.

| # | Step | Done when | Status |
|---|---|---|---|
| 1 | Write this plan and its devlog; link them from AGENTS.md. | The owner merges it. | Done |
| 2 | Read `TELMA_HOST` and `TELMA_USER` once in `check-drift.py`; make `deploy.py`, the smoke scripts and `evals/` use them instead of `agents-vps` and `/home/agent`. Make `INSTALLS` cover a host with Telma alone; the bot's install and `/opt/hermes-guard` are checked only where present. | Tests cover unset and set values and a Telma-only fake host; the owner's check is clean. | in progress |
| 2b | `deploy.py` and `check-drift.py` keep the record in `refs/telma/` by default and in pushed tags with `DEPLOY_TAGS=origin`; `deploy.py` appends each deploy to `/var/lib/telma/<user>/deploys.jsonl` (root, file 644, folders 755) and brings back missing refs from it, only on commits reachable from `origin/main`. The owner's values file gets `DEPLOY_TAGS=origin`. | Tests cover a plain clone that never reads or pushes `origin`'s tags, a `git pull` after the owner pushes a tag of the same name, a lost clone whose refs come back from the log, a log line naming a commit off `origin/main` (refused), and two users' logs kept apart; the owner's next deploy writes the first line and its tag is pushed as before. | todo |
| 3a | Fill placeholders in the manifest's host path and owner column (`{{HOME}}`, `{{USER}}`) and in `subset` mode before comparing; `deploy.py` prints the `hermes config set` commands filled. Add `{{KEY:default}}` placeholders, the key ending at the first colon, and refuse model values for the owner's Telma. | Tests cover a home other than `/home/agent` in every mode, a default holding a colon used and overridden, and a model value refused for `agent` on `agents-vps`. | todo |
| 3b | Put `{{HOME}}` in `deploy.manifest`, `config.overrides.yaml`, `brain-triage-prompt.txt` and both `*.hooks.yaml`, and `{{TIMEZONE}}` and the three model placeholders in `config.overrides.yaml`. | The owner's check is clean with the placeholders filled and no model values set. | todo |
| 3c | Put `{{HOME}}` and `{{AGENT_NAME}}` in `SOUL.md`. | The eval ran with the owner's yes, or the owner waived it; the owner's check is clean. | todo |
| 4 | Pin Hermes: add `vps/hermes/VERSION`; `check-drift.py` compares it with `hermes --version`. | The check reports the version line; a fake host with another version shows drift. | todo |
| 5 | Write `setup/check-brain.py`, its tests and its CI job. | It passes on a copy of `brain-template` and names each missing path on a broken copy. | todo |
| 6 | Generalise `vps/kill-switch.md` (any host is the default, ticket-bay-bot one aside), and write `~` for the agent user's home in `vps/README.md` and `brain-skills/README.md`. | Each reads correctly for a host with Telma alone under another user. | todo |
| 7 | Write `setup/SETUP.md` and `setup/answers.example`, plus a CI check that every `vps/` path the guide names exists. | The guide covers Step 0 to Verify, Updating (`git pull`, then `deploy.py`) and the private-copy aside; CI is green. | todo |
| 8 | Check `telma-test` can't clash with the live agents: systemd unit names, gateway ports, rootless Docker, `/opt/hermes-guard`, the network guard's uid rules, alert webhooks. | Each shared piece is listed in the devlog as separate or handled, and the owner says go. | todo |
| 9 | Run the guide as `telma-test` on the VPS with a fresh agent, from a plain clone; fix the guide and add Traps from the run; link it from the README; add "Last verified"; delete `telma-test`. | Verify passes on the run, `check-drift.py` is clean for `telma-test`, its tags came back from its host log in a second clone, and the user is gone afterwards. | todo |

## Needs the owner

- A yes before each `check-drift.py` or `deploy.py` run against the live host (steps 2 to 4, 9).
- Step 2b: a yes to add `DEPLOY_TAGS=origin` to the owner's values file, and to create
  `/var/lib/telma/` on the live host (root), done by the next deploy.
- Step 3c: the eval with the owner's yes, or the owner's waiver; it changes `SOUL.md`.
- Step 8: the go for a second Hermes on the live host.
- Step 9: a yes to create `telma-test`; the ☝️ steps (a throwaway Discord server, a test brain from
  the template, an OpenRouter key); a yes for each job switch-on; a yes to delete the user.
- Any eval run: the owner's yes first.

## Docs to update

| Doc | What changes | Step |
|---|---|---|
| [AGENTS.md](../../AGENTS.md) | "Start here" names this plan. | 1 |
| [vps/README.md](../../vps/README.md) | `TELMA_HOST`, `TELMA_USER`, the placeholders, the values file, `VERSION`. | 2–4 |
| [docs/deploy/PLAN.md](../deploy/PLAN.md), [vps/README.md](../../vps/README.md) | `refs/telma/`, `DEPLOY_TAGS`, the host log and refs brought back from it. | 2b |
| [docs/evals/PLAN.md](../evals/PLAN.md) | How to run the eval against another host and user. | 2 |
| [docs/deploy/PLAN.md](../deploy/PLAN.md) | The filled-`SOUL.md` and values-file decisions cover the new placeholders. | 3a |
| [vps/kill-switch.md](../../vps/kill-switch.md), [vps/brain-skills/README.md](../../vps/brain-skills/README.md) | Any host and user. | 6 |
| [README.md](../../README.md) | Quick Start links `setup/SETUP.md`. | 9 |

## Open

- **The Lima and VPS branches of Step 1 aren't re-run** by the acceptance run; they rest on the
  owner's earlier runs.
- **Users follow `main` or release tags?** `main` needs nothing new; release tags are safer for a
  user but need the owner to cut releases. Decide before step 7.
