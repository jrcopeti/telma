#!/usr/bin/env python3
"""Pick the number for a new step of an epic's PLAN.md, and the row to put it after.

Usage:
  next-number.py <docs/<topic>/PLAN.md> [--extends <n>] [<number>]

  --extends <n>  a follow-up to step <n>: the next letter after the highest one that
                 <n>'s whole number already has, right after that group's last row.
  <number>       a number the owner gives: [1-9][0-9]*[a-z]?, not already in the table.
  neither        new work: the highest whole number plus one, after the last row.

Prints "number: <n>" and "after: <row number>". Reads the plan, never writes it.
"""

import re
import sys
from pathlib import Path

NUM = r"[1-9][0-9]*[a-z]?"


def die(msg):
    print(f"next-number: {msg}", file=sys.stderr)
    sys.exit(1)


def cells(row):
    parts = re.split(r"(?<!\\)\|", row.strip())
    return [c.strip().replace("\\|", "|") for c in parts[1:-1]]


def read_numbers(plan):
    try:
        lines = Path(plan).read_text().splitlines()
    except (OSError, UnicodeDecodeError) as e:
        die(f"cannot read {plan}: {e}")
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
    if "#" not in head:
        die(f"the Steps table needs a '#' column; it has: {', '.join(head)}")
    i_num = head.index("#")
    nums = []
    for row in table[2:]:
        c = cells(row)
        if len(c) != len(head):
            die(f"row has {len(c)} cells, the header {len(head)}: {row}")
        if not re.fullmatch(NUM, c[i_num]):
            die(f"bad step number {c[i_num]!r} in row: {row}")
        nums.append(c[i_num])
    return nums


def whole(num):
    return int(re.match(r"\d+", num).group())


def group_end(nums, w):
    """The last row of whole number w's group: its highest-lettered row, else the bare row."""
    group = [n for n in nums if whole(n) == w]
    return max(group, key=lambda n: n[len(str(w)):])


def main():
    args = sys.argv[1:]
    extends = None
    if "--extends" in args:
        i = args.index("--extends")
        if i + 1 >= len(args):
            die("--extends needs a step number")
        extends = args[i + 1]
        del args[i:i + 2]
    if not 1 <= len(args) <= 2 or (extends is not None and len(args) != 1):
        if extends is not None and len(args) == 2:
            die("--extends and a number together are refused")
        die("usage: next-number.py <PLAN.md> [--extends <n>] [<number>]")
    plan, given = args[0], (args[1] if len(args) == 2 else None)
    if given is not None and not re.fullmatch(NUM, given):
        die(f"{given!r} is not a step number: use digits starting 1-9, then an optional letter a-z")
    nums = read_numbers(plan)

    if extends is not None:
        if extends not in nums:
            die(f"step {extends!r} is not in the table")
        w = whole(extends)
        after = group_end(nums, w)
        letter = after[len(str(w)):]
        if letter == "z":
            die(f"step {w} already has {after}; give a number instead")
        number = f"{w}{chr(ord(letter) + 1) if letter else 'a'}"
    elif given is not None:
        if given in nums:
            die(f"step {given} is already in the table")
        number = given
        w = whole(given)
        after = group_end(nums, w) if given[-1].isalpha() and any(whole(n) == w for n in nums) else nums[-1]
    else:
        number = str(max(whole(n) for n in nums) + 1)
        after = nums[-1]
    print(f"number: {number}")
    print(f"after: {after}")


if __name__ == "__main__":
    main()
