import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXCALIBUR = REPO / "scripts" / "excalibur"


def sh(cwd, *cmd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)


def load_excalibur():
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    loader = SourceFileLoader("excalibur_module", str(EXCALIBUR))
    module = module_from_spec(spec_from_loader("excalibur_module", loader))
    loader.exec_module(module)
    return module


class ExcaliburTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "proj"
        self.root.mkdir()
        sh(self.root, "git", "init", "-q", "-b", "main")
        sh(self.root, "git", "config", "user.email", "t@example.com")
        sh(self.root, "git", "config", "user.name", "t")
        (self.root / "app.txt").write_text("v1\n")
        (self.root / ".majesty").mkdir()
        self.set_verify("exit 0")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "init")

    def tearDown(self):
        getattr(self, "unlock", lambda: None)()
        self._tmp.cleanup()

    def set_verify(self, body):
        v = self.root / ".majesty" / "verify"
        v.write_text("#!/bin/sh\n" + body + "\n")
        v.chmod(0o755)

    def on_remote(self, owner, fork=False, login="me"):
        """An origin remote and a fake gh that logs each question, so ownership never reaches the network."""
        sh(self.root, "git", "remote", "add", "origin", "https://github.com/x/y.git")
        self.fake = Path(self._tmp.name) / "fakebin"
        self.fake.mkdir()
        gh = self.fake / "gh"
        gh.write_text(f'''#!/bin/sh
echo asked >> "$HOME/gh.log"
if [ -z "{login}" ]; then exit 1; fi
if [ "$1" = repo ]; then printf '{owner}\\t{str(fork).lower()}\\n'; exit 0; fi
echo "{login}"
''')
        gh.chmod(0o755)

    def gh_questions(self):
        log = Path(self._tmp.name) / "gh.log"
        return len(log.read_text().splitlines()) if log.exists() else 0

    def ignored(self, name):
        return subprocess.run(["git", "check-ignore", "-q", name], cwd=self.root).returncode == 0

    def ex(self, *args, stdin=None):
        env = dict(os.environ, HOME=self._tmp.name)
        if getattr(self, "fake", None):
            env["PATH"] = f"{self.fake}:{env['PATH']}"
        p = subprocess.run([sys.executable, str(EXCALIBUR), *args], cwd=self.root, input=stdin, env=env,
                           capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr

    def full_log(self):
        path = Path(self._tmp.name) / ".local" / "share" / "majesty" / "gate-events.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def gate_log(self):
        """What the hook decided. Runs of the gate are logged too, and run_log has those."""
        return [e for e in self.full_log() if e["event"] not in ("run", "skip")]

    def run_log(self):
        return [(e["event"], e["detail"]) for e in self.full_log() if e["event"] in ("run", "skip")]

    def hook(self, agent, event, session="s1", **extra):
        payload = dict({"session_id": session, "cwd": str(self.root)}, **extra)
        code, out, err = self.ex("hook", agent, event, stdin=json.dumps(payload))
        self.assertEqual(code, 0, err)
        return json.loads(out) if out.strip() else None

    # python bytecode left by an earlier state of the tree

    def test_stale_bytecode_cannot_pass_broken_work(self):
        (self.root / ".gitignore").write_text("__pycache__/\n")
        module = self.root / "mod.py"
        module.write_text("V = 1\n")
        self.set_verify('exec python3 -c "import mod, sys; sys.exit(0 if mod.V == 1 else 1)"')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "module")
        sh(self.root, sys.executable, "-c", "import mod")
        before = module.stat()
        module.write_text("V = 2\n")
        os.utime(module, ns=(before.st_atime_ns, before.st_mtime_ns))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED", out)

    def test_the_bytecode_cache_is_fresh_and_outside_the_project(self):
        seen = Path(self._tmp.name) / "cache-path"
        self.set_verify(f'printf %s "$PYTHONPYCACHEPREFIX" > {seen}')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "print the cache")
        self.assertEqual(self.ex("run")[0], 0)
        cache = Path(seen.read_text())
        self.assertTrue(cache.is_absolute())
        self.assertNotIn(str(self.root), str(cache))
        self.assertFalse(cache.exists())

    def test_a_cache_the_user_set_is_not_trusted_either(self):
        seen = Path(self._tmp.name) / "cache-path"
        self.set_verify(f'printf %s "$PYTHONPYCACHEPREFIX" > {seen}')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "print the cache")
        p = subprocess.run([sys.executable, str(EXCALIBUR), "run"], cwd=self.root, capture_output=True, text=True,
                           env={**os.environ, "PYTHONPYCACHEPREFIX": "/nonexistent/mine"})
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertNotEqual(seen.read_text(), "/nonexistent/mine")

    # a read-only .git, as inside Codex's sandbox

    def lock_objects(self):
        objects = self.root / ".git" / "objects"
        dirs = [objects, *[p for p in objects.rglob("*") if p.is_dir()]]
        for d in dirs:
            d.chmod(0o555)

        def unlock():
            for d in dirs:
                d.chmod(0o755)

        self.unlock = unlock
        return unlock

    def object_count(self):
        return sum(1 for p in (self.root / ".git" / "objects").rglob("*") if p.is_file())

    def test_evidence_from_a_read_only_git_holds_outside_it(self):
        (self.root / "app.txt").write_text("v2\n")
        unlock = self.lock_objects()
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        unlock()
        code, out, _ = self.ex("check")
        self.assertEqual(code, 0, out)

    def test_evidence_from_outside_holds_in_a_read_only_git(self):
        (self.root / "app.txt").write_text("v2\n")
        self.assertEqual(self.ex("run")[0], 0)
        self.lock_objects()
        code, out, _ = self.ex("check")
        self.assertEqual(code, 0, out)

    def test_an_edit_is_seen_in_a_read_only_git(self):
        (self.root / "app.txt").write_text("v2\n")
        self.lock_objects()
        self.assertEqual(self.ex("run")[0], 0)
        (self.root / "app.txt").write_text("v3\n")
        code, out, _ = self.ex("check")
        self.assertEqual(code, 1)
        self.assertIn("stale", out)

    def test_a_new_file_is_seen_in_a_read_only_git(self):
        self.lock_objects()
        self.assertEqual(self.ex("run")[0], 0)
        (self.root / "new.txt").write_text("x\n")
        self.assertEqual(self.ex("check")[0], 1)

    def test_a_tracked_edit_made_by_verify_is_seen_in_a_read_only_git(self):
        self.set_verify("echo changed > app.txt")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "verify edits")
        self.lock_objects()
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertIn("changed files while running", out)

    def test_fingerprinting_adds_nothing_to_the_repository(self):
        (self.root / "app.txt").write_text("v2\n")
        (self.root / "new.txt").write_text("x\n")
        before = self.object_count()
        self.assertEqual(self.ex("run")[0], 0)
        self.assertEqual(self.object_count(), before)

    # run / check

    def test_passing_run_is_verified_until_a_file_changes(self):
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("verified", out)
        self.assertEqual(self.ex("check")[0], 0)
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("check")
        self.assertEqual(code, 1)
        self.assertIn("stale", out)

    def test_a_folder_holding_only_state_does_not_switch_the_gate_on(self):
        (self.root / ".majesty" / "verify").unlink()
        (self.root / ".majesty" / "state").mkdir()
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.assertIsNone(self.hook("claude", "stop"))

    def test_exit_78_is_recorded_as_not_verified_and_does_not_block(self):
        self.hook("claude", "session-start")
        self.set_verify("echo 'NOT VERIFIED: tools not installed for lint'; exit 78")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.strip().splitlines()[-1], "excalibur: NOT verified (tools not installed for lint)")
        self.assertIn("waived", self.ex("check")[1])
        result = self.hook("claude", "stop")
        self.assertNotIn("decision", result)
        self.assertIn("NOT verified", result["systemMessage"])

    def test_project_with_no_checks_warns_without_asking_for_a_run(self):
        self.hook("claude", "session-start")
        (self.root / ".majesty" / "checks.json").write_text(
            json.dumps({"checks": [{"name": "forge-check", "command": "true"}]}))
        (self.root / "app.txt").write_text("v2\n")
        result = self.hook("claude", "stop")
        self.assertNotIn("decision", result)
        self.assertIn("no checks", result["systemMessage"])

    def commit_test_file(self, path="tests/test_app.py"):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("assert 1 == 1\nassert 2 == 2\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "add test")
        return f

    def test_passing_run_notes_an_existing_test_that_lost_lines(self):
        # rule: excalibur.tests-changed
        f = self.commit_test_file()
        f.write_text("assert 1 == 1\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        lines = out.strip().splitlines()
        self.assertIn("existing tests changed (tests/test_app.py -1)", lines[0])
        self.assertTrue(lines[-1].startswith("excalibur: verified"), out)
        evidence = json.loads((self.root / ".majesty" / "state" / "evidence.json").read_text())
        self.assertEqual(evidence["tests_changed"], ["tests/test_app.py"])

    def test_note_finds_test_files_by_name_outside_a_tests_folder(self):
        paths = ("src/slug.test.ts", "pkg/slug_test.go", "lib/test_slug.py")
        files = [self.commit_test_file(path) for path in paths]
        for f in files:
            f.unlink()
        _, out, _ = self.ex("run")
        for path in paths:
            self.assertIn(path, out)

    def test_no_note_for_added_tests_or_source_edits(self):
        f = self.commit_test_file()
        f.write_text("assert 1 == 1\nassert 2 == 2\nassert 3 == 3\n")
        (self.root / "tests" / "test_new.py").write_text("assert 4 == 4\n")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("existing tests changed", out)

    def test_a_branch_that_only_adds_tests_is_named(self):
        # rule: excalibur.tests-added
        f = self.commit_test_file("tests/test_app.py")
        f.write_text("def test_one():\n    assert 1\n" + "".join(f"def test_new_{i}():\n    assert {i}\n" for i in range(3)))
        (self.root / "web").mkdir()
        (self.root / "web" / "cart.test.ts").write_text("it('adds', () => {})\ntest(\"removes\", () => {})\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("this branch adds 6 tests and removes none (tests/test_app.py, web/cart.test.ts)", out)
        self.assertIn("Name in your report the existing test each new one could not join", out)
        self.assertTrue(out.strip().splitlines()[-1].startswith("excalibur: verified"), out)

    def test_no_growth_note_for_a_few_tests_or_when_some_are_removed(self):
        f = self.root / "tests" / "test_app.py"
        f.parent.mkdir(parents=True)
        f.write_text("def test_old():\n    assert 1\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "old test")
        f.write_text("".join(f"def test_case_{i}():\n    assert {i}\n" for i in range(4)))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("this branch adds", out)
        f.write_text("".join(f"def test_case_{i}():\n    assert {i}\n" for i in range(9)))
        code, out, _ = self.ex("run")
        self.assertNotIn("this branch adds", out)
        f.unlink()  # a deleted file's tests count as removed
        (self.root / "tests" / "test_other.py").write_text(
            "".join(f"def test_case_{i}():\n    assert {i}\n" for i in range(9)))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("this branch adds", out)

    def test_committing_verified_changes_keeps_evidence_fresh(self):
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "v2")
        code, out, _ = self.ex("check")
        self.assertEqual(code, 0, out)

    def test_gitignored_files_do_not_count(self):
        (self.root / ".gitignore").write_text("build/\n")
        self.ex("run")
        (self.root / "build").mkdir()
        (self.root / "build" / "out.bin").write_text("artifact")
        self.assertEqual(self.ex("check")[0], 0)

    def test_new_untracked_file_makes_evidence_stale(self):
        self.ex("run")
        (self.root / "new.txt").write_text("x")
        self.assertIn("stale", self.ex("check")[1])

    def test_removing_an_untracked_file_nothing_names_keeps_the_pass(self):
        # exception: excalibur.stale-pass/pruned-only
        (self.root / "public").mkdir()
        (self.root / "public" / "stray-copy.webp").write_text("img")
        self.set_verify("n=$(cat \"$HOME/runs\" 2>/dev/null || echo 0); echo $((n+1)) > \"$HOME/runs\"; exit 0")
        self.assertEqual(self.ex("run")[0], 0)
        (self.root / "public" / "stray-copy.webp").unlink()
        code, out, _ = self.ex("check")
        self.assertEqual(code, 0, out)
        self.assertIn("no file names were removed", out)
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("not run again", out)
        self.assertEqual((Path(self._tmp.name) / "runs").read_text().strip(), "1")

    def test_removing_an_untracked_file_checks_find_by_pattern_is_stale(self):
        # squire: checks find code, tests and config by convention, never by a name another file spells out
        for name in ("conftest.py", "test_extra.py", ".eslintrc"):
            (self.root / name).write_text("x")
            self.ex("run")
            (self.root / name).unlink()
            self.assertIn("stale", self.ex("check")[1], name)

    def test_removing_an_untracked_file_a_file_names_is_stale(self):
        (self.root / "logo.png").write_text("img")
        (self.root / "app.txt").write_text("shows logo.png\n")
        sh(self.root, "git", "commit", "-qam", "use logo")
        self.ex("run")
        (self.root / "logo.png").unlink()
        self.assertIn("stale", self.ex("check")[1])

    def test_removing_an_untracked_file_with_an_edit_is_stale(self):
        # rule: excalibur.stale-pass
        (self.root / "stray.png").write_text("x")
        self.ex("run")
        (self.root / "stray.png").unlink()
        (self.root / "app.txt").write_text("v2\n")
        self.assertIn("stale", self.ex("check")[1])

    def test_removing_an_untracked_file_with_an_edit_to_a_staged_file_is_stale(self):
        (self.root / "stray.png").write_text("x")
        (self.root / "staged.txt").write_text("a")
        sh(self.root, "git", "add", "staged.txt")
        self.ex("run")
        (self.root / "stray.png").unlink()
        (self.root / "staged.txt").write_text("b")
        self.assertIn("stale", self.ex("check")[1])

    def test_a_staged_file_deleted_since_does_not_hide_an_edit_to_another(self):
        (self.root / "stray.png").write_text("x")
        (self.root / "gone.txt").write_text("a")
        (self.root / "kept.txt").write_text("a")
        sh(self.root, "git", "add", "gone.txt", "kept.txt")
        (self.root / "gone.txt").unlink()
        self.ex("run")
        (self.root / "stray.png").unlink()
        (self.root / "kept.txt").write_text("b")
        self.assertIn("stale", self.ex("check")[1])

    def test_committing_then_removing_an_unnamed_image_keeps_the_pass(self):
        # squire: the usual ending, pass, commit the new work, then delete a stray copy
        (self.root / "stray.png").write_text("x")
        (self.root / "new.txt").write_text("work")
        self.ex("run")
        sh(self.root, "git", "add", "new.txt")
        sh(self.root, "git", "commit", "-qm", "work")
        (self.root / "stray.png").unlink()
        code, out, _ = self.ex("check")
        self.assertEqual(code, 0, out)

    def test_same_size_edit_in_the_same_second_with_a_removal_is_stale(self):
        for _ in range(5):  # racy stat: an edit that keeps size and mtime second must still count
            (self.root / "stray.png").write_text("x")
            self.ex("run")
            (self.root / "stray.png").unlink()
            (self.root / "app.txt").write_text("v9\n")
            self.assertIn("stale", self.ex("check")[1])
            (self.root / "app.txt").write_text("v1\n")

    def test_failing_run_prints_only_the_tail_and_is_failed(self):
        self.set_verify("i=0; while [ $i -lt 100 ]; do echo line$i; i=$((i+1)); done; exit 3")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("FAILED", out)
        self.assertIn("line99", out)
        self.assertNotIn("line10\n", out)  # only the last 40 lines are shown
        code, out, _ = self.ex("check")
        self.assertEqual(code, 1)
        self.assertIn("failed", out)

    def test_verify_that_changes_files_does_not_count(self):
        self.set_verify("echo changed >> app.txt")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("changed files", out)
        self.assertEqual(self.ex("check")[0], 1)

    def test_verify_that_only_creates_artifacts_still_counts(self):
        self.set_verify("mkdir -p build && echo artifact > build/out.bin")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("created 1 untracked file(s) (build/out.bin)", out)
        self.assertEqual(self.ex("check")[0], 0)

    def test_verify_that_edits_an_untracked_source_does_not_count(self):
        (self.root / "draft.txt").write_text("v1\n")
        self.set_verify("echo more >> draft.txt")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("changed files", out)

    def test_no_verify_command_is_reported(self):
        (self.root / ".majesty" / "verify").unlink()
        code, out, _ = self.ex("run")
        self.assertEqual(code, 2)
        self.assertIn("no verify command", out)

    def test_makefile_verify_target_is_used(self):
        (self.root / ".majesty" / "verify").unlink()
        (self.root / "Makefile").write_text("verify:\n\t@true\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("make verify", out)

    def test_state_folder_does_not_dirty_the_tree(self):
        self.ex("run")
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(status.stdout.strip(), "")

    # hooks

    def test_hook_does_nothing_without_majesty_folder(self):
        sh(self.root, "git", "rm", "-rq", ".majesty")
        sh(self.root, "git", "commit", "-q", "-m", "drop")
        (self.root / "app.txt").write_text("v2\n")
        self.assertIsNone(self.hook("claude", "session-start"))
        self.assertIsNone(self.hook("claude", "stop"))
        self.assertEqual(self.hook("cursor", "stop"), {})

    def test_session_without_changes_may_stop(self):
        # exception: excalibur.unverified/unchanged
        self.hook("claude", "session-start")
        self.assertIsNone(self.hook("claude", "stop"))

    def test_unverified_change_blocks_then_verified_change_passes(self):
        # rule: excalibur.unverified
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        out = self.hook("claude", "stop")
        self.assertEqual(out["decision"], "block")
        self.assertIn("excalibur run", out["reason"])
        self.ex("run")
        self.assertIsNone(self.hook("claude", "stop"))

    def test_blocks_are_bounded_then_the_user_is_told(self):
        # exception: excalibur.unverified/max-blocks
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        for _ in range(3):
            self.assertEqual(self.hook("claude", "stop")["decision"], "block")
        out = self.hook("claude", "stop")
        self.assertNotIn("decision", out)
        self.assertIn("NOT verified", out["systemMessage"])

    def test_waiver_is_reported_as_not_verified(self):
        # exception: excalibur.unverified/waived
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("waive", "no device available")
        out = self.hook("claude", "stop")
        self.assertIn("NOT verified (waived: no device available)", out["systemMessage"])

    def test_each_block_is_logged_with_its_project_and_agent(self):
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.hook("claude", "stop")
        events = self.gate_log()
        self.assertEqual([e["event"] for e in events], ["block"])
        self.assertEqual(set(events[0]), {"ts", "project", "agent", "event", "detail", "rule", "object"})
        self.assertEqual(events[0]["rule"], "excalibur.unverified")
        self.assertEqual((Path(events[0]["project"]).resolve(), events[0]["agent"]), (self.root.resolve(), "claude"))

    def test_a_waiver_is_logged_once_however_often_the_agent_stops(self):
        self.hook("codex", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("waive", "no device available")
        self.hook("codex", "stop")
        self.hook("codex", "stop")
        self.assertEqual([(e["event"], e["detail"]) for e in self.gate_log()], [("waived", "no device available")])
        self.assertEqual((self.gate_log()[0]["rule"], self.gate_log()[0]["exception"]), ("excalibur.unverified", "waived"))

    def test_giving_up_is_logged_once(self):
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        for _ in range(6):
            self.hook("claude", "stop")
        self.assertEqual([e["event"] for e in self.gate_log()], ["block", "block", "block", "gave-up"])

    def test_files_that_already_passed_are_not_checked_again(self):
        self.set_verify('echo ran >> "$HOME/ran.log"')
        ran = Path(self._tmp.name) / "ran.log"
        self.assertEqual(self.ex("run")[0], 0)
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0)
        self.assertIn("excalibur: verified", out)
        self.assertIn("not run again", out)
        self.assertEqual(ran.read_text().split(), ["ran"])
        self.assertEqual(self.ex("check")[0], 0)

    def test_an_edit_or_force_checks_again(self):
        self.set_verify('echo ran >> "$HOME/ran.log"')
        ran = Path(self._tmp.name) / "ran.log"
        self.ex("run")
        (self.root / "app.txt").write_text("v2\n")
        self.assertNotIn("not run again", self.ex("run")[1])
        self.assertNotIn("not run again", self.ex("run", "--force")[1])
        self.assertEqual(ran.read_text().split(), ["ran", "ran", "ran"])

    def test_a_failure_is_always_checked_again(self):
        self.set_verify('echo ran >> "$HOME/ran.log"; exit 1')
        self.ex("run")
        self.assertEqual(self.ex("run")[0], 1)
        self.assertEqual((Path(self._tmp.name) / "ran.log").read_text().split(), ["ran", "ran"])

    def test_a_changed_gate_kept_out_of_git_checks_again(self):
        (self.root / ".git" / "info" / "exclude").write_text(".majesty/\n")
        sh(self.root, "git", "rm", "-rq", "--cached", ".majesty")
        sh(self.root, "git", "commit", "-qm", "local gate")
        self.assertEqual(self.ex("run")[0], 0)
        self.set_verify("echo broken; exit 1")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)

    def test_a_skipped_run_still_names_changed_tests(self):
        (self.root / "test_app.py").write_text("assert 1\nassert 2\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-qm", "test")
        (self.root / "test_app.py").write_text("assert 1\n")
        self.ex("run")
        out = self.ex("run")[1]
        self.assertIn("not run again", out)
        self.assertIn("existing tests changed (test_app.py -1)", out)

    def test_each_run_is_logged_with_its_time_for_hoard(self):
        self.ex("run")
        self.ex("run")
        self.set_verify("exit 1")
        self.ex("run")
        self.assertEqual(self.run_log(), [("run", "verified"), ("skip", "unchanged"), ("run", "failed")])
        self.assertIn("seconds", self.full_log()[0])

    def test_a_verified_stop_logs_nothing(self):
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        self.hook("claude", "stop")
        self.assertEqual(self.gate_log(), [])

    def test_a_log_that_cannot_be_written_never_changes_the_gate(self):
        (Path(self._tmp.name) / ".local").write_text("not a folder")
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_a_gate_run_keeps_instruction_files_local_on_someone_elses_repository(self):
        self.on_remote("some-company")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.ignored("AGENTS.md") and self.ignored("CLAUDE.md"))
        self.assertIn("kept out of git", out)

    def test_a_session_start_does_it_too_and_prints_nothing_the_agent_would_parse(self):
        self.on_remote("some-company")
        self.assertIsNone(self.hook("claude", "session-start"))
        self.assertTrue(self.ignored("AGENTS.md"))

    def test_your_own_repository_is_left_alone(self):
        self.on_remote("me")
        self.ex("run")
        self.assertFalse(self.ignored("AGENTS.md"))

    def test_the_owner_is_only_asked_once(self):
        self.on_remote("some-company")
        self.ex("run")
        asked = self.gh_questions()
        self.ex("run")
        self.assertEqual(self.gh_questions(), asked)

    def test_an_owner_gh_cannot_confirm_changes_nothing_and_is_asked_again(self):
        self.on_remote("", login="")
        self.ex("run")
        self.assertFalse(self.ignored("AGENTS.md"))
        asked = self.gh_questions()
        self.ex("run")
        self.assertGreater(self.gh_questions(), asked)

    # a screen that changed must be looked at

    def shot(self, name="shot.png", width=1280, age=0):
        path = Path(self._tmp.name) / name
        path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + width.to_bytes(4, "big") + (800).to_bytes(4, "big"))
        if age:
            past = path.stat().st_mtime - age
            os.utime(path, (past, past))
        return str(path)

    def edit_screen(self, name="src/Page.tsx", text="export const Page = () => <h1>Hi</h1>\n"):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text)

    def test_a_changed_screen_blocks_the_stop_until_it_is_looked_at(self):
        # rule: excalibur.screen
        self.hook("claude", "session-start")
        self.edit_screen()
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0)
        self.assertIn("nobody looked at the screen", out)
        self.assertIn("src/Page.tsx", out)
        self.assertIn("excalibur: verified", out.splitlines()[-1])
        stop = self.hook("claude", "stop")
        self.assertEqual(stop["decision"], "block")
        self.assertIn("excalibur seen", stop["reason"])
        code, out, _ = self.ex("seen", self.shot())
        self.assertEqual(code, 0, out)
        self.assertIn("1 changed screen file(s), 1 screenshot(s), 1280 px wide", out)
        self.assertIn("no screenshot at phone size", out)
        self.assertIsNone(self.hook("claude", "stop"))
        self.assertNotIn("nobody looked", self.ex("run")[1])
        self.assertIn(("block", "screen not looked at"), [(e["event"], e["detail"]) for e in self.gate_log()])

    def merge_others_work(self, path, text):
        """Someone else pushes path to origin/main, and this session, on its own branch, merges it in."""
        remote, other = Path(self._tmp.name) / "remote.git", Path(self._tmp.name) / "other"
        sh(self.root, "git", "clone", "-q", "--bare", str(self.root), str(remote))
        sh(self.root, "git", "remote", "add", "origin", str(remote))
        sh(self.root, "git", "fetch", "-q", "origin")
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        sh(Path(self._tmp.name), "git", "clone", "-q", str(remote), str(other))
        (other / path).parent.mkdir(parents=True, exist_ok=True)
        (other / path).write_text(text)
        sh(other, "git", "add", "-A")
        sh(other, "git", "-c", "user.email=o@e.com", "-c", "user.name=o", "commit", "-q", "-m", "theirs")
        sh(other, "git", "push", "-q", "origin", "HEAD:main")
        self.hook("claude", "session-start")
        sh(self.root, "git", "fetch", "-q", "origin")
        sh(self.root, "git", "-c", "user.email=t@e.com", "-c", "user.name=t", "merge", "-q", "--no-edit", "origin/main")

    def test_screens_merged_in_from_the_default_branch_ask_for_no_look(self):
        # exception: excalibur.screen/not-yours
        # The screen rule named 51 web files that only differed because the branch carried others' work.
        self.merge_others_work("src/Banner.tsx", "export const Banner = () => <p>New</p>\n")
        (self.root / "app.txt").write_text("v2\n")  # the session's own edit, which is not a screen
        self.assertNotIn("nobody looked", self.ex("run")[1])
        self.assertIsNone(self.hook("claude", "stop"))
        self.edit_screen()
        self.ex("run")
        stop = self.hook("claude", "stop")
        self.assertEqual(stop["decision"], "block")
        self.assertIn("src/Page.tsx", stop["reason"])
        self.assertNotIn("Banner", stop["reason"])

    def test_on_the_default_branch_its_own_remote_excuses_nothing(self):
        self.merge_others_work("src/Banner.tsx", "export const Banner = () => <p>New</p>\n")
        sh(self.root, "git", "remote", "set-head", "origin", "main")
        sh(self.root, "git", "checkout", "-q", "main")
        sh(self.root, "git", "merge", "-q", "--ff-only", "origin/main")
        (self.root / "src" / "Banner.tsx").write_text("export const Banner = () => <p>Mine</p>\n")
        sh(self.root, "git", "-c", "user.email=t@e.com", "-c", "user.name=t", "commit", "-qam", "mine")
        self.hook("claude", "session-start", session="s9")
        (self.root / "src" / "Banner.tsx").write_text("export const Banner = () => <p>New</p>\n")
        self.ex("run")
        stop = self.hook("claude", "stop", session="s9")
        self.assertEqual(stop["decision"], "block")
        self.assertIn("Banner", stop["reason"])

    def say(self, text, session="s1"):
        """The stop hook as Claude fires it, with a transcript that ends on text."""
        t = Path(self._tmp.name) / f"t-{abs(hash(text))}.jsonl"
        rows = [{"type": "user", "message": {"content": "fix it"}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}]
        t.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return self.hook("claude", "stop", session=session, transcript_path=str(t))

    def test_a_verified_change_is_reported_with_the_gates_own_line(self):
        # rule: excalibur.line
        # A final answer that paraphrases the gate ("all tests pass") cannot be told from a claim with no run behind it.
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        out = self.say("Fixed it, all tests pass.")
        self.assertEqual(out["decision"], "block")
        self.assertIn("word for word", out["reason"])
        self.assertIsNone(self.say("Fixed it.\n\nexcalibur: verified (.majesty/verify, 0.1s)"))
        self.assertEqual(self.gate_log()[-1]["rule"], "excalibur.line")

    def test_the_line_is_not_asked_of_a_question_an_unknown_message_or_twice_more(self):
        # exception: excalibur.line/question
        # exception: excalibur.line/no-transcript
        # exception: excalibur.line/max-blocks
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        self.assertIsNone(self.say("Fixed. Should the banner stay?"))
        self.assertIsNone(self.hook("claude", "stop"))
        for _ in range(2):
            self.assertEqual(self.say("Done.")["decision"], "block")
        self.assertIn("does not give the gate's result line", self.say("Done.")["systemMessage"])

    def test_an_edit_after_the_look_asks_for_a_new_look(self):
        self.hook("claude", "session-start")
        self.edit_screen()
        self.ex("seen", self.shot())
        self.edit_screen(text="export const Page = () => <h1>Bye</h1>\n")
        self.ex("run")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_a_screenshot_older_than_the_last_edit_is_refused(self):
        self.edit_screen()
        code, out, _ = self.ex("seen", self.shot(age=3600))
        self.assertEqual(code, 1)
        self.assertIn("older than the last edit to src/Page.tsx", out)
        code, out, _ = self.ex("seen", str(self.root / "app.txt"))
        self.assertEqual(code, 1)
        self.assertIn("is not a screenshot", out)
        self.assertEqual(self.ex("seen")[0], 2)

    def test_a_screenshot_used_for_an_earlier_look_is_refused(self):
        self.edit_screen()
        shot = self.shot()
        self.assertEqual(self.ex("seen", shot)[0], 0)
        self.edit_screen(text="export const Page = () => <h1>Bye</h1>\n")
        os.utime(shot)  # touched, so it looks newer than the edit
        code, out, _ = self.ex("seen", shot)
        self.assertEqual(code, 1)
        self.assertIn("already recorded for an earlier look", out)
        self.assertEqual(self.ex("seen", self.shot("new.png", width=1300))[0], 0)

    def fake_browser(self, works=True):
        """A browser that writes a PNG as wide as --window-size asks, and logs its arguments."""
        browser = Path(self._tmp.name) / "fake-chrome"
        browser.write_text(f"""#!{sys.executable}
import sys, pathlib
args = sys.argv[1:]
open(pathlib.Path.home() / "browser.log", "a").write(" ".join(args) + "\\n")
if not {works}:
    sys.exit("cannot open display")
width = int(next(a for a in args if a.startswith("--window-size=")).split("=")[1].split(",")[0])
out = next(a for a in args if a.startswith("--screenshot=")).split("=", 1)[1]
open(out, "wb").write(b"\\x89PNG\\r\\n\\x1a\\n\\x00\\x00\\x00\\rIHDR" + width.to_bytes(4, "big") + (800).to_bytes(4, "big"))
""")
        browser.chmod(0o755)
        return str(browser)

    def test_the_gate_takes_the_screenshots_itself(self):
        self.hook("claude", "session-start")
        self.edit_screen("index.html", "<h1>Welcome</h1>\n")
        self.ex("run")
        self.assertIn("excalibur shot URL", self.hook("claude", "stop")["reason"])
        os.environ["EXCALIBUR_BROWSER"] = self.fake_browser()
        try:
            code, out, _ = self.ex("shot", "index.html")
        finally:
            del os.environ["EXCALIBUR_BROWSER"]
        self.assertEqual(code, 0, out)
        self.assertIn("390 px wide, 1280 px wide", out)
        self.assertNotIn("no screenshot at phone size", out)
        shots = sorted((self.root / ".majesty" / "state" / "shots").glob("*.png"))
        self.assertEqual(len(shots), 2)
        logged = (Path(self._tmp.name) / "browser.log").read_text()
        self.assertIn((self.root / "index.html").resolve().as_uri(), logged)
        self.assertIn("--user-data-dir=", logged)  # a throwaway profile, never the user's own
        self.assertIsNone(self.hook("claude", "stop"))
        self.assertEqual(self.ex("check")[0], 0)  # the shots live in the state folder, outside the evidence

    def test_a_browser_that_fails_or_a_missing_page_records_nothing(self):
        self.edit_screen("index.html", "<h1>Welcome</h1>\n")
        os.environ["EXCALIBUR_BROWSER"] = self.fake_browser(works=False)
        try:
            code, out, _ = self.ex("shot", "index.html")
            self.assertEqual(code, 1)
            self.assertIn("took no screenshot", out)
            self.assertIn("cannot open display", out)
            self.assertIn("neither a URL nor a file", self.ex("shot", "nope.html")[1])
        finally:
            del os.environ["EXCALIBUR_BROWSER"]
        self.assertFalse((self.root / ".majesty" / "state" / "seen.json").exists())
        os.environ["EXCALIBUR_BROWSER"] = str(Path(self._tmp.name) / "no-such-browser")
        try:
            self.assertIn("no headless Chrome", self.ex("shot", "index.html")[1])
        finally:
            del os.environ["EXCALIBUR_BROWSER"]

    def test_a_phone_size_screenshot_is_recognised(self):
        self.edit_screen("web/style.css", "h1 { color: red }\n")
        code, out, _ = self.ex("seen", self.shot(width=390), self.shot("wide.png"))
        self.assertEqual(code, 0)
        self.assertNotIn("no screenshot at phone size", out)
        self.edit_screen("web/style.css", "h1 { color: blue }\n")
        self.assertNotIn("no screenshot at phone size", self.ex("seen", self.shot("retina.png", width=1170), "--phone")[1])

    def test_a_screen_committed_during_the_session_still_needs_a_look(self):
        self.hook("claude", "session-start")
        self.edit_screen()
        self.ex("run")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "page")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")
        self.assertEqual(self.ex("seen", self.shot())[0], 0)
        self.assertIsNone(self.hook("claude", "stop"))

    def test_a_screen_already_edited_before_the_session_is_not_this_sessions_to_look_at(self):
        self.edit_screen()
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        self.assertIsNone(self.hook("claude", "stop"))

    def test_a_screen_that_cannot_be_opened_is_reported_and_blocks_only_until_said(self):
        # exception: excalibur.screen/waived
        self.hook("claude", "session-start")
        self.edit_screen()
        self.ex("run")
        code, out, _ = self.ex("seen", "--not", "no browser in this sandbox")
        self.assertEqual(code, 0)
        self.assertIn("NOT looked at (no browser in this sandbox)", out)
        self.assertIn("NOT looked at (no browser in this sandbox)", self.hook("claude", "stop")["systemMessage"])
        self.assertIn("NOT looked at (no browser in this sandbox)", self.ex("run")[1])

    def test_screen_blocks_are_bounded_and_tests_and_other_files_never_ask(self):
        # exception: excalibur.screen/max-blocks
        self.hook("claude", "session-start")
        self.edit_screen("src/Page.test.tsx")
        self.edit_screen("src/logic.ts", "export const n = 1\n")
        code, out, _ = self.ex("run")
        self.assertNotIn("looked", out)
        self.assertIsNone(self.hook("claude", "stop"))
        self.assertIn("nothing to look at", self.ex("seen", self.shot())[1])
        self.edit_screen()
        self.ex("run")
        for _ in range(3):
            self.assertEqual(self.hook("codex", "stop")["decision"], "block")
        self.assertIsNone(self.hook("codex", "stop"))
        self.assertIn("excalibur seen", self.hook("cursor", "stop", session="c1")["followup_message"])

    def test_an_app_screen_needs_a_look_too(self):
        # Compose screens reached a phone checked only by tests that find their text.
        self.hook("claude", "session-start")
        self.edit_screen("app/src/main/kotlin/ui/Home.kt",
                         "@Composable\nfun Home() { Text(\"grab\") }\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0)
        self.assertIn("nobody looked at the screen", out)
        reason = self.hook("claude", "stop")["reason"]
        self.assertIn("Roborazzi", reason)
        self.assertIn("adb exec-out screencap", reason)
        self.assertNotIn("excalibur shot URL", reason)  # a browser cannot open an app screen
        code, out, _ = self.ex("seen", self.shot(width=1080))
        self.assertEqual(code, 0, out)
        self.assertNotIn("no screenshot at phone size", out)  # a device screenshot is the phone, at any pixel width
        self.assertIsNone(self.hook("claude", "stop"))

    def test_app_files_that_draw_nothing_never_ask(self):
        from_disk = load_excalibur()
        root = Path(self._tmp.name) / "app"
        files = {
            "app/src/main/kotlin/Grab.kt": "class Grab { fun run() = 1 }\n",
            "app/src/main/kotlin/ui/Home.kt": "@Composable\nfun Home() {}\n",
            "app/src/test/kotlin/HomeTest.kt": "@Composable\nfun Fake() {}\n",
            "app/src/androidTest/kotlin/ui/Shot.kt": "@Composable\nfun Fake() {}\n",
            "ios/App/HomeView.swift": "import SwiftUI\nstruct HomeView: View { var body: some View { Text(\"x\") } }\n",
            "ios/App/Store.swift": "import Foundation\nfinal class Store {}\n",
            "ios/AppTests/HomeViewTests.swift": "import SwiftUI\n",
            "lib/home.dart": "class Home extends StatelessWidget {\n  Widget build(BuildContext c) => Text('x');\n}\n",
            "lib/api.dart": "Future<int> fetch() async => 1;\n",
            "test/home_test.dart": "class F extends StatelessWidget {}\n",
            "app/src/main/res/layout/home.xml": "<LinearLayout/>\n",
            "app/src/main/res/values-night/themes.xml": "<resources/>\n",
            "app/src/main/res/values/strings.xml": "<resources/>\n",
            "app/src/main/res/values/ids.xml": "<resources/>\n",
            "app/src/main/kotlin/testimonials/Wall.kt": "@Composable\nfun Wall() {}\n",
            "app/src/testDebug/kotlin/Shot.kt": "@Composable\nfun Fake() {}\n",
            "app/src/main/AndroidManifest.xml": "<manifest/>\n",
        }
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        screens = sorted(name for name in files if from_disk.is_screen(name, root))
        self.assertEqual(screens, ["app/src/main/kotlin/testimonials/Wall.kt",
                                   "app/src/main/kotlin/ui/Home.kt", "app/src/main/res/layout/home.xml",
                                   "app/src/main/res/values-night/themes.xml", "app/src/main/res/values/strings.xml",
                                   "ios/App/HomeView.swift", "lib/home.dart"])
        self.assertFalse(from_disk.is_screen("app/src/main/kotlin/ui/Home.kt"))  # no root, no reading
        self.assertTrue(from_disk.is_screen("src/Page.tsx"))

    def test_blocks_spent_on_the_checks_leave_the_screen_its_own_budget(self):
        self.hook("claude", "session-start")
        self.edit_screen()
        self.set_verify("exit 1")
        for _ in range(3):
            self.assertEqual(self.hook("claude", "stop")["decision"], "block")
        self.set_verify("exit 0")
        self.ex("run")
        stop = self.hook("claude", "stop")
        self.assertEqual(stop["decision"], "block")  # before, the screen gave up here without ever asking
        self.assertIn("nobody looked at the screen", stop["reason"])

    def test_each_check_is_timed_in_the_log(self):
        (self.root / ".majesty" / "checks.json").write_text(json.dumps(
            {"version": 1, "checks": [{"name": "quick", "command": "true"}, {"name": "slow", "command": "sleep 1"}]}))
        self.ex("run")
        run = [e for e in self.full_log() if e["event"] == "run"][-1]
        self.assertEqual(set(run["checks"]), {"quick", "slow"})
        self.assertGreaterEqual(run["checks"]["slow"], 1)

    # a merge conflict never passes

    def test_an_unresolved_conflict_fails_even_when_the_checks_pass(self):
        # rule: excalibur.conflict
        marked = "intro\n" + "<" * 7 + " HEAD\nours\n" + "=" * 7 + "\ntheirs\n" + ">" * 7 + " branch\n"
        (self.root / "README.md").write_text(marked)
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("unresolved merge conflict in 1 file(s) (README.md)", out)
        self.assertEqual(self.ex("check")[0], 1)
        sh(self.root, "git", "add", "README.md")
        sh(self.root, "git", "commit", "-q", "-m", "committed with the markers")
        self.assertIn("(README.md)", self.ex("run")[1])
        (self.root / "README.md").write_text("intro\nours\n")
        self.assertEqual(self.ex("run")[0], 0)

    def test_a_path_git_still_lists_as_unmerged_fails(self):
        sh(self.root, "git", "checkout", "-q", "-b", "side")
        (self.root / "app.txt").write_text("side\n")
        sh(self.root, "git", "commit", "-q", "-am", "side")
        sh(self.root, "git", "checkout", "-q", "main")
        (self.root / "app.txt").write_text("main\n")
        sh(self.root, "git", "commit", "-q", "-am", "main")
        subprocess.run(["git", "merge", "-q", "side"], cwd=self.root, capture_output=True)
        (self.root / "app.txt").write_text("resolved by hand, not added\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("(app.txt)", out)

    def test_evidence_recorded_before_the_check_cannot_cover_a_conflict(self):
        self.hook("claude", "session-start")
        (self.root / "README.md").write_text("<" * 7 + " HEAD\na\n" + "=" * 7 + "\nb\n" + ">" * 7 + " x\n")
        self.set_verify("exit 0")
        ev = self.root / ".majesty" / "state" / "evidence.json"
        self.assertEqual(self.ex("run")[0], 1)
        record = json.loads(ev.read_text())
        record.update(passed=True, exit_code=0)  # what an older gate wrote for these same files
        ev.write_text(json.dumps(record))
        self.assertIn("unresolved merge conflict", self.ex("check")[1])
        self.assertIn("unresolved merge conflict", self.ex("run")[1])
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_lines_that_only_look_like_markers_pass(self):
        (self.root / "notes.md").write_text("Title\n" + "=" * 7 + "\n\n" + "<" * 7 + " is how git marks a conflict\n")
        self.assertEqual(self.ex("run")[0], 0)
    # work pulled in during a session is not the session's own

    def side_branch(self, text="side\n", name="side", fetched=True):
        """A branch with one commit. fetched puts it on a remote branch, as a pull of merged work would."""
        sh(self.root, "git", "checkout", "-q", "-b", name)
        (self.root / "app.txt").write_text(text)
        sh(self.root, "git", "commit", "-q", "-am", name)
        sh(self.root, "git", "checkout", "-q", "main")
        if fetched:
            sh(self.root, "git", "update-ref", f"refs/remotes/origin/{name}", name)

    def test_a_fast_forward_pull_during_the_session_asks_for_nothing(self):
        # exception: excalibur.unverified/brought-in
        self.side_branch()
        self.hook("claude", "session-start")
        sh(self.root, "git", "merge", "-q", "--ff-only", "side")
        (self.root / ".git" / "info" / "exclude").write_text("tasks/\n")
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "todo.md").write_text("- [ ] review\n")  # ignored notes, like the user's tasks folder
        self.assertIsNone(self.hook("claude", "stop"))
        self.assertEqual(self.gate_log(), [])
        self.hook("claude", "session-end")
        self.assertEqual(self.gate_log(), [])

    def test_a_branch_switch_or_a_reset_asks_for_nothing(self):
        self.side_branch()
        self.hook("claude", "session-start")
        sh(self.root, "git", "checkout", "-q", "side")
        self.assertIsNone(self.hook("claude", "stop"))
        sh(self.root, "git", "reset", "-q", "--hard", "main")
        self.assertIsNone(self.hook("claude", "stop"))

    def test_an_edit_or_a_commit_after_the_pull_is_the_sessions_own(self):
        self.side_branch()
        self.hook("claude", "session-start")
        sh(self.root, "git", "merge", "-q", "--ff-only", "side")
        (self.root / "app.txt").write_text("mine\n")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")
        sh(self.root, "git", "commit", "-q", "-am", "mine")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_a_local_branch_nobody_else_holds_is_not_brought_in(self):
        self.side_branch(fetched=False)
        self.hook("claude", "session-start")
        sh(self.root, "git", "checkout", "-q", "side")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_the_stop_waits_for_a_run_already_going_and_never_counts_it(self):
        self.set_verify("sleep 4")
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        env = dict(os.environ, HOME=self._tmp.name)
        gate = subprocess.Popen([sys.executable, str(EXCALIBUR), "run"], cwd=self.root, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            marker = self.root / ".majesty" / "state" / "running.json"
            for _ in range(50):
                if marker.exists():
                    break
                import time
                time.sleep(0.1)
            self.assertIsNone(self.hook("claude", "stop"))  # it waited, and the run passed
        finally:
            gate.wait()
        self.assertFalse(marker.exists())
        self.assertNotIn("block", [e["event"] for e in self.gate_log()])

    def set_checks(self, *pairs):
        (self.root / ".majesty" / "verify").unlink(missing_ok=True)
        checks = []
        for item in pairs:
            if isinstance(item, dict):
                checks.append(item)
            else:
                checks.append({"name": item[0], "command": item[1]})
        (self.root / ".majesty" / "checks.json").write_text(json.dumps({"version": 1, "checks": checks}))

    def commit_checks(self, *pairs):
        self.set_checks(*pairs)
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "checks")

    def test_a_check_with_paths_runs_only_when_those_paths_changed(self):
        (self.root / ".gitignore").write_text("backend.log\nsite.log\nalways.log\n")
        self.commit_checks(
            {"name": "backend", "command": "echo ran >> backend.log", "paths": ["api/"]},
            {"name": "site", "command": "echo ran >> site.log", "paths": ["site/"]},
            ("always", "echo ran >> always.log"),
        )
        sh(self.root, "git", "checkout", "-q", "-b", "landing")
        (self.root / "site").mkdir()
        (self.root / "site" / "index.html").write_text("<p>hi</p>\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "landing")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("SKIPPED: backend (no changed file matches its paths)", out)
        self.assertFalse((self.root / "backend.log").exists())
        self.assertEqual((self.root / "site.log").read_text(), "ran\n")
        self.assertEqual((self.root / "always.log").read_text(), "ran\n")
        (self.root / "api").mkdir()
        (self.root / "api" / "main.py").write_text("x = 1\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / "backend.log").read_text(), "ran\n")
        self.assertIn("SKIPPED: site (its files are the ones that passed at", out)
        self.assertEqual((self.root / "site.log").read_text(), "ran\n")
        self.assertEqual((self.root / "always.log").read_text(), "ran\nran\n")

    def reuse_project(self, command="echo ran >> api.log"):
        (self.root / ".gitignore").write_text("api.log\nsite.log\n")
        self.commit_checks({"name": "api", "command": command, "paths": ["api/"]},
                           {"name": "site", "command": "echo ran >> site.log", "paths": ["site/"]})
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        for d in ("api", "site"):
            (self.root / d).mkdir()
            (self.root / d / "a.txt").write_text("1\n")

    def test_a_check_whose_files_passed_is_not_run_again_after_another_edit(self):
        self.reuse_project()
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        (self.root / "site" / "a.txt").write_text("2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("SKIPPED: api (its files are the ones that passed at", out)
        self.assertEqual((self.root / "api.log").read_text(), "ran\n")
        self.assertEqual((self.root / "site.log").read_text(), "ran\nran\n")
        (self.root / "api" / "b.txt").write_text("new\n")  # a new untracked file is one of its files too
        code, out, _ = self.ex("run")
        self.assertEqual((self.root / "api.log").read_text(), "ran\nran\n")
        (self.root / "api" / "b.txt").unlink()
        (self.root / "site" / "a.txt").write_text("3\n")
        code, out, _ = self.ex("run", "--force")
        self.assertEqual((self.root / "api.log").read_text(), "ran\nran\nran\n")

    def test_a_reused_pass_needs_the_same_command_and_gate(self):
        self.reuse_project()
        self.ex("run")
        self.set_checks({"name": "api", "command": "echo ran >> api.log; true", "paths": ["api/"]},
                        {"name": "site", "command": "echo ran >> site.log", "paths": ["site/"]})
        (self.root / "site" / "a.txt").write_text("2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / "api.log").read_text(), "ran\nran\n")

    def test_a_forced_run_that_fails_forgets_the_pass(self):
        self.reuse_project("echo ran >> api.log; test ! -f flag")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        (self.root / "flag").write_text("")  # outside its paths, as a flaky check's cause would be
        code, out, _ = self.ex("run", "--force")
        self.assertEqual(code, 1, out)
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertNotIn("SKIPPED: api", out)

    def test_a_failing_check_is_not_remembered(self):
        self.reuse_project("echo ran >> api.log; exit 1")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        (self.root / "site" / "a.txt").write_text("2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertEqual((self.root / "api.log").read_text(), "ran\nran\n")

    LINT = "for f in bad*.txt; do [ -f \"$f\" ] && echo \"$f:1: error E1\" && fail=1; done; exit ${fail:-0}"

    def test_errors_the_base_commit_already_had_do_not_fail_a_branch(self):
        # exception: excalibur.new-errors/inherited
        # Lint failed in develop's own file on every branch, and each run was waived by hand.
        (self.root / "bad1.txt").write_text("x\n")
        self.commit_checks(("unit", "true"), ("lint", self.LINT))
        code, out, _ = self.ex("run")  # on main, clean: the failure is recorded for this commit
        self.assertEqual(code, 1, out)
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("excalibur: verified, failing as on the branch's base in lint", out)
        (self.root / "bad2.txt").write_text("x\n")  # an error of the branch's own
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint", out)

    def test_a_worktree_missing_a_tool_keeps_what_another_recorded_for_the_commit(self):
        (self.root / "bad1.txt").write_text("x\n")
        (self.root / ".gitignore").write_text(".notool\n")
        self.commit_checks(("unit", "true"), ("lint", "[ -f .notool ] && exit 127; " + self.LINT))
        self.assertEqual(self.ex("run")[0], 1)  # main records lint's errors for this commit
        bare = self.worktree("bare")
        (bare / ".notool").write_text("")
        self.assertIn("MISSING: lint", self.ex_in(bare, "run")[1])
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("failing as on the branch's base in lint", out)

    def test_failures_recorded_without_the_env_files_are_not_inherited_with_them(self):
        (self.root / ".gitignore").write_text("*.log\n")
        self.commit_checks(("unit", "true"),
                           ("lint", "if [ ! -f .env ] || [ -f broken.txt ]; then echo 'x:1: error E1'; exit 1; fi"))
        (self.root / ".env").write_text("A=1\n")
        noenv = self.worktree("noenv")
        self.assertEqual(self.ex_in(noenv, "run")[0], 1)            # fails only for want of .env, and is recorded
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "broken.txt").write_text("x\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint", out)

    def test_many_passes_in_one_worktree_keep_another_worktree_s_path_scoped_pass(self):
        (self.root / ".gitignore").write_text("*.log\n")
        self.commit_checks({"name": "api", "command": "echo ran >> api.log", "paths": ["api/"]})
        (self.root / "api").mkdir()
        (self.root / "api" / "a.py").write_text("mine\n")
        self.ex("run")
        busy = self.worktree("busy")
        (busy / "api").mkdir()
        for i in range(9):
            (busy / "api" / "a.py").write_text(f"{i}\n")
            self.ex_in(busy, "run")
        (self.root / "app.txt").write_text("v2\n")
        self.assertIn("SKIPPED: api (its files are the ones that passed", self.ex("run")[1])

    def test_an_edit_to_env_on_a_branch_keeps_the_base_s_errors_inherited(self):
        (self.root / ".env").write_text("A=1\n")
        (self.root / "bad1.txt").write_text("x\n")
        self.commit_checks(("unit", "true"), ("lint", self.LINT))
        self.assertEqual(self.ex("run")[0], 1)
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / ".env").write_text("A=1\nB=2\n")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("failing as on the branch's base in lint", out)

    def test_a_failure_record_from_before_sharing_still_counts(self):
        (self.root / "bad1.txt").write_text("x\n")
        self.commit_checks(("unit", "true"), ("lint", self.LINT))
        self.assertEqual(self.ex("run")[0], 1)
        shared = self.root / ".git" / "majesty" / "commit-failures.json"
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, capture_output=True, text=True).stdout.strip()
        (self.root / ".majesty" / "state" / "commit-failures.json").write_text(
            json.dumps({head: next(v for k, v in json.loads(shared.read_text()).items() if k.startswith(head))}))
        shared.unlink()
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("failing as on the branch's base in lint", out)

    def test_this_checkout_s_own_record_wins_over_one_with_more_env_files(self):
        (self.root / ".gitignore").write_text(".env\n")
        self.commit_checks(("unit", "true"), ("lint", "[ -f .env ] || { echo 'x:1: error E1'; exit 1; }"))
        self.assertEqual(self.ex("run")[0], 1)                      # no .env here: lint's error is recorded
        withenv = self.worktree("withenv")
        (withenv / ".env").write_text("A=1\n")
        self.assertEqual(self.ex_in(withenv, "run")[0], 0)          # the same commit passes with a .env
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("failing as on the branch's base in lint", out)

    def test_a_check_this_checkout_passed_on_the_base_is_not_inherited_from_another(self):
        (self.root / ".gitignore").write_text(".env\n")
        self.commit_checks(("unit", "true"), ("lint", "if [ -f .env ] || [ -f bad.txt ]; then echo 'x:1: error E1'; exit 1; fi"))
        self.assertEqual(self.ex("run")[0], 0)                      # no .env here: lint passes
        withenv = self.worktree("withenv")
        (withenv / ".env").write_text("A=1\n")
        self.assertEqual(self.ex_in(withenv, "run")[0], 1)          # the same commit fails with a .env
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "bad.txt").write_text("x\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint", out)

    def test_with_no_run_recorded_on_the_base_a_failure_stays_a_failure(self):
        (self.root / "bad1.txt").write_text("x\n")
        self.commit_checks(("unit", "true"), ("lint", self.LINT))
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertNotIn("recorded on", out)

    def test_a_check_whose_script_is_only_on_another_branch_is_skipped(self):
        # exception: excalibur.new-errors/elsewhere-only
        # checks.json is local, so a check added with its script on one branch reached every branch.
        self.commit_checks(("always", "true"))
        sh(self.root, "git", "checkout", "-q", "-b", "tracker")
        (self.root / "scripts").mkdir()
        (self.root / "scripts" / "check-tracker.sh").write_text("#!/bin/sh\nexit 0\n")
        os.chmod(self.root / "scripts" / "check-tracker.sh", 0o755)
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "tracker check")
        sh(self.root, "git", "checkout", "-q", "main")
        sh(self.root, "git", "checkout", "-q", "-b", "catalogue")
        self.set_checks(("always", "true"), ("tracker", "scripts/check-tracker.sh"),
                        ("gone", "scripts/never-existed.sh"))
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertIn("SKIPPED: tracker (scripts/check-tracker.sh is on another branch, not this one)", out)
        self.assertIn("MISSING: gone", out)  # a script on no branch at all still blocks
        self.assertNotEqual(code, 0, out)
        self.set_checks(("always", "true"), ("tracker", "scripts/check-tracker.sh"))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        sh(self.root, "git", "checkout", "-q", "tracker")
        sh(self.root, "git", "rm", "-q", "scripts/check-tracker.sh")
        sh(self.root, "git", "commit", "-q", "-m", "drop the tracker check")
        sh(self.root, "git", "checkout", "-q", "catalogue")
        (self.root / "app.txt").write_text("v3\n")
        code, out, _ = self.ex("run")
        self.assertIn("MISSING: tracker", out)  # deleted everywhere, so its history alone does not excuse it

    def test_force_and_an_empty_change_set_run_every_path_scoped_check(self):
        (self.root / ".gitignore").write_text("backend.log\nalways.log\n")
        self.commit_checks(
            {"name": "backend", "command": "echo ran >> backend.log", "paths": ["api/"]},
            ("always", "echo ran >> always.log"),
        )
        code, out, _ = self.ex("run")  # on main, nothing changed since the base
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / "backend.log").read_text(), "ran\n")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("SKIPPED: backend (no changed file matches its paths)", out)
        self.assertEqual((self.root / "backend.log").read_text(), "ran\n")
        self.assertEqual((self.root / "always.log").read_text(), "ran\nran\n")
        code, out, _ = self.ex("run", "--force")
        self.assertEqual(code, 0, out)
        self.assertNotIn("SKIPPED: backend", out)
        self.assertEqual((self.root / "backend.log").read_text(), "ran\nran\n")

    def test_a_slow_check_is_not_started_after_another_failed(self):
        self.set_checks(("lint", "test -f ok.txt"), ("test", "echo ran >> runs.log"), ("quick", "echo q >> quick.log"))
        state = self.root / ".git" / "majesty"
        (self.root / ".gitignore").write_text("runs.log\nquick.log\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)                                    # nothing known about durations yet: all ran
        self.assertEqual((self.root / "runs.log").read_text(), "ran\n")
        (state / "check-seconds.json").write_text(json.dumps({"lint": 0.1, "test": 400.0, "quick": 1.0}))
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("SKIPPED: test (a check failed before it, and test took 400s last time", out)
        self.assertEqual((self.root / "runs.log").read_text(), "ran\n")
        self.assertEqual((self.root / "quick.log").read_text(), "q\nq\n")   # a fast check still reports
        (self.root / "ok.txt").write_text("")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.root / "runs.log").read_text(), "ran\nran\n")
        self.assertLess(json.loads((state / "check-seconds.json").read_text())["test"], 60)

    def test_the_setup_check_runs_first_so_its_failure_costs_no_test_run(self):
        self.set_checks(("test", "echo ran >> runs.log"), ("forge-check", "test -f ok.txt"))
        (self.root / ".gitignore").write_text("runs.log\n")
        state = self.root / ".git" / "majesty"
        state.mkdir(exist_ok=True)
        (state / "check-seconds.json").write_text(json.dumps({"test": 400.0, "forge-check": 0.3}))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("SKIPPED: test (a check failed before it", out)
        self.assertFalse((self.root / "runs.log").exists())

    def test_a_second_run_waits_for_the_first_and_does_not_run_twice(self):
        self.set_verify("echo run >> runs.log; sleep 2")
        (self.root / ".gitignore").write_text("runs.log\n")
        (self.root / "app.txt").write_text("v2\n")
        env = dict(os.environ, HOME=self._tmp.name)
        first = subprocess.Popen([sys.executable, str(EXCALIBUR), "run"], cwd=self.root, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            marker = self.root / ".majesty" / "state" / "running.json"
            import time
            for _ in range(100):
                if marker.exists():
                    break
                time.sleep(0.05)
            code, out, _ = self.ex("run")
        finally:
            first.wait()
        self.assertEqual(code, 0, out)
        self.assertIn("another run of the gate started", out)
        self.assertIn("not run again", out)
        self.assertEqual((self.root / "runs.log").read_text(), "run\n")

    def test_a_second_run_reports_the_failure_of_the_first_on_the_same_files(self):
        self.set_verify("echo run >> runs.log; sleep 2; echo boom; exit 1")
        (self.root / ".gitignore").write_text("runs.log\n")
        env = dict(os.environ, HOME=self._tmp.name)
        first = subprocess.Popen([sys.executable, str(EXCALIBUR), "run"], cwd=self.root, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            marker = self.root / ".majesty" / "state" / "running.json"
            import time
            for _ in range(100):
                if marker.exists():
                    break
                time.sleep(0.05)
            code, out, _ = self.ex("run")
        finally:
            first.wait()
        self.assertEqual(code, 1)
        self.assertIn("boom", out)
        self.assertIn("result of the run that just finished", out)
        self.assertEqual((self.root / "runs.log").read_text(), "run\n")

    def test_a_pass_only_counts_for_the_env_files_it_ran_with(self):
        (self.root / ".gitignore").write_text(".env\n")
        (self.root / ".env").write_text("LIVE=1\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "ignore env")
        self.set_verify("grep -q LIVE=0 .env")
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.assertEqual(self.ex("run")[0], 1)
        (self.root / ".env").write_text("LIVE=0\n")                  # switch the hard part off, pass, switch it back
        self.assertEqual(self.ex("run")[0], 0)
        (self.root / ".env").write_text("LIVE=1\n")
        code, out, _ = self.ex("check")
        self.assertIn(".env changed after the last run", out)
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")
        self.assertEqual(self.ex("run")[0], 1)                       # and the pass is not remembered for this env
        (self.root / ".env").write_text("LIVE=0\n")
        self.assertIn("not run again", self.ex("run")[1])

    def test_an_env_file_changed_during_the_run_voids_it(self):
        (self.root / ".gitignore").write_text(".env\n")
        (self.root / ".env").write_text("A=1\n")
        self.set_verify("echo A=2 > .env")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn(".env changed while the checks ran", out)

    def test_a_check_that_changes_its_answer_on_the_same_files_is_called_flaky(self):
        self.set_checks(("unit", "true"), ("live", "test -f \"$HOME/up\""))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertNotIn("different result", out)
        (Path(self._tmp.name) / "up").write_text("")
        code, out, _ = self.ex("run", "--force")
        self.assertEqual(code, 0, out)
        self.assertIn("note, live gave a different result than in the last run, on the same files", out)
        self.assertIn(("flaky", "live"), [(e["event"], e["detail"]) for e in self.full_log()])
        (self.root / "app.txt").write_text("v2\n")
        (Path(self._tmp.name) / "up").unlink()
        self.assertNotIn("different result", self.ex("run")[1])       # other files: a real failure, not a flake

    def test_a_session_is_not_sent_to_verify_what_changed_before_its_turn(self):
        self.hook("cursor", "session-start", session="mine")
        (self.root / "app.txt").write_text("someone else, while this session was idle\n")
        self.assertEqual(self.hook("cursor", "prompt", session="mine"), {"continue": True})
        self.assertEqual(self.hook("cursor", "stop", session="mine"), {})   # a question was answered, no file moved
        self.assertNotIn("block", [e["event"] for e in self.gate_log()])
        self.hook("cursor", "prompt", session="mine")
        (self.root / "app.txt").write_text("this session, this turn\n")
        self.assertIn("excalibur run", self.hook("cursor", "stop", session="mine")["followup_message"])
        self.hook("cursor", "prompt", session="mine")       # the block comes back as a prompt, or the user replies
        self.assertIn("excalibur run", self.hook("cursor", "stop", session="mine")["followup_message"])
        self.ex("run")
        self.assertEqual(self.hook("cursor", "stop", session="mine"), {})
        (self.root / "app.txt").write_text("someone else again\n")
        self.hook("cursor", "prompt", session="mine")
        self.assertEqual(self.hook("cursor", "stop", session="mine"), {})

    def test_the_prompt_hook_says_nothing_to_claude_and_codex(self):
        for agent in ("claude", "codex"):
            self.assertIsNone(self.hook(agent, "prompt", session=agent))
            (self.root / "app.txt").write_text(f"{agent}\n")
            self.assertEqual(self.hook(agent, "stop", session=agent)["decision"], "block")

    def test_an_env_file_changed_during_the_turn_is_a_change(self):
        (self.root / ".gitignore").write_text(".env\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "ignore env")
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        self.hook("claude", "prompt")
        self.assertIsNone(self.hook("claude", "stop"))
        (self.root / ".env").write_text("LIVE=0\n")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_a_claude_hook_run_by_cursor_does_nothing(self):
        self.hook("cursor", "session-start", session="c1")
        (self.root / "app.txt").write_text("v2\n")
        self.assertIsNone(self.hook("claude", "stop", session="c1", cursor_version="2.1"))
        self.assertIsNone(self.hook("claude", "stop", session="c1", transcript_path="/home/x/.cursor/projects/p/t.jsonl"))
        self.assertEqual([e["agent"] for e in self.gate_log()], [])
        self.assertIn("followup_message", self.hook("cursor", "stop", session="c1"))

    def test_a_failed_check_keeps_its_whole_output_and_names_the_failing_test(self):
        noise = "; ".join(f"echo line {i}" for i in range(80))
        self.set_checks(("lint", "true"),
                        ("test", f"echo 'FAILED tests/test_live.py::test_deadline - assert 1 == 2'; {noise}; exit 1"))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1)
        self.assertIn("FAILED tests/test_live.py::test_deadline", out)       # 80 lines further up, still shown
        self.assertIn("FAILED: test (exit 1)", out)
        log = self.root / ".majesty" / "state" / "logs" / "test.log"
        self.assertIn("  full output: .majesty/state/logs/test.log", out)
        self.assertIn("line 0", log.read_text())
        self.assertIn("line 79", log.read_text())
        self.assertTrue(self.ignored(".majesty/state/logs/test.log"))

    def test_each_verdict_survives_when_two_checks_fail_at_length(self):
        noise = "; ".join(f"echo {i}" for i in range(60))
        self.set_checks(("one", f"{noise}; exit 1"), ("two", f"{noise}; exit 2"))
        out = self.ex("run")[1]
        for line in ("FAILED: one (exit 1)", "FAILED: two (exit 2)", "logs/one.log", "logs/two.log"):
            self.assertIn(line, out)

    def test_a_failed_verify_script_keeps_its_whole_output(self):
        self.set_verify("echo 'FAILED tests/test_a.py::test_x'; " + "; ".join(f"echo {i}" for i in range(80)) + "; exit 1")
        out = self.ex("run")[1]
        self.assertIn("FAILED tests/test_a.py::test_x", out)
        self.assertIn("logs/verify.log", out)

    def start_run(self):
        env = dict(os.environ, HOME=self._tmp.name)
        proc = subprocess.Popen([sys.executable, str(EXCALIBUR), "run"], cwd=self.root, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        marker = self.root / ".majesty" / "state" / "running.json"
        import time
        for _ in range(200):
            if marker.exists() and "check" in marker.read_text():
                return proc, json.loads(marker.read_text())
            time.sleep(0.05)
        self.fail("the run never started its check")

    def test_stopping_a_run_stops_its_check(self):
        self.set_checks(("slow", "sleep 30"))
        (self.root / "app.txt").write_text("v2\n")
        proc, run = self.start_run()
        proc.terminate()
        err = proc.communicate(timeout=10)[1]
        self.assertEqual(proc.returncode, 130)
        self.assertIn("no result recorded", err)
        self.assertNotIn("Traceback", err)
        import time
        time.sleep(0.3)
        with self.assertRaises(OSError):
            os.killpg(run["check"], 0)                      # the sleep is gone
        self.assertFalse((self.root / ".majesty" / "state" / "running.json").exists())

    def test_the_tests_a_killed_run_left_behind_are_stopped(self):
        self.set_checks(("slow", "sleep 30"))
        (self.root / "app.txt").write_text("v2\n")
        proc, run = self.start_run()
        proc.kill()                                          # SIGKILL: it cannot clean up
        proc.communicate()
        os.killpg(run["check"], 0)                           # the orphan is still running
        self.set_checks(("quick", "true"))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("stopped the tests a killed run left behind", out)
        import time
        time.sleep(0.3)
        with self.assertRaises(OSError):
            os.killpg(run["check"], 0)

    def test_a_run_on_files_that_changed_since_is_stopped_not_waited_for(self):
        self.set_checks(("slow", "sleep 30"))
        (self.root / "app.txt").write_text("v2\n")
        proc, run = self.start_run()
        try:
            (self.root / "app.txt").write_text("v3\n")
            self.set_checks(("quick", "true"))
            import time
            began = time.time()
            code, out, _ = self.ex("run")
            self.assertLess(time.time() - began, 15)
        finally:
            proc.kill()
            proc.communicate()
        self.assertEqual(code, 0, out)
        self.assertIn("on files that have changed since", out)

    def test_worktrees_of_one_repository_take_turns_at_the_gate(self):
        self.set_checks(("slow", "sleep 2; echo done >> \"$HOME/order.log\""))
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "checks")
        other = Path(self._tmp.name) / "other"
        sh(self.root, "git", "worktree", "add", "-q", "-b", "side", str(other))
        (self.root / "app.txt").write_text("v2\n")
        proc, _ = self.start_run()
        try:
            env = dict(os.environ, HOME=self._tmp.name)
            (other / "app.txt").write_text("v9\n")
            second = subprocess.run([sys.executable, str(EXCALIBUR), "run"], cwd=other, env=env, capture_output=True,
                                    text=True, timeout=60)
        finally:
            proc.communicate()
        self.assertIn("in another worktree of this repository", second.stdout)
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertEqual((Path(self._tmp.name) / "order.log").read_text(), "done\ndone\n")
        self.assertFalse((self.root / ".git" / "majesty-gate.json").exists())

    def test_a_marker_left_by_a_dead_run_is_ignored(self):
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        (self.root / ".majesty" / "state" / "running.json").write_text(json.dumps({"pid": 999999, "fingerprint": "x"}))
        self.assertIn("excalibur run", self.hook("claude", "stop")["reason"])

    def test_a_local_merge_makes_a_tree_nobody_checked(self):
        self.side_branch()
        (self.root / "other.txt").write_text("main\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "main moves")
        self.hook("claude", "session-start")
        sh(self.root, "git", "merge", "-q", "--no-edit", "side")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_an_agent_commit_followed_by_a_pull_is_still_its_own(self):
        self.side_branch()
        self.hook("claude", "session-start")
        sh(self.root, "git", "checkout", "-q", "-b", "mine")
        (self.root / "other.txt").write_text("mine\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "mine")
        sh(self.root, "git", "checkout", "-q", "main")
        sh(self.root, "git", "merge", "-q", "--ff-only", "mine")
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    # a tree that already passed is not checked again

    def counting_verify(self):
        self.set_verify('echo ran >> "$HOME/runs.log"')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "count runs")

    def runs(self):
        log = Path(self._tmp.name) / "runs.log"
        return len(log.read_text().splitlines()) if log.exists() else 0

    def test_switching_back_to_a_branch_that_passed_runs_nothing(self):
        self.counting_verify()
        self.assertEqual(self.ex("run")[0], 0)
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "app.txt").write_text("v2\n")
        sh(self.root, "git", "commit", "-q", "-am", "v2")
        self.assertEqual(self.ex("run")[0], 0)
        self.assertEqual(self.runs(), 2)
        sh(self.root, "git", "checkout", "-q", "main")
        self.assertEqual(self.ex("check")[1].split(" (")[0], "excalibur: verified")
        self.hook("claude", "session-start", session="s9")
        (self.root / "app.txt").write_text("v3\n")
        (self.root / "app.txt").write_text("v1\n")  # an edit undone
        self.assertIsNone(self.hook("claude", "stop", session="s9"))
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0)
        self.assertIn("these exact files passed at", out)
        self.assertEqual(self.runs(), 2)
        self.assertIn(("skip", "remembered"), self.run_log())
        sh(self.root, "git", "checkout", "-q", "work")
        self.ex("run")
        self.assertEqual(self.runs(), 2)

    def test_a_changed_gate_or_force_forgets_the_remembered_trees(self):
        self.counting_verify()
        self.ex("run")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v1\n")
        self.ex("run", "--force")
        self.assertEqual(self.runs(), 3)
        (self.root / "app.txt").write_text("v2\n")
        self.set_verify('echo ran >> "$HOME/runs.log"; exit 0')
        self.assertEqual(self.ex("check")[1].split(" (")[0], "excalibur: stale")
        self.ex("run")
        self.assertEqual(self.runs(), 4)

    def test_a_tree_that_failed_is_never_remembered_as_passed(self):
        self.set_verify("exit 1")
        self.ex("run")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v1\n")
        self.assertEqual(self.ex("check")[0], 1)
        self.assertNotIn("not run again", self.ex("run")[1])

    def worktree(self, name, *branch):
        tree = Path(self._tmp.name) / name
        sh(self.root, "git", "worktree", "add", "-q", *(("-b", branch[0]) if branch else ("--detach",)), str(tree))
        return tree

    def ex_in(self, where, *args):
        p = subprocess.run([sys.executable, str(EXCALIBUR), *args], cwd=where, env=dict(os.environ, HOME=self._tmp.name),
                           capture_output=True, text=True)
        return p.returncode, p.stdout

    def test_a_tree_that_passed_in_one_worktree_passes_in_another_without_a_run(self):
        self.counting_verify()
        self.assertEqual(self.ex("run")[0], 0)
        self.assertEqual(self.runs(), 1)
        other = self.worktree("other")
        code, out = self.ex_in(other, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("not run again", out)
        self.assertEqual(self.runs(), 1)
        (other / "app.txt").write_text("v9\n")                    # a tree nobody proved still runs
        self.assertNotIn("not run again", self.ex_in(other, "run")[1])
        self.assertEqual(self.runs(), 2)

    def test_a_path_scoped_pass_in_one_worktree_holds_in_another(self):
        (self.root / ".gitignore").write_text("*.log\n")
        self.commit_checks(("api", "echo ran >> api.log"), ("web", "echo ran >> web.log"))
        checks = json.loads((self.root / ".majesty" / "checks.json").read_text())
        checks["checks"][0]["paths"], checks["checks"][1]["paths"] = ["api/"], ["web/"]
        (self.root / ".majesty" / "checks.json").write_text(json.dumps(checks))
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "scope checks")
        first = self.worktree("first", "first")
        (first / "api").mkdir()
        (first / "api" / "a.py").write_text("x = 1\n")
        self.assertEqual(self.ex_in(first, "run")[0], 0)
        second = self.worktree("second", "second")
        (second / "api").mkdir()
        (second / "api" / "a.py").write_text("x = 1\n")      # the same api files as the first
        (second / "web").mkdir()
        (second / "web" / "w.js").write_text("y\n")
        code, out = self.ex_in(second, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("SKIPPED: api (its files are the ones that passed", out)
        self.assertFalse((second / "api.log").exists())
        self.assertTrue((second / "web.log").exists())

    def test_a_failure_in_one_worktree_keeps_the_pass_another_holds_on_other_files(self):
        (self.root / ".gitignore").write_text("*.log\n")
        self.commit_checks({"name": "api", "command": "grep -q pass api/a.py && echo ran >> api.log", "paths": ["api/"]},
                           {"name": "web", "command": "echo ran >> web.log", "paths": ["web/"]})
        first, second = self.worktree("first", "first"), self.worktree("second", "second")
        for tree, body in ((first, "pass\n"), (second, "fail\n")):
            (tree / "api").mkdir()
            (tree / "api" / "a.py").write_text(body)
        self.assertEqual(self.ex_in(first, "run")[0], 0)
        self.assertEqual(self.ex_in(second, "run")[0], 1)          # other api files, failing
        (first / "web").mkdir()
        (first / "web" / "w.js").write_text("y\n")
        code, out = self.ex_in(first, "run")
        self.assertEqual(code, 0, out)
        self.assertIn("SKIPPED: api (its files are the ones that passed", out)

    def test_state_written_here_when_git_is_read_only_is_the_one_read(self):
        self.counting_verify()
        self.ex("run")                                               # v1 kept in the shared memory
        shared = self.root / ".git" / "majesty"
        shared.chmod(0o555)
        try:
            (self.root / "app.txt").write_text("v2\n")
            self.ex("run")                                           # v2 kept in this worktree's state only
            (self.root / "app.txt").write_text("v1\n")
            self.ex("run")
            (self.root / "app.txt").write_text("v2\n")
            self.assertIn("not run again", self.ex("run")[1])
            self.assertEqual(self.runs(), 2)
        finally:
            shared.chmod(0o755)

    def test_env_files_of_a_worktree_inside_the_checkout_are_not_the_checkout_s(self):
        (self.root / ".gitignore").write_text(".claude/\n")
        self.counting_verify()
        (self.root / ".env").write_text("A=1\n")
        inner = self.root / ".claude" / "worktrees"
        inner.mkdir(parents=True)
        sh(self.root, "git", "worktree", "add", "-q", "--detach", str(inner / "x"))
        (inner / "x" / ".env").write_text("A=1\n")
        self.assertEqual(self.ex_in(inner / "x", "run")[0], 0)
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("not run again", out)
        self.assertEqual(self.runs(), 1)

    def test_a_pass_kept_here_while_git_was_read_only_survives_another_worktree_s_write(self):
        self.counting_verify()
        self.ex("run")                                               # v1, shared
        shared = self.root / ".git" / "majesty"
        shared.chmod(0o555)
        try:
            (self.root / "app.txt").write_text("v2\n")
            self.ex("run")                                           # v2, kept here only
        finally:
            shared.chmod(0o755)
        other = self.worktree("other")
        (other / "app.txt").write_text("v3\n")
        self.ex_in(other, "run")                                     # the shared copy is now the newer one
        (self.root / "app.txt").write_text("v1\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v2\n")
        self.assertIn("not run again", self.ex("run")[1])
        self.assertEqual(self.runs(), 3)

    def test_a_path_scoped_pass_kept_here_survives_another_worktree_s_pass_of_that_check(self):
        (self.root / ".gitignore").write_text("*.log\n")
        self.commit_checks({"name": "api", "command": "echo ran >> api.log", "paths": ["api/"]})
        self.ex("run")
        shared = self.root / ".git" / "majesty"
        (self.root / "api").mkdir()
        (self.root / "api" / "a.py").write_text("mine\n")
        shared.chmod(0o555)
        try:
            self.assertEqual(self.ex("run")[0], 0)                   # this pass is kept here only
        finally:
            shared.chmod(0o755)
        other = self.worktree("other")
        (other / "api").mkdir()
        (other / "api" / "a.py").write_text("theirs\n")
        self.ex_in(other, "run")                                    # a newer shared list for api
        (self.root / "app.txt").write_text("v2\n")
        self.assertIn("SKIPPED: api (its files are the ones that passed", self.ex("run")[1])

    def test_a_failure_while_git_is_read_only_drops_the_shared_pass(self):
        (self.root / ".gitignore").write_text("*.log\nstop.flag\n")
        self.commit_checks({"name": "api", "command": "test ! -f stop.flag", "paths": ["api/"]})
        (self.root / "api").mkdir()
        (self.root / "api" / "a.py").write_text("x\n")
        self.assertEqual(self.ex("run")[0], 0)                      # the pass on these api files is shared
        shared = self.root / ".git" / "majesty"
        shared.chmod(0o555)
        try:
            (self.root / "stop.flag").write_text("")               # the same files now fail
            self.assertEqual(self.ex("run", "--force")[0], 1)
            (self.root / "app.txt").write_text("v2\n")            # an edit outside api's paths
            code, out, _ = self.ex("run")
            self.assertEqual(code, 1, out)
            self.assertNotIn("SKIPPED: api", out)
        finally:
            shared.chmod(0o755)

    def test_a_failure_while_git_is_read_only_stays_after_another_worktree_writes(self):
        (self.root / ".gitignore").write_text("*.log\nstop.flag\n")
        self.commit_checks({"name": "api", "command": "test ! -f stop.flag", "paths": ["api/"]})
        (self.root / "api").mkdir()
        (self.root / "api" / "a.py").write_text("x\n")
        self.assertEqual(self.ex("run")[0], 0)
        shared = self.root / ".git" / "majesty"
        shared.chmod(0o555)
        try:
            (self.root / "stop.flag").write_text("")
            self.assertEqual(self.ex("run", "--force")[0], 1)        # the removal is kept here only
        finally:
            shared.chmod(0o755)
        other = self.worktree("other")
        (other / "api").mkdir()
        (other / "api" / "a.py").write_text("theirs\n")
        self.assertEqual(self.ex_in(other, "run")[0], 0)            # the shared copy is now the newer one
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertNotIn("SKIPPED: api", out)

    def test_removed_worktrees_share_one_cap(self):
        self.counting_verify()
        for n in range(3):
            tree = self.worktree(f"gone{n}")
            for i in range(20):
                (tree / "app.txt").write_text(f"{n}-{i}\n")
                self.ex_in(tree, "run")
            sh(self.root, "git", "worktree", "remove", "--force", str(tree))
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        self.assertLessEqual(len(json.loads((self.root / ".git" / "majesty" / "verified.json").read_text())), 21)

    def install(self, tree, *packages, kind="node_modules"):
        if kind == "node_modules":
            (tree / "node_modules" / ".pnpm").mkdir(parents=True, exist_ok=True)
            for name in packages:
                (tree / "node_modules" / ".pnpm" / name).mkdir(exist_ok=True)
        else:
            site = tree / kind / "lib" / "python3.12" / "site-packages"
            site.mkdir(parents=True, exist_ok=True)
            for name in packages:
                (site / f"{name}.dist-info").mkdir(exist_ok=True)

    def test_a_worktree_with_nothing_installed_does_not_reuse_a_pass(self):
        (self.root / ".gitignore").write_text("node_modules/\n.venv/\n")
        self.counting_verify()
        self.install(self.root, "react@18.2.0")
        self.assertEqual(self.ex("run")[0], 0)
        bare = self.worktree("bare")
        self.assertNotIn("not run again", self.ex_in(bare, "run")[1])
        self.assertEqual(self.runs(), 2)

    def test_the_same_install_reuses_and_another_version_runs_again(self):
        (self.root / ".gitignore").write_text("node_modules/\n.venv/\n")
        self.counting_verify()
        self.install(self.root, "react@18.2.0")
        self.install(self.root, "requests-2.32.0", kind=".venv")
        self.ex("run")
        same = self.worktree("same")
        self.install(same, "react@18.2.0")
        self.install(same, "requests-2.32.0", kind=".venv")
        self.assertIn("not run again", self.ex_in(same, "run")[1])
        newer = self.worktree("newer")
        self.install(newer, "react@19.0.0")
        self.install(newer, "requests-2.32.0", kind=".venv")
        self.assertNotIn("not run again", self.ex_in(newer, "run")[1])
        self.assertEqual(self.runs(), 2)

    def test_an_update_of_a_package_makes_a_path_scoped_check_run_again(self):
        (self.root / ".gitignore").write_text("*.log\nnode_modules/\n")
        self.commit_checks({"name": "web", "command": "echo ran >> web.log", "paths": ["web/"]},
                           {"name": "other", "command": "true", "paths": ["other/"]})
        (self.root / "web").mkdir()
        (self.root / "web" / "a.js").write_text("x\n")
        self.install(self.root, "react@18.2.0")
        self.ex("run")
        self.install(self.root, "lodash@4.17.21")
        (self.root / "app.txt").write_text("v2\n")
        self.assertNotIn("SKIPPED: web (its files", self.ex("run")[1])
        self.assertEqual((self.root / "web.log").read_text(), "ran\nran\n")

    def test_without_a_record_of_the_install_versions_count_and_caches_do_not(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        self.set_verify('echo ran >> "$HOME/runs.log"; mkdir -p node_modules/.cache')   # a tool cache appears
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "count runs")
        react = self.root / "node_modules" / "react"
        react.mkdir(parents=True)
        (react / "package.json").write_text('{"version": "18.2.0"}')
        self.assertEqual(self.ex("run")[0], 0)
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v1\n")
        self.assertIn("not run again", self.ex("run")[1])
        (react / "package.json").write_text('{"version": "19.0.0"}')
        self.assertNotIn("not run again", self.ex("run")[1])
        self.assertEqual(self.runs(), 3)

    def test_a_check_that_installs_its_own_dependencies_still_passes(self):
        (self.root / ".gitignore").write_text(".venv/\n")
        self.set_verify('echo ran >> "$HOME/runs.log"; mkdir -p .venv/lib/python3.12/site-packages/pytest-8.0.dist-info')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "count runs")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("a check installed the dependencies", out)
        self.assertEqual(self.ex("check")[0], 0)                  # the stop hook sees the run as fresh
        other = self.worktree("other")
        (other / ".venv" / "lib" / "python3.12" / "site-packages" / "pytest-8.0.dist-info").mkdir(parents=True)
        self.assertNotIn("not run again", self.ex_in(other, "run")[1])   # not kept for another worktree
        self.assertEqual(self.runs(), 2)

    def test_a_check_that_installs_then_fails_drops_the_pass_on_the_new_install(self):
        (self.root / ".gitignore").write_text("*.log\nnode_modules/\nfail.flag\n")
        self.commit_checks({"name": "web", "command": "mkdir -p node_modules/.pnpm/react@19 && test ! -f fail.flag",
                            "paths": ["web/"]})
        (self.root / "web").mkdir()
        (self.root / "web" / "a.js").write_text("x\n")
        self.ex("run")
        self.assertEqual(self.ex("run")[0], 0)                      # passes on react 19, kept
        import shutil
        shutil.rmtree(self.root / "node_modules")
        (self.root / "fail.flag").write_text("")
        self.assertEqual(self.ex("run")[0], 1)                      # installs react 19 again, then fails
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertNotIn("SKIPPED: web (its files", out)

    def test_a_base_s_errors_stay_inherited_after_an_install_on_the_branch(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        (self.root / "bad1.txt").write_text("x\n")
        self.commit_checks(("unit", "true"), ("lint", self.LINT))
        self.assertEqual(self.ex("run")[0], 1)                      # recorded with nothing installed
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        self.install(self.root, "react@18.2.0")
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("failing as on the branch's base in lint", out)

    def test_errors_of_a_worktree_with_nothing_installed_are_not_inherited_where_it_is(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        self.commit_checks(("unit", "true"),
                           ("lint", "if [ ! -d node_modules ] || [ -f bad.txt ]; then echo 'x:1: error E1'; exit 1; fi"))
        self.install(self.root, "react@18.2.0")
        self.assertEqual(self.ex("run")[0], 0)                      # installed: lint passes on main
        bare = self.worktree("bare")
        self.assertEqual(self.ex_in(bare, "run")[0], 1)             # nothing installed: the same commit fails
        sh(self.root, "git", "checkout", "-q", "-b", "work")
        (self.root / "bad.txt").write_text("x\n")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED: lint", out)

    def test_a_check_after_one_that_installs_does_not_reuse_a_pass_on_the_old_install(self):
        (self.root / ".gitignore").write_text("*.log\nnode_modules/\nupgrade.flag\n")
        self.commit_checks({"name": "install", "command": "[ ! -f upgrade.flag ] || mkdir -p node_modules/.pnpm/react@19"},
                           {"name": "web", "command": "echo ran >> web.log", "paths": ["web/"]})
        (self.root / "web").mkdir()
        (self.root / "web" / "a.js").write_text("x\n")
        self.install(self.root, "react@18")
        self.assertEqual(self.ex("run")[0], 0)                      # web passes on react 18, kept
        (self.root / "upgrade.flag").write_text("")
        (self.root / "app.txt").write_text("v2\n")
        out = self.ex("run")[1]                                     # install moves to react 19 before web
        self.assertNotIn("SKIPPED: web (its files", out)
        self.assertEqual((self.root / "web.log").read_text(), "ran\nran\n")

    def test_a_tool_cache_where_nothing_is_installed_is_not_an_install(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        self.set_verify('echo ran >> "$HOME/runs.log"; mkdir -p node_modules/.cache')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "count runs")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertNotIn("changed the installed dependencies", out)
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v1\n")
        self.assertIn("not run again", self.ex("run")[1])
        self.assertEqual(self.runs(), 2)

    def test_a_run_that_changed_an_install_is_run_again(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        self.set_verify('echo ran >> "$HOME/runs.log"; mkdir -p node_modules/.pnpm/react@19')
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "count runs")
        self.install(self.root, "react@18")
        code, out, _ = self.ex("run")
        self.assertEqual(code, 0, out)
        self.assertIn("Run the gate again to prove the new install", out)
        self.assertNotEqual(self.ex("check")[0], 0)                # stale until checks ran on the new install
        self.assertNotIn("not run again", self.ex("run")[1])
        self.assertEqual(self.runs(), 2)

    def test_a_pass_from_before_installs_were_recorded_is_not_reused(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        self.counting_verify()
        self.install(self.root, "react@18.2.0")
        self.ex("run")
        shared = self.root / ".git" / "majesty" / "verified.json"
        old = [{k: v for k, v in e.items() if k != "installs"} for e in json.loads(shared.read_text())]
        for e in old:
            e["env"] = {}                                          # as a gate without install records wrote it
        shared.write_text(json.dumps(old))
        bare = self.worktree("bare")
        self.assertNotIn("not run again", self.ex_in(bare, "run")[1])
        self.assertEqual(self.runs(), 2)

    def test_a_run_recorded_by_an_older_gate_is_named_as_such(self):
        (self.root / ".gitignore").write_text("node_modules/\n.env\n")
        self.counting_verify()
        self.install(self.root, "react@18.2.0")
        self.ex("run")
        evidence = self.root / ".majesty" / "state" / "evidence.json"
        ev = json.loads(evidence.read_text())
        ev.pop("installs", None)
        ev["env"] = {}                                             # as the gate of #88 wrote it
        evidence.write_text(json.dumps(ev))
        out = self.ex("check")[1]
        self.assertIn("recorded by an older majesty", out)
        self.assertNotIn("node_modules changed", out)
        (self.root / ".env").write_text("A=1\n")                 # a real change still says what changed
        self.assertIn(".env", self.ex("check")[1].split("changed after")[0])

    def test_in_a_nested_worktree_an_env_edit_after_an_older_run_is_named(self):
        (self.root / ".gitignore").write_text(".claude/\n.env\n")
        self.counting_verify()
        inner = self.root / ".claude" / "worktrees" / "x"
        inner.parent.mkdir(parents=True)
        sh(self.root, "git", "worktree", "add", "-q", "--detach", str(inner))
        self.ex_in(inner, "run")
        evidence = inner / ".majesty" / "state" / "evidence.json"
        ev = json.loads(evidence.read_text())
        ev.pop("installs", None)
        evidence.write_text(json.dumps(ev))
        (inner / ".env").write_text("A=1\n")
        out = self.ex_in(inner, "check")[1]
        self.assertIn(".env changed after the last run", out)

    def test_npm_s_record_of_its_install_is_what_counts(self):
        (self.root / ".gitignore").write_text("node_modules/\n")
        self.counting_verify()
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / ".package-lock.json").write_text('{"packages": {"a": "1"}}')
        self.ex("run")
        (self.root / "node_modules" / "stray").mkdir()               # a folder npm did not record changes nothing
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v1\n")
        self.assertIn("not run again", self.ex("run")[1])
        (self.root / "node_modules" / ".package-lock.json").write_text('{"packages": {"a": "2"}}')
        self.assertNotIn("not run again", self.ex("run")[1])
        self.assertEqual(self.runs(), 3)

    def test_many_trees_in_one_worktree_keep_another_worktree_s_pass(self):
        self.counting_verify()
        self.ex("run")                                              # main's tree, v1
        busy = self.worktree("busy")
        for i in range(41):                                         # more than twice the memory of one worktree
            (busy / "app.txt").write_text(f"w{i}\n")
            self.ex_in(busy, "run")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v1\n")
        self.assertIn("not run again", self.ex("run")[1])

    def test_a_worktree_with_other_env_files_does_not_replace_a_pass(self):
        (self.root / ".gitignore").write_text("*.log\n")
        self.commit_checks({"name": "api", "command": "echo ran >> api.log", "paths": ["api/"]})
        (self.root / ".env").write_text("A=1\n")
        (self.root / "api").mkdir()
        (self.root / "api" / "a.py").write_text("x\n")
        self.assertEqual(self.ex("run")[0], 0)                      # main, with its .env
        noenv = self.worktree("noenv")
        (noenv / "api").mkdir()
        (noenv / "api" / "a.py").write_text("x\n")
        self.assertEqual(self.ex_in(noenv, "run")[0], 0)            # the same files, no .env
        (self.root / "app.txt").write_text("v2\n")
        code, out, _ = self.ex("run")
        self.assertIn("SKIPPED: api (its files are the ones that passed", out)
        (self.root / "app.txt").write_text("v1\n")
        self.ex("run")
        (self.root / "app.txt").write_text("v2\n")
        self.assertIn("not run again", self.ex("run")[1])
        self.assertEqual((self.root / "api.log").read_text(), "ran\n")

    def test_memory_kept_before_sharing_still_counts(self):
        self.counting_verify()
        self.ex("run")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        shared = self.root / ".git" / "majesty" / "verified.json"
        local = self.root / ".majesty" / "state" / "verified.json"
        local.write_text(shared.read_text())
        shared.unlink()
        (self.root / "app.txt").write_text("v1\n")
        self.assertIn("not run again", self.ex("run")[1])
        self.assertEqual(self.runs(), 2)

    def test_the_memory_keeps_the_last_trees_only(self):
        self.counting_verify()
        for i in range(25):
            (self.root / "app.txt").write_text(f"v{i}\n")
            self.ex("run")
        known = json.loads((self.root / ".git" / "majesty" / "verified.json").read_text())
        self.assertEqual(len(known), 20)
        (self.root / "app.txt").write_text("v24\n")
        self.assertIn("not run again", self.ex("run")[1])
        (self.root / "app.txt").write_text("v2\n")
        self.assertNotIn("not run again", self.ex("run")[1])

    def test_codex_uses_decision_block(self):
        self.hook("codex", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.assertEqual(self.hook("codex", "stop")["decision"], "block")

    def test_cursor_uses_followup_message_and_skips_aborted_runs(self):
        self.hook("cursor", "session-start", session=None, conversation_id="c1")
        (self.root / "app.txt").write_text("v2\n")
        out = self.hook("cursor", "stop", session=None, conversation_id="c1", status="completed")
        self.assertIn("excalibur run", out["followup_message"])
        self.assertEqual(self.hook("cursor", "stop", session=None, conversation_id="c1", status="aborted"), {})

    def test_antigravity_uses_decision_continue_gates_pre_invocation_and_skips_canceled(self):
        self.assertEqual(self.hook("antigravity", "session-start", session=None, conversationId="ag1"), {})
        self.assertEqual(self.hook("antigravity", "prompt", session=None, conversationId="ag1", invocationNum=0), {})
        sf = self.root / ".majesty/state/sessions/ag1.json"
        self.assertIn("turn", json.loads(sf.read_text()))
        (self.root / "app.txt").write_text("v2\n")
        # Follow-up model calls in the same turn must not overwrite the turn snapshot.
        self.assertEqual(self.hook("antigravity", "prompt", session=None, conversationId="ag1", invocationNum=1), {})
        out = self.hook("antigravity", "stop", session=None, conversationId="ag1", terminationReason="NO_TOOL_CALL")
        self.assertEqual(out["decision"], "continue")
        self.assertIn("excalibur run", out["reason"])
        self.assertEqual(self.gate_log()[-1]["agent"], "antigravity")
        self.assertEqual(self.hook("antigravity", "stop", session=None, conversationId="ag1", terminationReason="USER_CANCELED"),
                         {"decision": "stop"})
        self.ex("run")
        self.assertEqual(self.hook("antigravity", "stop", session=None, conversationId="ag1", terminationReason="NO_TOOL_CALL"),
                         {"decision": "stop"})
        # Non-majesty repo cleanly emits valid Antigravity JSON.
        other = Path(self._tmp.name) / "plain"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        self.assertEqual(self.hook("antigravity", "session-start", session=None, conversationId="ag2", cwd=str(other)), {})
        self.assertEqual(self.hook("antigravity", "stop", session=None, conversationId="ag2", cwd=str(other),
                                   terminationReason="NO_TOOL_CALL"), {"decision": "stop"})

    def test_cursor_session_end_records_an_unverified_ending_and_never_blocks(self):
        # cursor-agent -p fires sessionEnd but never stop. Its payload has a reason, not a status.
        self.hook("cursor", "session-start", session=None, conversation_id="c1")
        (self.root / "app.txt").write_text("v2\n")
        end = dict(session=None, conversation_id="c1", reason="completed")
        self.assertEqual(self.hook("cursor", "session-end", **end), {})
        self.hook("cursor", "session-end", **end)  # fired twice, logged once
        self.assertEqual([(e["event"], e["agent"]) for e in self.gate_log()], [("ended-unverified", "cursor")])

    def test_cursor_session_end_after_a_passing_run_logs_nothing(self):
        self.hook("cursor", "session-start", session=None, conversation_id="c1")
        (self.root / "app.txt").write_text("v2\n")
        self.ex("run")
        self.assertEqual(self.hook("cursor", "session-end", session=None, conversation_id="c1", reason="completed"), {})
        self.assertEqual(self.gate_log(), [])

    def fake_cursor(self, fixes_on_resume):
        """A cursor-agent that fires the hooks headless Cursor fires: sessionStart and sessionEnd, never stop."""
        self.fake = Path(self._tmp.name) / "fakebin"
        self.fake.mkdir(exist_ok=True)
        ex = f"{sys.executable} {EXCALIBUR}"
        hook = f'echo \'{{"conversation_id":"c1","cwd":"{self.root}","reason":"completed"}}\' | {ex} hook cursor'
        fix = f"{ex} run >/dev/null" if fixes_on_resume else "true"
        agent = self.fake / "cursor-agent"
        agent.write_text(f"""#!/bin/sh
printf '%s\\n' "$*" >> "$HOME/agent.log"
{hook} session-start >/dev/null
case "$*" in *--resume*) {fix} ;; *) echo v2 > app.txt ;; esac
{hook} session-end >/dev/null
""")
        agent.chmod(0o755)

    def agent_calls(self):
        return (Path(self._tmp.name) / "agent.log").read_text().splitlines()

    def test_excalibur_cursor_resumes_the_chat_until_the_work_is_verified(self):
        self.fake_cursor(fixes_on_resume=True)
        code, _, err = self.ex("cursor", "-p", "--force", "--model", "auto", "fix the bug")
        self.assertEqual(code, 0, err)
        calls = self.agent_calls()
        self.assertEqual(calls[0], "-p --force --model auto fix the bug")
        self.assertTrue(calls[1].startswith("-p --force --model auto --resume c1 excalibur: changes are not verified"), calls)
        self.assertEqual(len(calls), 2)
        self.assertEqual([e["event"] for e in self.gate_log()], ["block"])  # the session end hook stayed quiet

    def test_excalibur_cursor_gives_up_after_the_block_limit(self):
        self.fake_cursor(fixes_on_resume=False)
        _, _, err = self.ex("cursor", "-p", "do it")
        self.assertEqual(len(self.agent_calls()), 4)
        self.assertEqual([e["event"] for e in self.gate_log()], ["block", "block", "block", "gave-up"])
        self.assertIn("NOT verified after 3 attempts", err)

    def test_session_start_after_compaction_keeps_the_first_baseline(self):
        self.hook("claude", "session-start")
        (self.root / "app.txt").write_text("v2\n")
        self.hook("claude", "session-start")  # fired again after compaction, same session id
        self.assertEqual(self.hook("claude", "stop")["decision"], "block")

    def test_sessions_are_independent(self):
        (self.root / "app.txt").write_text("v2\n")
        self.hook("claude", "session-start", session="a")  # starts on an already-dirty tree
        self.assertIsNone(self.hook("claude", "stop", session="a"))


if __name__ == "__main__":
    unittest.main()
