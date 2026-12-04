"""Round three adversarial tests for step 2b. Run: python3 -m unittest vps/test_adversarial_2b_round3.py"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_deploy import TODAY  # noqa: E402
from test_deploy_tags import LOG, Base  # noqa: E402


class Loaded(Base):
    """deploy.py loaded in this process, pointed at the fake host and clone; env and cwd put back after."""

    def setUp(self):
        super().setUp()
        self._cwd = os.getcwd()
        self._env = dict(os.environ)
        os.environ["DRIFT_HOST_ROOT"] = str(self.f.host)
        os.environ.update({k: v for k, v in self.f.env().items() if k.startswith("GIT_")})
        os.chdir(self.f.repo)
        spec = importlib.util.spec_from_file_location("deploy_r3", self.f.repo / "vps/deploy.py")
        self.mod = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode, self._bc = True, sys.dont_write_bytecode
        spec.loader.exec_module(self.mod)

    def tearDown(self):
        os.chdir(self._cwd)
        os.environ.clear()
        os.environ.update(self._env)
        sys.dont_write_bytecode = self._bc
        super().tearDown()

    def finish(self, remote):
        out, err = io.StringIO(), io.StringIO()
        real = self.mod.remote
        self.mod.remote = remote
        try:
            with redirect_stdout(out), redirect_stderr(err), mock.patch.object(self.mod, "confirm", lambda q: False):
                self.mod.finish([], [], self.full(), "/b", "summary: x", 0)
        finally:
            self.mod.remote = real
        return out.getvalue() + err.getvalue()


def failing_readlog(real, exc=None, code=4):
    def remote(req):
        if req["action"] == "readlog":
            if exc:
                raise exc
            return subprocess.CompletedProcess([], code, "", "boom")
        return real(req)
    return remote


class FinishRestore(Loaded):
    tags = "local"

    def test_an_unreadable_log_at_finish_still_prints_the_tag_commands(self):
        """finish's docstring: what it can't do 'is printed as the commands to run by hand'. The restore now
        sits in the same try as next_tag, so a readlog failure drops the tag step: 'tag by hand', no command."""
        out = self.finish(failing_readlog(self.mod.remote))
        self.assertIn("update-ref refs/telma/deploy/", out, out)

    def test_ctrl_c_during_the_restore_at_finish_does_not_escape_finish(self):
        """finish 'never raises': its prompts catch KeyboardInterrupt. The restore is an ssh call now, and the
        try around it catches Exception only."""
        out = None
        try:
            out = self.finish(failing_readlog(self.mod.remote, exc=KeyboardInterrupt()))
        except KeyboardInterrupt:
            self.fail("KeyboardInterrupt escaped finish() after the copy ran")
        self.assertIn("deployed", out)


class ByHandCommand(Loaded):
    tags = "local"

    def cmd(self, msg):
        return self.mod.tag_commands(f"deploy/{TODAY}-1", self.full(), msg)

    def test_the_by_hand_one_liner_never_deletes_a_tag_of_the_users_that_has_its_temp_name(self):
        """`git tag -a tmp ... && update-ref ... ; git tag -d tmp`: when `tag -a` fails because a tag named
        telma-by-hand-tag exists, the `;` still runs `git tag -d` on it, and that tag is the user's."""
        self.f.git("tag", "telma-by-hand-tag", "HEAD")
        [cmd] = self.cmd(["m"])
        subprocess.run(cmd, shell=True, cwd=self.f.repo, capture_output=True)
        self.assertEqual(self.f.lg("tag", "-l", "telma-by-hand-tag"), "telma-by-hand-tag")

    def test_hostile_messages_survive_bash_and_zsh_and_a_path_with_spaces(self):
        msg = ["it's $(touch PWNED) `touch PWNED2`", "line\nbreak \"q\" \\ $HOME", "files: vps/a b.sh; touch PWNED3"]
        for sh in ("bash", "zsh"):
            if not shutil.which(sh):
                continue
            with tempfile.TemporaryDirectory() as d:
                work = Path(d) / "a b"
                subprocess.run(["git", "clone", "-q", str(self.f.repo), str(work)], check=True, capture_output=True)
                [cmd] = self.cmd(msg)
                r = subprocess.run([sh, "-c", cmd], cwd=work, capture_output=True, text=True,
                                   env={**os.environ, **{k: v for k, v in self.f.env().items() if k.startswith("GIT_")}})
                self.assertEqual(r.returncode, 0, (sh, r.stderr))
                body = subprocess.run(["git", "for-each-ref", "--format=%(contents)", f"refs/telma/deploy/{TODAY}-1"],
                                      cwd=work, capture_output=True, text=True).stdout
                self.assertIn("$(touch PWNED)", body)
                self.assertIn("\\ $HOME", body)
                self.assertEqual([p.name for p in work.iterdir() if p.name.startswith("PWNED")], [])
                self.assertEqual(subprocess.run(["git", "tag", "-l"], cwd=work, capture_output=True, text=True).stdout, "")

    def test_running_the_one_liner_twice_leaves_the_first_ref_and_no_temp_tag(self):
        [cmd] = self.cmd(["m"])
        subprocess.run(cmd, shell=True, cwd=self.f.repo, check=True, capture_output=True)
        first = self.full(f"refs/telma/deploy/{TODAY}-1")
        subprocess.run(cmd, shell=True, cwd=self.f.repo, capture_output=True)
        self.assertEqual(self.full(f"refs/telma/deploy/{TODAY}-1"), first)
        self.assertEqual(self.f.lg("tag", "-l"), "")


class OriginDeployedAlready(Base):
    def test_deployed_already_on_head_on_origin_but_absent_here_still_gets_its_log_line(self):
        """Origin mode: origin has `deployed` on HEAD, this clone has not fetched it, the log lacks the line."""
        self.f.git("tag", "-d", "deployed")
        self.assertEqual(self.log(), [])
        self.assertEqual(self.f.deploy("--deployed", answers="y\n"), 0, self.f.out)
        self.assertEqual([(e["event"], e["commit"]) for e in self.log()], [("deployed", self.full())], self.f.out)


class LogLacksDeployedShapes(Loaded):
    tags = "local"

    def test_odd_log_lines_never_crash_it(self):
        head = self.full()
        lines = ["[]", "\"deployed\"", "5", "null", "{\"event\": [\"deployed\"], \"commit\": []}", "{", "",
                 json.dumps({"event": "deployed", "commit": head[:7]})]

        def remote(req):
            return subprocess.CompletedProcess([], 0, json.dumps({"lines": lines}), "")
        self.mod.remote = remote
        self.assertTrue(self.mod.log_lacks_deployed(head))
        lines.append(json.dumps({"event": "deployed", "commit": head}))
        self.assertFalse(self.mod.log_lacks_deployed(head))


class RestoreShapes(Loaded):
    tags = "local"

    def test_hostile_log_lines_are_skipped_not_fatal(self):
        head = self.full()
        good = {"event": "tag", "tag": f"deploy/{TODAY}-1", "commit": head, "message": ["files: x"]}
        lines = [json.dumps(l) for l in (
            {"event": "tag", "tag": f"deploy/{TODAY}-9", "commit": head, "message": ["\ud800"]},
            {"event": "tag", "tag": f"deploy/{TODAY}-8", "commit": head, "message": ["a\nobject " + head]},
            {"event": "tag", "tag": "deploy/" + "9" * 300 + "-1", "commit": head, "message": ["m"]},
            {"event": "tag", "tag": f"deploy/{TODAY}-7", "commit": head, "message": ["x" * 100000]},
            good)]
        self.mod.remote = lambda req: subprocess.CompletedProcess([], 0, json.dumps({"lines": lines}), "")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.mod.restore_refs()
        self.assertIn(f"refs/telma/deploy/{TODAY}-1", self.refs("refs/telma"))
        self.assertEqual(self.mod.next_tag(TODAY), f"deploy/{TODAY}-9")


if __name__ == "__main__":
    unittest.main()
