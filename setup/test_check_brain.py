import contextlib
import importlib.util
import io
import os
import pathlib
import re
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location("check_brain", os.path.join(HERE, "check-brain.py"))
cb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cb)


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cb.main(["check-brain.py", *args])
    return rc, out.getvalue()


def build(root):
    for rel, kind in cb.REQUIRED:
        path = os.path.join(root, rel)
        if kind == cb.DIR:
            os.makedirs(path, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(rel)


def remove(root, rel):
    path = os.path.join(root, rel)
    shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)


def snapshot(root):
    snap = {}
    for base, dirs, files in os.walk(root):
        for name in dirs + files:
            path = os.path.join(base, name)
            st = os.stat(path)
            snap[path] = (st.st_mtime_ns, pathlib.Path(path).read_text() if os.path.isfile(path) else None)
    return snap


class CheckBrain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = os.path.join(self.tmp, "brain")
        os.mkdir(self.root)
        build(self.root)

    def test_full_tree_passes(self):
        rc, out = run(self.root)
        self.assertEqual((rc, out), (0, f"brain OK: {self.root}\n"))

    def test_each_missing_path_is_named(self):
        for rel, _ in cb.REQUIRED:
            with self.subTest(rel=rel):
                shutil.rmtree(self.root)
                os.mkdir(self.root)
                build(self.root)
                remove(self.root, rel)
                rc, out = run(self.root)
                self.assertEqual(rc, 1)
                self.assertIn(f"{rel}: missing", out.splitlines())

    def test_several_missing(self):
        gone = ["skills/triage/SKILL.md", "sync.mjs", "notes"]
        for rel in gone:
            remove(self.root, rel)
        rc, out = run(self.root)
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [f"{rel}: missing" for rel in
                                            ("sync.mjs", "skills/triage/SKILL.md", "notes")])

    def test_wrong_kind(self):
        remove(self.root, "test")
        open(os.path.join(self.root, "test"), "w").close()
        remove(self.root, "index.md")
        os.mkdir(os.path.join(self.root, "index.md"))
        rc, out = run(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("test: is a file, expected a folder", out.splitlines())
        self.assertIn("index.md: is a folder, expected a file", out.splitlines())

    def test_bad_arguments(self):
        file_path = os.path.join(self.tmp, "afile")
        open(file_path, "w").close()
        for args in ([], [file_path], [os.path.join(self.tmp, "nope")]):
            with self.subTest(args=args):
                rc, out = run(*args)
                self.assertEqual(rc, 2)
                self.assertEqual(len(out.splitlines()), 1)
                self.assertNotIn("Traceback", out)

    def test_never_writes(self):
        remove(self.root, "notes")
        before = snapshot(self.root)
        run(self.root)
        self.assertEqual(snapshot(self.root), before)


def read(*parts):
    with open(os.path.join(REPO, *parts)) as f:
        return f.read()


class Drift(unittest.TestCase):
    def test_mounted_paths_match_docker_volumes(self):
        text = read("vps", "hermes", "config.overrides.yaml")
        prefix = "{{HOME}}/brain/"
        found = set()
        lines = text.split("docker_volumes:\n", 1)[1].splitlines()
        for line in lines:
            item = re.match(r"\s+-\s+[\"']?([^\"'\s]+)", line)
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not item:
                break
            host = item.group(1).split(":")[0]
            if host.startswith(prefix):
                found.add(host[len(prefix):])
        self.assertEqual(found, {rel for rel, _ in cb.MOUNTED})

    def test_sync_folders_match(self):
        text = read("vps", "sync-brain.py")
        m = re.search(r'^FOLDERS = r"\^\(([^)]*)\)/"', text, re.M)
        self.assertTrue(m)
        self.assertEqual(set(m.group(1).split("|")), {rel for rel, kind in cb.SYNC if kind == cb.DIR})
        allowed = re.search(r'^ALLOWED = .*$', text, re.M).group(0)
        self.assertIn(r"^index\.md", allowed)
        self.assertIn(("index.md", cb.FILE), cb.SYNC)

    def test_skills_match_repo(self):
        base = os.path.join(REPO, "vps", "brain-skills")
        names = {n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n))}
        self.assertEqual(names, {rel.split("/")[1] for rel, _ in cb.SKILLS})


if __name__ == "__main__":
    unittest.main()
