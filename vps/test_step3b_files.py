"""Step 3b: the repo files carry the placeholders (found by an adversarial pass), and a forgotten TIMEZONE stops early.
Run: python3 -m unittest vps/test_step3b_files.py"""
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_check_drift import Fake, SCRIPT  # noqa: E402
from test_placeholders import placeholder_fake  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FILES = ["vps/deploy.manifest", "vps/hermes/config.overrides.yaml", "vps/hermes/brain-triage-prompt.txt",
         "vps/cron-alert.hooks.yaml", "vps/exfil-tripwire.hooks.yaml"]
OWNER = {"HOME": "/home/agent", "USER": "agent", "TIMEZONE": "Europe/Berlin"}


def drift():
    s = importlib.util.spec_from_file_location("cd3b", SCRIPT)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Hardcodes(unittest.TestCase):
    def test_no_literal_home_timezone_or_model_in_the_files(self):
        bad = re.compile(r"/home/|Europe/Berlin|deepseek|ling-3|ernie")
        for p in FILES:
            for n, line in enumerate((REPO / p).read_text().splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                for tok in re.split(r"\{\{[^}]*\}\}", line):  # text outside placeholders
                    self.assertIsNone(bad.search(tok), f"{p}:{n}: {line}")

    def test_hook_yaml_snippets_follow_home(self):
        m = drift()
        for p in FILES[3:]:
            got = m.filled_yaml((REPO / p).read_bytes(), p, {**OWNER, "HOME": "/home/ana"})
            for e in got:
                self.assertIn("/home/ana/.hermes/agent-hooks/", e["command"], p)
                self.assertNotIn("/home/agent", e["command"])

    def test_every_model_key_is_overridable(self):
        m = drift()
        cfg = m.filled_yaml((REPO / FILES[1]).read_bytes(), "x",
                            {**OWNER, "MODEL": "a/m", "FALLBACK_1": "b/f1", "FALLBACK_2": "c/f2:free"})
        self.assertEqual(cfg["model"]["default"], "a/m")
        self.assertEqual([f["model"] for f in cfg["fallback_providers"]], ["b/f1", "c/f2:free"])

    def test_config_has_exactly_the_expected_placeholders(self):
        txt = (REPO / FILES[1]).read_text()
        keys = sorted(set(re.findall(r"\{\{([A-Z0-9_]+)", txt)))
        self.assertEqual(keys, ["FALLBACK_1", "FALLBACK_2", "HOME", "MODEL", "TIMEZONE"])

    def test_special_values_cannot_change_shape(self):
        m = drift()
        for tz in ['Mars"x', "a: b", "a #b", "- x", "{{HOME}}"]:
            cfg = m.filled_yaml((REPO / FILES[1]).read_bytes(), "x", {**OWNER, "TIMEZONE": tz, "MODEL": tz, "FALLBACK_1": tz})
            self.assertEqual(cfg["timezone"], tz)
            self.assertEqual(cfg["model"]["default"], tz)


class MissingTimezone(unittest.TestCase):
    def test_forgotten_timezone_stops_before_the_host_is_touched(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = placeholder_fake(Path(tmp), user="agent")
            cfg = f.repo / "vps/config.overrides.yaml"
            cfg.write_text(cfg.read_text() + 'timezone: "{{TIMEZONE}}"\n')
            f.commit()
            shutil.rmtree(f.host)  # reaching the host would fail differently
            f.run(TELMA_SOLO="1")
            self.assertEqual(f.code, 2, f.out)
            self.assertIn("TIMEZONE", f.out)
            self.assertIn("private-values", f.out)

    def test_blank_timezone_line_is_treated_as_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = placeholder_fake(Path(tmp), user="agent")
            cfg = f.repo / "vps/config.overrides.yaml"
            cfg.write_text(cfg.read_text() + 'timezone: "{{TIMEZONE}}"\n')
            f.commit()
            pv = f.repo / ".git/info/private-values"
            pv.write_text(pv.read_text() + "TIMEZONE=   \n")
            shutil.rmtree(f.host)
            f.run(TELMA_SOLO="1")
            self.assertEqual(f.code, 2, f.out)
            self.assertIn("TIMEZONE", f.out)


class DeployPrintsTimezone(unittest.TestCase):
    def test_deploy_config_commands_with_and_without_timezone(self):
        code = ("import importlib.util as u,sys,pathlib;s=u.spec_from_file_location('d','vps/deploy.py');m=u.module_from_spec(s);"
                "s.loader.exec_module(m);m.drift.private_values=lambda:{'HOME':'/home/agent','USER':'agent','DEPLOY_TAGS':'local'}\n"
                "rows={r['repo']:r for r in m.drift.read_manifest()}\n"
                "try: print(m.config_commands(rows,True))\nexcept m.Stop as e: print('STOP',e)")
        r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
        self.assertIn("STOP", r.stdout, r.stdout + r.stderr)
        self.assertIn("TIMEZONE", r.stdout)
        code2 = code.replace("'USER':'agent'", "'USER':'agent','TIMEZONE':'Asia/Tokyo'")
        r = subprocess.run([sys.executable, "-c", code2], cwd=REPO, capture_output=True, text=True)
        self.assertIn("hermes config set timezone Asia/Tokyo", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
