---
name: add-step
description: "Add one step to an existing epic plan. Use when the owner says add a step, one more step, add a task to the epic, add this to the plan, or hands over a single step-sized task for an epic that already has a PLAN.md. Skips the grill: asks at most two questions (a yes/no on follow-up vs new work when unclear, and a testable Done when if missing), picks the step number with next-number.py, adds one row to the Steps table and one DEVLOG entry, runs /code-review, opens the plan PR and loops on the owner's review. After the owner merges, runs sync-issues.py (dry run, then --yes on approval). Never files an issue before the merge, never merges and never runs /factory run: the owner does both."
model: opus
---

# Adding one step to an epic

Input: one step-sized task and its epic plan (`docs/<topic>/PLAN.md`). For a new
epic or several steps, use `planning-epic` instead. Run on Opus unless the owner
names another model.

## Steps

1. **Check the task.** It needs a testable "Done when": a check someone else can run.
   If not, **Ask** the owner for one. Decide whether it is a follow-up to a step `<n>`,
   new work, or has a number the owner gave (`/add-step <number> <task>`). If the
   owner's words don't make a follow-up clear and they gave no number, **Ask** one
   yes/no question ("Is this a follow-up to step <n>?"); never guess. Done when the
   task has a Done when and you know which of the three it is.

2. **Edit on a new branch off fresh main.** Follow the Branches, Plan and devlog sections of
   `factory/conventions.md`:
   `git checkout main && git pull && git checkout -b docs/<topic>-add-<slug>`.
   - **PLAN.md:** run the script, with `--extends <n>` for a follow-up, nothing for new
     work, or the owner's number:

     ```bash
     .claude/skills/add-step/scripts/next-number.py docs/<topic>/PLAN.md [--extends <n>] [<number>]
     ```

     It prints `number: <n>` and `after: <row number>`. If it exits non-zero, show its
     message, **Ask** the owner for a number and run it again with that number.
     Add exactly one row in the existing table shape, with that number, right after
     the `after` row, Status `todo`:

     ```markdown
     | 8f | **Name:** imperative description. | a check someone else can run | todo |
     ```

     Never renumber or edit other rows. Add a Docs to update row or a Needs the
     owner line only when this step needs one.
   - **DEVLOG.md:** append one dated entry: what was added and why.

   Done when `git diff main --stat` shows only the plan and devlog, and the plan diff
   has one new Steps row.

3. **Review, fix, commit, open the PR.** Run `planning-epic` steps 3 to 5: `/code-review`
   with `--max-findings all` and every finding fixed, a one-line Conventional Commits
   message (`docs(<topic>): add step <n>`), push, and `gh pr create --base main --title "docs: <topic> add step <n>"`.
   Done when the PR URL is in the conversation.

4. **Ask** the owner to review the PR. Stop and wait. On proposed fixes, apply them, go
   back to step 3 and push to the same PR (`planning-epic` steps 6 and 7).
   Done when the owner approves; the owner merges.

5. **File the issue, after the merge only.** Continue only when
   `gh pr view <n> --json state --jq .state` prints `MERGED`. Then `git checkout main && git pull` and dry-run:

   ```bash
   .claude/skills/planning-epic/scripts/sync-issues.py docs/<topic>/PLAN.md
   ```

   Only when the new step needs the owner's hands (a VPS touch, an email, a merge),
   add `--no-factory <n>` with its step number; never pass the flag without a number.
   Show the dry run, **Ask** the owner to approve it, then run the same command again
   with `--yes`. Done when a second dry run prints `in sync: nothing to do`.

Then tell the owner the step is ready for `/factory run`, and stop.

## Gotchas

- Never file an issue before the merge, never merge, never run `/factory run`.
- At most two questions: the yes/no on follow-up vs new work, and a missing Done when. Don't grill.
- One row and one DEVLOG entry; no renumbering, no other plan edits.
- `/code-review` with no effort level reuses the last one typed. If the owner typed
  `high` or `max` earlier, say so before step 3.
