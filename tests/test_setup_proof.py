import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROOF = REPO / "bench" / "setup_proof.py"
COMPILES = "test:\n\t@python3 -c \"import ast; ast.parse(open('app.py').read())\"\n"
IGNORES_THE_CODE = "test:\n\t@true\n"


class SetupProofTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def project(self, makefile, name="proj"):
        root = self.tmp / name
        root.mkdir()
        (root / "Makefile").write_text(makefile)
        (root / "app.py").write_text("x = 1\n")
        for args in (["init", "-q", "-b", "main"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "first"]):
            subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
        return root

    def run_proof(self, *args):
        p = subprocess.run([sys.executable, str(PROOF), *args], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def result(self, root):
        out = self.tmp / "result.json"
        code, text = self.run_proof("run", str(root), "--out", str(out))
        return code, text, json.loads(out.read_text())[root.name]

    def test_a_working_project_passes_and_both_controls_fail_as_they_must(self):
        code, text, arms = self.result(self.project(COMPILES))
        self.assertEqual(code, 0, text)
        self.assertEqual(arms["bare"]["verdict"], "verified")
        self.assertTrue(arms["bare"]["control_fails"])
        self.assertEqual(arms["bare"]["probe"], "blocked (app.py)")

    def test_a_probe_no_check_reads_is_reported_not_counted(self):
        arms = self.result(self.project(IGNORES_THE_CODE))[2]
        self.assertEqual(arms["bare"]["verdict"], "verified")
        self.assertEqual(arms["bare"]["probe"], "not reached")

    def test_the_real_project_is_left_untouched(self):
        root = self.project(COMPILES)
        self.result(root)
        self.assertEqual(subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout, "")
        self.assertFalse((root / ".majesty").exists())

    def test_the_deps_arm_exists_only_when_there_are_dependencies(self):
        root = self.project(COMPILES)
        self.assertEqual(list(self.result(root)[2]), ["bare"])
        (root / ".git" / "info" / "exclude").write_text("node_modules\n")
        (root / "node_modules").mkdir()
        self.assertEqual(sorted(self.result(root)[2]), ["bare", "deps"])

    def test_the_deps_arm_works_on_a_copy_so_the_project_stays_untouched(self):
        root = self.project("test:\n\t@test -d node_modules && touch node_modules/written\n")
        (root / ".git" / "info" / "exclude").write_text("node_modules\n")
        (root / "node_modules").mkdir()
        arms = self.result(root)[2]
        self.assertEqual(arms["deps"]["verdict"], "verified")
        self.assertEqual(list((root / "node_modules").iterdir()), [])

    def test_one_project_that_cannot_run_keeps_the_others_and_fails_the_run(self):
        root = self.project(COMPILES)
        out = self.tmp / "result.json"
        code, text = self.run_proof("run", str(root), str(self.tmp / "missing"), "--out", str(out))
        self.assertEqual(code, 1, text)
        self.assertIn("missing: could not run", text)
        self.assertEqual(list(json.loads(out.read_text())), ["proj"])

    def test_a_timeout_kills_what_the_tool_started(self):
        marker = f"3{os.getpid()}.5"
        script = self.tmp / "slow.py"
        script.write_text(f"import subprocess\nsubprocess.run(['sleep', '{marker}'])\n")
        spec = importlib.util.spec_from_file_location("setup_proof", PROOF)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.tool(script, self.tmp, dict(os.environ), 1), (None, "timed out"))
        found = subprocess.run(["pgrep", "-f", f"sleep {marker}"], capture_output=True, text=True).stdout
        self.assertEqual(found, "")

    def write_result(self, name, **changes):
        arm = {"checks": ["test", "forge-check"], "debt": [], "verdict": "verified", "control_fails": True,
               "probe": "blocked (app.py)"}
        path = self.tmp / name
        path.write_text(json.dumps({"p": {"bare": dict(arm, **changes)}}))
        return str(path)

    def test_compare_passes_when_nothing_regressed(self):
        code, out = self.run_proof("compare", self.write_result("a"), self.write_result("b", verdict="NOT verified"))
        self.assertEqual(code, 0, out)
        self.assertIn("verdict verified to NOT verified", out)

    def test_compare_catches_a_lost_check(self):
        code, out = self.run_proof("compare", self.write_result("a"), self.write_result("b", checks=["forge-check"]))
        self.assertEqual(code, 1, out)
        self.assertIn("lost checks test", out)

    def test_compare_catches_a_control_that_stopped_failing(self):
        code, out = self.run_proof("compare", self.write_result("a"), self.write_result("b", control_fails=False))
        self.assertEqual(code, 1, out)
        self.assertIn("control no longer fails", out)

    def test_compare_catches_a_probe_that_stopped_being_noticed(self):
        code, out = self.run_proof("compare", self.write_result("a"), self.write_result("b", probe="not reached"))
        self.assertEqual(code, 1, out)
        self.assertIn("probe now not reached", out)
