"""Round four adversarial tests for step 2b. Run: python3 -m unittest vps/test_adversarial_2b_round4.py"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_check_drift import GIT_ENV  # noqa: E402
from test_deploy_tags import Base  # noqa: E402

HERE = Path(__file__).resolve().parent
# What a CI runner or a user's new machine has: no global git identity, and no guessing one.
NO_IDENT = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.useConfigOnly", "GIT_CONFIG_VALUE_0": "true",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
# The tests that run git in the test process itself, outside the fake's GIT_ENV: red on the PR's CI run.
NEEDS_NO_IDENTITY = [
    "vps.test_deploy_tags.Local.test_a_deploy_records_in_refs_telma_and_never_touches_origin",
    "vps.test_adversarial_2b.ReviewFixes.test_a_local_deploy_tag_is_never_overwritten",
    "vps.test_adversarial_2b_round2.LocalByHand.test_the_by_hand_local_tag_is_annotated_like_the_one_deploy_makes",
    "vps.test_adversarial_2b_round2.LocalByHand.test_the_by_hand_local_tag_does_not_overwrite_an_existing_one",
    "vps.test_adversarial_2b_round2.Race.test_a_tag_name_another_laptop_logged_meanwhile_is_not_logged_again_for_another_commit",
]


class CiLike(unittest.TestCase):
    def test_the_new_tests_pass_with_no_global_git_identity(self):
        """CI (ubuntu-24.04, drift-check job) ran these five red on eb984dc: 'Committer identity unknown'."""
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_AUTHOR", "GIT_COMMITTER"))}
        env.update(NO_IDENT)
        r = subprocess.run([sys.executable, "-m", "unittest", *NEEDS_NO_IDENTITY], cwd=HERE.parent, env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])


class Fresh(Base):
    tags = "local"

    def test_the_missing_values_file_message_names_deploy_tags(self):
        """A new clone has no info/private-values at all; the stop must tell it DEPLOY_TAGS is needed."""
        (self.f.repo / ".git/info/private-values").unlink()
        self.f.run()
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("DEPLOY_TAGS", self.f.out)

    def test_no_identity_in_local_mode_stops_the_tag_step_only_and_says_why(self):
        self.f.change({"vps/a.sh": "echo noid\n"})
        env = {k: v for k, v in self.f.env().items() if not k.startswith(("GIT_AUTHOR", "GIT_COMMITTER"))}
        env.update(NO_IDENT)
        master, slave = self.f.terminal("y\ny\ny\n")
        try:
            r = subprocess.run([sys.executable, str(self.f.repo / "vps/deploy.py"), "vps/a.sh"], cwd=self.f.repo,
                               env=env, stdin=slave, capture_output=True, text=True)
        finally:
            os.close(master), os.close(slave)
        out = r.stdout + r.stderr
        self.assertNotIn("Traceback", out)
        self.assertIn("identity", out)
        self.assertEqual(self.f.host_text("/h/a.sh"), "echo noid\n")  # the copy ran first
        self.assertEqual(self.f.lg("rev-parse", "refs/telma/deployed"), self.f.lg("rev-parse", "HEAD"))

    def test_deploy_py_keeps_each_users_log_in_their_own_folder(self):
        """The 'two users' test drives the host script; this drives deploy.py's own LOG_DIR."""
        old = os.environ.get("TELMA_USER")
        os.environ["TELMA_USER"] = "telma-test"
        try:
            spec = importlib.util.spec_from_file_location("deploy_r4", self.f.repo / "vps/deploy.py")
            mod = importlib.util.module_from_spec(spec)
            bc, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                spec.loader.exec_module(mod)
            finally:
                sys.dont_write_bytecode = bc
            self.assertEqual(mod.LOG_DIR, "/var/lib/telma/telma-test")
        finally:
            if old is None:
                os.environ.pop("TELMA_USER", None)
            else:
                os.environ["TELMA_USER"] = old


class Shallow(Base):
    tags = "local"

    def test_restore_in_a_shallow_clone_does_not_crash(self):
        self.deploy_a()
        self.f.change({"vps/a.sh": "echo more\n"})
        self.f.change({"vps/a.sh": "echo more2\n"})
        shallow = Path(self.tmp.name) / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "main", "file://" + str(self.f.origin), str(shallow)],
                       check=True, capture_output=True, env={**os.environ, **GIT_ENV})
        (shallow / ".git/info/private-values").write_text((self.f.repo / ".git/info/private-values").read_text())
        master, slave = self.f.terminal("n\n")
        try:
            r = subprocess.run([sys.executable, str(shallow / "vps/deploy.py"), "--deployed"], cwd=shallow,
                               env=self.f.env(), stdin=slave, capture_output=True, text=True)
        finally:
            os.close(master), os.close(slave)
        self.assertNotIn("Traceback", r.stdout + r.stderr)


class FreshClone(Base):
    tags = "local"

    def setUp(self):
        super().setUp()
        self.f.git("update-ref", "-d", "refs/telma/deployed")

    def test_first_deploy_with_no_deployed_ref_and_deployed_alone_work(self):
        self.assertEqual(self.f.deploy("--deployed", answers="y\n"), 0, self.f.out)
        self.assertEqual(self.f.lg("rev-parse", "refs/telma/deployed"), self.f.lg("rev-parse", "HEAD"))
        self.f.git("update-ref", "-d", "refs/telma/deployed")
        self.assertEqual(self.deploy_a(), 0, self.f.out)

    def test_detached_head_and_a_renamed_origin(self):
        self.f.change({"vps/a.sh": "echo det\n"})
        self.f.git("checkout", "-q", "--detach", "HEAD")
        self.assertEqual(self.f.deploy("vps/a.sh", answers="y\ny\ny\n"), 0, self.f.out)
        self.f.git("remote", "rename", "origin", "upstream")
        self.assertEqual(self.f.deploy("--deployed", answers="n\n"), 2, self.f.out)
        self.assertNotIn("Traceback", self.f.out)


if __name__ == "__main__":
    unittest.main()
