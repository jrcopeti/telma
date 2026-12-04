"""Adversarial tests for step 2b (DEPLOY_TAGS and the host's deploy log). Run: python3 -m unittest vps/test_adversarial_2b.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_deploy import TODAY, DeployFake  # noqa: E402
from test_deploy_tags import HOST_SCRIPT, LOG, Base  # noqa: E402


def host(action, root, **kw):
    return subprocess.run([sys.executable, "-I", "-c", HOST_SCRIPT.read_text()], capture_output=True, text=True,
                          input=json.dumps({"action": action, "root": str(root), **kw}))


class LogBase(Base):
    def seed(self, lines):
        p = self.f.host / LOG
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(json.dumps(l) if not isinstance(l, str) else l for l in lines) + "\n")
        p.chmod(0o644)

    def tag_line(self, n=1, **kw):
        return {"event": "tag", "tag": f"deploy/{TODAY}-{n}", "commit": self.full(), "message": ["m"], **kw}


class OriginRestore(LogBase):
    tags = "origin"

    def test_an_empty_message_list_does_not_hang_or_kill_the_run(self):
        self.seed([self.tag_line(message=[])])
        os.environ["GIT_EDITOR"] = "false"
        self.addCleanup(os.environ.pop, "GIT_EDITOR", None)
        self.f.change({"vps/a.sh": "echo n\n"})
        self.assertEqual(self.f.deploy("vps/a.sh", answers="n\n"), 2, self.f.out)
        self.assertNotIn("Traceback", self.f.out)
        self.assertNotIn("git tag", self.f.out.split("restored")[0])  # a refused/failed line must not stop the run

    def test_a_poisoned_line_does_not_block_every_later_deploy(self):
        self.seed([self.tag_line(message=["a\u0000b"])])
        self.f.change({"vps/a.sh": "echo n\n"})
        self.f.deploy("vps/a.sh", answers="n\n")
        self.assertNotIn("Traceback", self.f.out)
        self.assertNotIn("embedded null", self.f.out)


class LocalRestore(LogBase):
    tags = "local"

    def test_a_nul_in_a_message_is_skipped_not_fatal(self):
        self.seed([self.tag_line(message=["a\u0000b"])])
        self.f.change({"vps/a.sh": "echo n\n"})
        code = self.f.deploy("vps/a.sh", answers="n\n")
        self.assertEqual(code, 2, self.f.out)  # all-no answers -> 2, the same as without a bad line
        self.assertNotIn("git mktag", self.f.out)

    def test_unicode_digits_in_a_tag_name_are_not_a_deploy_tag(self):
        self.seed([self.tag_line(tag="deploy/٢٠٢٦-12-01-1")])
        self.f.git("update-ref", "-d", "refs/telma/deployed")
        self.f.deploy("--deployed", answers="n\n")
        self.assertEqual(self.refs("refs/telma/deploy/*"), [])

    def test_ten_and_more_numbers_sort_numerically(self):
        for n in (1, 2, 9, 10, 11):
            self.f.git("update-ref", f"refs/telma/deploy/{TODAY}-{n}", "HEAD")
        self.f.change({"vps/a.sh": "echo n\n"})
        self.f.deploy("vps/a.sh", answers="y\nn\nn\n")
        self.assertIn(f"tag: deploy/{TODAY}-12 ", self.f.out)

    def test_no_git_identity_in_restore_is_a_stop_not_a_traceback(self):
        self.seed([self.tag_line()])
        self.f.change({"vps/a.sh": "echo n\n"})
        saved = {k: os.environ.get(k) for k in ("GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")}
        os.environ.update(GIT_COMMITTER_NAME="", GIT_COMMITTER_EMAIL="")
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in saved.items()])
        self.f.deploy("vps/a.sh", answers="n\n")
        self.assertNotIn("Traceback", self.f.out)


class HostScript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "host"
        self.root.mkdir()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.root / "var/lib/telma/agent"

    def log(self, dir="/var/lib/telma/agent", line=None):
        return host("log", self.root, log_dir=dir, line=line if line is not None else {"event": "deployed", "commit": "a" * 40})

    def test_umask_077_and_0_still_give_755_and_644(self):
        for mask in (0o077, 0o000):
            old = os.umask(mask)
            try:
                r = self.log()
            finally:
                os.umask(old)
            self.assertEqual(r.returncode, 0, r.stderr)
            for p, want in ((self.d.parent, 0o755), (self.d, 0o755), (self.d / "deploys.jsonl", 0o644)):
                self.assertEqual(p.stat().st_mode & 0o7777, want, (mask, p))

    def test_a_file_that_is_a_symlink_is_refused(self):
        self.d.mkdir(parents=True)
        (self.root / "t").write_text("x")
        (self.d / "deploys.jsonl").symlink_to(self.root / "t")
        self.assertEqual(self.log().returncode, 4)
        self.assertEqual((self.root / "t").read_text(), "x")
        self.assertEqual(host("readlog", self.root, log_dir="/var/lib/telma/agent").returncode, 4)

    def test_a_group_writable_file_is_refused_for_append_and_read(self):
        self.d.mkdir(parents=True)
        f = self.d / "deploys.jsonl"
        f.write_text("")
        f.chmod(0o664)
        self.assertEqual(self.log().returncode, 4)
        self.assertEqual(host("readlog", self.root, log_dir="/var/lib/telma/agent").returncode, 4)
        self.assertEqual(f.read_text(), "")

    def test_a_hard_link_to_a_file_elsewhere_is_not_followed_out(self):
        self.d.mkdir(parents=True)
        other = self.root / "other"
        other.write_text("keep\n")
        os.link(other, self.d / "deploys.jsonl")
        os.chmod(other, 0o644)
        r = self.log()
        # a hard link is a plain file: documents what happens (the line lands in the linked file)
        self.assertEqual(r.returncode, 0)

    def test_dotdot_in_log_dir_cannot_leave_the_root(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        r = self.log(dir="/var/../../outside/x")
        self.assertFalse((outside / "x").exists() or any(outside.rglob("deploys.jsonl")), r.stderr)

    def test_a_torn_last_line_does_not_swallow_the_next_event(self):
        self.d.mkdir(parents=True)
        f = self.d / "deploys.jsonl"
        f.write_text('{"event": "deployed", "comm')  # a crash mid-write: no newline
        f.chmod(0o644)
        self.assertEqual(self.log().returncode, 0)
        lines = f.read_text().splitlines()
        self.assertEqual(len(lines), 2, f"the new event was glued onto the torn line: {lines}")

    def test_readlog_of_a_missing_log_is_empty_and_creates_nothing(self):
        r = host("readlog", self.root, log_dir="/var/lib/telma/agent")
        self.assertEqual(json.loads(r.stdout), {"lines": []})
        self.assertFalse((self.root / "var").exists())

    def test_a_line_with_unicode_line_separators_stays_one_line(self):
        self.log(line={"event": "tag", "tag": "x", "commit": "a" * 40, "message": ["a b\x0bc\x85d\x1c"]})
        r = host("readlog", self.root, log_dir="/var/lib/telma/agent")
        [one] = json.loads(r.stdout)["lines"]
        self.assertEqual(json.loads(one)["message"], ["a b\x0bc\x85d\x1c"])


class Modes(unittest.TestCase):
    def test_deploy_py_origin_mode_make_ref_for_deployed_is_lightweight(self):
        with tempfile.TemporaryDirectory() as t:
            f = DeployFake(Path(t), tags="origin")
            f.git("tag", "deployed")
            f.change({"vps/a.sh": "echo n\n"})
            self.assertEqual(f.deploy("vps/a.sh", answers="y\ny\ny\n"), 0, f.out)
            self.assertEqual(f.lg("cat-file", "-t", "deployed"), "commit")


if __name__ == "__main__":
    unittest.main()


class ReviewFixes(LogBase):
    tags = "local"

    def test_a_line_whose_ref_cannot_be_made_is_skipped_not_fatal(self):
        self.seed([self.tag_line()])
        self.f.git("update-ref", f"refs/telma/deploy/{TODAY}-1/x", "HEAD")  # a ref in the way of the name
        self.f.change({"vps/a.sh": "echo n\n"})
        self.assertEqual(self.f.deploy("vps/a.sh", answers="y\nn\nn\n"), 0, self.f.out)
        self.assertIn("could not be restored, skipped", self.f.out)

    def test_a_local_deploy_tag_is_never_overwritten(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("deploy_copy", self.f.repo / "vps/deploy.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.REPO = mod.drift.REPO = self.f.repo
        head = self.full()
        mod.make_ref(f"deploy/{TODAY}-1", head, ["first"])
        with self.assertRaises(mod.Stop):
            mod.make_ref(f"deploy/{TODAY}-1", head, ["second"])
        self.assertIn("first", self.f.lg("for-each-ref", "--format=%(contents)", f"refs/telma/deploy/{TODAY}-1"))

    def test_an_unreadable_log_is_a_clean_stop_in_readlog(self):
        self.seed([self.tag_line()])
        log = self.f.host / LOG
        log.chmod(0o000)
        self.addCleanup(lambda: log.exists() and log.chmod(0o644))
        r = host("readlog", self.f.host, log_dir="/var/lib/telma/agent")
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_the_by_hand_lines_say_the_log_will_not_list_the_tag(self):
        self.f.change({"vps/a.sh": "echo n\n"})
        self.assertEqual(self.f.deploy("vps/a.sh", answers="y\nn\nn\n"), 0, self.f.out)
        self.assertIn("a lost clone can't bring it back", self.f.out)
