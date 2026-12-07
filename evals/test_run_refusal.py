"""Round 3 on step 2: evals/run.py's refusal of another TELMA_USER. Every host call is stubbed to raise,
so nothing here can reach a host."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

DRIVER = r'''
import os, sys
sys.path.insert(0, %r)
import run
class Touched(Exception): pass
def boom(*a, **k): raise Touched("host call")
run.check_clean = lambda: None
run.pin_brain = lambda d, ref=None: "abc1234"
run.strip_eval_notes = lambda d: []
run.eval_leaks = lambda *a: []
run.unhash = lambda *a: None
run.check_tasks = lambda *a: None
run.repo_soul = lambda: (None, None)
def no_model(): sys.exit("no model: values file is missing")
run.eval_model = no_model if os.environ.get("TEST_NO_MODEL") else (lambda: "some/model")
if os.environ.get("TEST_MANIFEST"):
    run.check_drift.MANIFEST = os.environ["TEST_MANIFEST"]
run.drift_report = boom
run.sync_profile = boom
run.vps = boom
try:
    run.main(sys.argv[1:])
except SystemExit as e:
    print("EXIT", repr(e.code))
except Touched:
    print("TOUCHED")
'''


def drive(args, **env):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("TELMA_", "DRIFT_"))}
    e.update(env)
    return subprocess.run([sys.executable, "-B", "-c", DRIVER % str(HERE), *args], capture_output=True, text=True, env=e, cwd=HERE)


class RunRefusal(unittest.TestCase):
    def test_another_user_is_refused_before_any_host_call(self):
        # Since step 3b the owner's manifest says {{HOME}}; the refusal is for one that still hard-codes /home/agent.
        manifest = Path(tempfile.mkdtemp()) / "deploy.manifest"
        manifest.write_text("vps/a.sh /home/agent/.hermes/scripts/a.sh exact agent:agent 755 none\n")
        r = drive([], TELMA_USER="bob", TEST_MANIFEST=str(manifest))
        self.assertIn("outside /home/bob", r.stdout + r.stderr)
        self.assertIn("EXIT", r.stdout, r.stdout + r.stderr)
        self.assertNotIn("TOUCHED", r.stdout)

    def test_another_user_reaches_the_host_step_with_the_owners_manifest(self):
        r = drive([], TELMA_USER="bob")
        self.assertIn("TOUCHED", r.stdout, r.stdout + r.stderr)

    def test_owner_default_reaches_the_host_step(self):
        r = drive([])
        self.assertIn("TOUCHED", r.stdout, r.stdout + r.stderr)

    def test_dry_run_is_not_refused(self):
        r = drive(["--check"], TELMA_USER="bob")
        self.assertNotIn("EXIT 'evals", r.stdout, r.stdout + r.stderr)

    def test_a_model_that_cannot_be_worked_out_stops_before_any_host_call(self):
        r = drive([], TEST_NO_MODEL="1")
        self.assertIn("EXIT 'no model", r.stdout, r.stdout + r.stderr)
        self.assertNotIn("TOUCHED", r.stdout)

    def test_solo_flag_alone_does_not_refuse_the_owner(self):
        r = drive([], TELMA_SOLO="1")
        self.assertIn("TOUCHED", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
