#!/usr/bin/env python3
"""Check Telma's files and your brain folder, and say what is wrong in plain words.

Usage: verify.py [--raw] <path to the brain repo>

Runs vps/check-drift.py and setup/check-brain.py, then reports one entry per problem with what
to do. Read-only, stdlib only; all host access is check-drift.py's. --raw also prints both
tools' own output, for the agent. Exit 0 if all is well, 1 for any problem (including a check
that couldn't run), 2 for a bad argument.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DRIFT = os.path.join(os.path.dirname(HERE), "vps", "check-drift.py")
BRAIN = os.path.join(HERE, "check-brain.py")

ALL_GOOD = "All good: Telma's files, settings and your brain folder are all as they should be."
DEPLOY = "Run vps/deploy.py to put the repo's files on the server (it asks before changing anything)."
# longest first, so "perm differs" and "both changed" win over "differs"
STATUSES = ["in sync", "perm differs", "both changed", "repo ahead", "host ahead", "host only",
            "differs", "missing", "link"]
DIFFERENT = {"differs", "repo ahead", "host ahead", "both changed", "host only"}
SETTINGS = {
    "hermes": ("The Hermes installs on the server differ from each other",
               "Ask your agent to look at the Hermes installs on the server."),
    "hooks": ("The hook health check on the server failed",
              "Ask your agent to look at the hook health check on the server."),
    "version": ("The Hermes version on the server isn't the one this repo pins",
                "Ask your agent to bring the Hermes version in line with vps/hermes/VERSION."),
}


def entry(what, todo):
    return f"{what}\n  What to do: {todo}"


def run(script, *args):
    p = subprocess.run([sys.executable, script, *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def drift_entries(rc, out, err):
    if rc == 2:
        reason = next((line for line in err.splitlines() if line.startswith("check-drift:")), "")
        reason = reason[len("check-drift:"):].strip() or "no reason given"
        if "reading the host failed" in reason:
            return [entry("Can't reach the server.",
                          "Check that the server is on and that you can ssh to it, then run this "
                          "again. Ask your agent to help if it still fails.")]
        return [entry(f"The drift check couldn't run: {reason}.",
                      "Ask your agent to fix this, then run this again.")]
    if rc not in (0, 1):
        return [entry(f"The drift check couldn't run (exit {rc}).",
                      "Ask your agent to fix this, then run this again.")]
    found = []
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) < 2 or parts[0] == "summary:":
            continue
        name, rest = parts
        if name in SETTINGS:
            if not rest.startswith("ok"):
                what, todo = SETTINGS[name]
                found.append(entry(f"{what}: {rest.strip()}", todo))
            continue
        status = next((s for s in STATUSES if rest.startswith(s)), None)
        if status == "in sync":
            continue
        if status == "link":
            found.append(entry(f"{name} is a link on the server where a file is expected.",
                               f"Ask your agent to look at {name} on the server."))
        elif status == "missing":
            found.append(entry(f"{name} is missing on the server.", DEPLOY))
        elif status and (status == "perm differs" or rest[len(status):].lstrip().startswith("+perm")):
            found.append(entry(f"{name} has the wrong owner or permissions on the server.", DEPLOY))
        else:
            found.append(entry(f"{name} on the server is different from the repo's copy.", DEPLOY))
    if rc == 1 and not found:
        found.append(entry("The drift check found differences Verify can't describe.",
                           "Ask your agent to run vps/check-drift.py and look at its output."))
    return found


def brain_entries(rc, out, path):
    if rc == 0:
        return []
    if rc == 2:
        return [entry(f"The brain folder {path} isn't there.",
                      "Check the path you gave, or ask your agent where your brain repo is, "
                      "then run this again.")]
    found = []
    for line in out.splitlines() if rc == 1 else []:
        rel, sep, why = line.partition(": ")
        if not sep:
            found = []
            break
        if why == "missing":
            found.append(entry(f"Your brain folder has no {rel}.",
                               f"Ask your agent to add {rel} to your brain repo."))
        elif why.startswith("is a "):
            found.append(entry(f"{rel} in your brain folder is the wrong kind ({why}).",
                               f"Ask your agent to fix {rel} in your brain repo."))
        else:
            found = []
            break
    if found:
        return found
    first = out.splitlines()[0] if out.strip() else f"exit {rc}"
    return [entry(f"The brain check couldn't run: {first}.",
                  "Ask your agent to fix this, then run this again.")]


def raw_block(name, rc, out, err):
    sys.stdout.write(f"--- {name} (exit {rc}) ---\n{out}{err}")


def main(argv):
    args = argv[1:]
    raw = "--raw" in args
    args = [a for a in args if a != "--raw"]
    if len(args) != 1:
        print("usage: verify.py [--raw] <path to the brain repo>")
        return 2
    path = args[0]
    drift = run(DRIFT)
    brain = run(BRAIN, path)
    entries = drift_entries(*drift) + brain_entries(brain[0], brain[1], path)
    print("\n".join(entries) if entries else ALL_GOOD)
    if raw:
        raw_block("check-drift.py", *drift)
        raw_block("check-brain.py", *brain)
    return 1 if entries else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
