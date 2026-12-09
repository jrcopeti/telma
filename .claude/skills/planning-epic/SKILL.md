---
name: planning-epic
description: "Plan an epic, then file its steps as factory issues. Use when the owner says plan an epic, plan this feature, let's plan, new epic, grill me on this epic, or write the plan and the issues, and when an epic's steps change. Grills the owner with docs, writes docs/<topic>/PLAN.md and DEVLOG.md in the layout of `factory/conventions.md`, runs /code-review, fixes, opens the plan PR, loops on the owner's review, and after the owner merges, files one GitHub issue per step with the queue label. Never merges and never starts the factory: the owner does both."
model: opus
---

# Planning an epic

The owner is in the loop at every step marked **Ask**. It runs on
`models.planning-epic` in `factory/config.json`, which Claude Code takes from this file's
frontmatter; `preflight` checks the two match. The factory starts only when the owner says
`/factory run`.

## Steps

0. **Preflight.** Run `factory/bin/preflight --planning`. If it prints FAIL,
   stop and show the owner its output. Done when it prints `preflight: ready`.

1. **Grill with docs.** Read `factory/conventions.md` and the project's docs (for example `AGENTS.md` and `docs/`), then call the Skill tool twice,
   for `mattpocock-skills:grilling` and `mattpocock-skills:domain-modeling`
   (together they are `grill-with-docs`). Grill until the design tree is empty.
   **Ask** the owner to confirm the shared understanding. Done when the owner
   says yes and the glossary and ADRs from the grill are written.

2. **Write PLAN.md and DEVLOG.md.** Branch off a fresh base branch (`<base>` is `base_branch`
   in `factory/config.json`):
   `git checkout <base> && git pull && git checkout -b docs/<topic>-plan`. Follow the
   Plan and devlog section of `factory/conventions.md`. Write the Steps table in exactly this
   shape, one row per step, each step small enough for one PR:

   ```markdown
   | # | Step | Done when | Status |
   |---|---|---|---|
   | 1 | **Name:** imperative description. | a check someone else can run | todo |
   ```

   The DEVLOG starts with one dated entry: the grill and the decisions it made.
   Done when `scripts/sync-issues.py docs/<topic>/PLAN.md` prints one
   `create` line per step that isn't done.

3. **Review.** Stage the plan, then call the Skill tool with `code-review` and
   args `--max-findings all`, no effort level
   (the Code review section of `factory/conventions.md`). Done when the review
   has run and its findings are in the conversation: severity, scenario, fix.

4. **Fix** every finding. Done when each one is fixed, or says why not.

5. **Commit and open the PR.** Commit with a one-line Conventional Commits
   message (`docs(<topic>): plan the epic`; the Commits section of `factory/conventions.md`), push, and
   `gh pr create --base <base> --title "docs: <topic> plan"`. Done when the PR URL
   is in the conversation.

6. **Ask** the owner to review the PR: approve, or propose fixes. Stop and wait.
   Done when the owner answers.

7. **Loop or merge.** On proposed fixes: apply them, go back to step 3, and push
   to the same PR. On approval: the owner merges. Never merge yourself. Done
   when `gh pr view <n> --json state --jq .state` prints `MERGED`.

8. **File the issues.** `git checkout <base> && git pull`, then dry-run:

   ```bash
   .claude/skills/planning-epic/scripts/sync-issues.py docs/<topic>/PLAN.md --no-factory <steps only the owner can do>
   ```

   Take the `--no-factory` list from the plan's Needs the owner section
   (a VPS touch, an email, a merge). Show the dry run. **Ask** the owner to
   approve it, then run it again with `--yes`. Done when a second dry run
   prints `in sync: nothing to do`.

Then tell the owner the epic is ready for `/factory run`, and stop.

## When the steps change

To add a single step, use the `add-step` skill. For other changes, change `PLAN.md` and add a DEVLOG entry on a new branch, then run steps 3 to 7.
After the merge, run step 8 again: the script retitles, relabels, reopens and
closes issues to match. The docs and the issues never differ after a merge.

## Gotchas

- The script finds issues by the marker on the body's first line
  (`<!-- epic:<plan path> step:<n> -->`). Never edit that line on GitHub.
- Every open issue with the queue label (`labels.queue` in `factory/config.json`) is built. A step that needs the owner's
  hands never gets the label: pass it to `--no-factory`.
- The factory's builder sets the step's Status to `done <date> (#<pr>)` in its
  PR. Don't set it by hand for a factory step.
- `grill-with-docs` can't be called by an agent; it is the two skills in step 1.
- `/code-review` with no effort level reuses the last one typed. If the owner
  typed `high` or `max` earlier, say so before step 3.
