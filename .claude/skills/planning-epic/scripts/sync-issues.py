#!/usr/bin/env python3
"""Make the repo's GitHub issues match the Steps table of an epic's PLAN.md.

Usage:
  sync-issues.py <docs/<topic>/PLAN.md> [--no-factory 6c,6d] [--yes]

One issue per step, titled "<#> <name>", with the step's description, Done
when and Status in the body, in the repo that holds the plan. A new issue for a
step that isn't done gets the queue label (`labels.queue` in the repo's
factory/config.json) unless the step is in --no-factory (a step only the owner
can do); a step in --no-factory loses the label. The script never adds the
label to an existing issue, so a job the owner rejected stays out of the queue.
A done step's open issue is closed; a done step with no issue gets none. An
issue whose step left the plan is closed with a comment. A closed issue whose step isn't done is reported, never reopened.

Without --yes it prints what it would do and changes nothing.
"""

import json
import re
import subprocess
import sys
from pathlib import Path


def die(msg):
    print(f"sync-issues: {msg}", file=sys.stderr)
    sys.exit(1)


CWD = None  # the plan's repo; gh acts on it, not on the current directory
LABEL = None  # labels.queue from the plan's repo's factory/config.json


def queue_label(top):
    path = Path(top) / "factory" / "config.json"
    try:
        label = json.loads(path.read_text())["labels"]["queue"]
    except (OSError, ValueError, KeyError, TypeError):
        die(f"can't read labels.queue from {path}")
    if not isinstance(label, str) or not label.strip() or label != label.strip() or "," in label:
        die(f"labels.queue in {path} must be a label name, with no comma or surrounding spaces")
    return label


def gh(*args):
    res = subprocess.run(["gh", *args], cwd=CWD, capture_output=True, text=True)
    if res.returncode != 0:
        die(f"gh {' '.join(args[:2])} failed: {res.stderr.strip()}")
    return res.stdout


def cells(line):
    parts = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip().replace("\\|", "|") for c in parts[1:-1]]


def parse_steps(plan):
    lines = plan.read_text().splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if re.match(r"^##\s+Steps\s*$", l))
    except StopIteration:
        die(f"{plan} has no '## Steps' heading")
    table = []
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        if l.startswith("|"):
            table.append(l)
        elif table:
            break
    if len(table) < 3:
        die(f"{plan} has no Steps table under '## Steps'")
    head = [h.lower() for h in cells(table[0])]
    for col in ("#", "done when", "status"):
        if col not in head:
            die(f"the Steps table needs a '{col}' column; it has: {', '.join(head)}")
    i_num, i_done, i_status = head.index("#"), head.index("done when"), head.index("status")
    i_step = next(i for i in range(len(head)) if i not in (i_num, i_done, i_status))
    steps = []
    for row in table[2:]:
        c = cells(row)
        if len(c) != len(head):
            die(f"row has {len(c)} cells, the header {len(head)}: {row}")
        text = c[i_step]
        m = re.match(r"\*\*(.+?):?\*\*:?\s*(.*)", text)
        name, desc = (m.group(1).rstrip(":"), m.group(2) or m.group(1)) if m else (text.split(". ")[0], text)
        name = name.rstrip(".")
        steps.append({"num": c[i_num], "name": name.strip(), "desc": desc.strip(),
                      "done_when": c[i_done], "status": c[i_status]})
    return steps


def is_done(status):
    return re.match(r"[^a-z]*done\b", status.lower()) is not None


def marker(plan_rel, num):
    return f"<!-- epic:{plan_rel} step:{num} -->"


def body(plan_rel, s):
    return (f"{marker(plan_rel, s['num'])}\n"
            f"Epic: {plan_rel}, step {s['num']}\n\n"
            f"## Description\n{s['desc']}\n\n"
            f"## Done when\n{s['done_when']}\n\n"
            f"## Status\n{s['status']}\n")


def main(argv):
    yes = "--yes" in argv
    argv = [a for a in argv if a != "--yes"]
    no_factory = set()
    if "--no-factory" in argv:
        i = argv.index("--no-factory")
        if i + 1 >= len(argv):
            die("--no-factory needs a comma-separated list of step numbers")
        no_factory = {n.strip() for n in argv[i + 1].split(",") if n.strip()}
        del argv[i:i + 2]
    if len(argv) != 1:
        die(__doc__.strip())
    plan = Path(argv[0]).resolve()
    if not plan.is_file():
        die(f"no such file: {argv[0]}")
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=plan.parent,
                         capture_output=True, text=True).stdout.strip()
    if not top:
        die(f"{argv[0]} isn't inside a git repo")
    global CWD, LABEL
    CWD = top
    LABEL = queue_label(top)
    plan_rel = str(plan.relative_to(Path(top).resolve()))
    steps = parse_steps(plan)
    nums = {s["num"] for s in steps}
    unknown = no_factory - nums
    if unknown:
        die(f"--no-factory names steps not in the plan: {', '.join(sorted(unknown))}")

    # Every issue, paginated; the REST list includes PRs, which are dropped.
    pages = gh("api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100",
               "--jq", '.[] | select(.pull_request | not) | {number, title, body, state, labels: [.labels[].name]}')
    issues = [json.loads(l) for l in pages.splitlines() if l.strip()]
    prefix = f"<!-- epic:{plan_rel} step:"
    by_step = {}
    for i in issues:
        first = (i["body"] or "").split("\n", 1)[0]
        if first.startswith(prefix):
            num = first[len(prefix):].split(" ", 1)[0]
            if num in by_step:
                die(f"step {num} has two issues, #{by_step[num]['number']} and #{i['number']}: close one")
            i["state"] = i["state"].upper()
            by_step[num] = i

    actions = []
    for s in steps:
        done = is_done(s["status"])
        title, want_body = f"{s['num']} {s['name']}", body(plan_rel, s)
        want_label = not done and s["num"] not in no_factory
        i = by_step.get(s["num"])
        if i is None:
            if done:
                print(f"skip    step {s['num']}: done, no issue")
                continue
            args = ["issue", "create", "--title", title, "--body", want_body]
            if want_label:
                args += ["--label", LABEL]
            actions.append((f"create  step {s['num']}: {title}" + (f" [{LABEL}]" if want_label else ""), args))
            continue
        n = str(i["number"])
        has_label = LABEL in i["labels"]
        if i["title"] != title or (i["body"] or "").strip() != want_body.strip():
            actions.append((f"update  #{n} step {s['num']}: title/body", ["issue", "edit", n, "--title", title, "--body", want_body]))
        if s["num"] in no_factory and has_label and i["state"] == "OPEN":
            actions.append((f"label   #{n} step {s['num']}: remove {LABEL}", ["issue", "edit", n, "--remove-label", LABEL]))
        if done and i["state"] == "OPEN":
            actions.append((f"close   #{n} step {s['num']}: done", ["issue", "close", n, "--comment", f"Done: {s['status']}"]))
        if not done and i["state"] != "OPEN":
            print(f"warn    #{n} step {s['num']}: the issue is closed, but PLAN.md says {s['status']!r}; "
                  "update the plan, or reopen it by hand")
    for num, i in sorted(by_step.items()):
        if num not in nums and i["state"] == "OPEN":
            n = str(i["number"])
            actions.append((f"close   #{n} step {num}: no longer in the plan",
                            ["issue", "close", n, "--comment", f"Step {num} was removed from {plan_rel}."]))

    if not actions:
        print("in sync: nothing to do")
        return
    for desc, args in actions:
        print(desc)
        if yes:
            out = gh(*args).strip()
            if out:
                print(f"        {out}")
    if not yes:
        print(f"\ndry run: {len(actions)} change(s). Run again with --yes to apply.")


if __name__ == "__main__":
    main(sys.argv[1:])
