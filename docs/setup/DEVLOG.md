# Devlog: setup

## Branches

| Branch | Step | State |
|---|---|---|
| `docs/setup-plan` | 1 | merged |
| `feat/setup-2-host-user-env` | 2 | merged (#122) |
| `feat/setup-2b-deploy-tags` | 2b | code and tests done; PR open |
| `feat/issue-133-3e-the-eval-s` | 3e | code and tests done; PR open |
| `feat/issue-135-5-write-setup-check` | 5 | code and tests done; PR open |
| `docs/setup-plan-no-fork` | plan change: no fork (step 2b), releases and `--update` (7), plain Verify (8), steps renumbered | merged (#121) |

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
- Added step 2b; steps 3a, 3b, 7 and 9 changed (now 9 and 11). Step 2's branch needs no change and merges after this.
- The owner wants the guide to reach people who use agents but don't write code. Asked whether the
  no-fork design is enough: it removes a GitHub step, but a server, a deploy key, a Discord bot and
  a per-file deploy that asks the user to read diffs remain. Two audiences were weighed: people who
  use a coding agent but don't write code (reachable with this design) and people who never open a
  terminal (a different product). The owner chose the first.
- Added for that reader: Step 0 asks Mac or server, with no default (the owner's call, over making
  Lima the default); users follow releases the owner cuts; `deploy.py --update` with one yes;
  `setup/verify.py` in plain words; screenshots for the Discord and GitHub stops. Steps 7 and 8 are
  new; the old 7, 8 and 9 became 9, 10 and 11.
- `/code-review` on that change found twelve gaps, all fixed: updating is only `deploy.py --update`
  (no `git pull`); the install starts from the newest release, and `--update` offers only a release
  after the deployed commit; a private copy updates by hand with a yes per file; the model refusal
  is keyed on the clone that pushes tags to `jrcopeti/telma`, since `agent` and `agents-vps` are
  every user's defaults; `PLACEHOLDER` must allow digits for `FALLBACK_1`; refs are restored before
  a deploy is numbered; and wording left over from the fork.
- A third `/code-review` found thirteen more. The owner's calls: a user's update takes the
  release's eval record (AGENTS.md's eval rule covers the owner's Telma; it says so in step 7); a
  user's own chain is applied with the untested warning, past the eval gate; a release may contain
  a skipped eval, named in its notes; `DEPLOY_TAGS` is required, so a new clone of the owner's can't
  quietly stop pushing or start taking model values. The rest went into the steps: `--update`
  applies config keys, jobs and brain skills too; fetches take only `release/*`; the host log has
  tag and `deployed` lines; YAML placeholders are quoted; `origin`'s URL forms are matched.
- Three reviews found 9, 12 and 13 issues, more as the plan got more detailed. The owner shipped
  after the third; each step's own review checks the details against code.

## 2026-11-28: step 2

- `check-drift.py` reads `TELMA_HOST` and `TELMA_USER` once (a plain name or exit 2, since both end up
  in ssh and su command lines); `deploy.py`, `smoke-deploy.py` and `evals/` use `drift.HOST`,
  `drift.USER` and `drift.HOME`. The eval's `sync_profile.py` takes the home as its fourth argument.
- `INSTALLS` is now the agent user's own install; the bot's and `/opt/hermes-guard` are
  `OPTIONAL_INSTALLS`, compared only where the folder exists. A wrong `TELMA_USER` still shows as drift:
  the required install is unreadable.
- Tests: a Telma-only host under another user, a lone install, a present optional install still
  compared, a wrong user, and a bad value. All `vps/` and `evals/` suites pass; `smoke-deploy.py --local`
  passes. Still to do: the owner's `check-drift.py` against the live host, which needs the owner's yes.
- `/code-review` and the adversarial tester found no proved defect. Fixed from them: an empty
  `TELMA_USER` or `TELMA_HOST` exits 2 instead of meaning the live default; a dangling link where an
  optional install goes counts as drift; the `hermes` line says how many installs it compared;
  `deploy.py` refuses another `TELMA_USER` while the manifest's `/home/` paths say `agent` (it goes
  away with step 3a); `sync_profile.py` takes the home as an argument (its last check is main's prefix match again; see 2026-11-30).
- Superseded 2026-11-30 (below): a missing bot install or `/opt/hermes-guard` is drift on the owner's
  host again; `TELMA_SOLO=1` makes a Telma-only host compare her install alone.
- The live `check-drift.py` ran twice and could not reach the host (ssh timed out). It is still pending.

## 2026-11-30: step 2 reviewed again

- The live `check-drift.py` ran clean on the rebased branch: 18 of 18 in sync, hermes ok across 3
  installs, hooks ok, `deployed` at `bcd7732`.
- `/code-review` and the adversarial tester ran again. The owner's calls: `TELMA_SOLO=1` replaces
  "compared only where present", so a vanished bot install or guard is still drift on the owner's host.
- Fixed from them: `deploy.py --deployed` skipped the refusal of another user, and `check-drift.py`
  read `/home/agent` files for it. One `refuse_foreign_home` is now called from `check-drift.py`,
  `deploy.py`, `--deployed` and the eval's `run.py`; `root` and `ticket-bay-bot` can't be the user; every
  ssh call puts the host after `--`; a rejected value says which variable and what is allowed.
- Not changed: the eval's prompt names `{HOME}/brain` while `SOUL.md` says `/home/agent/brain`, which
  differs only for another user and step 3c fixes; the smoke test assumes the group is named like the
  user, true for the user the guide creates; `sync_profile.py` has one caller, which passes all four
  arguments.
- On the local machine `test_sync_brain.py` fails (73) because macOS has no `timeout`; the two interrupt
  tests in `test_deploy_adversarial2.py` fail under load and pass alone. Neither is from this change.
- A second adversarial round found that `sync_profile.py`'s last guard had become exact (`brain` then
  `/`, `:`, space or the end), so `/home/agent/brainstorm` and `brain.bak` passed it where main
  refused them. The owner's call: restore main's prefix guard; the config rewrite keeps the exact
  match. The eval's `run.py` refusal got its test (`evals/test_run_refusal.py`), and the README says
  "every direct ssh call", since the two `rsync -e` calls don't take `--`.

## 2026-12-01: step 2 merged

- #122 merged, just after midnight local time. The owner ran `deploy.py vps/cron-alert.py` from `main`
  afterwards: `already in sync`, nothing deployed. That reads the live file over ssh through the new
  settings and copies nothing, so a real copy through `deploy.py` has not run on the host; only
  `smoke-deploy.py` has run the copy's host side.
- Step 2b is next. It needs the owner's yes to add `DEPLOY_TAGS=origin` to the values file and to create
  `/var/lib/telma/` on the host; not given yet.

## 2026-12-01: step 2b, code

- `DEPLOY_TAGS` is read from `info/private-values` through `drift.deploy_tags()` and `drift.ref()`, so
  `check-drift.py` and `deploy.py` share it; both stop without it. The private values file is now
  read on every check, not only when a redacted file needs it.
- `local` keeps the record in `refs/telma/`. The deploy tag is an annotated tag object made with
  `git mktag` and `update-ref`, so it carries the same message as an `origin` tag; `deployed` is a plain
  ref. A `local` run fetches `main` with `--no-tags`, so no tag of origin's comes in beside it.
- `deploy_host.py` got two actions, `log` and `readlog`. The folders are made 755 by root and the file
  644; the last two folders and the file must be the process's own and closed to others' writes, and a
  link anywhere on the path stops the run.
- Lines: `deploy` (after the copy), `tag` (once made), `deployed` (each move). A failed write is
  printed with its line and does not undo the copy. A run restores from `tag` and `deployed` lines
  only, and only for commits on `origin/main`; `origin` mode restores locally and never pushes, and
  skips a tag origin already has.
- The owner said yes to `DEPLOY_TAGS=origin` in the values file, and it is there. Not done: nothing was
  run against the live host, so `/var/lib/telma/` doesn't exist yet; the owner's next deploy makes it
  and writes the first line, and runs the new folder code on the host's Python for the first time.
- Adversarial review of the code (a fresh agent, 18 tests in `vps/test_adversarial_2b.py`) found no
  broken criterion. Fixed: a restore line that can't be made (an empty or NUL message) is skipped, not
  fatal, since the log is root's and append-only; deploy tag names take ASCII digits only; a torn last
  log line no longer swallows the next event; `..` in the log folder is refused; the folders are
  `fchmod`ed on the opened fd, not `chmod` with `follow_symlinks=False`, which some Linux builds lack.
- Owner's call on the one open finding: `--deployed` finds `deployed` already on HEAD and, when the
  host's log has no `deployed` line for that commit, writes it (once; a log it can't read adds
  nothing). A failed write is then retried by `--deployed` alone.
- Second adversarial round and the code review's fixes: the by-hand note moved out of the command list
  (a `#` line with an apostrophe breaks a paste into zsh without interactive comments, the macOS
  default) and is printed after it, for `local` only, since an `origin` tag pushed by hand does come
  back from origin; the by-hand `local` tag is annotated and refuses a name already taken, like
  `make_ref`; the end of a deploy restores from the log again before it numbers the tag, so a tag
  another clone logged meanwhile takes its number (a few seconds' window remains, and `origin` mode
  is covered by the failing push); an existing log folder left closed is opened to 755.
- Left alone: `deploy.py` prints `git tag -f deployed … && git push -f origin deployed` when the
  `deployed` move is declined. It is unguarded and was already so; a follow-up could print
  `python3 vps/deploy.py --deployed` instead.
- Third adversarial round: the by-hand `local` tag one-liner removes only its own temporary tag (named
  after the deploy tag) and only after making it; a host log that can't be read at the end of a
  deploy, or a Ctrl-C there, now warns and still numbers and prints the tag, where it had dropped
  the tag step; the by-hand `deployed` line for a `local` clone is `python3 vps/deploy.py --deployed`,
  the guarded move that also writes the log line.

## 2026-12-04: the by-hand `deployed` line is the guarded move

- `deploy.py` printed `git tag -f deployed … && git push -f origin deployed` in `origin` mode when the
  `deployed` move was declined, and the same force-push in the message of a refused push. Both now print
  `python3 vps/deploy.py --deployed`, which refuses to go backwards, leases origin's tag and writes the
  host log line. This closes the "left alone" note in the 2b entry above.
- `test_deploy_adversarial3` checks that the refused-push output names the guarded command and no
  force-push.

## 2026-12-05: step 3a, placeholders

- `{{HOME}}` and `{{USER}}` are filled in the manifest's host path and owner column, and in `SOUL.md`,
  the config overrides, `jobs.overrides.yaml` and the job prompt. They come from `TELMA_USER`; a
  different `HOME=` or `USER=` in the values file stops the run, so the files and the ssh user can't
  disagree.
- `{{KEY:default}}`: the key is upper case, digits allowed, and ends at the first colon, so the default
  may hold colons (`…:free`). A value in the values file wins, else the default, else a stop.
- A YAML file is read first and its string values filled afterwards, so a value with a quote or a
  newline can't change the file's shape. The raw files stay valid YAML as long as each placeholder is quoted.
- `MODEL`, `FALLBACK_1` and `FALLBACK_2` in the values file are refused when `DEPLOY_TAGS=origin` and
  `origin` is `jrcopeti/telma` (ssh, ssh://, https, with or without `.git` or a trailing slash).
- `deploy.py` prints the config commands filled. When the values file sets a model key, it prints the
  model keys without `--eval-run` and says the chain is untested; a clone with none keeps the gate as
  it was (step 7 settles what a user's update takes instead).
- Nothing in the repo uses a placeholder yet beyond `{{OWNER_NAME}}`; 3b and 3c add them to the files.

- Review round (code review and an adversarial agent), fixed: the owner's clone is matched on any form of
  origin's URL (credentials, a port, `git://`, `www.`, a leading slash, case), as configured and after
  git's `insteadOf`; `DEPLOY_TAGS=local` is still not the owner's clone on purpose, since a user's plain
  clone has the same origin; a manifest comment is cut before filling, so it may name a placeholder; a
  key with an empty value is left out of the values; a `{{` that isn't a placeholder (a brace in a
  default, an unclosed one) stops instead of reaching a file raw; the values file is read once per run
  and again when it changes.
- Known and left: a placeholder in a YAML key isn't filled (values only); a quoted placeholder always
  yields a string, so it can't stand for a number; `{{UPPER:text}}` in prose is a placeholder; any one
  model key in the values file ungates the model keys (a user's chain needs no eval; step 7 settles
  what a user's update takes instead).
- Second review: the manifest line is split into fields before it is filled, so a filled value can never
  move a field boundary. A space in a manifest default isn't supported: it stops naming the placeholder,
  not the field count. The README says an ssh host alias for `origin` isn't resolved.

## 2026-12-05: step 3b, the placeholders in the files

- `{{HOME}}` replaces `/home/agent` in `deploy.manifest`, `config.overrides.yaml` (the terminal cwd, both
  sides of every brain mount, the skills directory and the three hook commands), `brain-triage-prompt.txt`
  and both `*.hooks.yaml`. The config overrides also take `{{TIMEZONE}}` and the three model keys, with the
  owner's chain as their defaults. Each placeholder in a YAML file is quoted, a hook command too, since a
  value starting with `{` would read as a flow map.
- `test_placeholders.py` checks that no file keeps the literal home, that the raw YAML files parse, that
  the owner's values fill the config to what is live, and that another home, timezone and model reach it.
- Not done yet: `check-drift.py` against the live host, which needs the owner's yes.
- Review round (code review and an adversarial agent), fixed: the manifest's owner column is
  `{{USER}}:{{USER}}` (3a already fills it), so a user on another home isn't chowned to `agent`; the new
  tests sit above the `__main__` guard; the mount is looked up by its container side, not an index;
  `test_step3b_files.py` (from the adversarial pass) mutation-guards the model keys and both hook files,
  and a forgotten or blank `TIMEZONE` stops before ssh; `test_placeholders.py`, `test_step3b_files.py` and
  `evals/test_run_refusal.py` now run in CI (3a's file never did); the refusal test checks the
  "outside /home/bob" message; `refuse_foreign_home`'s docstring and the README no longer say "until step 3".
- Known and left, in the plan's Open section: `triage-gate.sh` still hard-codes `TZ=Europe/Berlin`, and
  `evals/eval_profile.py` names the owner's model.
- The first live `check-drift.py` ran clean (18 of 18, hermes ok, hooks ok) with `TIMEZONE=Europe/Berlin`
  added to the owner's values file.

## 2026-12-07: steps 2b and 3b done

- The owner's values file already held `DEPLOY_TAGS=origin` and `TIMEZONE=Europe/Berlin`. `check-drift.py`
  against the live host, from `main` at `0452e30`: 18 of 18 in sync, hermes ok, hooks ok, so the files
  that 2b and 3b changed match what is live.
- The host's log is there: `/var/lib/telma/` and `/var/lib/telma/agent/` are root's with mode 755,
  `deploys.jsonl` is root's with mode 644. Its one line is a `deployed` move to `6cb47bb` (#124) of
  2026-12-04, made with `--deployed`. That is 2b's first line; no full deploy has run since.
- `deployed` (tag and host log) was still at `6cb47bb`, before #126 and #127. `deploy.py --deployed`
  needs the owner at a terminal, so the owner moves it; nothing was copied.
- Audit of the open steps before filing them: 3c's placeholder is `{{AGENT_NAME:Telma}}`, because the
  owner's values file has no `AGENT_NAME` and a placeholder with no default would stop the check.
  Step 4 now says what `VERSION` holds: `hermes --version` prints `Hermes Agent v0.23.2 (2026.9.24) ·
  stable · local ae2a81ccc00e`, while the check compares only the install's commit today.
- Found and left for the owner: step 7 needs Verify (step 8) to exist and is more than one PR;
  `triage-gate.sh` (`TZ=Europe/Berlin`) and `evals/eval_profile.py` (the model) have no step, though the
  plan says to settle them before step 9.

## 2026-12-07: step 7 split, and the two orphans get steps

- `deploy.py --deployed` moved `deployed` past #126 and #127; #129 (2b and 3b done) is merged.
- Old step 7 (releases and `--update`) ran Verify, which old step 8 wrote, and was several PRs. Verify is
  now step 7 (after `check-brain.py`, step 5). Releases and `--update` are 8a (HEAD at a release tag, how
  the owner cuts one), 8b (find, show and copy the newest release's files) and 8c (config keys, jobs, brain
  skills, restart, Verify, the release's eval record; AGENTS.md's eval rule). Nothing was filed under the
  old numbers.
- `triage-gate.sh` computes the triage hour with `TZ=Europe/Berlin`: step 3d makes it a `redacted` file
  with `TZ={{TIMEZONE}}`, as `SOUL.md` is. `trial.py` discards any trial answered by a model other than
  `eval_profile.MODEL`, so a user's own chain would discard every trial: step 3e reads the model from
  the filled config instead. Neither runs the eval.
- The factory has no dependency order (`factory/bin/job queue` lists every labelled issue, and
  `concurrency` is 3), so later steps are filed without the `factory` label and the owner adds it once
  what they need has merged (the plan's Needs the owner).
- Review round: the `--deployed` move is no longer listed as pending; step 9 waits for 3d and 3e too; 3d's
  Done when says a missing `TIMEZONE` stops and the filled file equals the live one; 3e's says the default
  equals the model the last full run stamped. A grep of `AGENTS.md`, `README.md`, `vps/README.md` and
  `docs/deploy/PLAN.md` found no mention of old steps 7 or 8.

## 2026-12-07: step 3d, the triage hour (#132)

- `vps/triage-gate.sh` computes its 09:00 hour with `TZ={{TIMEZONE}}`, and its manifest mode is `redacted`
  (was `exact`), so `check-drift.py` and `deploy.py` fill it from `info/private-values`. Unquoted, so the
  file filled with `Europe/Berlin` is byte-equal to the script on main before this change (a test).
- The raw-text fill pastes the value into a shell command, so `filled()` refuses a `TIMEZONE` that isn't
  letters, digits, `/`, `_`, `+` or `-`, with a plain message. Refusing was chosen over quoting: quoting would
  change the filled bytes and a quote in the value could still break it. YAML files, `fill_text` and
  `filled_yaml` are unchanged. A well-formed name that isn't a real zone still makes `date` fall back to UTC.
- Tests in `vps/test_step3b_files.py` (the gate's list in `checks.sh` names that file): the zone's hour with a
  stubbed `date`, `TRIAGE_HOUR` winning, the Berlin byte-equality, a missing `TIMEZONE` stopping both tools with
  exit 2 before the host, and the refused and accepted values.
- Still the owner's: the live `check-drift.py` run with `TIMEZONE=Europe/Berlin` and the deploy of
  `triage-gate.sh`. 3d stays built, not done, until then.

## 2026-12-07: step 3e, the eval's model

- `eval_profile.MODEL` is gone. `eval_model()` reads `model.default` of `vps/hermes/config.overrides.yaml`
  at HEAD, filled by check-drift's `filled_yaml` and `private_values` (a `MODEL` in the values wins, else the
  placeholder's default), once per run. `setup_stamp()` stamps it and `trial.verdict()` discards any trial
  answered by another model, so a user's own `MODEL` keeps their trials. The check-drift loading is one
  helper shared with `repo_soul()`.
- A model that can't be worked out (no values file, a placeholder with no value, no `model.default`) ends
  in `sys.exit` with the message. `run.py` calls `eval_model()` right after `repo_soul()`, before any host call.
- Tests: the default, a set `MODEL`, a discarded trial for both, the default equal to the model the last full
  run stamped, a `Stop` and a config without a model, and the run stopping before any host call.
  No eval was run; the fallback providers are still cleared by the profile.
- CI, after the owner's feedback on the PR: `eval-grader` failed because the stamp tests called
  `eval_model()`, which needs `info/private-values`; the gate passed locally only because the owner's
  machine has that file. The tests now patch `eval_model`. The merge of `origin/main` conflicted in
  `docs/setup/PLAN.md` in a way the base-sync script can't resolve (a bullet that isn't a Steps-table row),
  so the builder merged by hand.
- The adversarial review then found that `eval-grader` installs no PyYAML, which `ModelTest` and
  `VerdictTest` need (check-drift parses the config). The builder skipped those tests when `yaml` was
  missing, so a runner without it would run fewer tests and still pass. That was the wrong fix: the tests
  must not skip.
- Fixed outside the factory, by the owner's request: `eval-grader` now installs `python3-yaml` (the same
  step `drift-check` has) and the `skipUnless` guards are gone. The factory couldn't make this change:
  `.github/*` is in `protected_paths` in `factory/config.json`, so its agents may not edit the workflow,
  and the guards can only go once the step exists. The job's reviewers and approver did not see this last
  commit; `factory/checks.sh` passed on it and so did every CI check.

## 2026-12-09: step 3c, `SOUL.md`'s name and home (#131)

- `vps/hermes/SOUL.md` has `{{AGENT_NAME:Telma}}` in its title and first line and `{{HOME}}` in its closing
  line (the brain path). The default name means the owner's values file needs no `AGENT_NAME`; a user's sets
  one. The file was already `redacted` in the manifest, so no tool changed.
- Tests in `vps/test_step3b_files.py`: the default name used, `AGENT_NAME` overriding it everywhere, the brain
  path following `HOME`, no literal `/home/agent` or `Telma` outside a placeholder, and a missing `OWNER_NAME`
  still stopping.
- Built without the factory (no `factory` label on the issue, owner's call). The gate passed locally.
- Eval, with the owner's yes (`--repo-soul`, 10 tasks at k=2, `2026-12-09T1805-6e54777`, $0.10): 19 of 20
  trials pass. `lint-1` trial 1 failed (no contradiction banners); trial 2 passed. The run's `SOUL.md` hash equals
  the live file's (`e065a7a3be2c`), so the model saw the same prompt as today. `lint-1` is flaky on that same
  prompt (5 of 5 in the last full run, then 3 of 10 and 6 of 10 on 24 Nov).
- **Waiver, the owner's call (2026-12-09):** the `lint-1` failure is not from this change, so the eval is waived
  for this `SOUL.md` deploy (`deploy.py --skip-eval`). The run was partial (k=2, 10 of 30 tasks), not a full one.
- Still the owner's: the live `check-drift.py` run, which should show `SOUL.md` in sync. 3c stays built, not
  done, until it and the deploy are done.

## 2026-12-09: step 3c done

- #149 merged. The owner's live `check-drift.py` run was clean (18 of 18 in sync, `SOUL.md` at `e065a7a3be2c`, the
  filled repo file equal to the live one), so there was nothing to copy and `deploy.py --skip-eval` was not needed.
  The owner moved `deployed` to `3a4b02a` with `deploy.py --deployed`.
- The eval waiver above still stands as the record: the run's `lint-1` failure was flaky, not from this change.


## 2026-12-09: step 6 built

- `vps/kill-switch.md` now reads for a host with Telma alone under any user. It sets `U` (`agent` by default,
  or `TELMA_USER`) and `H` (from `getent passwd`) once, before step 1, and every command and path uses them.
  ticket-bay-bot is an aside for a host that also runs it; "the VPS" became "the host".
- The sudo tilde risk is handled: no `~` is left in the file, so no admin or root shell expands one. Every
  step is kept as it was.
- `vps/README.md` says `~` is the agent user's home (`/home/agent` by default, or `TELMA_USER`'s) and
  names `agent` as the default; `vps/brain-skills/README.md` says `~/brain/skills`.
- Docs only; nothing was run on a host.

## 2026-12-09: step 4, Hermes pinned

- Added `vps/hermes/VERSION` (`release=v0.23.2`, `commit=ae2a81ccc00e`, not deployed). The `check-drift.py`
  collector runs `hermes --version` as the agent user and sends the `Hermes Agent ...` line (the first one, so login-profile output above it is skipped); the laptop matches it against
  strict patterns and prints a `version` line. A different release or commit, an unreadable line, empty output or a
  failing command is drift (exit 1); a missing or malformed `VERSION` stops the check (exit 2). The lockstep line is unchanged.
- Tests with the fake host cover each case. No live run and no deploy: both stay the owner's.

## 2026-12-09: step 5, `setup/check-brain.py`

- Built `setup/check-brain.py`: read-only, stdlib only. It takes a brain path and names every missing or
  wrong-kind path (relative to the root), exit 0 / 1 / 2 (ok / problems / bad argument).
- The list of required paths is a constant in the script. `setup/test_check_brain.py` has a drift test that reads
  `docker_volumes` in `config.overrides.yaml`, `FOLDERS` and `ALLOWED` in `sync-brain.py` and the folders of
  `vps/brain-skills/` as text, and fails when the list disagrees with any of them.
- New workflow `.github/workflows/check-brain.yml` runs the unit tests and the script on a checkout of
  `brain-template`. `tests.yml` is protected, so it is a separate file.
- Still the owner's: add `python3 -m unittest setup/test_check_brain.py` to `factory/checks.sh` (protected).

## 2026-12-12: releases follow semver

- The owner chose semantic versioning for releases: annotated tags `vX.Y.Z` replace `release/<date>-<n>`.
  Deploy tags (`deploy/<date>-<n>`) are unchanged: they log what was copied to the host, not a release.
- Steps 8a to 8c were still `todo`, so only their rows and the decisions changed; no code did. The fetch
  in step 2b's test (`release/*`, done) changes with 8b.
- What each number means (owner, 2026-12-12): major when a user must do something beyond `--update`,
  minor for new behaviour or files `--update` applies itself, patch for fixes and docs only. `--update`
  offers the highest version that descends from the deployed commit and never a pre-release.
- The first release, `v1.0.0`, and a `CHANGELOG.md` come as a later step, added with `/add-step` after
  this plan PR merges.
- Review fixes: a release is exactly `vX.Y.Z`, pushed tags are never moved, ancestry decides "descends", and a
  jump to a higher major shows its manual steps and asks a separate yes (8b's tests cover it). The `v*` fetch
  in the code changes only when 8b lands.

## 2026-12-12: step 12, the first release

- Added step 12: `CHANGELOG.md`, generated with the `changelog-generator` skill, and the first release tag
  `v1.0.0`, on a `deployed` commit after the acceptance run (step 11). The owner cuts the tag; the factory
  doesn't. Follows the semver decision of the same day.
- `CHANGELOG.md` sits at the repo root in the Keep a Changelog layout, one section per release, so users and
  agents find it first. `docs/deploy/PLAN.md` gets one rule: each release adds its section.
- Order (review fix): `v1.0.0` is cut after 8c and 9 and before the acceptance run (11), which installs from
  it; a later release serves step 11's `--update` check. Step 12 is an owner step and is never labelled `factory`.

## 2026-12-12: Verify's tests in the gate and in CI

- Added `setup/test_verify.py` to `factory/checks.sh` and to the `unit-tests` job of `check-brain.yml`,
  before step 7 (#137) is built, so the factory's gate and CI run them from its first branch. Both are
  protected paths, so the owner made the change.
- Each line is guarded (`[ ! -f setup/test_verify.py ] || ...`) because the file doesn't exist yet and a plain
  line would fail every branch until step 7 merges. Each guard prints a "skipped" line, so a renamed or
  moved file shows. Drop both guards in a follow-up once step 7 has merged.
- The `unit-tests` job installs no PyYAML. If step 7's tests import `yaml`, step 7 adds the install to that job
  (a protected path, so the owner does it) or the tests avoid the import.

## 2026-12-12: step 7, Verify in plain words

- Added `setup/verify.py <brain path> [--raw]`: runs `vps/check-drift.py` and `setup/check-brain.py`, prints one
  "All good" line or one entry per problem with a "What to do:" line, and exits 1 for any problem, including a
  check that couldn't run. `--raw` adds both tools' own output. Nothing under `vps/` changed.
- `setup/test_verify.py` runs it against fake tools, so it needs no host and no PyYAML. It covers all good, drift,
  a missing brain path, the brain folder missing, an unreachable host and another drift failure, `--raw`, and the
  argument count.
- The guards in `factory/checks.sh` and `.github/workflows/check-brain.yml` can now be dropped (both protected;
  for the owner, in a follow-up). The CI `unit-tests` job needs no PyYAML for these tests.

## 2026-12-18: step 9 gets the SSH password trap

- The owner's rebuild after a provider incident found that a fresh Ubuntu image from the provider shipped
  `/etc/ssh/sshd_config.d/50-cloud-init.conf` with `PasswordAuthentication yes`. sshd keeps the first value it
  reads, so root accepted passwords from the internet until a `00-keys-only.conf` drop-in came first (about four
  hours, only the owner's logins succeeded).
- Step 9's row now asks Step 1b of the guide to write that drop-in on a VPS and to check
  `sudo sshd -T` for `passwordauthentication no` and `kbdinteractiveauthentication no` before anything else
  goes on the host, stopping on any other output. (Keyboard-interactive is the second way a provider's
  settings can still let passwords in.) The open PR #166 adds the same check to the rebuild path in
  `vps/kill-switch.md`; it is not on `main` yet.
- Nothing else in the plan changed; no step was added.
