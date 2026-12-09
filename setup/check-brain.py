#!/usr/bin/env python3
"""Check a brain repo against what Telma needs from it. Read-only, stdlib only.

Usage: check-brain.py <path to the brain repo>

Checks that every path Telma mounts, her four skills and the folders sync-brain lets her
push exist, each as the right kind (folder or file). Contents are not looked at.
Exit 0 if all is well, 1 if paths are missing or the wrong kind, 2 for a bad argument.
`test_check_brain.py` fails when this list drifts from the sources it comes from.
"""
import os
import sys

DIR, FILE = "folder", "file"

# vps/hermes/config.overrides.yaml, terminal.docker_volumes (host side, bare brain root excluded)
MOUNTED = [
    ("skills", DIR), (".github", DIR), ("test", DIR), (".git/hooks", DIR),
    ("AGENTS.md", FILE), ("CLAUDE.md", FILE), ("README.md", FILE),
    ("sync.mjs", FILE), ("install.mjs", FILE), (".git/config", FILE),
]
# vps/brain-skills/
SKILLS = [(f"skills/{name}/SKILL.md", FILE) for name in ("capture", "ask-brain", "triage", "lint")]
# vps/sync-brain.py, FOLDERS and ALLOWED
SYNC = [(f"{name}", DIR) for name in
        ("inbox", "sources", "notes", "guidelines", "decisions", "projects", "intents")] + [("index.md", FILE)]
REQUIRED = MOUNTED + SKILLS + SYNC


def problems(root):
    found = []
    for rel, kind in REQUIRED:
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            found.append(f"{rel}: missing")
        elif kind == DIR and not os.path.isdir(path):
            found.append(f"{rel}: is a file, expected a folder")
        elif kind == FILE and not os.path.isfile(path):
            found.append(f"{rel}: is a folder, expected a file")
    return found


def main(argv):
    if len(argv) != 2:
        print("usage: check-brain.py <path to the brain repo>")
        return 2
    root = argv[1]
    if not os.path.isdir(root):
        print(f"{root}: not a folder, give the path to your brain repo")
        return 2
    found = problems(root)
    if not found:
        print(f"brain OK: {root}")
        return 0
    print("\n".join(found))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
