#!/usr/bin/env python3
"""Whether Telma's deployed files, config, jobs and skills match this repo. Read-only.

Run from the local machine: python3 vps/check-drift.py
One line per file in deploy.manifest (path, status, owner:group, mode, short hash of the host file),
then the Hermes lockstep, `hermes hooks doctor` and the Hermes version against vps/hermes/VERSION. The doctor runs each hook once on a test payload,
so cron-alert posts one `test-session` alert per check. Exit 0 when everything is in sync and ok,
1 on drift, 2 when the check can't run. DRIFT_HOST_ROOT=<folder> reads a fake host from that folder
instead of the VPS (the tests). TELMA_HOST (default agents-vps) and TELMA_USER (default agent) name
the host and the agent user; deploy.py, smoke-deploy.py and evals/ read them from here. TELMA_SOLO=1
says the host has Telma alone: only her Hermes install is compared, not the bot's or /opt/hermes-guard.
DEPLOY_TAGS in info/private-values (required) says where the deploy record lives: `origin` is the
`deployed` and `deploy/<date>-<n>` tags, pushed to origin; `local` is refs/telma/deployed and
refs/telma/deploy/<date>-<n>, kept in this clone and never pushed. The check reads `deployed` from
whichever the setting names.
"""
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

REPO = Path(__file__).resolve().parent.parent
MANIFEST = "vps/deploy.manifest"
VERSION_FILE = "vps/hermes/VERSION"
RELEASE_RE = r"v\d+\.\d+\.\d+"
COMMIT_RE = r"[0-9a-f]{12,}"


def setting(name, default, shape, want="a plain name"):
    """An environment value that ends up in an ssh or su command line: its shape or it stops."""
    value = os.environ.get(name, default)  # set but empty is refused, like DRIFT_HOST_ROOT: never the live default
    if not re.fullmatch(shape, value):
        print(f"check-drift: {name}={value!r} isn't {want}; set it to one, or unset it for the default", file=sys.stderr)
        sys.exit(2)
    return value


HOST = setting("TELMA_HOST", "agents-vps", r"[A-Za-z0-9_][A-Za-z0-9_.@-]*")
USER = setting("TELMA_USER", "agent", r"[a-z_][a-z0-9_-]*")
if USER in ("root", "ticket-bay-bot"):  # the two accounts that must never be taken for Telma's; refuse_foreign_home and the guide's Step 1 cover the rest
    print(f"check-drift: TELMA_USER={USER} is not Telma's own user", file=sys.stderr)
    sys.exit(2)
SOLO = setting("TELMA_SOLO", "0", r"[01]", "0 or 1") == "1"  # 1: a host with Telma alone, no bot install and no guard
HOME = f"/home/{USER}"
SSH = ["ssh", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=4"]
SSH_TO = [*SSH, "--", HOST]  # the host after `--`, so a value can never be read as an ssh option
TAG = "deployed"
MODES = {"exact", "redacted", "subset", "jobs", "tree"}
TREE_SKIP = {"README.md", "LICENSE"}  # the template's credit, not deployed
# Every Hermes install must be on one commit. A host with Telma alone (TELMA_SOLO=1) has only her own.
INSTALLS = [f"{HOME}/.hermes/hermes-agent"] + ([] if SOLO else ["/home/ticket-bay-bot/.hermes/hermes-agent", "/opt/hermes-guard"])
ENV_FILE = f"{HOME}/.hermes/.env"
# {{KEY}} or {{KEY:default}}: the key ends at the first colon (model IDs hold colons), digits allowed.
PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*)(?::([^{}]*))?\}\}")
ZONE_NAME = re.compile(r"[A-Za-z0-9_+/-]+")  # what a shell file may paste for {{TIMEZONE}}
MODEL_KEYS = ("MODEL", "FALLBACK_1", "FALLBACK_2")  # a value for one is the user's own chain
# Any form of the owner's repo URL: scheme, credentials, port and www. are dropped before the match.
GITHUB_URL = re.compile(r"(?:[a-z+]+://)?(?:[^/]*@)?(?:www\.)?github\.com(?::\d+(?=/))?[:/]+(.*)", re.I)
OWNER_REPO = "jrcopeti/telma"
# Text that starts like a placeholder, so one that doesn't match PLACEHOLDER is a mistake, not prose.
PLACEHOLDER_START = re.compile(r"\{\{[A-Z]")

# Runs on the host (or against DRIFT_HOST_ROOT) and prints one JSON object: stat and hashes only,
# config.yaml's text (parsed locally, in memory), the named jobs' fields, the named .env lines.
COLLECT = r'''
import grp, hashlib, json, os, pwd, subprocess, sys
req = json.loads(sys.argv[1])
R = req["root"]
def st(p):
    s = os.lstat(R + p)
    return "%s:%s %o" % (pwd.getpwuid(s.st_uid).pw_name, grp.getgrgid(s.st_gid).gr_name, s.st_mode & 0o7777)
def sha(p):
    with open(R + p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()
def link_on_path(p):
    """The first symlink on p, the path's own folders included, or None."""
    parts = p.rstrip("/").split("/")
    for i in range(2, len(parts) + 1):
        if os.path.islink(R + "/".join(parts[:i])):
            return "/".join(parts[:i])
    return None
def entry(p):
    """A file's stat and hash; a symlink (or one on its path) only as one, never followed; None when absent."""
    link = link_on_path(p)
    if link:
        return {"stat": st(link), "sha": None, "link": True}
    return {"stat": st(p), "sha": sha(p)} if os.path.isfile(R + p) else None
def skill_list(j):
    """The skills a job loads, as Hermes reads them (cron/jobs.py _normalize_skill_list)."""
    skills = j.get("skills")
    raw = ([j.get("skill")] if j.get("skill") else []) if skills is None else [skills] if isinstance(skills, str) else list(skills)
    out = []
    for s in raw:
        s = str(s or "").strip()
        if s and s not in out:
            out.append(s)
    return out
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout
out = {"files": {}, "texts": {}, "trees": {}}
for p in req["files"] + req["texts"] + req["jobs_files"]:
    out["files"][p] = entry(p)
for p in req["texts"]:
    if os.path.isfile(R + p) and not link_on_path(p):
        out["texts"][p] = open(R + p).read()
for root in req["trees"]:
    files = {}
    if link_on_path(root):
        out["trees"][root] = {"": entry(root)}
        continue
    for d, dirs, names in os.walk(R + root):
        for n in names + [n for n in dirs if os.path.islink(os.path.join(d, n))]:
            p = os.path.join(d, n)[len(R):]
            files[p[len(root):]] = entry(p)
    out["trees"][root] = files
for p in req["jobs_files"]:
    if not os.path.isfile(R + p) or link_on_path(p):
        continue
    jobs = json.load(open(R + p))["jobs"]
    found = {}
    for j in jobs:
        if j.get("name") in req["jobs"]:
            found.setdefault(j["name"], []).append({
                "schedule": (j.get("schedule") or {}).get("display"), "script": j.get("script"), "interpreter": j.get("interpreter"),
                "skills": skill_list(j), "toolsets": j.get("enabled_toolsets"),
                "enabled": j.get("enabled"), "no_agent": j.get("no_agent"), "deliver": j.get("deliver"),
                "prompt_sha": hashlib.sha256((j.get("prompt") or "").encode()).hexdigest()})
    out["jobs"] = {"found": found, "others": sum(1 for j in jobs if j.get("name") not in req["jobs"])}
env = {}
if req["env"] and os.path.isfile(R + req["env_file"]):
    for line in open(R + req["env_file"]):
        name, _, value = line.rstrip("\n").partition("=")
        if name in req["env"]:
            env[name] = value
out["env"] = env
out["commits"] = {}
for d in req["installs"]:
    code, text = run(["git", "-c", "safe.directory=*", "-C", R + d, "rev-parse", "HEAD"])
    out["commits"][d] = text.strip() if code == 0 else None
code, text = run(req["as_agent"] + ["hermes hooks doctor"])
lines = [l for l in text.splitlines() if l.strip()]
out["doctor"] = {"code": code, "last": lines[-1].strip() if lines else ""}
code, text = run(req["as_agent"] + ["hermes --version"])
banner = [l.strip() for l in text.splitlines() if l.startswith("Hermes Agent ")]  # her login profile may print above it
out["version"] = {"code": code, "first": (banner or [""])[0][:200]}
print(json.dumps(out))
'''


class Stop(Exception):
    """The check can't run: a bad manifest, a missing private value, ssh failed."""


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True)
    if check and r.returncode:
        raise Stop(f"git {' '.join(args)}: {r.stderr.decode().strip()}")
    return r


def read_manifest():
    rows = []
    for n, line in enumerate((REPO / MANIFEST).read_text().splitlines(), 1):
        fields = [fill_text(f, {"HOME": HOME, "USER": USER}, f"{MANIFEST}:{n}") for f in line.split("#", 1)[0].split()]  # split first: a value with a space stays one field
        if not fields:
            continue
        if len(fields) != 6 or fields[2] not in MODES:
            raise Stop(f"{MANIFEST}:{n}: want repo path, host path, mode, owner:group, perm, after")
        row = dict(zip(["repo", "host", "mode", "owner", "perm", "after"], fields))
        if (row["mode"] == "tree") != row["repo"].endswith("/") or (row["mode"] == "tree") != row["host"].endswith("/"):
            raise Stop(f"{MANIFEST}:{n}: a tree's two paths end in /, other paths don't")
        rows.append(row)
    return rows


def read_version():
    """The pinned release and commit: two lines, release=vX.Y.Z and commit=<12 or more lowercase hex>."""
    try:
        text = (REPO / VERSION_FILE).read_text()
    except (OSError, UnicodeDecodeError) as e:
        raise Stop(f"{VERSION_FILE} can't be read: {type(e).__name__}")
    shapes = {"release": RELEASE_RE, "commit": COMMIT_RE}
    found = {}
    for n, line in enumerate(text.splitlines(), 1):
        key, _, value = line.partition("=")
        if key not in shapes or key in found or not re.fullmatch(shapes[key], value):
            raise Stop(f"{VERSION_FILE}:{n}: want release=vX.Y.Z and commit=<12 or more lowercase hex digits>, each once")
        found[key] = value
    if len(found) != len(shapes):
        raise Stop(f"{VERSION_FILE}: needs both release= and commit=")
    return found["release"], found["commit"]


def version_line(pinned, host):
    """Compare the pinned release and commit with the host's `hermes --version` first line.
    Only parts matched by the strict patterns are ever shown, never the raw host text."""
    release, commit = pinned
    m = re.fullmatch(rf"Hermes Agent ({RELEASE_RE}) \([^)]*\)(?: · [^·]+)* · local ({COMMIT_RE})", host["first"]) if host["code"] == 0 else None
    if m is None:
        return f"unreadable (pinned {release} {commit})"
    if m.groups() == pinned:
        return f"ok {release} {commit}"
    return f"differs: pinned {release} {commit}, found {m.group(1)} {m.group(2)}"


_cache = {}  # (path, mtime, size) -> the checked values: the file is read, and git asked, once per run


def private_values():
    """KEY=value lines from info/private-values in the common git dir, so worktrees share it.
    A key with no value is left out. HOME and USER come from TELMA_USER; a different value in the
    file stops. A model value is refused in the owner's own clone, where the model changes only in
    git, through the eval."""
    if "common" not in _cache:
        common = Path(git("rev-parse", "--git-common-dir").stdout.decode().strip())
        _cache["common"] = (REPO / common if not common.is_absolute() else common) / "info" / "private-values"
    path = _cache["common"]
    if not path.is_file():
        raise Stop(f"{path} is missing: it holds DEPLOY_TAGS=local or DEPLOY_TAGS=origin (always needed) "
                   "and the values redacted files need (OWNER_NAME=…)")
    stat = path.stat()
    stamp = (stat.st_mtime_ns, stat.st_size)
    if _cache.get("stamp") == stamp:
        return dict(_cache["values"])
    values = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.startswith("#") and value.strip():
            values[key.strip()] = value.strip()
    for key, want in (("HOME", HOME), ("USER", USER)):
        if values.setdefault(key, want) != want:
            raise Stop(f"{key}={values[key]} in info/private-values, but TELMA_USER={USER} makes it {want}")
    if any(k in values for k in MODEL_KEYS) and owner_clone(values):
        raise Stop("a model value (" + ", ".join(k for k in MODEL_KEYS if k in values) + ") in info/private-values: this is "
                   "the owner's clone, where the model changes only in git, through the eval")
    _cache.update(stamp=stamp, values=values)
    return dict(values)


def owner_clone(values):
    """DEPLOY_TAGS=origin and origin is the owner's repo, in any form of its URL, as configured or after
    git's own url.<base>.insteadOf rewrite. A user's plain clone has the same origin but DEPLOY_TAGS=local."""
    if values.get("DEPLOY_TAGS") != "origin":
        return False
    urls = [git(*args, check=False).stdout.decode().strip()
            for args in (("config", "--get", "remote.origin.url"), ("ls-remote", "--get-url", "origin"))]
    return any((m := GITHUB_URL.fullmatch(u)) and m.group(1).strip("/").removesuffix(".git").lower() == OWNER_REPO
               for u in urls)


def deploy_tags():
    """`origin` or `local`: where the deploy record lives. Required, so a new clone never quietly
    records another way than its owner meant."""
    value = private_values().get("DEPLOY_TAGS")
    if value not in ("local", "origin"):
        raise Stop("DEPLOY_TAGS in info/private-values must be local or origin "
                   f"(it is {'missing' if value is None else repr(value)}): origin keeps the deploy record in tags "
                   "pushed to origin, local keeps it in this clone's refs/telma/")
    return value


def ref(name):
    """The full ref for a record name (`deployed`, `deploy/<date>-<n>`) under the DEPLOY_TAGS setting."""
    return f"refs/{'tags' if deploy_tags() == 'origin' else 'telma'}/{name}"


def fill_text(text, values, path):
    """text with each {{KEY}} or {{KEY:default}} replaced: the value if there is one, else the default."""
    def one(m):
        key, default = m.groups()
        if key in values:
            return values[key]
        if default is None:
            raise Stop(f"{path} needs {key} in info/private-values")
        return default
    if len(PLACEHOLDER_START.findall(text)) != len(PLACEHOLDER.findall(text)):
        raise Stop(f"{path} has a {{{{ that isn't a placeholder ({{{{KEY}}}} or {{{{KEY:default}}}}, a default without braces)")
    return PLACEHOLDER.sub(one, text)


def filled(data, path, values):
    """A redacted repo file with each placeholder filled from info/private-values. A shell file pastes
    {{TIMEZONE}} into a command, so the value must be a plain zone name."""
    if "{{TIMEZONE}}" in data.decode() and "TIMEZONE" in values and not ZONE_NAME.fullmatch(values["TIMEZONE"]):
        raise Stop(f"{path}: TIMEZONE in info/private-values must be a zone name of letters, digits, / _ + - only (got {values['TIMEZONE']!r})")
    return fill_text(data.decode(), values, path).encode()


def filled_yaml(data, path, values):
    """Parsed YAML with each placeholder filled in its string values, after parsing, so a value can't
    change the file's shape. Every placeholder in a YAML file is quoted, so the raw file parses."""
    def walk(node):
        if isinstance(node, str):
            return fill_text(node, values, path)
        if isinstance(node, list):
            return [walk(n) for n in node]
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        return node
    return walk(load_yaml(data, path))


def user_chain(values):
    """The model keys the values file sets: the user's own chain, untested."""
    return [k for k in MODEL_KEYS if k in values]


class Repo:
    """A repo file now (the checkout) or at `deployed`; None when absent."""

    def __init__(self):
        self.ref = ref(TAG)
        self.tagged = git("rev-parse", "-q", "--verify", self.ref, check=False).returncode == 0

    def read(self, path, at_tag=False):
        if not at_tag:
            p = REPO / path
            return p.read_bytes() if p.is_file() else None
        if not self.tagged:
            return None
        r = git("show", f"{self.ref}:{path}", check=False)
        return r.stdout if r.returncode == 0 else None

    def tree(self, folder, at_tag=False):
        """Relative path -> bytes, tracked files only, the template's credit left out."""
        args = ["ls-tree", "-rz", "--name-only", self.ref, "--", folder] if at_tag else ["ls-files", "-z", "--", folder]
        names = [n for n in git(*args).stdout.decode().split("\0") if n]
        rel = [n[len(folder):] for n in names]
        return {r: self.read(folder + r, at_tag) for r in rel if r not in TREE_SKIP}


def direction(host_matches, want_now, want_tag, tagged):
    """The status table in docs/deploy/PLAN.md. host_matches(want) says whether the host equals it."""
    if want_now is None:
        return "host only"
    if host_matches(want_now):
        return "in sync"
    if not tagged or want_tag is None:
        return "differs"
    if host_matches(want_tag):
        return "repo ahead"
    return "host ahead" if want_now == want_tag else "both changed"


def subset_diff(want, have, prefix=""):
    """Keys in `want` whose value differs in `have`, by name only; dicts compared key by key."""
    have = have if isinstance(have, dict) else {}
    diff = []
    for key, value in want.items():
        if isinstance(value, dict) and isinstance(have.get(key), dict):
            diff += subset_diff(value, have[key], f"{prefix}{key}.")
        elif key not in have or have[key] != value:
            diff.append(prefix + key)
    return diff


def env_name(key):
    """Hermes's .env name for a terminal key (TERMINAL_CONFIG_ENV_MAP); `cwd` isn't mirrored."""
    return None if key == "cwd" else "TERMINAL_ENV" if key == "backend" else f"TERMINAL_{key.upper()}"


def env_value(value):
    """The .env line's value as Hermes writes it (_terminal_env_value, then _quote_env_value)."""
    text = json.dumps(value) if isinstance(value, (list, dict)) else str(value)
    if text and ("#" in text or '"' in text or "'" in text or any(c.isspace() for c in text)):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return text


def env_diff(overrides, env):
    diff = []
    for key, value in ((overrides or {}).get("terminal") or {}).items():
        name = env_name(key)
        if name and env.get(name) != env_value(value):
            diff.append(f".env {name}")
    return diff


def load_yaml(data, where):
    """Parsed YAML, or a stop that names the line only: a host file's text is never printed."""
    try:
        return yaml.safe_load(data) or {}
    except Exception as e:  # a bad tag raises ValueError or KeyError, carrying the value
        mark = getattr(e, "problem_mark", None)
        raise Stop(f"{where} isn't valid YAML" + (f" (line {mark.line + 1})" if mark else ""))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def collect(request):
    root = os.environ.get("DRIFT_HOST_ROOT")
    if root == "":
        raise Stop("DRIFT_HOST_ROOT is set but empty: a fake host folder, or unset for the VPS")
    request = {**request, "root": root or "", "installs": INSTALLS,
               "env_file": ENV_FILE,
               "as_agent": ["bash", "-c"] if root else ["su", "-", USER, "-c"]}
    arg = json.dumps(request)
    if root:
        cmd = [sys.executable, "-I", "-c", COLLECT, arg]
    else:
        cmd = [*SSH_TO, f"python3 -I - {shlex.quote(arg)}"]
    r = subprocess.run(cmd, input=None if root else COLLECT, capture_output=True, text=True)
    if r.returncode:
        raise Stop(f"reading the host failed ({r.returncode}): {r.stderr.strip()[-500:]}")
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise Stop("the host's reply isn't the collector's JSON (a login script printing to stdout?)")


def refuse_foreign_home(rows):
    """A manifest row with a hard-coded home outside TELMA_USER's would compare against, and write over,
    another user's files. The repo's manifest says {{HOME}}, so this catches a hand-edited one."""
    stray = [r["host"] for r in rows if r["host"].startswith("/home/") and not r["host"].startswith(HOME + "/")]
    if stray:
        raise Stop(f"TELMA_USER={USER}, but {MANIFEST} has host paths outside {HOME}: {stray[0]}")


def check():
    if yaml is None:
        raise Stop("PyYAML is missing: pip install pyyaml")
    rows = read_manifest()
    refuse_foreign_home(rows)
    pinned = read_version()
    values = private_values()
    repo = Repo()

    def fill(data, path):
        return None if data is None else filled(data, path, values)

    def jobs_want(path, at_tag):
        """The overrides with each prompt file read at the same commit, as a hash."""
        data = repo.read(path, at_tag)
        if data is None:
            return None
        want = filled_yaml(data, path, values)
        if not all(isinstance(job, dict) for job in want.values()):
            raise Stop(f"{path}: every job is a map of its fields")
        for job in want.values():
            prompt = job.pop("prompt", None)
            text = repo.read(prompt, at_tag) if prompt else b""
            job["prompt_sha"] = sha(fill_text(text.decode(), values, prompt).removesuffix("\n").encode()) if text is not None else None
        return want

    # Read every repo side first: a missing private value stops the check before ssh.
    wants = []
    for row in rows:
        mode, path = row["mode"], row["repo"]
        if mode == "exact":
            wants.append((repo.read(path), repo.read(path, True)))
        elif mode == "redacted":
            wants.append((fill(repo.read(path), path), fill(repo.read(path, True), path)))
        elif mode == "subset":
            wants.append(tuple(None if d is None else filled_yaml(d, path, values)
                               for d in (repo.read(path), repo.read(path, True))))
        elif mode == "jobs":
            wants.append((jobs_want(path, False), jobs_want(path, True)))
        else:
            wants.append((repo.tree(path), repo.tree(path, True) if repo.tagged else {}))

    # Names from both sides, so the tag's side is judged against what the host has for it too.
    env_names = sorted({n for row, pair in zip(rows, wants) if row["mode"] == "subset" for w in pair
                        for n in (env_name(k) for k in ((w or {}).get("terminal") or {})) if n})
    jobs = sorted({n for row, pair in zip(rows, wants) if row["mode"] == "jobs" for w in pair for n in (w or {})})
    host = collect({"files": [r["host"] for r in rows if r["mode"] in ("exact", "redacted")],
                    "texts": [r["host"] for r in rows if r["mode"] == "subset"],
                    "jobs_files": [r["host"] for r in rows if r["mode"] == "jobs"],
                    "trees": [r["host"] for r in rows if r["mode"] == "tree"],
                    "env": env_names, "jobs": jobs})

    lines = []

    def status_of(f, matches, now, tag):
        if f is None:
            return "missing"
        if f.get("link"):
            return "link"
        return direction(matches, now, tag, repo.tagged)

    def line(path, status, stat, digest, row, notes=()):
        want = f"{row['owner']} {row['perm']}"
        if stat and row["perm"] == "-":
            ok_stat = stat.split()[0] == row["owner"]
        else:
            ok_stat = stat == want
        if stat and not ok_stat and status != "link":  # a link's own mode means nothing
            status = "perm differs" if status == "in sync" else status + " +perm"
            notes = [*notes, f"want {want}"]
        owner, _, perm = (stat or "- -").partition(" ")
        lines.append((status, f"{path:<44} {status:<14} {owner:<13} {perm:<4} {digest[:12] if digest else '-':<12}"
                      + (f"  {', '.join(notes)}" if notes else "")))

    for row, (now, tag) in zip(rows, wants):
        mode = row["mode"]
        if mode in ("exact", "redacted"):
            f = host["files"][row["host"]]
            status = status_of(f, lambda w: sha(w) == f["sha"], now, tag)
            line(row["repo"], status, f and f["stat"], f and f["sha"], row)
        elif mode == "subset":
            f = host["files"][row["host"]]
            text = host["texts"].get(row["host"])
            have = load_yaml(text, row["host"]) if text is not None else None
            diff = lambda w: subset_diff(w, have) + env_diff(w, host["env"])
            status = status_of(f, lambda w: not diff(w), now, tag)
            line(row["repo"], status, f and f["stat"], f and f["sha"], row,
                 diff(now) if text is not None and now is not None else ())
        elif mode == "jobs":
            f = host["files"][row["host"]]
            found = (host.get("jobs") or {}).get("found", {})
            have = {name: hits[0] for name, hits in found.items() if len(hits) == 1}

            def jobs_diff(want):
                return [name for name, fields in want.items() if have.get(name) != fields]
            status = status_of(f, lambda w: not jobs_diff(w), now, tag)
            notes = jobs_diff(now) if status not in ("missing", "link") and now is not None else []
            notes = [f"{n} ×{len(found[n])}" if len(found.get(n, [])) > 1 else n for n in notes]
            others = (host.get("jobs") or {}).get("others")
            if others is not None:
                notes.append(f"{others} other job(s), not checked")
            line(row["repo"], status, f and f["stat"], None, row, notes)
        else:
            have = {p: v for p, v in host["trees"][row["host"]].items() if p not in TREE_SKIP or (v or {}).get("link")}
            for rel in sorted(set(now) | set(have)):
                f = have.get(rel)
                status = status_of(f, lambda w: sha(w) == f["sha"], now.get(rel), tag.get(rel))
                line(row["repo"] + rel, status, f and f["stat"], f and f["sha"], row)

    commits = host["commits"]
    if None not in commits.values() and len(set(commits.values())) == 1:
        hermes = f"ok {next(iter(commits.values()))[:12]} ({len(commits)} install{'s' * (len(commits) > 1)})"
    else:
        hermes = "differs: " + ", ".join(f"{d} {(c or 'unreadable')[:12]}" for d, c in commits.items())
    doctor = host["doctor"]
    hooks = "ok" if doctor["code"] == 0 and doctor["last"] == "All shell hooks look healthy." \
        else doctor["last"] or f"doctor failed ({doctor['code']})"
    version = version_line(pinned, host["version"])

    for _, text in lines:
        print(text)
    print(f"{'hermes':<44} {hermes}")
    print(f"{'hooks':<44} {hooks}")
    print(f"{'version':<44} {version}")
    drift = [s for s, _ in lines if s != "in sync"]
    tag = git("rev-parse", "--short", repo.ref, check=False).stdout.decode().strip() if repo.tagged else "none"
    print(f"summary: {len(lines) - len(drift)} of {len(lines)} in sync, hermes {hermes.split()[0].rstrip(':')}, "
          f"hooks {'ok' if hooks == 'ok' else 'not ok'}, version {'ok' if version.startswith('ok') else 'not ok'}, {TAG} {tag}")
    return 0 if not drift and hermes.startswith("ok") and hooks == "ok" \
        and version.startswith("ok") else 1


def main():
    try:
        return check()
    except Stop as e:
        print(f"check-drift: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # exit 1 means drift; anything unexpected means the check didn't run
        print(f"check-drift: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
