"""The leak check shared by gate, job and preflight: does a text copy the private brain?

A text leaks when it holds a run of config.json `brain.leak_words` consecutive words that also
appears in a text file under `brain.path`. Texts and files are lowercased and split on whitespace
first, so case, line breaks and extra spaces don't hide a copy. A run is let through when the base
branch's tracked files already hold it, or when it holds a phrase in `brain.leak_allow`. With no
brain set, `load` returns None and the callers do nothing. Everything is read from local state.
"""

import os
import subprocess
from pathlib import Path


class LeakCheckError(Exception):
    pass


def normalize(text):
    """The words of a text: lowercased, every run of whitespace a separator."""
    return text.lower().split()


def read_text(data):
    """The text of file bytes, or None when they are not UTF-8 text."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if "\0" in text else text


def runs_of(words, n):
    for i in range(len(words) - n + 1):
        yield i, " ".join(words[i:i + n])


class Brain:
    def __init__(self, root, n, allow):
        self.root, self.n = root, n
        self.allow = [p for p in (normalize(a) for a in allow) if p]
        self.runs = {}  # run -> the brain file (relative path) it first appears in
        top = root.resolve()
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d != ".git")
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if path.is_symlink() and not path.resolve().is_relative_to(top):
                    continue
                try:
                    text = read_text(path.read_bytes())
                except OSError:
                    continue
                if text is not None:
                    rel = path.relative_to(root).as_posix()
                    for _, run in runs_of(normalize(text), n):
                        self.runs.setdefault(run, rel)

    def allowed(self, run):
        words = run.split()
        return any(words[i:i + len(p)] == p for p in self.allow for i in range(len(words) - len(p) + 1))

    def matches(self, text, in_base=frozenset()):
        """(brain file, run) for the first leaking run per brain file in the text."""
        found = {}
        for _, run in runs_of(normalize(text), self.n):
            rel = self.runs.get(run)
            if rel and rel not in found and run not in in_base and not self.allowed(run):
                found[rel] = run
        return sorted(found.items())

    def base_runs(self, repo, base):
        """The brain runs that tracked files on origin/<base> already hold."""
        return {run for _, _, run in self._scan_base(repo, base, lines=False)}

    def base_findings(self, repo, base):
        """(tracked file, line number, brain file, run) for each leaking run in origin/<base>'s files."""
        return [(path, line, self.runs[run], run) for path, line, run in self._scan_base(repo, base, lines=True)
                if not self.allowed(run)]

    def _scan_base(self, repo, base, lines):
        seen = set()
        for path, text in tracked_texts(repo, base):
            numbered = [(n, w) for n, row in enumerate(text.lower().splitlines(), 1) for w in row.split()]
            words = [w for _, w in numbered]
            for i, run in runs_of(words, self.n):
                key = (path, numbered[i][0], run) if lines else run
                if run in self.runs and key not in seen:
                    seen.add(key)
                    yield (path, numbered[i][0], run)


def load(config):
    """The Brain for config.json's `brain` block, or None when no brain is set. A path that isn't a directory raises."""
    block = config.get("brain")
    if not isinstance(block, dict) or not isinstance(block.get("path"), str):
        return None
    root = Path(block["path"]).expanduser()
    if not root.is_dir():
        raise LeakCheckError(f"brain.path is set but {root} is not a directory, so the leak check can't run")
    return Brain(root, block["leak_words"], block.get("leak_allow", []))


def git_bytes(repo, *args, stdin=None):
    res = subprocess.run(["git", *args], cwd=repo, input=stdin, capture_output=True)
    if res.returncode != 0:
        raise LeakCheckError(f"`git {' '.join(args)}` failed: {res.stderr.decode(errors='replace').strip()}")
    return res.stdout


def tracked_texts(repo, base):
    """(path, text) of each UTF-8 text file tracked on origin/<base>, read from git, not the working tree."""
    listing = git_bytes(repo, "ls-tree", "-r", "-z", f"origin/{base}")
    entries = []
    for entry in listing.split(b"\0"):
        meta, _, path = entry.partition(b"\t")
        mode, kind, sha = (meta.split() + [b"", b"", b""])[:3]
        if kind == b"blob" and mode != b"120000":
            entries.append((path.decode("utf-8", errors="replace"), sha))
    if not entries:
        return
    out = git_bytes(repo, "cat-file", "--batch", stdin=b"".join(sha + b"\n" for _, sha in entries))
    pos = 0
    for path, _ in entries:
        end = out.index(b"\n", pos)
        size = int(out[pos:end].split()[2])
        data = out[end + 1:end + 1 + size]
        pos = end + 1 + size + 1
        text = read_text(data)
        if text is not None:
            yield path, text
