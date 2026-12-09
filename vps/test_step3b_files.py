"""Step 3b: the repo files carry the placeholders (found by an adversarial pass), and a forgotten TIMEZONE stops early.
Step 3d: triage-gate.sh takes its hour from {{TIMEZONE}}, and a shell file refuses a TIMEZONE that isn't a zone name.
Step 3c: SOUL.md takes the agent's name ({{AGENT_NAME:Telma}}) and the home ({{HOME}}).
Run: python3 -m unittest vps/test_step3b_files.py"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_check_drift import OWNER as FILE_OWNER, SCRIPT, Fake  # noqa: E402
from test_deploy import DeployFake  # noqa: E402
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


_drift = []


def drift_once():
    """One module for the file, so its Stop is the one the tests catch."""
    if not _drift:
        _drift.append(drift())
    return _drift[0]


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


GATE = REPO / "vps/triage-gate.sh"
GOOD = ["Europe/Berlin", "America/Argentina/Buenos_Aires", "Etc/GMT+3"]
BAD = ["Europe/Berlin; touch x", "$(id)", "`id`", "a b", "Europe/Berlin\n", ""]


def fill(tz):
    return drift_once().filled(GATE.read_bytes(), "vps/triage-gate.sh", {**OWNER, "TIMEZONE": tz})


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name)
        (self.t / "brain/inbox").mkdir(parents=True)
        (self.t / "bin").mkdir()
        # a date that reports the TZ it was given, so the hour needs no wall clock
        (self.t / "bin/date").write_text('#!/bin/sh\necho "$TZ"\n')
        (self.t / "bin/date").chmod(0o755)

    def run_gate(self, tz, **env):
        script = self.t / "gate.sh"
        script.write_bytes(fill(tz))
        e = {**os.environ, "PATH": f"{self.t}/bin:{os.environ['PATH']}", "BRAIN_DIR": str(self.t / "brain"),
             "TRIAGE_GATE_STATE": str(self.t / "state"), "TRIAGE_JOBS_FILE": str(self.t / "jobs.json"), **env}
        return subprocess.run(["bash", str(script)], env=e, capture_output=True, text=True).stdout

    def test_the_hour_is_computed_in_the_filled_zone(self):
        for tz in ("Asia/Tokyo", "America/Sao_Paulo"):
            script = self.t / "gate.sh"
            script.write_bytes(fill(tz))
            self.assertIn(f"TZ={tz} date +%H", script.read_text())
            # the stub prints the zone, which is not an hour, so the gate fails to match 09 and stays quiet
            self.assertEqual(self.run_gate(tz), "")

    def test_the_hour_is_that_zones_not_berlins(self):
        (self.t / "bin/date").write_text('#!/bin/sh\ncase "$TZ" in Asia/Tokyo) echo 09;; *) echo 03;; esac\n')
        self.assertIn("inbox", self.run_gate("Asia/Tokyo"))
        self.assertEqual(self.run_gate("Europe/Berlin"), "")

    def test_triage_hour_still_wins(self):
        self.assertIn("inbox", self.run_gate("Asia/Tokyo", TRIAGE_HOUR="09"))
        self.assertEqual(self.run_gate("Asia/Tokyo", TRIAGE_HOUR="03"), "")

    def test_berlin_fill_equals_the_script_before_the_change(self):
        # testdata holds the script as it was on main before step 3d, with Berlin spelled out
        self.assertEqual(fill("Europe/Berlin"), (REPO / "vps/testdata/triage-gate.berlin.sh").read_bytes())

    def test_no_literal_zone_outside_the_placeholder(self):
        for line in GATE.read_text().splitlines():
            for tok in re.split(r"\{\{[^}]*\}\}", line):
                self.assertNotIn("Europe/Berlin", tok)
        self.assertIn("TZ={{TIMEZONE}}", GATE.read_text())


class Guard(unittest.TestCase):
    def test_bad_values_are_refused_and_zone_names_fill(self):
        m = drift_once()
        for tz in BAD:
            with self.assertRaises(m.Stop, msg=repr(tz)) as c:
                fill(tz)
            self.assertIn("TIMEZONE", str(c.exception))
            self.assertIn("private-values", str(c.exception))
        for tz in GOOD:
            self.assertIn(f"TZ={tz} date", fill(tz).decode())

    def test_yaml_and_plain_text_without_the_placeholder_are_untouched(self):
        m = drift_once()
        self.assertEqual(m.filled(b"no zone here\n", "x", {**OWNER, "TIMEZONE": "a b"}), b"no zone here\n")


class MissingOrBad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = f = DeployFake(Path(self.tmp.name))
        row = f"vps/triage-gate.sh  {{{{HOME}}}}/.hermes/scripts/triage-gate.sh  redacted  {FILE_OWNER}  755  none\n"
        real = [l for l in (REPO / "vps/deploy.manifest").read_text().splitlines() if l.startswith("vps/triage-gate.sh")][0]
        self.assertEqual(real.split()[:3] + real.split()[4:], row.split()[:3] + row.split()[4:])  # the real row, owner aside
        f.write_repo({"vps/triage-gate.sh": GATE.read_text(),
                      "vps/deploy.manifest": (f.repo / "vps/deploy.manifest").read_text().rstrip("\n") + "\n" + row})
        f.git("tag", "deployed")
        f.commit()
        f.push()
        f.write_host("/home/agent/.hermes/scripts/triage-gate.sh", fill("Europe/Berlin").decode(), 0o755)
        self.pv = f.repo / ".git/info/private-values"
        self.ssh_log = f.bin / "ssh.log"
        ssh = f.bin / "ssh"
        ssh.write_text(f'#!/bin/sh\necho "$@" >> {self.ssh_log}\nexit 1\n')
        ssh.chmod(0o755)

    def test_check_drift_without_timezone_exits_2_naming_it(self):
        self.f.run(TELMA_SOLO="1")
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("TIMEZONE", self.f.out)
        self.assertIn("private-values", self.f.out)
        self.assertFalse(self.ssh_log.exists())

    def test_deploy_without_timezone_exits_2_naming_it(self):
        self.f.deploy("vps/triage-gate.sh", answers="y\n")
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("TIMEZONE", self.f.out)
        self.assertFalse(self.ssh_log.exists())

    def test_a_bad_timezone_value_stops_the_check(self):
        self.pv.write_text(self.pv.read_text() + "TIMEZONE=Europe/Berlin; touch x\n")
        self.f.run(TELMA_SOLO="1")
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("TIMEZONE", self.f.out)
        self.assertFalse(self.ssh_log.exists())

    def test_the_owner_zone_is_in_sync(self):
        self.pv.write_text(self.pv.read_text() + "TIMEZONE=Europe/Berlin\n")
        s = self.f.run(TELMA_SOLO="1")
        self.assertEqual(s["vps/triage-gate.sh"], "in sync", self.f.out)


class SoulPlaceholders(unittest.TestCase):
    """Step 3c: the repo's SOUL.md, filled. The default name keeps the owner's values file as it is."""
    SOUL = REPO / "vps/hermes/SOUL.md"
    VALUES = {**OWNER, "OWNER_NAME": "Ana"}

    def fill(self, **extra):
        return drift_once().filled(self.SOUL.read_bytes(), "vps/hermes/SOUL.md", {**self.VALUES, **extra}).decode()

    def test_the_default_name_is_used_without_agent_name_in_the_values(self):
        text = self.fill()
        self.assertTrue(text.startswith("# SOUL.md — Telma\n\nYou are Telma, the keeper of Ana's"), text[:80])
        self.assertNotIn("{{", text)

    def test_an_agent_name_in_the_values_overrides_the_default_everywhere(self):
        text = self.fill(AGENT_NAME="Nova")
        self.assertTrue(text.startswith("# SOUL.md — Nova\n\nYou are Nova, the keeper of Ana's"), text[:80])
        self.assertNotIn("Telma", text)

    def test_the_brain_path_follows_home(self):
        self.assertIn("My second brain is at /home/agent/brain.", self.fill())
        other = self.fill(HOME="/home/ana")
        self.assertIn("My second brain is at /home/ana/brain.", other)
        self.assertNotIn("/home/agent", other)

    def test_no_literal_home_or_name_outside_a_placeholder(self):
        raw = self.SOUL.read_text()
        self.assertNotIn("/home/", re.sub(r"\{\{HOME\}\}", "", raw))
        self.assertNotIn("telma", re.sub(r"\{\{AGENT_NAME:Telma\}\}", "", raw).lower())

    def test_an_empty_agent_name_line_means_the_default(self):
        """private_values() leaves out a key with no value, so a blank AGENT_NAME= never empties the prompt."""
        d = drift_once()
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "private-values"
            f.write_text("AGENT_NAME=\nOWNER_NAME=Ana\n")
            d._cache.clear()
            d._cache["common"] = f
            self.assertNotIn("AGENT_NAME", d.private_values())
            d._cache.clear()

    def test_a_missing_owner_name_still_stops(self):
        values = {k: v for k, v in self.VALUES.items() if k != "OWNER_NAME"}
        with self.assertRaises(drift_once().Stop):
            drift_once().filled(self.SOUL.read_bytes(), "vps/hermes/SOUL.md", values)


if __name__ == "__main__":
    unittest.main()
