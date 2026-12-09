"""Tests for check-drift.py against a fake host folder (DRIFT_HOST_ROOT) and a throwaway repo.
Run: python3 -m unittest vps/test_check_drift.py"""
import grp
import json
import os
import pwd
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check-drift.py"
OWNER = f"{pwd.getpwuid(os.getuid()).pw_name}:{grp.getgrgid(os.getgid()).gr_name}"
GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
           "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
os.environ.update(GIT_ENV)  # in this process too: the tests call deploy.py's git in-process, and CI has no global identity
JOBS = {"job-a": {"schedule": "every 15m", "script": "a.sh", "interpreter": "/usr/bin/python3", "skills": [], "toolsets": None,
                  "enabled": True, "no_agent": True, "deliver": "discord"},
        "job-b": {"schedule": "0 9 * * *", "script": None, "interpreter": None, "skills": ["triage"], "toolsets": ["file"],
                  "enabled": True, "no_agent": False, "deliver": "discord", "prompt": "vps/prompt.txt"}}


class Fake:
    """A repo with every manifest mode, and a host folder that matches it."""

    def __init__(self, tmp, user="agent", bot=True, guard=True, tags="origin"):
        self.user = user
        self.repo, self.host, self.bin = tmp / "repo", tmp / "host", tmp / "bin"
        self.git("init", "-q", str(self.repo), cwd=tmp)
        (self.repo / "vps").mkdir()
        shutil.copy(SCRIPT, self.repo / "vps/check-drift.py")
        self.write_repo({
            "vps/hermes/VERSION": (SCRIPT.parent / "hermes/VERSION").read_text(),
            "vps/a.sh": "echo a\n",
            "vps/SOUL.md": "You keep {{OWNER_NAME}}'s brain.\n",
            "vps/config.overrides.yaml": "model:\n  default: m1\nterminal:\n  backend: docker\n  cwd: /w\n"
                                         "  docker_volumes:\n    - /a:/b\n",
            "vps/jobs.overrides.yaml": json.dumps(JOBS),
            "vps/prompt.txt": "Run triage.\n",
            "vps/skills/README.md": "credit\n", "vps/skills/LICENSE": "MIT\n",
            "vps/skills/triage/SKILL.md": "# triage\n",
            "vps/deploy.manifest": "\n".join([
                "# repo path  host path  mode  owner:group  perm  after",
                f"vps/a.sh  /h/a.sh  exact  {OWNER}  755  none",
                f"vps/SOUL.md  /h/SOUL.md  redacted  {OWNER}  644  new-chat",
                f"vps/config.overrides.yaml  /h/config.yaml  subset  {OWNER}  600  restart-gateway",
                f"vps/jobs.overrides.yaml  /h/jobs.json  jobs  {OWNER}  600  none",
                f"vps/skills/  /h/skills/  tree  {OWNER}  -  none", ""])})
        (self.repo / ".git/info/private-values").write_text(f"OWNER_NAME=Ana\nDEPLOY_TAGS={tags}\n")
        self.commit()
        self.write_host("/h/a.sh", "echo a\n", 0o755)
        self.write_host("/h/SOUL.md", "You keep Ana's brain.\n")
        self.write_host("/h/config.yaml", "model:\n  default: m1\n  provider: x\nterminal:\n  backend: docker\n"
                        "  cwd: /w\n  timeout: 60\n  docker_volumes:\n  - /a:/b\nstreaming: true\n", 0o600)
        self.write_host(f"/home/{user}/.hermes/.env", 'OPENROUTER_API_KEY=sk-secret\nTERMINAL_ENV=docker\n'
                        'TERMINAL_DOCKER_VOLUMES="[\\"/a:/b\\"]"\nTERMINAL_TIMEOUT=60\n', 0o600)
        self.jobs = [{"name": "job-a", "schedule": {"display": "every 15m"}, "script": "a.sh", "interpreter": "/usr/bin/python3", "skills": [],
                      "enabled_toolsets": None, "prompt": "", "enabled": True, "no_agent": True, "deliver": "discord"},
                     {"name": "job-b", "schedule": {"display": "0 9 * * *"}, "script": None, "skills": ["triage"],
                      "enabled_toolsets": ["file"], "prompt": "Run triage.", "enabled": True, "no_agent": False,
                      "deliver": "discord"},
                     {"name": "dentist-reminder", "schedule": {"display": "once"}, "prompt": "call the dentist"}]
        self.write_jobs()
        self.write_host("/h/skills/triage/SKILL.md", "# triage\n")
        origin = tmp / "hermes-origin"
        origin.mkdir()
        self.git("init", "-q", cwd=origin)
        self.git("commit", "-q", "--allow-empty", "-m", "v1", cwd=origin)
        installs = [f"home/{user}/.hermes/hermes-agent"] + (["home/ticket-bay-bot/.hermes/hermes-agent"] if bot else []) \
            + (["opt/hermes-guard"] if guard else [])
        for d in installs:
            self.git("clone", "-q", str(origin), str(self.host / d), cwd=tmp)
        self.bin.mkdir()
        self.version_line, self.version_code = self.version_from_repo(), 0
        self.doctor("All shell hooks look healthy.")

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True,
                       env={**os.environ, **GIT_ENV})

    def write_repo(self, files):
        for path, text in files.items():
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text(text)

    def write_host(self, path, text, mode=0o644):
        p = self.host / path.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        p.chmod(mode)

    def write_jobs(self):
        self.write_host("/h/jobs.json", json.dumps({"jobs": self.jobs}), 0o600)

    def version_from_repo(self):
        pins = dict(l.split("=") for l in (self.repo / "vps/hermes/VERSION").read_text().split())
        return f"Hermes Agent {pins['release']} (2026.9.24) · stable · local {pins['commit']}"

    def doctor(self, last_line):
        self.last_line = last_line
        self.write_hermes()

    def hermes_version(self, first_line, code=0):
        """What `hermes --version` prints (its first line, then an update note) and the code it exits with."""
        self.version_line, self.version_code = first_line, code
        self.write_hermes()

    def write_hermes(self):
        hermes = self.bin / "hermes"
        hermes.write_text(f"#!/bin/sh\nif [ \"$1\" = --version ]; then\n  printf '%s\\n' '{self.version_line}'\n"
                          f"  echo 'Update available: v9.9.9'\n  exit {self.version_code}\nfi\n"
                          f"echo 'Checking 3 configured shell hook(s)...'\necho\necho '{self.last_line}'\n")
        hermes.chmod(0o755)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")

    def run(self, **extra):
        env = {**os.environ, **GIT_ENV, "DRIFT_HOST_ROOT": str(self.host),
               "PATH": f"{self.bin}:{os.environ['PATH']}", **extra}
        r = subprocess.run(["python3", str(self.repo / "vps/check-drift.py")], cwd=self.repo, env=env,
                           capture_output=True, text=True)
        self.code, self.out = r.returncode, r.stdout + r.stderr
        return {line[:44].strip(): line[45:59].strip() for line in r.stdout.splitlines()
                if not line.startswith("summary:")}


class CheckDrift(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Fake(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def assertStatus(self, statuses, path, want):
        self.assertEqual(statuses.get(path), want, self.f.out)

    def test_everything_in_sync(self):
        s = self.f.run()
        for path in ("vps/a.sh", "vps/SOUL.md", "vps/config.overrides.yaml", "vps/jobs.overrides.yaml",
                     "vps/skills/triage/SKILL.md"):
            self.assertStatus(s, path, "in sync")
        self.assertTrue(s["hermes"].startswith("ok"), self.f.out)
        self.assertEqual(s["hooks"], "ok")
        self.assertIn("version" + " " * 37 + " ok v0.23.2 ae2a81ccc00e\n", self.f.out)
        self.assertIn("summary: 5 of 5 in sync, hermes ok, hooks ok, version ok, deployed none", self.f.out)
        self.assertEqual(self.f.code, 0, self.f.out)

    def test_without_the_tag_a_difference_has_no_direction(self):
        self.f.write_host("/h/a.sh", "echo hand edit\n", 0o755)
        self.assertStatus(self.f.run(), "vps/a.sh", "differs")
        self.assertEqual(self.f.code, 1)

    def test_repo_ahead_host_ahead_both_changed(self):
        self.f.git("tag", "deployed")
        self.f.write_repo({"vps/a.sh": "echo a2\n"})
        self.f.commit()
        self.assertStatus(self.f.run(), "vps/a.sh", "repo ahead")
        self.f.write_host("/h/a.sh", "echo hand edit\n", 0o755)
        self.assertStatus(self.f.run(), "vps/a.sh", "both changed")
        self.f.write_repo({"vps/a.sh": "echo a\n"})
        self.assertStatus(self.f.run(), "vps/a.sh", "host ahead")

    def test_a_file_absent_at_the_tag_differs(self):
        self.f.git("tag", "deployed")
        self.f.write_repo({"vps/b.sh": "echo b\n", "vps/deploy.manifest": (self.f.repo / "vps/deploy.manifest")
                           .read_text() + f"vps/b.sh  /h/b.sh  exact  {OWNER}  644  none\n"})
        self.f.write_host("/h/b.sh", "echo old b\n")
        self.assertStatus(self.f.run(), "vps/b.sh", "differs")

    def test_a_file_absent_on_the_host_is_missing(self):
        (self.f.host / "h/a.sh").unlink()
        self.assertStatus(self.f.run(), "vps/a.sh", "missing")

    def test_owner_or_mode_change_is_drift(self):
        (self.f.host / "h/a.sh").chmod(0o777)
        s = self.f.run()
        self.assertStatus(s, "vps/a.sh", "perm differs")
        self.assertIn(f"want {OWNER} 755", self.f.out)
        self.assertEqual(self.f.code, 1)

    def test_redacted_file_is_filled_before_comparing(self):
        self.f.write_host("/h/SOUL.md", "You keep Bea's brain.\n")
        self.assertStatus(self.f.run(), "vps/SOUL.md", "differs")

    def test_a_missing_private_value_stops_before_reading_the_host(self):
        (self.f.repo / ".git/info/private-values").unlink()
        shutil.rmtree(self.f.host)  # reaching the host would fail differently
        self.f.run()
        self.assertEqual(self.f.code, 2)
        self.assertIn("private-values is missing", self.f.out)

    def test_config_names_the_key_that_differs_never_its_value(self):
        self.f.write_host("/h/config.yaml", "model:\n  default: leaked-value\nterminal:\n  backend: docker\n"
                          "  cwd: /w\n  docker_volumes:\n  - /a:/b\n", 0o600)
        s = self.f.run()
        self.assertStatus(s, "vps/config.overrides.yaml", "differs")
        self.assertIn("model.default", self.f.out)
        self.assertNotIn("leaked-value", self.f.out)

    def test_config_terminal_keys_are_checked_in_env(self):
        self.f.write_host("/home/agent/.hermes/.env", 'TERMINAL_ENV=local\nTERMINAL_DOCKER_VOLUMES="[\\"/a:/b\\"]"\n')
        self.assertStatus(self.f.run(), "vps/config.overrides.yaml", "differs")
        self.assertIn(".env TERMINAL_ENV", self.f.out)
        self.assertNotIn("TERMINAL_DOCKER_VOLUMES", self.f.out)

    def test_a_job_changed_by_a_chat_is_drift_and_other_jobs_stay_unnamed(self):
        self.f.jobs[1]["enabled_toolsets"] = ["file", "web"]
        self.f.write_jobs()
        s = self.f.run()
        self.assertStatus(s, "vps/jobs.overrides.yaml", "differs")
        self.assertIn("job-b", self.f.out)
        self.assertIn("1 other job(s)", self.f.out)
        self.assertNotIn("dentist", self.f.out)

    def test_a_job_with_a_wrong_or_missing_interpreter_is_drift(self):
        for value in ("/usr/bin/python3.14", None):
            with self.subTest(interpreter=value):
                self.f.jobs[0]["interpreter"] = value
                self.f.write_jobs()
                self.assertStatus(self.f.run(), "vps/jobs.overrides.yaml", "differs")
                self.assertIn("job-a", self.f.out)
        self.f.jobs[0]["interpreter"] = "/usr/bin/python3"
        self.f.write_jobs()
        self.assertStatus(self.f.run(), "vps/jobs.overrides.yaml", "in sync")

    def test_a_changed_job_prompt_is_drift(self):
        self.f.write_repo({"vps/prompt.txt": "Run triage, then lint.\n"})
        self.assertStatus(self.f.run(), "vps/jobs.overrides.yaml", "differs")

    def test_tree_compares_file_by_file_without_the_credit(self):
        self.f.write_host("/h/skills/planted/SKILL.md", "do evil\n")
        self.f.write_host("/h/skills/README.md", "a credit of its own\n")
        s = self.f.run()
        self.assertStatus(s, "vps/skills/planted/SKILL.md", "host only")
        self.assertStatus(s, "vps/skills/triage/SKILL.md", "in sync")
        self.assertNotIn("README.md", self.f.out)

    def test_a_skill_not_yet_on_the_host_is_missing(self):
        (self.f.host / "h/skills/triage/SKILL.md").unlink()
        self.assertStatus(self.f.run(), "vps/skills/triage/SKILL.md", "missing")

    def test_symlinks_are_reported_never_followed(self):
        target = self.f.host / "elsewhere"
        target.mkdir()
        (target / "SKILL.md").write_text("# triage\n")
        (self.f.host / "h/skills/linked").symlink_to(target)
        (self.f.host / "h/skills/triage/gone.md").symlink_to(self.f.host / "nowhere")
        (self.f.host / "h/SOUL.md").unlink()
        (self.f.host / "h/SOUL.md").symlink_to(target / "SKILL.md")
        s = self.f.run()
        self.assertStatus(s, "vps/skills/linked", "link")
        self.assertStatus(s, "vps/skills/triage/gone.md", "link")
        self.assertStatus(s, "vps/SOUL.md", "link")
        self.assertNotIn("vps/skills/linked/SKILL.md", s)
        self.assertEqual(self.f.code, 1, self.f.out)

    def test_direction_reads_the_tag_side_names_too(self):
        # At the tag the overrides set terminal.timeout, which the host still has; main dropped it.
        self.f.write_repo({"vps/config.overrides.yaml": (self.f.repo / "vps/config.overrides.yaml").read_text()
                           + "  timeout: 60\n"})
        self.f.commit()
        self.f.git("tag", "deployed")
        self.f.write_repo({"vps/config.overrides.yaml": "model:\n  default: m2\nterminal:\n  backend: docker\n"
                           "  cwd: /w\n  docker_volumes:\n    - /a:/b\n"})
        self.assertStatus(self.f.run(), "vps/config.overrides.yaml", "repo ahead")

    def test_invalid_host_yaml_stops_without_printing_it(self):
        self.f.write_host("/h/config.yaml", "model: [unclosed secret-value\n", 0o600)
        self.f.run()
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("/h/config.yaml isn't valid YAML", self.f.out)
        self.assertNotIn("secret-value", self.f.out)

    def test_a_tree_line_without_trailing_slashes_stops(self):
        m = self.f.repo / "vps/deploy.manifest"
        m.write_text(m.read_text().replace("/h/skills/", "/h/skills"))
        self.f.run()
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("end in /", self.f.out)

    def test_hermes_out_of_lockstep(self):
        self.f.git("commit", "-q", "--allow-empty", "-m", "v2", cwd=self.f.host / "opt/hermes-guard")
        s = self.f.run()
        self.assertTrue(s["hermes"].startswith("differs"), self.f.out)
        self.assertEqual(self.f.code, 1)

    def test_hooks_doctor_issues(self):
        self.f.doctor("2 issue(s) found.  Fix before relying on these hooks.")
        self.f.run()
        self.assertIn("2 issue(s) found", self.f.out)
        self.assertEqual(self.f.code, 1)

    def version_drift(self, first_line, code=0, expect="unreadable"):
        self.f.hermes_version(first_line, code)
        self.f.run()
        line = next(l for l in self.f.out.splitlines() if l.startswith("version"))
        self.assertTrue(line[45:].startswith(expect), self.f.out)
        self.assertIn("version not ok", self.f.out)
        self.assertEqual(self.f.code, 1, self.f.out)
        return line

    def test_another_release_is_drift(self):
        line = self.version_drift("Hermes Agent v0.24.0 (2026.10.1) · stable · local ae2a81ccc00e", expect="differs:")
        self.assertIn("pinned v0.23.2 ae2a81ccc00e, found v0.24.0 ae2a81ccc00e", line)

    def test_another_commit_is_drift(self):
        line = self.version_drift("Hermes Agent v0.23.2 (2026.9.24) · stable · local 0123456789ab", expect="differs:")
        self.assertIn("pinned v0.23.2 ae2a81ccc00e, found v0.23.2 0123456789ab", line)

    def test_an_unreadable_version_line_is_drift(self):
        line = self.version_drift("garbage $(touch /tmp/x) secret-value")
        self.assertNotIn("secret-value", self.f.out)
        self.assertIn("pinned v0.23.2 ae2a81ccc00e", line)

    def test_a_version_line_with_no_commit_is_drift(self):
        self.version_drift("Hermes Agent v0.23.2 (2026.9.24) · stable")

    def test_login_output_above_the_version_line_is_skipped(self):
        wrapper = self.f.bin / "bash"
        wrapper.write_text(f"#!/bin/sh\necho 'Welcome to the VPS'\nexec {shutil.which('bash')} \"$@\"\n")
        wrapper.chmod(0o755)
        self.f.run()
        self.assertIn("version" + " " * 37 + " ok v0.23.2 ae2a81ccc00e\n", self.f.out)
        self.assertEqual(self.f.code, 0, self.f.out)

    def test_an_empty_version_line_is_drift(self):
        self.version_drift("")

    def test_a_failing_version_command_is_drift(self):
        self.version_drift(self.f.version_line, code=3)

    def stops_on_version_file(self, text):
        if text is None:
            (self.f.repo / "vps/hermes/VERSION").unlink()
        else:
            (self.f.repo / "vps/hermes/VERSION").write_text(text)
        shutil.rmtree(self.f.host, ignore_errors=True)  # reaching the host would fail differently
        self.f.run()
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("vps/hermes/VERSION", self.f.out)
        self.assertNotIn("version ", self.f.out.replace("vps/hermes/VERSION", ""))

    def test_a_missing_version_file_stops(self):
        self.stops_on_version_file(None)

    def test_a_malformed_version_file_stops(self):
        for text in ("release=v0.23.2\ncommit=AE2A81CCC00E\n", "release=0.23.2\ncommit=ae2a81ccc00e\n",
                     "release=v0.23.2\ncommit=abc\n", "release=v0.23.2\n", "", "release=v0.23.2\ncommit=ae2a81ccc00e\nx=1\n",
                     "release=v0.23.2\nrelease=v0.23.2\ncommit=ae2a81ccc00e\n", "v0.23.2 ae2a81ccc00e\n"):
            with self.subTest(text=text):
                self.stops_on_version_file(text)


class OtherHost(unittest.TestCase):
    """TELMA_USER names the agent user; TELMA_SOLO=1 says the host has Telma alone: no bot install, no guard."""

    def fake(self, **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Fake(Path(tmp.name), **kw)

    def test_a_telma_only_host_under_another_user_is_in_sync(self):
        f = self.fake(user="telma-test", bot=False, guard=False)
        s = f.run(TELMA_USER="telma-test", TELMA_SOLO="1")
        self.assertTrue(s["hermes"].startswith("ok"), f.out)
        self.assertEqual(s["vps/config.overrides.yaml"], "in sync", f.out)  # its .env came from /home/telma-test
        self.assertEqual(f.code, 0, f.out)

    def test_solo_makes_a_lone_install_enough(self):
        f = self.fake(bot=False, guard=False)
        s = f.run(TELMA_SOLO="1")
        self.assertTrue(s["hermes"].startswith("ok"), f.out)
        self.assertEqual(f.code, 0, f.out)

    def test_without_solo_a_missing_bot_install_or_guard_is_drift(self):
        for kw in ({"bot": False}, {"guard": False}, {"bot": False, "guard": False}):
            f = self.fake(**kw)
            self.assertTrue(f.run()["hermes"].startswith("differs"), (kw, f.out))
            self.assertEqual(f.code, 1, (kw, f.out))

    def test_without_solo_a_second_install_on_another_commit_is_drift(self):
        f = self.fake(guard=True)
        f.git("commit", "-q", "--allow-empty", "-m", "v2", cwd=f.host / "home/ticket-bay-bot/.hermes/hermes-agent")
        self.assertTrue(f.run()["hermes"].startswith("differs"), f.out)
        self.assertEqual(f.code, 1)

    def test_solo_leaves_the_bots_install_and_the_guard_uncompared(self):
        f = self.fake()
        f.git("commit", "-q", "--allow-empty", "-m", "v2", cwd=f.host / "home/ticket-bay-bot/.hermes/hermes-agent")
        s = f.run(TELMA_SOLO="1")
        self.assertRegex(f.out, r"hermes +ok \w+ \(1 install\)")
        self.assertEqual(f.code, 0, f.out)

    def test_solo_is_0_or_1(self):
        f = self.fake()
        for value in ("", "yes", "2", "true"):
            f.run(TELMA_SOLO=value)
            self.assertEqual(f.code, 2, (value, f.out))
            self.assertIn("TELMA_SOLO", f.out)

    def test_root_and_the_bots_user_are_not_telmas(self):
        f = self.fake()
        for user in ("root", "ticket-bay-bot"):
            f.run(TELMA_USER=user)
            self.assertEqual(f.code, 2, (user, f.out))
            self.assertIn("not Telma's own user", f.out)

    def test_the_wrong_user_finds_no_install_and_no_env(self):
        f = self.fake()
        s = f.run(TELMA_USER="someone")
        self.assertTrue(s["hermes"].startswith("differs"), f.out)
        self.assertEqual(f.code, 1)

    def test_a_user_or_host_that_isnt_a_plain_name_stops(self):
        f = self.fake()
        for env in ({"TELMA_USER": "a b; rm"}, {"TELMA_HOST": "-oProxyCommand=x"}):
            f.run(**env)
            self.assertEqual(f.code, 2, f.out)
            self.assertIn("isn't a plain name", f.out)
            self.assertIn("TELMA_USER" if "TELMA_USER" in env else "TELMA_HOST", f.out)

    def test_an_empty_user_or_host_stops_instead_of_meaning_the_live_default(self):
        f = self.fake()
        for env in ({"TELMA_USER": ""}, {"TELMA_HOST": ""}):
            f.run(**env)
            self.assertEqual(f.code, 2, f.out)

    def test_a_dangling_link_where_an_install_goes_is_drift(self):
        f = self.fake()
        shutil.rmtree(f.host / "opt/hermes-guard")
        (f.host / "opt/hermes-guard").symlink_to("/nonexistent-target")
        self.assertTrue(f.run()["hermes"].startswith("differs"), f.out)

    def test_the_hermes_line_says_how_many_installs_it_compared(self):
        f = self.fake()
        f.run()
        self.assertRegex(f.out, r"hermes +ok \w+ \(3 installs\)")
        f = self.fake(bot=False, guard=False)
        f.run(TELMA_SOLO="1")
        self.assertRegex(f.out, r"hermes +ok \w+ \(1 install\)")

    # Since step 3b the owner's manifest says {{HOME}}, so these use a manifest that still hard-codes /home/agent.
    def _hardcoded_manifest(self):
        d = tempfile.mkdtemp()
        path = Path(d) / "deploy.manifest"
        path.write_text("vps/a.sh /home/agent/.hermes/scripts/a.sh exact agent:agent 755 none\n")
        return str(path)

    def _run_as_telma_test(self, code):
        deploy = Path(SCRIPT).parent / "deploy.py"
        return subprocess.run(["python3", "-c", code, str(deploy), self._hardcoded_manifest()], capture_output=True, text=True,
                              cwd=Path(SCRIPT).parent.parent, env={**os.environ, "TELMA_USER": "telma-test"})

    def test_deploy_refuses_another_user_while_the_manifest_says_agent(self):
        code = ("import importlib.util as u, argparse, sys;s=u.spec_from_file_location('d', sys.argv[1]);m=u.module_from_spec(s);"
                "s.loader.exec_module(m)\nm.drift.MANIFEST=sys.argv[2]\n"
                "try: m.deploy(argparse.Namespace(paths=['vps/a.sh'], skip_eval=False))\n"
                "except m.Stop as e: print(e)")
        r = self._run_as_telma_test(code)
        self.assertIn("outside /home/telma-test", r.stdout, r.stdout + r.stderr)

    def test_deployed_refuses_another_user_before_it_checks_anything(self):
        code = ("import importlib.util as u, subprocess, sys;s=u.spec_from_file_location('d', sys.argv[1]);"
                "m=u.module_from_spec(s);s.loader.exec_module(m)\nm.drift.MANIFEST=sys.argv[2]\n"
                "m.preflight=lambda: 'abcdef0'\nran=[]\n"
                "m.subprocess.run=lambda *a, **k: ran.append(a)\n"
                "try: m.deployed_now()\nexcept m.Stop as e: print('stop:', e)\nprint('ran', len(ran))")
        r = self._run_as_telma_test(code)
        self.assertIn("outside /home/telma-test", r.stdout, r.stdout + r.stderr)
        self.assertIn("ran 0", r.stdout)

    def test_check_drift_itself_refuses_another_user_while_the_manifest_says_agent(self):
        code = ("import importlib.util as u, sys;s=u.spec_from_file_location('c','vps/check-drift.py');"
                "m=u.module_from_spec(s);s.loader.exec_module(m);m.MANIFEST=sys.argv[2]\n"
                "try: m.refuse_foreign_home(m.read_manifest())\nexcept m.Stop as e: print(e)")
        r = self._run_as_telma_test(code)
        self.assertIn("outside /home/telma-test", r.stdout, r.stdout + r.stderr)

    def test_the_owners_manifest_follows_the_user_it_is_given(self):
        r = subprocess.run(["python3", "-c", "import importlib.util as u;s=u.spec_from_file_location('c','vps/check-drift.py');"
                            "m=u.module_from_spec(s);s.loader.exec_module(m);m.refuse_foreign_home(m.read_manifest());print('ok')"],
                           capture_output=True, text=True, cwd=Path(SCRIPT).parent.parent,
                           env={**os.environ, "TELMA_USER": "telma-test"})
        self.assertEqual(r.stdout.strip(), "ok", r.stdout + r.stderr)

    def test_the_owners_manifest_passes_the_guard_for_the_default_user(self):
        r = subprocess.run(["python3", "-c", "import importlib.util as u;s=u.spec_from_file_location('c','vps/check-drift.py');"
                            "m=u.module_from_spec(s);s.loader.exec_module(m);m.refuse_foreign_home(m.read_manifest());print('ok')"],
                           capture_output=True, text=True, cwd=Path(SCRIPT).parent.parent,
                           env={k: v for k, v in os.environ.items() if k not in ("TELMA_USER", "TELMA_HOST", "TELMA_SOLO")})
        self.assertEqual(r.stdout.strip(), "ok", r.stdout + r.stderr)

    def test_every_ssh_call_puts_the_host_after_a_double_dash(self):
        r = subprocess.run(["python3", "-c", "import importlib.util as u;s=u.spec_from_file_location('c','vps/check-drift.py');"
                            "m=u.module_from_spec(s);s.loader.exec_module(m);print(*m.SSH_TO)"],
                           capture_output=True, text=True, cwd=Path(SCRIPT).parent.parent,
                           env={**os.environ, "TELMA_HOST": "box"})
        self.assertTrue(r.stdout.strip().endswith("-- box"), r.stdout + r.stderr)
        for name in ("vps/check-drift.py", "vps/deploy.py", "vps/smoke-deploy.py", "evals/vps.py", "evals/trial.py"):
            text = (Path(SCRIPT).parent.parent / name).read_text()
            self.assertNotRegex(text, r"\*(?:drift\.)?SSH,\s*(?:drift\.)?HOST", name)


if __name__ == "__main__":
    unittest.main()
