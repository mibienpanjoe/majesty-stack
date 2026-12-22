import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WARDEN = REPO / "scripts" / "warden"


class WardenTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@e.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", *c], cwd=self.root, check=True)
        self.env = dict(os.environ, PATH=f"{REPO / 'scripts'}:{os.environ['PATH']}", HOME=self._home())

    def _home(self) -> str:
        """A throwaway HOME, so the gate log a refusal writes is never the user's own."""
        self._home_tmp = tempfile.TemporaryDirectory()
        return self._home_tmp.name

    def tearDown(self):
        self._tmp.cleanup()
        self._home_tmp.cleanup()

    def warden(self, *args):
        p = subprocess.run([sys.executable, str(WARDEN), *args], cwd=self.root, capture_output=True, text=True,
                           env=self.env)
        return p.returncode, p.stdout

    def commit(self, *files):
        for name, data in files:
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        p = subprocess.run(["git", "commit", "-q", "-m", "x"], cwd=self.root, env=self.env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def test_hook_refuses_videos_and_screenshot_folders(self):
        # rule: warden.never-commit
        self.assertEqual(self.warden("init")[0], 0)
        self.assertEqual(self.warden("git-hook")[0], 0)
        code, out = self.commit(("demo.mp4", b"video"), ("docs/screenshots/a.png", b"png"), ("app.py", b"print(1)\n"))
        self.assertNotEqual(code, 0)
        self.assertIn("demo.mp4 (matches *.mp4)", out)
        self.assertIn("docs/screenshots/a.png (matches screenshots/)", out)
        self.assertIn("git restore --staged", out)

    def test_normal_files_and_brand_images_pass(self):
        self.warden("init")
        self.warden("git-hook")
        code, out = self.commit(("app.py", b"print(1)\n"), ("assets/brand/logo.png", b"png"))
        self.assertEqual(code, 0, out)

    def test_size_limit(self):
        (self.root / ".majesty").mkdir()
        (self.root / ".majesty" / "never-commit").write_text("max-size 1KB\n")
        self.warden("git-hook")
        code, out = self.commit(("big.bin", b"x" * 4096))
        self.assertNotEqual(code, 0)
        self.assertIn("big.bin", out)
        self.assertIn("over the", out)

    def test_defaults_apply_without_a_list(self):
        (self.root / "rec.mov").write_bytes(b"v")
        subprocess.run(["git", "add", "rec.mov"], cwd=self.root, check=True)
        code, out = self.warden("check")
        self.assertEqual(code, 1)
        self.assertIn("rec.mov", out)

    def test_foreign_pre_commit_hook_is_left_alone(self):
        hook = self.root / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho theirs\n")
        code, out = self.warden("git-hook")
        self.assertEqual(code, 1)
        self.assertIn("already exists", out)
        self.assertEqual(hook.read_text(), "#!/bin/sh\necho theirs\n")


if __name__ == "__main__":
    unittest.main()
