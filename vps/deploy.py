#!/usr/bin/env python3
"""Deploy the named files from this repo to Telma's host, then re-check every line.

Run from the local machine, on main as pushed, or a release on origin/main: python3 vps/deploy.py [--eval-run <results .jsonl> | --skip-eval] <repo path>...
(or --deployed alone, below).
Paths are deploy.manifest's repo paths. Only `exact` and `redacted` lines are copied; for config,
jobs and skills it prints how they change instead. It shows each file's diff and takes a yes per
file, copying nothing until all are answered. The copy is one ssh call (remote/deploy_host.py): each
file staged to a temp name in its folder with its owner and mode, the old one kept in
~/.hermes/deploy-backups/<time>/, then, if no job of hers is running, every file swapped in at once.
Then the host's deploy log gets the deploy's line, and check-drift.py runs (its hooks doctor posts
one test-session alert) and the script prints what each file still needs. Last it offers the deploy's tag, deploy/<day>-<n> (annotated: the files, the
backup folder, the check's summary line), and, when the check was in sync, `deployed`, each after
the owner's yes and only the owner's: no, q or end of input print the commands to run by hand. It
never restarts, rebuilds or runs a job. `python3 vps/deploy.py --deployed` re-checks now and offers
`deployed` alone (a hook awaiting re-approval leaves the first check not in sync; exit 1 when it
stays, 2 when the check couldn't run). `deployed` only moves forward. It runs only at a terminal.
Exit 0 after a copy the check finds in sync, 1 when it finds drift, 2 when nothing was copied (a stop,
every answer no, nothing to copy), 3 when the copy may have run part way (an error or Ctrl-C during it;
no tag is offered then), 4 when the copy ran but the check couldn't finish. DRIFT_HOST_ROOT=<folder>
deploys to a fake host folder instead of the VPS (the tests, which answer through a pseudo-terminal).

Where the record lives is DEPLOY_TAGS in info/private-values, required: `origin` pushes the `deployed` and
`deploy/<day>-<n>` tags to origin; `local` keeps them as refs/telma/deployed and refs/telma/deploy/<day>-<n>
in this clone and never reads or pushes origin's. Either way the host keeps one JSON line per event in
/var/lib/telma/<user>/deploys.jsonl (root's, readable by the agent user, not writable), and each run first
brings back any ref of the record missing here, from commits on origin/main only, before it numbers a tag.
"""
import argparse
import base64
import difflib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # importing check-drift.py must not leave a __pycache__ for the clean-tree check
HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("check_drift", HERE / "check-drift.py")
drift = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(drift)
REPO, Stop, git, sha = drift.REPO, drift.Stop, drift.git, drift.sha

COPIED = {"exact", "redacted"}
# AGENTS.md: a change to SOUL.md, a brain skill or the model or fallback order needs an eval run
# first. The skills and the config aren't copied here, but their lines are gated all the same.
EVAL_GATED = {"SOUL.md"}  # by file name; the tree line and the keys below are gated too
EVAL_KEYS = {"model", "fallback_providers"}
BACKUPS = f"{drift.HOME}/.hermes/deploy-backups"
LEDGER = f"{drift.HOME}/.hermes/cron/executions.db"
RESTART = f"sudo systemctl --user -M {drift.USER}@ restart hermes-gateway"
AFTER = {
    "new-chat": "takes effect in her next chat; a chat already open keeps the old one",
    "rebuild-sandbox": "rebuild the sandbox image (config's terminal.docker_image) as agent; containers "
                       "started after use it",
    "restart-gateway": f"restart her gateway: {RESTART}",
}


def root():
    r = os.environ.get("DRIFT_HOST_ROOT")
    if r == "":
        raise Stop("DRIFT_HOST_ROOT is set but empty: a fake host folder, or unset for the VPS")
    return r or ""


def remote(request):
    """remote/deploy_host.py as root on the host, or against DRIFT_HOST_ROOT, the request on stdin."""
    code = (HERE / "remote/deploy_host.py").read_text()
    cmd = [sys.executable, "-I", "-c", code] if root() else [*drift.SSH_TO, f"python3 -I -c {shlex.quote(code)}"]
    return subprocess.run(cmd, input=json.dumps({**request, "root": root()}), capture_output=True, text=True)


LOG_DIR = f"/var/lib/telma/{drift.USER}"
TAG_NAME = re.compile(r"deploy/[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]+")
SHA40 = re.compile(r"[0-9a-f]{40}")
RELEASE_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")


def local():
    return drift.deploy_tags() == "local"


def tag_numbers(day):
    """The numbers taken for deploy/<day>-<n>: here, and on origin too when the record is origin's."""
    pattern = f"deploy/{day}-*"
    taken = git("for-each-ref", "--format=%(refname)", drift.ref(pattern)).stdout.decode().split()
    if not local():
        remote_tags = git("ls-remote", "--tags", "origin", f"refs/tags/{pattern}", check=False)
        if remote_tags.returncode:
            raise Stop("git ls-remote origin failed: the deploy tag's number needs origin's tags")
        taken += [line.split("\t")[1].removesuffix("^{}") for line in remote_tags.stdout.decode().splitlines()]
    names = [t.split("/", 2)[2] for t in taken]  # refs/<tags|telma>/deploy/... -> deploy/...
    return [int(m.group(1)) for t in names if (m := re.fullmatch(rf"deploy/{day}-([0-9]+)", t))]


def next_tag(day):
    """deploy/<day>-<n>, n one past the highest taken."""
    return f"deploy/{day}-{max(tag_numbers(day), default=0) + 1}"


def host_log(line):
    """Appends one event to the host's deploy log. Never raises: the copy already ran, so a failure is
    printed, with the line, to put in by hand."""
    line = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **line}
    try:
        r = remote({"action": "log", "log_dir": LOG_DIR, "line": line})
        if r.returncode:
            raise Stop(r.stderr.strip()[-300:])
    except (Exception, KeyboardInterrupt) as e:
        print(f"deploy: the host's deploy log was not written ({e or type(e).__name__}); the record here is "
              f"complete, but a lost clone could not bring this back. The line: {json.dumps(line)}", file=sys.stderr)
        return False
    return True


def make_ref(name, commit, msg):
    """The record's ref `name` on commit, annotated with msg when it is a deploy tag. Origin's are
    refs/tags (git tag -a); local ones sit outside refs/tags, so a fetch of origin's tags never meets them."""
    full = drift.ref(name)
    if not local():
        git("tag", *([] if name == drift.TAG else ["-a"]), name, commit, *[a for m in msg for a in ("-m", m)])
        return
    if name == drift.TAG:
        git("update-ref", full, commit)
        return
    who = git("var", "GIT_COMMITTER_IDENT").stdout.decode().strip()
    body = f"object {commit}\ntype commit\ntag {name}\ntagger {who}\n\n" + "\n".join(msg) + "\n"
    made = subprocess.run(["git", "mktag"], cwd=REPO, input=body.encode(), capture_output=True)
    if made.returncode:
        raise Stop(f"git mktag: {made.stderr.decode().strip()}")
    git("update-ref", full, made.stdout.decode().strip(), "")  # "": only if the ref isn't there yet


def restore_refs():
    """Brings back the record's refs that this clone lacks, from the host's log: each deploy tag that
    was made, and `deployed` when it is missing. Only commits reachable from origin/main come back (the
    agent user can't write the log, but a line is checked all the same); a refused line is named."""
    r = remote({"action": "readlog", "log_dir": LOG_DIR})
    if r.returncode:
        raise Stop(f"reading the host's deploy log failed ({r.returncode}): {r.stderr.strip()[-300:]}")
    try:
        lines = json.loads(r.stdout)["lines"]
    except (ValueError, KeyError, TypeError):
        raise Stop("the host's reply isn't the log reader's JSON")
    main = "refs/remotes/origin/main"
    on_main = {}  # commit -> whether origin/main has it: each commit is asked once, however often the log names it
    back, deployed = [], None
    for text in lines:
        try:
            e = json.loads(text)
            kind, commit = e["event"], e["commit"]
            if kind not in ("tag", "deployed") or not isinstance(commit, str) or not SHA40.fullmatch(commit):
                continue  # a deploy line is history only
            if kind == "tag":
                msg = e["message"]
                if not (isinstance(e["tag"], str) and TAG_NAME.fullmatch(e["tag"])
                        and isinstance(msg, list) and msg and all(isinstance(m, str) and "\0" not in m for m in msg)):
                    raise ValueError
        except (ValueError, KeyError, TypeError):
            print(f"deploy log: a line that isn't an event of the record, skipped: {text[:80]!r}", file=sys.stderr)
            continue
        if commit not in on_main:
            on_main[commit] = not (git("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode
                                   or git("merge-base", "--is-ancestor", commit, main, check=False).returncode)
        if not on_main[commit]:
            print(f"deploy log: {kind} line for {commit[:7]} refused: not on origin/main, or not in this clone (a shallow clone lacks it)", file=sys.stderr)
            continue
        if kind == "tag":
            back.append((e["tag"], commit, msg))
        else:
            deployed = commit
    def present(name):
        """Here, or on origin when the record is origin's (a clone that hasn't fetched it yet)."""
        if git("rev-parse", "-q", "--verify", drift.ref(name), check=False).returncode == 0:
            return True
        if local():
            return False
        listed = git("ls-remote", "origin", drift.ref(name), check=False)
        if listed.returncode:
            raise Stop(f"git ls-remote origin {drift.ref(name)} failed")
        return bool(listed.stdout)

    restored = []
    for name, commit, msg in back:
        if present(name):  # a failed ls-remote stops the run: the numbers need origin
            continue
        try:
            make_ref(name, commit, msg)
            restored.append(name)
        except Exception as e:  # one line that can't be made never blocks every later deploy
            print(f"deploy log: {name} could not be restored, skipped: {e}", file=sys.stderr)
    if deployed and not present(drift.TAG):
        make_ref(drift.TAG, deployed, [])
        restored.append(drift.TAG)
    if restored:
        print(f"restored from the host's deploy log: {', '.join(restored)}")


def preflight():
    """main as pushed, or a release on origin/main (HEAD at a `vX.Y.Z` tag that origin/main has); nothing
    uncommitted under vps/ (the check reads the checkout). Returns the commit."""
    # only the v* tags come in, and only for an origin record: a local one never meets origin's tags and reads the v* tags already here
    tags = [] if local() else ["refs/tags/v*:refs/tags/v*"]  # not forced: a local tag is never moved
    if git("fetch", "-q", "--no-tags", "origin", "main", *tags, check=False).returncode:
        raise Stop("git fetch origin main failed: the deploy needs main as pushed, or a release on origin/main")
    head = git("rev-parse", "HEAD").stdout.decode().strip()
    main = git("rev-parse", "refs/remotes/origin/main").stdout.decode().strip()
    if head != main:
        names = git("tag", "--points-at", "HEAD").stdout.decode().splitlines()
        released = any(RELEASE_TAG.fullmatch(n) for n in names) and \
            git("merge-base", "--is-ancestor", head, "refs/remotes/origin/main", check=False).returncode == 0
        if not released:
            raise Stop(f"HEAD is {head[:7]}, origin/main is {main[:7]}: the deploy needs main as pushed, or a release on origin/main")
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", "vps").stdout.decode().strip()
    if dirty:
        raise Stop(f"uncommitted changes under vps/, which the check reads:\n{dirty}")
    return head


def check_eval_run(path, results, soul=None):
    """A committed run, made on a commit that has the file's last change. Returns that commit. For
    SOUL.md, `soul` is the filled file about to be written: the run must have tested the repo's SOUL.md
    (`run.py --repo-soul`) and its copy on the eval profile must hash the same as this."""
    if not results:
        raise Stop(f"{path} needs --eval-run evals/results/<run>.jsonl (AGENTS.md: the eval before the change)")
    p = Path(results).resolve()
    try:
        rel = p.relative_to(REPO / "evals/results")
    except ValueError:
        raise Stop(f"--eval-run {results}: not in evals/results/")
    committed = git("show", f"HEAD:evals/results/{rel}", check=False)  # never the working tree's copy
    if p.suffix != ".jsonl" or committed.returncode:
        raise Stop(f"--eval-run {results}: not a committed results .jsonl")
    rows = committed.stdout.decode().splitlines()
    try:
        stamp = json.loads(rows[0])["setup"]
        ran_on = stamp["telma_commit"]
    except (IndexError, ValueError, KeyError, TypeError):
        raise Stop(f"--eval-run {results}: no setup stamp in its first line")
    try:
        lines = [json.loads(l) for l in rows if l.strip()]
    except ValueError:
        raise Stop(f"--eval-run {results}: a row isn't JSON (a truncated or corrupt results file)")
    if soul is not None and any(l.get("setup") != stamp for l in lines if isinstance(l, dict)):
        raise Stop(f"--eval-run {results} holds rows of more than one setup (two runs in one file)")
    if not re.fullmatch(r"[0-9a-f]{7,40}", str(ran_on)):
        raise Stop(f"--eval-run {results}: its telma_commit {ran_on!r} isn't a commit hash")
    changed = git("log", "-1", "--format=%H", "--", path).stdout.decode().strip()
    if git("merge-base", "--is-ancestor", changed, ran_on, check=False).returncode:
        raise Stop(f"--eval-run {results} ran on {ran_on}, without {path}'s last change {changed[:7]}")
    if soul is not None:
        tested = stamp.get("eval_soul_sha")
        if stamp.get("soul_source") != "repo" or not tested or tested != stamp.get("repo_soul_sha"):
            raise Stop(f"--eval-run {results} didn't test the repo's {path}: rerun with run.py --repo-soul")
        if tested != sha(soul)[:12]:
            raise Stop(f"--eval-run {results} tested {path} {tested}, not the file to deploy {sha(soul)[:12]}: rerun with run.py --repo-soul")
    return ran_on


def show_diff(row, now, have, status):
    print(f"\n=== {row['repo']} -> {row['host']}  ({status})")
    if status in ("host ahead", "both changed"):
        print("    the host has a change this repo doesn't: deploying overwrites it (the backup keeps it)")
    elif status == "differs":
        print("    no direction without the deployed tag: read the diff to see which side changed")
    want = f"{row['owner']} {row['perm']}"
    if have and have["stat"] != want:
        print(f"    owner and mode: {have['stat']} -> {want}")
    old = base64.b64decode(have["data"]) if have else b""
    if old != now:
        sys.stdout.writelines(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                              for line in difflib.unified_diff(
                                  old.decode(errors="replace").splitlines(True),
                                  now.decode(errors="replace").splitlines(True),
                                  f"host {row['host']}", f"repo {row['repo']}"))


def ask(path):
    while True:
        try:
            answer = input(f"deploy {path}? [y/N/q] ").strip().lower()
        except EOFError:
            answer = "q"
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        if answer in ("q", "quit"):
            raise Stop("stopped at q: nothing copied")


def overrides(rows):
    """The config overrides, from the manifest's subset line."""
    path = next((r["repo"] for r in rows.values() if r["mode"] == "subset"), None)
    return drift.filled_yaml((REPO / path).read_bytes(), path, drift.private_values()) if path else {}


def config_commands(rows, gated):
    """`hermes config set` for each overridden key but the hooks (and the model and fallback keys
    when `gated`); lists as JSON."""
    def leaves(d, prefix=""):
        for k, v in d.items():
            if isinstance(v, dict):
                yield from leaves(v, f"{prefix}{k}.")
            else:
                yield prefix + k, v
    return [f"hermes config set {k} {shlex.quote(json.dumps(v) if isinstance(v, (list, dict)) else str(v))}"
            for k, v in leaves({k: v for k, v in overrides(rows).items()
                                if k != "hooks" and not (gated and k in EVAL_KEYS)})]


def hook_command(rows, host_path):
    """The hook's command as config.yaml declares it, which `hermes hooks revoke` takes."""
    for entries in (overrides(rows).get("hooks") or {}).values():
        for e in entries or []:
            if host_path in str(e.get("command", "")).split():
                return e["command"]
    return host_path


def after_step(rows, row):
    if row["after"] == "reapprove-hook":
        return (f"{row['repo']}: Hermes runs it fresh on its next call. The doctor reads it as modified since "
                "approval until it is re-approved: as agent, back to back (a revoke turns the hook off in the "
                f"gateway), hermes hooks revoke {shlex.quote(hook_command(rows, row['host']))}, then "
                f"hermes chat --accept-hooks, then {RESTART}")
    return f"{row['repo']}: {AFTER[row['after']]}" if row["after"] in AFTER else None


def deploy(args):
    if drift.yaml is None:
        raise Stop("PyYAML is missing: pip install pyyaml")
    rows = {r["repo"]: r for r in drift.read_manifest()}
    unknown = [p for p in args.paths if p not in rows]
    if unknown:
        raise Stop(f"not in {drift.MANIFEST}: {', '.join(unknown)}")
    if args.skip_eval and not any(Path(p).name in EVAL_GATED for p in args.paths):
        raise Stop(f"--skip-eval covers only {', '.join(sorted(EVAL_GATED))}: the skills, the model and the "
                   "fallback order still need --eval-run")
    drift.refuse_foreign_home(rows.values())
    head = preflight()

    files = []
    for path in dict.fromkeys(args.paths):
        row = rows[path]
        if row["mode"] in COPIED:
            files.append(row)
            continue
        if row["mode"] == "subset":
            chain = drift.user_chain(drift.private_values())
            gated = not args.eval_run and not chain  # a user's own chain needs no eval (docs/setup/PLAN.md)
            if chain:
                print(f"{path}: {', '.join(chain)} in info/private-values: this model chain is untested "
                      "(the injection results differ by model); it is applied as set")
            if args.eval_run:
                print(f"{path}: eval run on {check_eval_run(path, args.eval_run)}")
            print(f"{path}: config.yaml isn't written here. As agent, run the line of each key check-drift "
                  "names (the hooks are changed by hand):\n  " + "\n  ".join(config_commands(rows, gated)))
            if gated:
                print(f"  {', '.join(sorted(EVAL_KEYS))}: not printed without --eval-run (AGENTS.md)")
        elif row["mode"] == "jobs":
            print(f"{path}: jobs.json isn't written here. Change each job check-drift names with Hermes's "
                  f"cron tool until its fields match {path}.")
        else:
            print(f"{path}: eval run on {check_eval_run(path, args.eval_run)}")
            print(f"{path}: skills change through a PR on the brain repo; sync-brain brings them to the host.")
        if after_step(rows, row):
            print(f"  then: {after_step(rows, row)}")
    if not files:
        return 2
    now = datetime.now(timezone.utc)  # UTC for the tag's date and the backup's name alike
    restore_refs()  # before any number is taken, so a new clone never reuses one
    next_tag(f"{now:%Y-%m-%d}")  # stops before the copy if origin's tags can't be read; the tag is numbered again at the end

    values = drift.private_values() if any(r["mode"] == "redacted" for r in files) else {}
    repo = drift.Repo()

    def want(row, at_tag=False):
        data = repo.read(row["repo"], at_tag)
        if data is None or row["mode"] != "redacted":
            return data
        return drift.filled(data, row["repo"], values)

    wants = {row["repo"]: want(row) for row in files}
    missing = [p for p, w in wants.items() if w is None]
    if missing:
        raise Stop(f"not in the checkout: {', '.join(missing)}")
    for row in files:
        if Path(row["repo"]).name in EVAL_GATED:
            if args.skip_eval:
                print(f"{row['repo']}: eval skipped")
            else:
                print(f"{row['repo']}: eval run on {check_eval_run(row['repo'], args.eval_run, wants[row['repo']])}")
    r = remote({"action": "read", "files": [row["host"] for row in files]})
    if r.returncode:
        raise Stop(f"reading the host failed ({r.returncode}): {r.stderr.strip()[-500:]}")
    try:
        host = json.loads(r.stdout)
    except ValueError:
        raise Stop("the host's reply isn't the reader's JSON (a login script printing to stdout?)")

    chosen = []
    for row in files:
        have, new = host[row["host"]], wants[row["repo"]]
        if have and "link" in have:
            print(f"\n{row['repo']}: {have['link']} on the host is a symlink: not deployed, look at it by hand")
            continue
        if have and "unsafe" in have:
            print(f"\n{row['repo']}: {have['unsafe']}: not deployed, look at it by hand")
            continue
        status = "missing" if have is None else drift.direction(
            lambda w: sha(w) == have["sha"], new, want(row, True), repo.tagged)
        if status == "in sync" and have["stat"] == f"{row['owner']} {row['perm']}":
            print(f"\n{row['repo']}: already in sync")
            continue
        show_diff(row, new, have, status)
        if ask(row["repo"]):
            chosen.append((row, new, have))
    if not chosen:
        print("nothing deployed")
        return 2

    stamp = f"{now:%Y%m%dT%H%M%S}{now.microsecond // 1000:03d}Z"  # to the millisecond: two deploys can share a second
    backup = f"{BACKUPS}/{stamp}"
    files_req = []
    for row, new, have in chosen:
        user, group = row["owner"].split(":")
        files_req.append({"host": row["host"], "data": base64.b64encode(new).decode(), "user": user,
                          "group": group, "perm": row["perm"], "was": have and have["sha"]})
    deployed = [row for row, _, _ in chosen]
    try:
        r = remote({"action": "copy", "backups": BACKUPS, "stamp": stamp, "files": files_req, "ledger": LEDGER,
                    "running_code": (HERE / "remote/running_jobs.py").read_text(),
                    "as_agent": ["bash", "-c"] if root() else ["su", "-", drift.USER, "-c"]})
    except KeyboardInterrupt:
        r = None
    if r is not None and r.returncode in (4, 5):
        raise Stop(f"nothing copied: {r.stderr.strip()[-500:]}")
    if r is None or r.returncode:
        why = "Ctrl-C" if r is None else f"{r.returncode}: {r.stderr.strip()[-500:]}"
        print(f"deploy: the copy may have run part way ({why}); over ssh it may still be running.\n"
              f"run check-drift.py; the old files are in {backup}/ on the host", file=sys.stderr)
        print("no tag is offered for a copy that may not have run: when check-drift.py shows what landed, tag by hand",
              file=sys.stderr)
        return 3
    print(f"\ncopied {len(deployed)} file(s); the old ones are in {backup}/ on the host\n")
    skipped = args.skip_eval and any(Path(r["repo"]).name in EVAL_GATED for r in deployed)
    host_log({"event": "deploy", "commit": head, "files": [r["repo"] for r in deployed],
              "eval_skipped": bool(skipped), "backup": f"{backup}/"})
    try:
        check = subprocess.run([sys.executable, str(HERE / "check-drift.py")], capture_output=True, text=True)
        print(check.stdout + check.stderr, end="")
        code = check.returncode
        summary = next((line for line in check.stdout.splitlines() if line.startswith("summary:")),
                       f"summary: check-drift exited {code}")
    except KeyboardInterrupt:
        code, summary = None, "summary: the re-check was stopped (Ctrl-C)"
        print("\ndeploy: the re-check was stopped; run check-drift.py", file=sys.stderr)
    finish(rows, deployed, head, backup, summary, code, skipped)
    return {0: 0, 1: 1}.get(code, 4)


def confirm(question):
    """A yes, or nothing: no, q, Ctrl-D and anything else all decline."""
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def origin_ref(ref):
    """(the object origin's `ref` is, the commit it points at), or (None, None). They differ for an
    annotated tag, whose commit is the peeled one."""
    r = git("ls-remote", "origin", ref, f"{ref}^{{}}", check=False)
    if r.returncode:
        raise Stop(f"git ls-remote origin {ref} failed")
    shas = {line.split("\t")[1]: line.split("\t")[0] for line in r.stdout.decode().splitlines()}
    return shas.get(ref), shas.get(f"{ref}^{{}}") or shas.get(ref)


def log_lacks_deployed(commit):
    """True when the host's log has no `deployed` line for commit. A log that can't be read says False:
    a line is only added when the log is known to lack it."""
    r = remote({"action": "readlog", "log_dir": LOG_DIR})
    if r.returncode:
        return False
    try:
        lines = json.loads(r.stdout)["lines"]
    except (ValueError, KeyError, TypeError):
        return False
    for text in lines:
        try:
            e = json.loads(text)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("event") == "deployed" and e.get("commit") == commit:
            return False
    return True


def move_deployed(commit):
    """`deployed` to commit, never backwards, then one line in the host's log. A `deployed` already on
    commit gets its line too when the log lacks it (an earlier write failed). See move_origin and
    move_local for the two places it can live."""
    moved = (move_local if local() else move_origin)(commit)
    if moved is True or (moved == "already" and log_lacks_deployed(commit)):
        host_log({"event": "deployed", "commit": commit})


def move_local(commit):
    """refs/telma/deployed, onto a descendant of where it is here; nothing is read from or pushed to
    origin. True when it moved."""
    full = drift.ref(drift.TAG)
    now = git("rev-parse", "-q", "--verify", f"{full}^{{commit}}", check=False).stdout.decode().strip()
    if now == commit:
        print(f"{drift.TAG} is on {commit[:7]} already")
        return "already"
    if now and git("merge-base", "--is-ancestor", now, commit, check=False).returncode:
        print(f"{drift.TAG} stays on {now[:7]}: {commit[:7]} isn't after it")
        return False
    make_ref(drift.TAG, commit, [])
    print(f"{drift.TAG} on {commit[:7]}")
    return True


def move_origin(commit):
    """`deployed` to commit and pushed, never backwards: only onto a descendant of where origin has it,
    and the push leases that place, so a move made meanwhile isn't overwritten. This clone's tag is
    brought to origin's first, since the check reads it. True when it moved."""
    ref = f"refs/tags/{drift.TAG}"
    raw, now = origin_ref(ref)
    if now:
        git("fetch", "-q", "origin", f"+{ref}:{ref}", check=False)
    if now == commit:
        print(f"{drift.TAG} is on {commit[:7]} already")
        return "already"
    if now and git("merge-base", "--is-ancestor", now, commit, check=False).returncode:
        print(f"{drift.TAG} stays on {now[:7]}: {commit[:7]} isn't after it")
        return False
    git("tag", "-f", drift.TAG, commit)
    force = f"--force-with-lease={ref}:{raw}" if raw else "--no-force-with-lease"
    if git("push", "-q", force, "origin", ref, check=False).returncode:
        raise Stop(f"{drift.TAG} is on {commit[:7]} here, not pushed (origin's moved, or refused)")
    print(f"{drift.TAG} on {commit[:7]}, pushed")
    return True


def tag_commands(tag, head, msg):
    messages = " ".join(f"-m {shlex.quote(m)}" for m in msg)
    if local():  # annotated like make_ref's, and never over a ref that is already there
        tmp = "telma-by-hand-" + tag.replace("/", "-")  # its own name, so removing it can't touch another tag
        return [f"git tag -a {tmp} {head[:7]} {messages} && "
                f"{{ git update-ref {drift.ref(tag)} {tmp} \"\" ; git tag -d {tmp} ; }}"]
    return [f"git tag -a {tag} {head[:7]} {messages}", f"git push origin {tag}"]


def finish(rows, deployed, head, backup, summary, code, skipped_eval=None):
    """What each file still needs, then the deploy's tag and `deployed`, each after the owner's yes.
    Runs after every copy, so it never raises: what it can't or isn't allowed to do is printed as the
    commands to run by hand, each step on its own, so one failing doesn't hide the other."""
    msg = [f"deploy {head[:7]}", "files: " + ", ".join(r["repo"] for r in deployed),
           f"backup: {backup}/", f"after the copy: {summary}"]
    if skipped_eval:
        msg.insert(2, "eval skipped")  # fixed text: the tag is pushed to a public repo
    steps = []
    for row in deployed:
        try:
            step = after_step(rows, row)
        except Exception as e:
            step = f"{row['repo']}: {row['after']} (couldn't print its steps: {e})"
        if step:
            steps.append(step)
    if steps:
        print("\nstill to do:\n  " + "\n  ".join(steps))
    try:
        restore_refs()  # another clone's tag, logged while the prompts were open, takes its number
    except (Exception, KeyboardInterrupt) as e:
        print(f"\ndeploy: the host's deploy log could not be read ({e or type(e).__name__}); a tag another clone "
              "logged meanwhile may share this number", file=sys.stderr)
    try:
        tag = next_tag(f"{datetime.now(timezone.utc):%Y-%m-%d}")  # counted again here: the window since the start is long
    except Exception as e:
        tag = None
        print(f"\ndeploy: no tag number ({e}); tag by hand")
    if tag:
        print(f"\ntag: {tag} on {head[:7]}\n  " + "\n  ".join(msg[1:]))
    print(f"{drift.TAG}: " + (f"moves to {head[:7]}" if code == 0 else "stays: once check-drift.py exits 0"
          + (" (after the steps above)" if steps else "") + ", run python3 vps/deploy.py --deployed"))

    def step(question, do, by_hand, note=None):
        try:
            if confirm(question):
                do()
                return
            print("by hand:\n  " + "\n  ".join(by_hand) + (f"\n{note}" if note else ""))
        except (Exception, KeyboardInterrupt) as e:
            print(f"\ndeploy: {e or type(e).__name__}\nby hand:\n  " + "\n  ".join(by_hand)
                  + (f"\n{note}" if note else ""), file=sys.stderr)

    def make_tag():
        make_ref(tag, head, msg)
        if not local():
            if git("push", "-q", "origin", f"refs/tags/{tag}", check=False).returncode:
                git("tag", "-d", tag, check=False)  # so the commands below can run as printed
                raise Stop(f"{tag} was not pushed (taken on origin meanwhile, or refused)")
        print(f"{tag} {'made' if local() else 'pushed'}")
        host_log({"event": "tag", "tag": tag, "commit": head, "message": msg})

    if tag:
        step(f"create {'' if local() else 'and push '}{tag}?", make_tag, tag_commands(tag, head, msg),
             "A tag made by hand is not in the host's deploy log (it is root's), so a lost clone can't bring it back."
             if local() else None)
    if code == 0:
        step(f"move {drift.TAG} to {head[:7]}?", lambda: move_deployed(head),
             ["python3 vps/deploy.py --deployed"])  # the guarded move, which also logs it


def deployed_now():
    """--deployed: re-check now, and with a yes move `deployed` to HEAD (main as pushed, or a release on origin/main) if it is in sync."""
    drift.refuse_foreign_home(drift.read_manifest())
    head = preflight()
    restore_refs()
    check = subprocess.run([sys.executable, str(HERE / "check-drift.py")], capture_output=True, text=True)
    print(check.stdout + check.stderr, end="")
    if check.returncode:
        print(f"{drift.TAG} stays: check-drift.py exited {check.returncode}")
        return 2 if check.returncode == 2 else 1
    if confirm(f"move {drift.TAG} to {head[:7]}?"):
        move_deployed(head)
        return 0
    return 1


def main():
    parser = argparse.ArgumentParser(description="Deploy named files to Telma's host.", allow_abbrev=False)
    parser.add_argument("--eval-run", help="evals/results/<run>.jsonl, needed to deploy SOUL.md")
    parser.add_argument("--skip-eval", action="store_true", help="the owner's waiver of the eval gate for SOUL.md; "
                        "the deploy's tag says only that the eval was skipped (it is public: no reason is taken)")
    parser.add_argument("--deployed", action="store_true", help="no deploy: re-check and move `deployed` to HEAD")
    parser.add_argument("paths", nargs="*", help="repo paths as deploy.manifest names them")
    args = parser.parse_args()
    if bool(args.paths) == args.deployed or (args.deployed and (args.eval_run is not None or args.skip_eval)):
        parser.error("name the files to deploy, or --deployed alone")
    if args.eval_run is not None and args.skip_eval:
        parser.error("--eval-run and --skip-eval are alternatives")
    if not sys.stdin.isatty():
        print("deploy: needs a terminal: a deploy, its tag and `deployed` are moved only by the owner's own yes "
              "at the keyboard", file=sys.stderr)
        return 2
    try:
        return deployed_now() if args.deployed else deploy(args)
    except Stop as e:
        print(f"deploy: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"deploy: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
