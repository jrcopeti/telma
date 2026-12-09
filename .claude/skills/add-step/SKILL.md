---
name: add-step
description: "Add one step to an existing epic plan. Use when the owner says add a step, one more step, add a task to the epic, add this to the plan, or hands over a single step-sized task for an epic that already has a PLAN.md. Skips the long grill but never guesses: asks up to five quick questions to understand the request, fewer when it is clear and more when it is vague or unclear, picks the step number with next-number.py, adds one row to the Steps table and one DEVLOG entry, runs /code-review, opens the plan PR and loops on the owner's review. After the owner merges, runs sync-issues.py (dry run, then --yes on approval). Never files an issue before the merge, never merges and never runs /factory run: the owner does both."
model: opus
---

# Adding one step to an epic

Input: one step-sized task and its epic plan (`docs/<topic>/PLAN.md`). For a new
epic or several steps, use `planning-epic` instead. It runs on `models.add-step`
in `factory/config.json`, which Claude Code takes from this file's frontmatter; `preflight` checks
the two match.

## Steps

1. **Check the task.** Never guess: **Ask** until you understand the request well
   enough to plan the step. At most five questions in all, one at a time, each with your
   recommended answer. A clear request needs few or none; a vague and unclear one needs
   more. Cover only what you can't tell from the request and the plan:
   - What the step is and what it should change.
   - A testable "Done when" (a check someone else can run), when it is missing.
   - Follow-up to a step `<n>` or new work ("Is this a follow-up to step <n>?"), when
     it isn't clear and the owner gave no number (`/add-step <number> <task>`).
   - Design, scope or alternatives, when the answer changes how the step is built.

   Keep it fast: no question whose answer wouldn't change the row, and no walk through
   the whole decision tree (that is `planning-epic`). The cap counts only these
   questions, not the ask for a number in step 2. If five answers leave the request
   unclear, stop and tell the owner what is still unclear and that it needs a clearer
   request; don't guess and don't ask a sixth. Done when you understand the
   step, it has a Done when and you know if it is a follow-up, new work or has the
   owner's number.

2. **Edit on a new branch off the fresh base branch** (`<base>` is `base_branch` in
   `factory/config.json`). Follow the Branches, Plan and devlog sections of
   `factory/conventions.md`:
   `git checkout <base> && git pull && git checkout -b docs/<topic>-add-<slug>`.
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

   Done when `git diff <base> --stat` shows only the plan and devlog, and the plan diff
   has one new Steps row.

3. **Review, fix, commit, open the PR.** Run `planning-epic` steps 3 to 5: `/code-review`
   with `--max-findings all` and every finding fixed, a one-line Conventional Commits
   message (`docs(<topic>): add step <n>`), push, and `gh pr create --base <base> --title "docs: <topic> add step <n>"`.
   Done when the PR URL is in the conversation.

4. **Ask** the owner to review the PR. Stop and wait. On proposed fixes, apply them, go
   back to step 3 and push to the same PR (`planning-epic` steps 6 and 7).
   Done when the owner approves; the owner merges.

5. **File the issue, after the merge only.** Continue only when
   `gh pr view <n> --json state --jq .state` prints `MERGED`. Then `git checkout <base> && git pull` and dry-run:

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
- Never guess. Ask more when the request is vague and unclear, less when it is clear, at most five questions, one at a time. Fast, not a long grill: that is `planning-epic`'s job.
- One row and one DEVLOG entry; no renumbering, no other plan edits.
- `/code-review` with no effort level reuses the last one typed. If the owner typed
  `high` or `max` earlier, say so before step 3.
