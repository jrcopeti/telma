# Conventions

The rules every agent follows: the planner, the factory agents and the owner's own
sessions. Project-specific rules go in `factory/project.md`, not here.

## Settings

- `factory/config.json` is the one place for the factory's settings: models, labels, branch
  types, the base branch, the path lists, limits and ports. Skills, agents and docs name a key
  (`labels.queue`, `base_branch`) and read its value from that file; they never copy the value.
- It is a protected path: only the owner edits it.

## Branches

- Conventional Branch: `<type>/<slug>`.
- Factory jobs use `<type>/issue-<n>-<slug>`.
- The types are those in `branch_types` in `factory/config.json`.
- A branch carries one type.

## Commits

- One-line Conventional Commits: `<type>(<scope>): <description>`.
- The type matches the branch type.
- One commit per distinct piece of work.

## Plan and devlog

- `docs/<topic>/PLAN.md` says what is true, never what happened. Its sections, in order:
  Goal, Done when, Decisions, Steps, Needs the owner, Docs to update, Open.
- The Steps table has one row per step, each small enough for one PR:

  ```markdown
  | # | Step | Done when | Status |
  |---|---|---|---|
  | 1 | **Name:** imperative description. | a check someone else can run | todo |
  ```

- Status is `todo` or `done <date> (#<pr>)`.
- `docs/<topic>/DEVLOG.md` is append-only: dated entries, newest last. Never rewrite an old
  entry.
- Every PR that builds an epic step marks that step's row `done <date> (#<pr>)` in the epic's
  `PLAN.md` and appends a dated entry to the epic's `DEVLOG.md`.
- It also updates any doc or config the change makes out of date, including the plan's "Docs to
  update" rows for that step. A `config.json` or other protected file that is out of date is not
  edited by the builder: the PR description names it for the owner to update.
- The code reviewer fails a PR that skips any of these.
- A follow-up (see Follow-up in `GLOSSARY.md`) is proposed in the PR description or in
  `decision.md`, never filed as an issue. It becomes work only through a merged plan PR.

## Public prose

- A round that changes a file on `public_prose_paths` goes through the prose-writer after the build.
  The builder owns what those files claim. The prose-writer changes their wording and never a claim.

## Code review

- Run `code-review` with `--max-findings all` and no effort level.
- Each finding has a severity, a scenario and a fix.
- Every finding is fixed, or says why not.

## Brain

The repo's `AGENTS.md`, these conventions and `factory/project.md` win over the brain when they disagree.
