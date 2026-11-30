"""Adversarial round on step 2 (TELMA_HOST, TELMA_USER, TELMA_SOLO). Never touches a live host."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_check_drift import Fake  # noqa: E402


def imp(env_extra, script="check-drift.py", expr="m.HOST, m.USER, m.HOME", cwd=HERE):
    code = ("import importlib.util as u,sys;s=u.spec_from_file_location('m',sys.argv[1]);m=u.module_from_spec(s);"
            f"s.loader.exec_module(m);print(repr(({expr})))")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TELMA_", "DRIFT_"))}
    env.update(env_extra)
    return subprocess.run([sys.executable, "-B", "-c", code, str(HERE / script)], capture_output=True, text=True,
                          env=env, cwd=cwd)


class Values(unittest.TestCase):
    def test_odd_values_all_stop(self):
        for var, bad in [("TELMA_USER", v) for v in ("agent\n", " agent", "agent ", "age\tnt", "ag\u0435nt", "\uff41gent",
                                                      "-agent", "Agent", "agent\x00", "a;b", "$(id)")] + \
                        [("TELMA_HOST", v) for v in ("agents-vps\n", " h", "h ", "h\u0435st", "-v", "-oProxyCommand=x",
                                                      "h;x", "h$(id)", "h h", "")]:
            r = imp({var: bad}) if "\x00" not in bad else None
            if r is None:
                continue
            self.assertEqual(r.returncode, 2, (var, bad, r.stdout, r.stderr))

    def test_owner_defaults_unchanged(self):
        r = imp({})
        self.assertEqual(r.stdout.strip(), "('agents-vps', 'agent', '/home/agent')", r.stderr)

    def test_the_bot_or_root_is_accepted_as_the_agent_user(self):
        # TELMA_USER=ticket-bay-bot (the other trust domain) or root (home /root, not /home/root) is refused
        for u in ("ticket-bay-bot", "root"):
            r = imp({"TELMA_USER": u})
            self.assertEqual(r.returncode, 2, f"{u} accepted: {r.stdout}")


class Deployed(unittest.TestCase):
    def test_deployed_flag_refuses_another_user(self):
        code = ("import importlib.util as u,sys;s=u.spec_from_file_location('d',sys.argv[1]);m=u.module_from_spec(s);"
                "s.loader.exec_module(m)\n"
                "ran=[]\n"
                "m.preflight=lambda: 'abc1234'\n"
                "m.subprocess.run=lambda *a,**k: (ran.append(a), type('R',(),{'returncode':0,'stdout':'','stderr':''})())[1]\n"
                "m.confirm=lambda q: False\n"
                "try:\n  m.deployed_now()\nexcept m.Stop as e:\n  print('STOP', e)\n"
                "print('check-drift ran:', bool(ran))")
        r = subprocess.run([sys.executable, "-B", "-c", code, str(HERE / "deploy.py")], capture_output=True, text=True,
                           env={**os.environ, "TELMA_USER": "telma-test"})
        self.assertIn("STOP", r.stdout, r.stdout + r.stderr)


class FakeHost(unittest.TestCase):
    def fake(self, **kw):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        return Fake(Path(t.name), **kw)

    def test_required_missing_optional_present_is_drift(self):
        import shutil
        f = self.fake(bot=True, guard=False)
        shutil.rmtree(f.host / "home/agent/.hermes/hermes-agent")
        f.run()
        self.assertEqual(f.code, 1, f.out)

    def test_solo_ignores_an_empty_leftover_guard_folder(self):
        f = self.fake(bot=False, guard=False)
        (f.host / "opt/hermes-guard").mkdir(parents=True)
        f.run(TELMA_SOLO="1")
        self.assertEqual(f.code, 0, f.out)

    def test_wrong_user_never_reads_the_agents_files_as_clean(self):
        # manifest says /home/agent; TELMA_USER=bob has its own install: check says clean while comparing agent's files
        f = self.fake(user="bob", bot=False, guard=False)
        text = (f.repo / "vps/deploy.manifest").read_text().replace("/h/a.sh", "/home/agent/a.sh")
        f.write_repo({"vps/deploy.manifest": text})
        f.commit()
        f.write_host("/home/agent/a.sh", "echo a\n", 0o755)
        f.run(TELMA_USER="bob", TELMA_SOLO="1")
        self.assertEqual(f.code, 2, f.out)  # refused: the manifest's paths are another user's


if __name__ == "__main__":
    unittest.main()
