import contextlib
import importlib.util
import io
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("verify", os.path.join(HERE, "verify.py"))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

DEPLOY = "  What to do: " + v.DEPLOY
CLEAN_DRIFT = ("setup/a.txt          in sync   root 644 abc\n"
               + "hermes".ljust(44) + " ok one install\n"
               + "hooks".ljust(44) + " ok\n"
               + "version".ljust(44) + " ok v1\n"
               "summary: all in sync\n")
CLEAN_BRAIN = "brain OK: /brain\n"


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []

    def fake(self, name, out, err, rc):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w") as f:
            f.write("import sys\n"
                    f"open({path + '.args'!r}, 'w').write(' '.join(sys.argv[1:]))\n"
                    f"sys.stdout.write({out!r})\nsys.stderr.write({err!r})\nsys.exit({rc})\n")
        return path

    def verify(self, *args, drift=(CLEAN_DRIFT, "", 0), brain=(CLEAN_BRAIN, "", 0)):
        self.drift = self.fake("drift.py", *drift)
        self.brain = self.fake("brain.py", *brain)
        saved = v.DRIFT, v.BRAIN
        v.DRIFT, v.BRAIN = self.drift, self.brain
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc = v.main(["verify.py", *args])
        finally:
            v.DRIFT, v.BRAIN = saved
        return rc, out.getvalue()

    def test_all_good(self):
        rc, out = self.verify("/brain")
        self.assertEqual((rc, out), (0, v.ALL_GOOD + "\n"))

    def test_drift(self):
        pad = "hermes".ljust(44)
        drift = ("a.txt        differs        root 644 abc\n"
                 "b.txt        missing\n"
                 "c.txt        perm differs   root 600 abc\n"
                 "d.txt        in sync        root 644 abc\n"
                 + "version".ljust(44) + " differs: host v2, repo v1\n"
                 + pad + " ok\n"
                 "summary: 4 differ\n")
        rc, out = self.verify("/brain", drift=(drift, "", 1))
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [
            "a.txt on the server is different from the repo's copy.", DEPLOY,
            "b.txt is missing on the server.", DEPLOY,
            "c.txt has the wrong owner or permissions on the server.", DEPLOY,
            "The Hermes version on the server isn't the one this repo pins: differs: host v2, repo v1",
            "  What to do: Ask your agent to bring the Hermes version in line with vps/hermes/VERSION.",
        ])

    def test_plus_perm_and_link(self):
        drift = "a.txt   differs +perm  root 600 x\nb.txt   link\n"
        rc, out = self.verify("/brain", drift=(drift, "", 1))
        self.assertEqual(out.splitlines(), [
            "a.txt has the wrong owner or permissions on the server.", DEPLOY,
            "b.txt is a link on the server where a file is expected.",
            "  What to do: Ask your agent to look at b.txt on the server."])

    def test_brain_missing_paths(self):
        brain = "skills: missing\nAGENTS.md: is a folder, expected a file\n"
        rc, out = self.verify("/brain", brain=(brain, "", 1))
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [
            "Your brain folder has no skills.",
            "  What to do: Ask your agent to add skills to your brain repo.",
            "AGENTS.md in your brain folder is the wrong kind (is a folder, expected a file).",
            "  What to do: Ask your agent to fix AGENTS.md in your brain repo."])

    def test_brain_folder_not_there(self):
        rc, out = self.verify("/nope", brain=("/nope: not a folder, give the path\n", "", 2))
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [
            "The brain folder /nope isn't there.",
            "  What to do: Check the path you gave, or ask your agent where your brain repo is, "
            "then run this again."])

    def test_unreachable_host(self):
        err = "check-drift: reading the host failed (255): ssh: no route\n"
        rc, out = self.verify("/brain", drift=("", err, 2))
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [
            "Can't reach the server.",
            "  What to do: Check that the server is on and that you can ssh to it, then run this "
            "again. Ask your agent to help if it still fails."])

    def test_other_drift_reason(self):
        rc, out = self.verify("/brain", drift=("a.txt in sync\n", "check-drift: no values file\n", 2))
        self.assertEqual(rc, 1)
        self.assertNotIn("All good", out)
        self.assertEqual(out.splitlines(), [
            "The drift check couldn't run: no values file.",
            "  What to do: Ask your agent to fix this, then run this again."])

    def test_no_reason_given(self):
        rc, out = self.verify("/brain", drift=("", "", 2))
        self.assertIn("The drift check couldn't run: no reason given.", out)

    def test_raw(self):
        rc, out = self.verify("--raw", "/brain")
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith(v.ALL_GOOD + "\n"))
        self.assertIn("--- check-drift.py (exit 0) ---\n" + CLEAN_DRIFT, out)
        self.assertIn("--- check-brain.py (exit 0) ---\n" + CLEAN_BRAIN, out)
        rc, out = self.verify("/brain")
        self.assertNotIn("---", out)
        self.assertNotIn("summary:", out)

    def test_path_passed_as_given(self):
        self.verify("~/my brain/")
        with open(self.brain + ".args") as f:
            self.assertEqual(f.read(), "~/my brain/")

    def test_bad_argument_count(self):
        for args in ([], ["a", "b"], ["--raw"]):
            rc, out = self.verify(*args)
            self.assertEqual(rc, 2)
            self.assertTrue(out.startswith("usage: verify.py"))


if __name__ == "__main__":
    unittest.main()
