"""Round two adversarial tests for step 2b. Run: python3 -m unittest vps/test_adversarial_2b_round2.py"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_deploy import TODAY  # noqa: E402
from test_deploy_tags import HOST_SCRIPT, LOG, Base  # noqa: E402


def host(action, root, **kw):
    return subprocess.run([sys.executable, "-I", "-c", HOST_SCRIPT.read_text()], capture_output=True, text=True,
                          input=json.dumps({"action": action, "root": str(root), **kw}))


def by_hand_lines(out):
    """The indented lines after the first `by hand:` of a deploy's output."""
    lines, grab = [], False
    for l in out.splitlines():
        if "by hand:" in l:
            if grab:
                break
            grab = True
            continue
        if grab and l.startswith("  "):
            lines.append(l.strip())
        elif grab:
            break
    return lines


class LocalByHand(Base):
    tags = "local"

    def declined(self):
        self.assertEqual(self.deploy_a("y\nn\nn\n"), 0, self.f.out)
        return by_hand_lines(self.f.out)

    def test_the_by_hand_local_tag_is_annotated_like_the_one_deploy_makes(self):
        """deploy.py's docstring: the deploy's tag is annotated (files, backup, summary). The origin by-hand
        command keeps that with -m; the local one is a bare update-ref, so the record loses its message."""
        cmds = self.declined()
        cmd = [c for c in cmds if "update-ref" in c][0]
        subprocess.run(cmd, shell=True, cwd=self.f.repo, check=True)
        self.assertEqual(self.f.lg("cat-file", "-t", f"refs/telma/deploy/{TODAY}-1"), "tag")

    def test_the_by_hand_local_tag_does_not_overwrite_an_existing_one(self):
        """make_ref guards with update-ref ... "" so a taken name is never moved; the printed command has no guard."""
        cmds = self.declined()
        first = self.full()
        self.f.git("update-ref", f"refs/telma/deploy/{TODAY}-1", first)
        self.f.change({"vps/a.sh": "echo second\n"})
        cmd = [c for c in cmds if "update-ref" in c][0]
        subprocess.run(cmd.replace(first[:7], self.full()[:7]), shell=True, cwd=self.f.repo, check=True)
        self.assertEqual(self.full(f"refs/telma/deploy/{TODAY}-1"), first)

    def test_the_by_hand_block_pastes_into_a_default_zsh(self):
        """The note line is `# ...won't...`: zsh without interactive_comments (the macOS default) takes the
        apostrophe as an open quote and swallows what follows."""
        if not shutil.which("zsh"):
            self.skipTest("no zsh")
        cmds = self.declined()
        paste = "\n".join(cmds + ["echo AFTER_PASTE"]) + "\n"
        r = subprocess.run(["zsh", "-f", "-i"], input=paste, cwd=self.f.repo, capture_output=True, text=True,
                           env={**os.environ, "PROMPT": "", "PS1": "", "PS2": ""})
        self.assertIn("AFTER_PASTE", r.stdout + r.stderr)
        self.assertNotIn("bad pattern", r.stderr)
        self.assertNotIn("command not found", r.stderr)


class HostFolderMode(Base):
    def test_a_folder_that_already_exists_with_a_closed_mode_is_made_readable(self):
        """Criteria: folders 755 so the agent user can read the log. Only a folder made now gets the chmod."""
        d = self.f.host / "var/lib/telma/agent"
        d.mkdir(parents=True)
        (self.f.host / "var/lib/telma").chmod(0o755)
        d.chmod(0o700)
        r = host("log", self.f.host, log_dir="/var/lib/telma/agent", line={"event": "deployed", "commit": "a" * 40})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(d.stat().st_mode & 0o7777, 0o755)


class Race(Base):
    tags = "local"

    def load(self):
        spec = importlib.util.spec_from_file_location("deploy_under_test", self.f.repo / "vps/deploy.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_a_tag_name_another_laptop_logged_meanwhile_is_not_logged_again_for_another_commit(self):
        """Two laptops, one host log. B numbers its tag at the start (restore, then next_tag); A deploys and logs
        the same number before B's yes. B's finish counts only B's own refs, so the log gets the same name
        for two commits, and a lost clone restores only the first."""
        old = dict(os.environ)
        os.environ["DRIFT_HOST_ROOT"] = str(self.f.host)
        try:
            mod = self.load()
            head = self.full()
            a_commit = head
            self.f.change({"vps/a.sh": "echo b\n"})
            head = self.full()
            log = self.f.host / LOG
            log.parent.mkdir(parents=True, exist_ok=True)
            # A's line, written after B's restore and before B's finish
            log.write_text(json.dumps({"event": "tag", "tag": f"deploy/{TODAY}-1", "commit": a_commit, "message": ["A"]}) + "\n")
            log.chmod(0o644)
            with mock.patch.object(mod, "confirm", lambda q: True):
                mod.finish([], [], head, "/b", "summary: x", 1)
            names = [json.loads(l) for l in log.read_text().splitlines() if json.loads(l)["event"] == "tag"]
            self.assertEqual(len({n["tag"] for n in names}), len(names), names)
            self.assertEqual([n["tag"] for n in names], [f"deploy/{TODAY}-1", f"deploy/{TODAY}-2"])
        finally:
            os.environ.clear()
            os.environ.update(old)


class HostLogEdges(Base):
    def test_binary_junk_and_a_lone_newline_do_not_break_the_next_append_or_read(self):
        d = self.f.host / "var/lib/telma/agent"
        d.mkdir(parents=True)
        (self.f.host / "var/lib/telma").chmod(0o755)
        d.chmod(0o755)
        p = d / "deploys.jsonl"
        p.write_bytes(b"\xff\xfe\x00junk")
        p.chmod(0o644)
        r = host("log", self.f.host, log_dir="/var/lib/telma/agent", line={"event": "deployed", "commit": "a" * 40})
        self.assertEqual(r.returncode, 0, r.stderr)
        r = host("readlog", self.f.host, log_dir="/var/lib/telma/agent")
        lines = json.loads(r.stdout)["lines"]
        self.assertEqual(json.loads(lines[-1])["commit"], "a" * 40)

    def test_a_large_log_is_read_whole(self):
        d = self.f.host / "var/lib/telma/agent"
        d.mkdir(parents=True)
        (self.f.host / "var/lib/telma").chmod(0o755)
        d.chmod(0o755)
        p = d / "deploys.jsonl"
        p.write_text("".join(json.dumps({"event": "deploy", "commit": "c" * 40, "n": i}) + "\n" for i in range(50000)))
        p.chmod(0o644)
        r = host("readlog", self.f.host, log_dir="/var/lib/telma/agent")
        self.assertEqual(len(json.loads(r.stdout)["lines"]), 50000)


class PrivateValuesParse(Base):
    def run_with(self, text):
        (self.f.repo / ".git/info/private-values").write_text(text)
        self.f.run()
        return self.f.code

    def test_dos_line_endings_and_spaces_around_the_value_are_accepted(self):
        self.assertEqual(self.run_with("OWNER_NAME=Ana\r\nDEPLOY_TAGS = origin \r\n") in (0, 1), True, self.f.out)

    def test_a_missing_private_values_file_is_a_clean_stop(self):
        (self.f.repo / ".git/info/private-values").unlink()
        self.f.run()
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertNotIn("Traceback", self.f.out)


if __name__ == "__main__":
    unittest.main()
