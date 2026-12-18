# Setup: a SETUP.md that a user's coding agent follows to set up their own Telma

**Goal:** a user hands `setup/SETUP.md` to their coding agent (Claude Code, Codex, Cursor), which sets
up their own Telma on their own host, keeping their own brain, and stops at each ☝️ step where it
needs them. The user clones the repo; no fork and no copy of it of their own (their brain is
their one GitHub repo). The guide follows the m8 guide: a Doctor Agent brief, Step 0 decisions with
a default where there is one, a **Done when** check per step,
☝️ stops, secrets typed only in the user's own terminal, and a Traps section.

**Reader:** someone who uses a coding agent but doesn't write code (owner, 2026-11-30). The agent
does the technical work; the guide's words, its ☝️ stops, Verify and updates are written for a
reader who can't read a diff. People who never open a terminal are out of scope for now: they need
a one-click install and a hosted brain, a different product.

**Done when:** a fresh agent with no context from this work has run `setup/SETUP.md` end to end as a
new user on the VPS, Verify passes (with `check-drift.py` clean), the README's Quick Start links the
guide, its ☝️ stops for Discord and GitHub have screenshots, and the guide carries a "Last
verified" date.

**Status:** steps 1, 2, 2b, 3a, 3b, 3c, 4, 5 and 7 are done (#122, #124, #126, #127, #149, #155, #156, #137). The history is in the [devlog](DEVLOG.md).

## Decisions

- **The user gets their own Telma** with their own brain, Discord server and OpenRouter key; Telma
  only, no ticket-bay-bot and no shared host (owner, 2026-11-27).
- **Three targets, and only Step 1 differs:** a VPS, a Lima VM on a Mac, or a Linux box. There is no
  default: Step 0 asks the user whether Telma runs on their Mac or on a rented server, in plain
  words (a Mac: no server to rent, but Telma sleeps when the Mac does; a server: always on, a
  monthly bill, ssh). A Linux box is offered to a user who says they have one (owner, 2026-11-30).
  After Step 1 every step is the same, run through the access Step 0 chose (`ssh`, `limactl shell`
  with scripts on stdin, or local `sudo -iu`). Windows/WSL 2 is one line, untested; Hermes straight
  on macOS is out (no systemd or rootless Docker).
- **`vps/` stays the single source** of every file the setup installs. `setup/` holds only the
  guide, `check-brain.py` and `answers.example`.
- **The private values file** in the clone's git directory holds: `OWNER_NAME`, `AGENT_NAME`
  (default `Telma`), `USER` and `HOME` (default `agent`, `/home/agent`) and `TIMEZONE`, filled in as
  `{{…}}` on copy and on check; the optional `MODEL`, `FALLBACK_1` and `FALLBACK_2`, which override
  the model placeholders' defaults; `DEPLOY_TAGS`, read by `deploy.py` and `check-drift.py`; and
  `TELMA_SOLO=1`, which the guide writes: the host has Telma alone, so only her Hermes install is
  compared (the owner's host leaves it unset and keeps all three required).
  Files are byte-for-byte the tested ones
  after that substitution, and for the owner every filled file is what is live today. The repo, its
  docs and scripts keep the name Telma.
- **The user is never an existing one.** m8 creates `agent` too, so a user may already have one
  running Hermes; Step 1 stops and asks for another name if the user exists.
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
  key ends at the first colon, since model IDs hold colons (`…:free`), and may hold digits. Every
  placeholder in a YAML file is quoted, so the raw repo file stays valid YAML. The repo still shows
  the owner's chain. `check-drift.py` and `deploy.py` refuse a model value in the owner's clone
  (`DEPLOY_TAGS=origin` and `origin` is `jrcopeti/telma`, matched in its ssh and https forms, with or
  without `.git`), so the owner's model changes only in git, through the eval. Not keyed on `agent`
  and `agents-vps`: those are the defaults every user starts from.
- **A user's own chain needs no eval.** In any other clone, the model values are applied with the
  "untested" warning; the eval gate on the model keys stays for the owner's clone (owner,
  2026-11-30).
- **No prices anywhere in the guide:** they depend on the model and change (owner, 2026-11-27).
- **The eval is optional,** described for users who want it, run on their own OpenRouter key, and
  only on their yes. It is recommended when they chose an untested chain or Hermes version.
- **The user clones `jrcopeti/telma`; no fork** (owner, 2026-11-30). A fork of a public repo can't
  be private, so a fork would make the user's tags and changes public. `deploy.py`'s "main as
  pushed" check stays: a plain clone's `origin/main` is upstream's. The install and every update go
  through releases (below); the user never runs `git pull`.
- **A private copy is the advanced aside for users who change code.** `gh repo create --private`,
  push only `main` to it (not a mirror, which would carry the owner's `deployed` and `deploy/*`
  tags), and add `jrcopeti/telma` as `upstream`. Updating there is by hand: fetch only the release
  tags (`git fetch upstream 'refs/tags/v*:refs/tags/v*'`; the guide says to ignore any that isn't `vX.Y.Z`), merge a release, push
  `main` and that tag to their own `origin`, then `deploy.py` with a yes per file. `--update` is for
  plain clones only.
- **The repo still tracks every deploy, in the user's own refs.** `DEPLOY_TAGS` is required in the
  values file; without it `deploy.py` and `check-drift.py` stop, so a new clone of the owner's can't
  quietly change how it records (owner, 2026-11-30). `DEPLOY_TAGS=local`, which the guide writes,
  keeps the record in `refs/telma/deployed` and `refs/telma/deploy/<date>-<n>`, never reads
  `origin`'s `deployed` or `deploy/*`, and never pushes; fetches take only `v*` tags, and
  refs outside `refs/tags` never clash with the owner's tags. `DEPLOY_TAGS=origin` keeps today's
  behaviour, `deployed` and `deploy/<date>-<n>` tags pushed to `origin`, for the owner and for a
  private copy; a failed push still stops the run there. `check-drift.py` reads `deployed` from
  whichever place the setting names.
- **The host keeps a copy of the record:** one JSON line per event in
  `/var/lib/telma/<user>/deploys.jsonl`. A deploy's line is written once the copy ran (the commit,
  the files, whether the eval ran or was skipped); a tag gets its own line only once it is made, so
  a declined tag never comes back; each move of `deployed` gets a line too, `--deployed` included. The file is root's
  with mode 644, and `/var/lib/telma/` and `/var/lib/telma/<user>/` are root's with mode 755, so the
  agent user, and a prompt-injected Telma, can read the log but not change it. `deploy.py` brings
  back missing refs from it, only on commits reachable from `origin/main`, so a lost clone or a new
  laptop keeps the history. It restores them before it numbers a new `deploy/<date>-<n>`, so a new
  clone never reuses a number. Keyed by user, so `telma-test` and `agent` stay apart.
- **Users follow releases, not `main`** (owner, 2026-11-30). The owner cuts a release as an
  annotated tag `vX.Y.Z` ([semver](https://semver.org); owner, 2026-12-12), only on a commit that is `deployed` on the owner's host. Its
  message says in plain words what changed, what the user will notice, and whether the eval ran,
  or that the owner skipped it (a waived `SOUL.md` deploy can be released; owner, 2026-11-30). `deploy.py` accepts HEAD at a release tag on `origin/main`
  as well as `main` as pushed.
- **What each number means,** for a user's own Telma (owner, 2026-12-12). Major: the user must do
  something beyond `--update` (a new or renamed values-file key, a manifest or brain-layout change, a
  Hermes major jump). Minor: new behaviour, or changed files that `--update` applies by itself. Patch:
  fixes, and docs that change no live file. A pre-release tag (`v1.1.0-rc.1`) is never offered to a
  user. The first release is `v1.0.0` (step 12, before the acceptance run). The tag message says why the number was chosen.
  A release is exactly `vX.Y.Z` (`^v[0-9]+\.[0-9]+\.[0-9]+$`): anything else is not one. A pushed tag
  is never moved or deleted; a mistake gets a new patch. "Descends" is checked by git ancestry, never
  by tag date. When the target's major is higher than the deployed one, `--update` prints the tag
  message and the manual steps first, and asks a separate yes (or stops) before it checks anything out.
- **The install starts from the highest release,** not from `main`: the guide checks it out
  before the first deploy, so `deployed` is a release from the start.
- **Updating is one command and one yes.** `deploy.py --update` fetches the `v*` tags, finds
  the highest version that descends from the deployed commit, prints its notes, asks one yes, checks
  it out, and applies all of it: the copied files, the Hermes config keys, the jobs and the brain
  skills, the parts a per-file deploy only prints steps for. Then it restarts and runs Verify. It
  never offers a release that is older than, or not after, what is deployed; then it says there is
  nothing to update. The per-file yes stays for the owner and for private copies.
- **For a user, the release's eval record is the eval** (owner, 2026-11-30). AGENTS.md's eval rule
  covers the owner's Telma. A user's `--update` takes the release's record instead of a results
  file, since the user's filled files differ from the owner's only in placeholder values. A release
  whose eval the owner skipped, or a user on an untested chain or Hermes version, is named before
  the yes. AGENTS.md says this in step 8c, when `--update` exists.
- **Verify speaks plainly.** `setup/verify.py` runs `check-drift.py` and `check-brain.py` and says
  "all good", or for each problem what is wrong and what to do (ask the agent, or the command), in
  words a reader who can't read a diff follows. The raw output stays a flag away for the agent.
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
| 2 | Read `TELMA_HOST` and `TELMA_USER` once in `check-drift.py`; make `deploy.py`, the smoke scripts and `evals/` use them instead of `agents-vps` and `/home/agent`. Add `TELMA_SOLO=1`: a host with Telma alone compares only her install; without it the bot's install and `/opt/hermes-guard` are required, as today. Refuse `root` and `ticket-bay-bot` as the user, and another user while the manifest says `/home/agent` (`check-drift.py`, `deploy.py`, `--deployed`, the eval's `run.py`). | Tests cover unset and set values, a Telma-only fake host with and without `TELMA_SOLO`, and each refusal; the owner's check is clean. | Done 2026-12-01 (#122) |
| 2b | `deploy.py` and `check-drift.py` require `DEPLOY_TAGS` and keep the record in `refs/telma/` (`local`) or in pushed tags (`origin`); `deploy.py` appends the deploy, tag and `deployed` lines to `/var/lib/telma/<user>/deploys.jsonl` (root, file 644, folders 755) and brings back missing refs from it, only on commits reachable from `origin/main`, before it numbers a new deploy. The owner's values file gets `DEPLOY_TAGS=origin`. | Tests cover a missing `DEPLOY_TAGS` (stops), a `local` clone that never reads or pushes `origin`'s `deployed` or `deploy/*`, a fetch of `release/*` after the owner pushes a `deploy/*` tag of the same name, a declined tag left out of the restore, a `deployed` moved by `--deployed` restored, a lost clone whose refs come back from the log, a log line naming a commit off `origin/main` (refused), a new clone's deploy numbered after the restored refs, and two users' logs kept apart; the owner's next deploy writes the first line and its tag is pushed as before. | Done 2026-12-07 (#124) |
| 3a | Fill placeholders in the manifest's host path and owner column (`{{HOME}}`, `{{USER}}`) and in `subset` mode before comparing; `deploy.py` prints the `hermes config set` commands filled. Add `{{KEY:default}}` placeholders, the key ending at the first colon and allowed digits (widen `PLACEHOLDER` in `check-drift.py`), and refuse model values in the owner's clone; apply a user's with the untested warning, past the eval gate. | Tests cover a home other than `/home/agent` in every mode, `{{FALLBACK_1:…:free}}` used and overridden, every raw YAML file still parsing, a model value refused in the owner's clone for each `origin` URL form, and a model value applied for a user on `agent` and `agents-vps`. | Done 2026-12-05 (#126) |
| 3b | Put `{{HOME}}` in `deploy.manifest`, `config.overrides.yaml`, `brain-triage-prompt.txt` and both `*.hooks.yaml`, and `{{TIMEZONE}}` and the three model placeholders in `config.overrides.yaml`. | The owner's check is clean with the placeholders filled and no model values set. | Done 2026-12-07 (#127) |
| 3c | Put `{{HOME}}` and `{{AGENT_NAME:Telma}}` in `SOUL.md` (the default keeps the owner's values file as it is: a placeholder with no default and no value stops the check). | Tests cover `{{AGENT_NAME:Telma}}` used and overridden; the eval ran with the owner's yes, or the owner waived it; the owner's check is clean. | Done 2026-12-09 (#149); eval waived by the owner (`lint-1` flaky, filled file equals live); live check clean, `deployed` moved to `3a4b02a` |
| 3d | **Triage hour:** `triage-gate.sh` takes its timezone from `{{TIMEZONE}}`: change its manifest mode from `exact` to `redacted` and replace `TZ=Europe/Berlin` with `TZ={{TIMEZONE}}`. | Tests cover the hour computed in the filled timezone and `TRIAGE_HOUR` still overriding it; `test-triage-gate.sh` still passes; a missing `TIMEZONE` stops the check before ssh, as in 3b; the owner's check is clean with `TIMEZONE=Europe/Berlin`, the filled file equal to the live one. | Built 2026-12-07; waiting for the owner's live check and deploy |
| 3e | **The eval's model:** `evals/eval_profile.py` reads the model from the filled `config.overrides.yaml` (the `MODEL` placeholder and its default) instead of naming it, so `trial.py` keeps a user's trials answered by the user's own chain. No eval is run. | Tests cover the stamp's model with no `MODEL` in the values file (the default) and with one set, and a trial answered by another model still discarded; the default equals the `deepseek/deepseek-v4.1-flash` the last full run stamped. | done 2026-12-07 |
| 4 | `vps/hermes/VERSION` pins the Hermes release and commit; `check-drift.py` compares them with `hermes --version` and prints a `version` line. | The check reports the version line; a fake host with another version shows drift. | done 2026-12-09 (#155) |
| 5 | Write `setup/check-brain.py`, its tests and its CI job. | It passes on a copy of `brain-template` and names each missing path on a broken copy. | done 2026-12-09 (#156) |
| 6 | Generalise `vps/kill-switch.md` (any host is the default, ticket-bay-bot one aside), and write `~` for the agent user's home in `vps/README.md` and `brain-skills/README.md`. | Each reads correctly for a host with Telma alone under another user. | done 2026-12-09 (#154) |
| 7 | Write `setup/verify.py`: plain words over `check-drift.py` and `check-brain.py`, raw output behind a flag. | Tests cover all good, drift, a missing brain path and an unreachable host, each with the line a user sees and what to do. | done 2026-12-12 (#137) |
| 8a | **Releases:** `deploy.py` accepts HEAD at a release tag on `origin/main` as well as `main` as pushed. Write how the owner cuts a release (an annotated tag `vX.Y.Z` chosen by the rules in Decisions, only on a commit that is `deployed`, its message saying in plain words what changed, what the user will notice and whether the eval ran) in `docs/deploy/PLAN.md`. | Tests cover HEAD at a release tag on `origin/main` (accepted), a release tag off `origin/main` (refused), a tag not shaped `vX.Y.Z` such as `release/x` or `v1.0` (not a release) and `main` as pushed (still accepted). | todo |
| 8b | **`deploy.py --update`, the files:** fetch the `v*` tags, find the highest version that descends from the deployed commit, print its notes, ask one yes, check it out and copy its files. For plain clones only. | Tests cover an update across two releases, a deployed commit that is not a release, a higher version that isn't after the deployed commit (not offered), a pre-release tag (never offered), a version sorted by number not text (`v1.10.0` after `v1.9.0`), a release tag off `origin/main` (refused), a jump to a higher major (the manual steps shown and a separate yes asked), a tag not shaped `vX.Y.Z` (ignored) and nothing to update. The fetch in `vps/test_deploy_tags.py` takes `v*` instead of `release/*`; until 8b lands the code still fetches `release/*`. | todo |
| 8c | **`deploy.py --update`, the rest:** also apply the release's Hermes config keys, jobs and brain skills, restart, and run Verify (`setup/verify.py`, step 7). Take the release's eval record in place of a results file. AGENTS.md's eval rule names the user's case. | Tests cover a release changing a config key, a job and a brain skill (all applied), a release with a skipped eval named before the yes, a user on an untested chain told before the yes, and Verify run after the restart. | todo |
| 9 | Write `setup/SETUP.md` and `setup/answers.example` for the reader above, with screenshots for the Discord and GitHub ☝️ stops (no IDs in them), plus a CI check that every `vps/` path the guide names exists. Step 1b (lock the machine) on a VPS turns SSH passwords off with a drop-in that sorts before the provider's (`00-keys-only.conf`, setting `PasswordAuthentication no` and `KbdInteractiveAuthentication no`; a provider's `50-cloud-init.conf` can say `PasswordAuthentication yes`, and sshd keeps the first value it reads), then checks that `sudo sshd -T` prints `passwordauthentication no` and `kbdinteractiveauthentication no` before anything else goes on the host, and stops on any other output. | The guide covers Step 0 (with the Mac or server question), the install from the highest release, Verify, Updating (`deploy.py --update`) and the private-copy aside, and Step 1b writes the drop-in and stops unless both lines read `no`; CI is green. | todo |
| 10 | Check `telma-test` can't clash with the live agents: systemd unit names, gateway ports, rootless Docker, `/opt/hermes-guard`, the network guard's uid rules, alert webhooks. | Each shared piece is listed in the devlog as separate or handled, and the owner says go. | todo |
| 11 | Run the guide as `telma-test` on the VPS with a fresh agent, from a plain clone; fix the guide and add Traps from the run; link it from the README; add "Last verified"; delete `telma-test`. | Verify passes on the run, `check-drift.py` is clean for `telma-test`, its refs came back from its host log in a second clone, `deploy.py --update` took it to a newer release, and the user is gone afterwards. | todo |
| 12 | **First release `v1.0.0`:** write `CHANGELOG.md` at the repo root with the `changelog-generator` skill (Keep a Changelog layout, one `1.0.0` section from the history to the release commit, in plain words), state in `docs/deploy/PLAN.md` that each release adds a section to it, then the owner cuts the annotated `v1.0.0` tag with the Decisions' notes. An owner step, run with Claude's help, never a factory job. | `CHANGELOG.md` has a `1.0.0` section; `git tag -l v1.0.0` shows an annotated tag on a commit that is `deployed` and on `origin/main`, its message saying what changed, what the user will notice and whether the eval ran; `deploy.py --update` offers it to a clone that is older than it (after 8b). | todo |

## Needs the owner

- A yes before each `check-drift.py` or `deploy.py` run against the live host (steps 3c, 3d, 4, 8b, 8c, 11).
- Step 2b's first full deploy: until the owner runs one, the deploy line and the pushed `deploy/*` tag are tested but not seen live (only a `--deployed` line is in the host log).
- Step 3d: the live `check-drift.py` run with `TIMEZONE=Europe/Berlin` (the filled file equal to the live one), then a yes to deploy `triage-gate.sh`, whose manifest mode changes.
- Step 12: the `v1.0.0` tag, cut by the owner on a `deployed` commit after steps 8c and 9 and before step 11 (the acceptance run installs from it), with the eval line in its message. The owner cuts a later release (a patch is enough) for step 11's `--update` check. Step 12 never gets the `factory` label, and its issue is filed with `sync-issues.py --no-factory 12`.
- Step 8a: each release, cut by the owner as `vX.Y.Z`, with its plain-words notes and the reason for its number. Step 8c's tests run on a fake host; its live try is step 11, after `v1.0.0`.
- Labelling: the factory has no dependency order, so the owner puts `factory` on a later step once what it needs has merged: 7 after 5, 8b after 8a, 8c after 7 and 8b, 9 after 3d, 3e and 8c; 12 is never labelled (owner step, after 8c and 9).
- Step 10: the go for a second Hermes on the live host.
- Step 11: a yes to create `telma-test`; the ☝️ steps (a throwaway Discord server, a test brain from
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
| [docs/evals/PLAN.md](../evals/PLAN.md) | The eval stamps the model from the filled config. | 3e |
| [vps/kill-switch.md](../../vps/kill-switch.md), [vps/brain-skills/README.md](../../vps/brain-skills/README.md) | Any host and user. | 6 |
| [docs/deploy/PLAN.md](../deploy/PLAN.md), [vps/README.md](../../vps/README.md) | Releases (`vX.Y.Z`, what each number means) and how the owner cuts one (8a); `deploy.py --update` (8b, 8c). | 8a–8c |
| [AGENTS.md](../../AGENTS.md) | The eval rule covers the owner's Telma; a user's update takes the release's eval record. | 8c |
| [README.md](../../README.md) | Quick Start links `setup/SETUP.md`. | 11 |
| [docs/deploy/PLAN.md](../deploy/PLAN.md) | Each release adds a section to `CHANGELOG.md`. | 12 |

## Open

- **The Lima and VPS branches of Step 1 aren't re-run** by the acceptance run; they rest on the
  owner's earlier runs.
- **The acceptance run is by an agent, not a non-developer.** Whether the guide reads well for its
  reader is only checked when one tries it.
