"""Tests for DEPLOY_TAGS and the host's deploy log (docs/setup/PLAN.md step 2b): where the record lives,
what the host keeps, and what a run brings back. Run: python3 -m unittest vps/test_deploy_tags.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_deploy import TODAY, DeployFake  # noqa: E402

LOG = "var/lib/telma/agent/deploys.jsonl"
HOST_SCRIPT = Path(__file__).resolve().parent / "remote/deploy_host.py"


class Base(unittest.TestCase):
    tags = "origin"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = DeployFake(Path(self.tmp.name), tags=self.tags)
        self.ref = "refs/tags/" if self.tags == "origin" else "refs/telma/"
        self.f.git("update-ref", f"{self.ref}deployed", "HEAD")
        if self.tags == "origin":
            self.f.git("push", "-q", "origin", "deployed")

    def tearDown(self):
        self.tmp.cleanup()

    def origin(self, *args):
        return subprocess.run(["git", *args], cwd=self.f.origin, capture_output=True, text=True).stdout.strip()

    def refs(self, pattern):
        return self.f.lg("for-each-ref", "--format=%(refname)", pattern).split()

    def log(self):
        p = self.f.host / LOG
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def full(self, rev="HEAD"):
        return self.f.lg("rev-parse", rev)

    def deploy_a(self, answers="y\ny\ny\n"):
        self.f.change({"vps/a.sh": f"echo {os.urandom(4).hex()}\n"})
        return self.f.deploy("vps/a.sh", answers=answers)


class Missing(Base):
    def test_a_missing_or_wrong_deploy_tags_stops_both_scripts(self):
        self.f.change({"vps/a.sh": "echo changed\n"})
        for text in ("OWNER_NAME=Ana\n", "OWNER_NAME=Ana\nDEPLOY_TAGS=\n", "OWNER_NAME=Ana\nDEPLOY_TAGS=both\n"):
            (self.f.repo / ".git/info/private-values").write_text(text)
            self.assertEqual(self.f.deploy("vps/a.sh", answers="y\n"), 2, self.f.out)
            self.assertIn("DEPLOY_TAGS in info/private-values must be local or origin", self.f.out)
            self.assertEqual(self.f.host_text("/h/a.sh"), "echo a\n")
            self.f.run()
            self.assertEqual(self.f.code, 2, self.f.out)
            self.assertIn("DEPLOY_TAGS", self.f.out)
        self.assertEqual(self.log(), [])


class OriginCheck(Base):
    def test_the_check_reads_deployed_from_the_tag(self):
        self.f.change({"vps/a.sh": "echo a2\n"})
        self.assertEqual(self.f.run()["vps/a.sh"], "repo ahead")
        self.f.git("update-ref", "refs/telma/deployed", "HEAD~1")  # not read by an origin record
        self.f.git("tag", "-d", "deployed")
        self.assertEqual(self.f.run()["vps/a.sh"], "differs")


class Origin(Base):
    def test_the_first_deploy_writes_its_lines_and_pushes_its_tag_as_before(self):
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        kinds = [e["event"] for e in self.log()]
        self.assertEqual(kinds, ["deploy", "tag", "deployed"])
        first, tag, moved = self.log()
        self.assertEqual((first["commit"], first["files"], first["eval_skipped"]), (self.full(), ["vps/a.sh"], False))
        self.assertEqual((tag["tag"], tag["commit"]), (f"deploy/{TODAY}-1", self.full()))
        self.assertIn("files: vps/a.sh", tag["message"])
        self.assertEqual(moved["commit"], self.full())
        self.assertEqual(self.origin("rev-parse", "--short", f"deploy/{TODAY}-1^{{commit}}"), self.f.head())
        log = self.f.host / LOG
        self.assertEqual(oct(log.stat().st_mode & 0o7777), "0o644")
        for folder in ("var/lib/telma", "var/lib/telma/agent"):
            self.assertEqual(oct((self.f.host / folder).stat().st_mode & 0o7777), "0o755")

    def test_a_declined_tag_has_no_line_and_a_skipped_eval_is_in_the_deploy_line(self):
        self.assertEqual(self.deploy_a("y\nn\nn\n"), 0, self.f.out)
        self.assertEqual([e["event"] for e in self.log()], ["deploy"])
        self.f.change({"vps/SOUL.md": "You keep {{OWNER_NAME}}'s brain, again.\n"})
        self.assertEqual(self.f.deploy("--skip-eval", "vps/SOUL.md", answers="y\nn\nn\n"), 0, self.f.out)
        self.assertTrue(self.log()[-1]["eval_skipped"])

    def test_a_lost_local_tag_comes_back_from_the_log_unless_origin_has_it(self):
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        self.f.git("tag", "-d", f"deploy/{TODAY}-1")
        self.f.git("tag", "-d", "deployed")
        self.origin("tag", "-d", "deployed")
        self.f.change({"vps/a.sh": "echo more\n"})
        self.assertEqual(self.f.deploy("vps/a.sh", answers="y\nn\nn\n"), 0, self.f.out)
        self.assertEqual(self.f.lg("tag", "-l", "deploy/*"), "")  # origin has the tag: not made again
        self.assertEqual(self.full("deployed^{commit}"), self.log()[2]["commit"])  # origin hadn't `deployed`
        self.assertIn("restored from the host's deploy log: deployed", self.f.out)
        self.assertNotIn("deploy/", self.f.out.split("restored from the host's deploy log:")[1].splitlines()[0])


class Local(Base):
    tags = "local"

    def test_a_deploy_records_in_refs_telma_and_never_touches_origin(self):
        self.origin("tag", "deployed", "main")
        self.origin("tag", "-a", f"deploy/{TODAY}-1", "main", "-m", "the owner's")
        theirs = self.origin("rev-parse", "deployed")
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        self.assertIn(f"tag: deploy/{TODAY}-1 ", self.f.out)  # origin's tag of that name isn't counted
        self.assertEqual(self.refs("refs/telma"), [f"refs/telma/deploy/{TODAY}-1", "refs/telma/deployed"])
        self.assertEqual(self.full("refs/telma/deployed^{commit}"), self.full())
        note = self.f.lg("tag", "-l")  # nothing went into refs/tags here
        self.assertNotIn("deploy/", note)
        self.assertIn("files: vps/a.sh", self.f.lg("for-each-ref", "--format=%(contents)", f"refs/telma/deploy/{TODAY}-1"))
        self.assertEqual(self.origin("rev-parse", "deployed"), theirs)  # as the owner left it
        self.assertEqual(self.origin("tag", "-l", "deploy/*"), f"deploy/{TODAY}-1")
        self.assertEqual(self.origin("cat-file", "-t", f"deploy/{TODAY}-1"), "tag")
        self.assertEqual(self.origin("log", "-1", "--format=%s", f"deploy/{TODAY}-1"), "c")

    def test_a_fetch_of_origins_tags_never_meets_the_local_refs(self):
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        mine = self.full(f"refs/telma/deploy/{TODAY}-1")
        self.origin("tag", "-a", f"deploy/{TODAY}-1", "main", "-m", "the owner's own tag of the same name")
        fetched = subprocess.run(["git", "fetch", "-q", "origin", "refs/tags/*:refs/tags/*"], cwd=self.f.repo,
                                 capture_output=True, text=True)
        self.assertEqual(fetched.returncode, 0, fetched.stderr)
        self.assertEqual(self.full(f"refs/telma/deploy/{TODAY}-1"), mine)
        self.assertEqual(self.deploy_a("y\nn\nn\n"), 0, self.f.out)  # the next deploy still reads its own
        self.assertIn(f"tag: deploy/{TODAY}-2 ", self.f.out)

    def test_a_deploy_does_not_follow_origins_tags_in(self):
        self.f.change({"vps/a.sh": "echo a2\n"})
        self.origin("tag", "-a", "release/x", "main", "-m", "r")
        self.assertEqual(self.f.deploy("vps/a.sh", answers="n\n"), 2, self.f.out)
        self.assertEqual(self.f.lg("tag", "-l", "release/*"), "")

    def test_a_local_record_reads_a_v_tag_already_here_and_fetches_none(self):
        self.f.change({"vps/a.sh": "echo a2\n"})
        self.origin("tag", "-a", "v9.9.9", "main", "-m", "r")
        self.f.git("tag", "-a", "v1.0.0", "-m", "r")  # the user's own, fetched by hand
        self.f.change({"vps/a.sh": "echo a3\n"})
        self.f.git("checkout", "-q", "--detach", "v1.0.0")
        self.assertEqual(self.f.deploy("vps/a.sh", answers="y\nn\nn\n"), 0, self.f.out)
        self.assertEqual(self.f.host_text("/h/a.sh"), "echo a2\n")
        self.assertEqual(self.f.lg("tag", "-l", "v*"), "v1.0.0")

    def test_a_declined_tag_is_left_out_of_the_restore(self):
        self.assertEqual(self.deploy_a("y\nn\ny\n"), 0, self.f.out)
        self.assertEqual(self.refs("refs/telma/deploy/*"), [])
        self.f.git("update-ref", "-d", "refs/telma/deployed")
        self.assertEqual(self.f.deploy("--deployed", answers="n\n"), 1, self.f.out)
        self.assertEqual(self.refs("refs/telma/deploy/*"), [])
        self.assertEqual(self.full("refs/telma/deployed^{commit}"), self.full())  # `deployed` was logged
        self.assertEqual(self.deploy_a("y\nn\nn\n"), 0, self.f.out)
        self.assertIn(f"tag: deploy/{TODAY}-1 ", self.f.out)

    def test_a_moved_deployed_is_restored(self):
        self.assertEqual(self.deploy_a("y\nn\nn\n"), 0, self.f.out)  # declined: stays on the first commit
        self.assertEqual(self.f.deploy("--deployed", answers="y\n"), 0, self.f.out)  # now moved by --deployed
        self.f.git("update-ref", "-d", "refs/telma/deployed")
        self.assertEqual(self.f.deploy("--deployed", answers="n\n"), 1, self.f.out)
        self.assertIn("restored from the host's deploy log: deployed", self.f.out)
        self.assertEqual(self.full("refs/telma/deployed^{commit}"), self.full())

    def test_a_lost_clone_gets_its_refs_back_and_a_new_deploy_is_numbered_after_them(self):
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        for name in self.refs("refs/telma"):
            self.f.git("update-ref", "-d", name)
        self.assertEqual(self.deploy_a("y\ny\ny\n"), 0, self.f.out)
        self.assertIn(f"restored from the host's deploy log: deploy/{TODAY}-1, deploy/{TODAY}-2, deployed", self.f.out)
        self.assertIn(f"tag: deploy/{TODAY}-3 ", self.f.out)
        self.assertEqual(self.refs("refs/telma/deploy/*"), [f"refs/telma/deploy/{TODAY}-{n}" for n in (1, 2, 3)])
        self.assertIn("files: vps/a.sh", self.f.lg("for-each-ref", "--format=%(contents)", f"refs/telma/deploy/{TODAY}-1"))

    def test_a_log_line_naming_a_commit_off_origin_main_is_refused(self):
        self.f.git("checkout", "-q", "-b", "side")
        (self.f.repo / "vps/a.sh").write_text("echo side\n")
        self.f.commit()
        off = self.full()
        self.f.git("checkout", "-q", "main")
        logfile = self.f.host / LOG
        logfile.parent.mkdir(parents=True)
        lines = [{"event": "tag", "tag": f"deploy/{TODAY}-1", "commit": off, "message": ["m"]},
                 {"event": "deployed", "commit": off},
                 {"event": "tag", "tag": "../evil", "commit": self.full(), "message": ["m"]},
                 {"event": "tag", "tag": f"deploy/{TODAY}-2", "commit": "abc", "message": ["m"]}]
        logfile.write_text("\n".join(json.dumps(l) for l in lines) + "\nnot json\n")
        self.f.git("update-ref", "-d", "refs/telma/deployed")
        self.assertEqual(self.f.deploy("--deployed", answers="n\n"), 1, self.f.out)
        self.assertIn(f"tag line for {off[:7]} refused: not on origin/main", self.f.out)
        self.assertIn("deployed line for", self.f.out)
        self.assertEqual(self.refs("refs/telma"), [])
        self.assertEqual(self.f.lg("tag", "-l"), "")

    def test_a_log_that_is_a_link_stops_the_run(self):
        (self.f.host / "var/lib/telma").mkdir(parents=True)
        (self.f.host / "var/lib/telma/agent").symlink_to(self.f.host / "h")
        self.f.change({"vps/a.sh": "echo a2\n"})
        self.assertEqual(self.f.deploy("vps/a.sh", answers="y\n"), 2, self.f.out)
        self.assertIn("is a link or not a folder", self.f.out)
        self.assertEqual(self.f.host_text("/h/a.sh"), "echo a\n")

    def test_a_log_that_cannot_be_written_after_the_copy_is_said_and_the_record_goes_on(self):
        log = self.f.host / LOG
        log.parent.mkdir(parents=True)
        log.write_text("")
        log.chmod(0o444)
        self.assertEqual(self.deploy_a(), 0, self.f.out)
        self.assertIn("the host's deploy log was not written", self.f.out)
        self.assertEqual(self.refs("refs/telma/deploy/*"), [f"refs/telma/deploy/{TODAY}-1"])

    def test_a_deployed_line_that_failed_to_write_is_written_by_deployed_alone(self):
        log = self.f.host / LOG  # a log nobody can write to: every line fails
        log.parent.mkdir(parents=True)
        log.write_text("")
        log.chmod(0o444)
        self.assertEqual(self.deploy_a(), 0, self.f.out)  # copy ran; the three lines failed to write
        self.assertIn("the host's deploy log was not written", self.f.out)
        log.chmod(0o644)
        self.assertEqual(self.f.deploy("--deployed", answers="y\n"), 0, self.f.out)
        self.assertIn("already", self.f.out)
        self.assertEqual([(e["event"], e["commit"]) for e in self.log()], [("deployed", self.full())])
        self.assertEqual(self.f.deploy("--deployed", answers="y\n"), 0, self.f.out)  # not written twice
        self.assertEqual(len(self.log()), 1)

    def test_the_check_reads_deployed_from_refs_telma_only(self):
        self.f.change({"vps/a.sh": "echo a2\n"})
        self.assertEqual(self.f.run()["vps/a.sh"], "repo ahead")
        self.f.git("update-ref", "-d", "refs/telma/deployed")
        self.f.git("tag", "deployed", "HEAD~1")  # a tag of that name, which a local record never reads
        self.assertEqual(self.f.run()["vps/a.sh"], "differs")

    def test_two_users_logs_are_kept_apart(self):
        for user in ("agent", "telma-test"):
            r = subprocess.run([sys.executable, "-I", "-c", HOST_SCRIPT.read_text()], capture_output=True, text=True,
                               input=json.dumps({"action": "log", "root": str(self.f.host), "log_dir": f"/var/lib/telma/{user}",
                                                 "line": {"event": "deployed", "commit": user}}))
            self.assertEqual(r.returncode, 0, r.stderr)
        for user in ("agent", "telma-test"):
            text = (self.f.host / f"var/lib/telma/{user}/deploys.jsonl").read_text()
            self.assertEqual(json.loads(text)["commit"], user)


if __name__ == "__main__":
    unittest.main()
