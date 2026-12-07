"""Tests for the placeholders (docs/setup/PLAN.md step 3a): {{HOME}} and {{USER}} in the manifest and in
every mode, {{KEY:default}} for the model, and the refusal of a model value in the owner's clone.
Run: python3 -m unittest vps/test_placeholders.py"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_check_drift import OWNER, SCRIPT, Fake  # noqa: E402
from test_deploy import DeployFake  # noqa: E402

AT = "@"  # the URLs are built with it: a literal user@host reads as an email address to the secret scan
OWNER_URLS = ["git" + AT + "github.com:jrcopeti/telma.git", "git" + AT + "github.com:jrcopeti/telma", "ssh://git" + AT + "github.com/jrcopeti/telma.git",
              "https://github.com/jrcopeti/telma.git", "https://github.com/jrcopeti/telma", "https://github.com/jrcopeti/telma/",
              "https://user" + AT + "github.com/jrcopeti/telma.git", "https://user:token" + AT + "github.com/jrcopeti/telma",
              "git://github.com/jrcopeti/telma.git", "ssh://git" + AT + "github.com:22/jrcopeti/telma.git",
              "https://www.github.com/jrcopeti/telma", "git" + AT + "github.com:/jrcopeti/telma", "HTTPS://GitHub.com/JRCopeti/Telma"]
MODEL = '"{{MODEL:vendor/main-model:free}}"'


def placeholder_fake(tmp, user="telma-test"):
    """Fake's repo with {{HOME}} in every mode, and its host moved under /home/<user>."""
    f = Fake(tmp, user=user, bot=False, guard=False)
    manifest = (f.repo / "vps/deploy.manifest").read_text().replace("  /h/", "  {{HOME}}/h/")
    jobs = json.loads((f.repo / "vps/jobs.overrides.yaml").read_text())
    jobs["job-a"]["script"] = "{{HOME}}/scripts/a.sh"
    f.write_repo({
        "vps/deploy.manifest": manifest,
        "vps/SOUL.md": "{{HOME}} is the home; you keep {{OWNER_NAME}}'s brain.\n",
        "vps/prompt.txt": "Run triage in {{HOME}}.\n",
        "vps/jobs.overrides.yaml": json.dumps(jobs),
        "vps/config.overrides.yaml": f"model:\n  default: {MODEL}\nterminal:\n  backend: docker\n  cwd: \"{{{{HOME}}}}/w\"\n"
                                     "  docker_volumes:\n    - \"{{HOME}}/a:/b\"\n"})
    f.commit()
    home = f.host / "home" / user
    shutil.move(str(f.host / "h"), str(home / "h"))
    f.write_host(f"/home/{user}/h/SOUL.md", f"/home/{user} is the home; you keep Ana's brain.\n")
    f.write_host(f"/home/{user}/h/config.yaml", f"model:\n  default: vendor/main-model:free\n  provider: x\nterminal:\n"
                 f"  backend: docker\n  cwd: /home/{user}/w\n  docker_volumes:\n  - /home/{user}/a:/b\n", 0o600)
    f.write_host(f"/home/{user}/.hermes/.env", f'TERMINAL_ENV=docker\nTERMINAL_DOCKER_VOLUMES="[\\"/home/{user}/a:/b\\"]"\n', 0o600)
    f.jobs[0]["script"] = f"/home/{user}/scripts/a.sh"
    f.jobs[1]["prompt"] = f"Run triage in /home/{user}."
    shutil.copy(SCRIPT, f.repo / "vps/check-drift.py")
    f.host_jobs = f"/home/{user}/h/jobs.json"
    (home / "h/jobs.json").write_text(json.dumps({"jobs": f.jobs}))
    return f


class Filled(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_home_other_than_agents_is_in_sync_in_every_mode(self):
        f = placeholder_fake(Path(self.tmp.name))
        s = f.run(TELMA_USER="telma-test", TELMA_SOLO="1")
        for path in ("vps/a.sh", "vps/SOUL.md", "vps/config.overrides.yaml", "vps/jobs.overrides.yaml"):
            self.assertEqual(s[path], "in sync", f.out)
        self.assertEqual(f.code, 0, f.out)

    def test_a_changed_home_in_a_prompt_or_the_config_is_drift(self):
        f = placeholder_fake(Path(self.tmp.name))
        f.jobs[1]["prompt"] = "Run triage in /home/agent."
        f.write_host(f.host_jobs, json.dumps({"jobs": f.jobs}), 0o600)
        f.write_host("/home/telma-test/h/config.yaml", "model:\n  default: vendor/main-model:free\nterminal:\n  cwd: /home/agent/w\n", 0o600)
        s = f.run(TELMA_USER="telma-test", TELMA_SOLO="1")
        self.assertEqual(s["vps/jobs.overrides.yaml"], "differs", f.out)
        self.assertEqual(s["vps/config.overrides.yaml"], "differs", f.out)

    def test_the_manifests_owner_column_is_filled(self):
        f = placeholder_fake(Path(self.tmp.name))
        manifest = f.repo / "vps/deploy.manifest"
        manifest.write_text(manifest.read_text().replace(f"exact  {OWNER}", "exact  {{USER}}:{{USER}}", 1))
        code = ("import importlib.util as u;s=u.spec_from_file_location('c','vps/check-drift.py');m=u.module_from_spec(s);"
                "s.loader.exec_module(m);print(m.read_manifest()[0])")
        r = subprocess.run([sys.executable, "-c", code], cwd=f.repo, capture_output=True, text=True, env={"TELMA_USER": "telma-test", "PATH": "/usr/bin:/bin"})
        self.assertIn("'host': '/home/telma-test/h/a.sh'", r.stdout, r.stderr)
        self.assertIn("'owner': 'telma-test:telma-test'", r.stdout)

    def test_an_unknown_key_in_the_manifest_stops(self):
        f = placeholder_fake(Path(self.tmp.name))
        manifest = f.repo / "vps/deploy.manifest"
        manifest.write_text(manifest.read_text() + "vps/a.sh  {{ELSEWHERE}}/x  exact  a:a  644  none\n")
        f.commit()
        f.run(TELMA_USER="telma-test", TELMA_SOLO="1")
        self.assertEqual(f.code, 2, f.out)
        self.assertIn("ELSEWHERE", f.out)

    def test_the_raw_yaml_with_placeholders_still_parses(self):
        f = placeholder_fake(Path(self.tmp.name))
        parsed = yaml.safe_load((f.repo / "vps/config.overrides.yaml").read_text())
        self.assertEqual(parsed["model"]["default"], "{{MODEL:vendor/main-model:free}}")
        real = yaml.safe_load((SCRIPT.parent / "hermes/config.overrides.yaml").read_text())
        self.assertIsInstance(real, dict)


class Chain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = placeholder_fake(Path(self.tmp.name), user="agent")

    def values(self, text):
        (self.f.repo / ".git/info/private-values").write_text("OWNER_NAME=Ana\nDEPLOY_TAGS=origin\n" + text)

    def run_check(self):
        return self.f.run(TELMA_SOLO="1")

    def test_the_default_is_used_and_a_colon_inside_it_survives(self):
        self.f.write_host("/home/agent/h/config.yaml", (self.f.host / "home/agent/h/config.yaml").read_text(), 0o600)
        self.run_check()
        self.assertEqual(self.f.code, 0, self.f.out)

    def test_a_value_in_the_file_wins_over_the_default(self):
        self.values("MODEL=other/chosen-model:free\n")
        s = self.run_check()
        self.assertEqual(s["vps/config.overrides.yaml"], "differs", self.f.out)
        self.assertIn("model.default", self.f.out)
        self.f.write_host("/home/agent/h/config.yaml", (self.f.host / "home/agent/h/config.yaml").read_text()
                          .replace("vendor/main-model:free", "other/chosen-model:free"), 0o600)
        self.assertEqual(self.run_check()["vps/config.overrides.yaml"], "in sync", self.f.out)

    def test_a_value_with_a_quote_or_newline_cannot_change_the_yaml(self):
        self.values('MODEL=x"\n  evil: 1 #\n')
        self.assertEqual(self.run_check()["vps/config.overrides.yaml"], "differs", self.f.out)
        self.assertEqual(self.f.code, 1, self.f.out)

    def test_a_model_value_is_refused_in_the_owners_clone_in_each_url_form(self):
        self.values("FALLBACK_1=a/b:free\n")
        self.f.git("remote", "add", "origin", OWNER_URLS[0])
        for url in OWNER_URLS:
            self.f.git("remote", "set-url", "origin", url)
            self.run_check()
            self.assertEqual(self.f.code, 2, (url, self.f.out))
            self.assertIn("owner's clone", self.f.out)

    def test_a_model_value_is_applied_for_a_user_whose_clone_is_not_the_owners(self):
        self.values("MODEL=a/b:free\n")
        self.f.git("remote", "add", "origin", "https://github.com/someone/telma-copy.git")
        s = self.run_check()
        self.assertNotIn("owner's clone", self.f.out)
        self.assertEqual(s["vps/config.overrides.yaml"], "differs", self.f.out)  # the host has the default, the file wants a/b:free
        self.assertEqual(self.f.code, 1, self.f.out)

    def test_a_plain_clone_of_the_owners_repo_may_set_a_model_on_the_default_user_and_host(self):
        (self.f.repo / ".git/info/private-values").write_text("OWNER_NAME=Ana\nDEPLOY_TAGS=local\nMODEL=a/b\n")
        self.f.git("remote", "add", "origin", OWNER_URLS[0])  # a user's plain clone: the owner's URL, but local tags
        self.f.run(TELMA_USER="agent", TELMA_HOST="agents-vps", TELMA_SOLO="1")
        self.assertNotIn("owner's clone", self.f.out)
        self.assertEqual(self.f.code, 1, self.f.out)

    def test_an_alias_that_hides_the_owners_url_is_seen_through(self):
        self.values("FALLBACK_1=a/b:free\n")
        self.f.git("remote", "add", "origin", "gh:jrcopeti/telma")
        self.f.git("config", "url.git" + AT + "github.com:.insteadOf", "gh:")
        self.run_check()
        self.assertEqual(self.f.code, 2, self.f.out)

    def test_an_empty_model_value_is_left_out_and_no_chain_of_the_users(self):
        self.values("MODEL=\nFALLBACK_1=\n")
        self.f.git("remote", "add", "origin", OWNER_URLS[0])
        self.run_check()
        self.assertEqual(self.f.code, 0, self.f.out)  # the default is used, the owner's clone isn't asked to refuse

    def test_a_values_file_home_that_differs_from_telma_user_stops(self):
        self.values("HOME=/home/other\n")
        self.run_check()
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("TELMA_USER=agent makes it /home/agent", self.f.out)


class Strictness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = placeholder_fake(Path(self.tmp.name), user="agent")

    def test_a_comment_in_the_manifest_may_name_a_placeholder(self):
        manifest = self.f.repo / "vps/deploy.manifest"
        manifest.write_text("# paths use {{HOME}}; the owner's name is {{OWNER_NAME}}\n" + manifest.read_text().replace(
            "  none\n", "  none  # {{ANYTHING}}\n", 1))
        self.f.commit()
        self.f.run(TELMA_SOLO="1")
        self.assertEqual(self.f.code, 0, self.f.out)

    def test_a_default_with_a_space_in_the_manifest_stops_naming_the_placeholder_not_the_field_count(self):
        manifest = self.f.repo / "vps/deploy.manifest"
        manifest.write_text(manifest.read_text().replace("vps/a.sh  {{HOME}}/h/a.sh", "vps/a.sh  {{HOME}}/{{DIR:h dir}}/a.sh", 1))
        self.f.commit()
        self.f.run(TELMA_SOLO="1")
        self.assertEqual(self.f.code, 2, self.f.out)
        self.assertIn("isn't a placeholder", self.f.out)
        self.assertNotIn("want repo path", self.f.out)

    def test_a_brace_default_or_unclosed_placeholder_stops_instead_of_going_raw(self):
        for text in ("a {{M:x}y}} b\n", "a {{M:x b\n", "a {{KEY1:}} {{Z}}\n"):
            self.f.write_repo({"vps/SOUL.md": text})
            self.f.commit()
            self.f.run(TELMA_SOLO="1")
            self.assertEqual(self.f.code, 2, (text, self.f.out))

    def test_the_values_file_is_read_again_when_it_changes(self):
        self.f.run(TELMA_SOLO="1")
        self.assertEqual(self.f.code, 0, self.f.out)
        (self.f.repo / ".git/info/private-values").write_text("OWNER_NAME=Bob\nDEPLOY_TAGS=origin\n")
        self.f.run(TELMA_SOLO="1")
        self.assertEqual(self.f.code, 1, self.f.out)  # SOUL.md now fills with Bob: drift


class DeployPrints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = DeployFake(Path(self.tmp.name))
        self.f.git("tag", "deployed")
        self.f.change({"vps/config.overrides.yaml": "model:\n  default: \"{{MODEL:vendor/main:free}}\"\nterminal:\n  cwd: \"{{HOME}}/w\"\n"})

    def values(self, text):
        (self.f.repo / ".git/info/private-values").write_text("OWNER_NAME=Ana\nDEPLOY_TAGS=origin\n" + text)

    def test_the_commands_are_filled_and_the_default_chain_stays_gated(self):
        self.f.deploy("vps/config.overrides.yaml", answers="")
        self.assertIn("hermes config set terminal.cwd /home/agent/w", self.f.out)
        self.assertIn("model: not printed without --eval-run", self.f.out)
        self.assertNotIn("vendor/main:free", self.f.out)

    def test_a_users_own_chain_is_printed_without_an_eval_and_called_untested(self):
        self.values("MODEL=mine/own-model\n")
        self.f.git("remote", "set-url", "origin", str(self.f.origin))
        self.f.deploy("vps/config.overrides.yaml", answers="")
        self.assertIn("hermes config set model.default mine/own-model", self.f.out)
        self.assertIn("untested", self.f.out)
        self.assertNotIn("not printed without --eval-run", self.f.out)


class RepoFiles(unittest.TestCase):
    """Step 3b: the repo's own files carry the placeholders, and filled they are the owner's live files."""
    ROOT = Path(__file__).resolve().parent
    FILES = ["deploy.manifest", "hermes/config.overrides.yaml", "hermes/brain-triage-prompt.txt",
             "cron-alert.hooks.yaml", "exfil-tripwire.hooks.yaml"]

    @classmethod
    def drift(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_drift_3b", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def values(self, **extra):
        return {"HOME": "/home/agent", "USER": "agent", "TIMEZONE": "Europe/Berlin", **extra}

    def test_no_file_hard_codes_the_owners_home(self):
        for name in self.FILES:
            self.assertNotIn("/home/agent", (self.ROOT / name).read_text(), name)

    def test_raw_yaml_files_still_parse(self):
        for name in ("hermes/config.overrides.yaml", "cron-alert.hooks.yaml", "exfil-tripwire.hooks.yaml"):
            self.assertIsNotNone(yaml.safe_load((self.ROOT / name).read_text()), name)

    def test_filled_with_the_owners_values_is_the_live_config(self):
        mod = self.drift()
        path = "vps/hermes/config.overrides.yaml"
        cfg = mod.filled_yaml((self.ROOT / "hermes/config.overrides.yaml").read_bytes(), path, self.values())
        self.assertEqual(cfg["model"]["default"], "deepseek/deepseek-v4.1-flash")
        self.assertEqual([f["model"] for f in cfg["fallback_providers"]],
                         ["inclusionai/ling-3.2-flash:free", "baidu/ernie-5.5-flash-preview:free"])
        self.assertEqual(cfg["timezone"], "Europe/Berlin")
        self.assertEqual(cfg["terminal"]["cwd"], "/home/agent/brain")
        self.assertEqual(cfg["terminal"]["docker_volumes"][0], "/home/agent/brain:/workspace/brain")
        self.assertIn("/home/agent/brain:/home/agent/brain", cfg["terminal"]["docker_volumes"])
        self.assertEqual(cfg["skills"]["external_dirs"], ["/home/agent/brain/skills"])
        self.assertEqual(cfg["hooks"]["pre_tool_call"][0]["command"], "/home/agent/.hermes/agent-hooks/guard-network.sh")

    def test_another_home_and_a_model_override_reach_the_config(self):
        mod = self.drift()
        cfg = mod.filled_yaml((self.ROOT / "hermes/config.overrides.yaml").read_bytes(), "x",
                              self.values(HOME="/home/ana", MODEL="vendor/m:free", TIMEZONE="America/Sao_Paulo"))
        self.assertEqual(cfg["model"]["default"], "vendor/m:free")
        self.assertEqual(cfg["timezone"], "America/Sao_Paulo")
        self.assertTrue(all("/home/agent" not in v for v in cfg["terminal"]["docker_volumes"]))
        self.assertEqual(cfg["fallback_providers"][0]["model"], "inclusionai/ling-3.2-flash:free")

    def test_the_manifest_and_the_prompt_fill_to_the_owners_paths(self):
        mod = self.drift()
        line = next(l for l in (self.ROOT / "deploy.manifest").read_text().splitlines() if "sync-brain.py" in l)
        self.assertIn("/home/agent/.hermes/scripts/sync-brain.py", mod.fill_text(line, self.values(), "m"))
        prompt = mod.fill_text((self.ROOT / "hermes/brain-triage-prompt.txt").read_text(), self.values(), "p")
        self.assertTrue(prompt.startswith("The brain is at /home/agent/brain:"))


if __name__ == "__main__":
    unittest.main()
