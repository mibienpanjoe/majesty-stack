import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHRONICLE = REPO / "scripts" / "chronicle"
REGENT = REPO / "scripts" / "regent"


class ChronicleTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.home = tmp / "home"
        self.home.mkdir()
        self.root = tmp / "my_proj.v2"
        (self.root / ".majesty").mkdir(parents=True)
        (self.root / ".majesty" / "verify").write_text("#!/bin/sh\nexit 0\n")
        for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@e.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", *c], cwd=self.root, check=True)
        (self.root / "a.txt").write_text("a\n")
        subprocess.run(["git", "add", "a.txt"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=self.root, check=True)
        self.env = dict(os.environ, HOME=str(self.home), MAJESTY_OFFLINE="1")
        self.memory = self.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.root)) / "memory"
        self.memory.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def run_(self, script, *args, stdin=None):
        p = subprocess.run([sys.executable, str(script), *args], cwd=self.root, env=self.env, input=stdin,
                           capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def claude_memory(self, name, kind, description):
        (self.memory / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: \"{description}\"\nmetadata:\n  type: {kind}\n---\n\nBody.\n")

    def test_claude_rules_are_read_where_claude_keeps_them_and_only_rule_kinds_count(self):
        self.claude_memory("plain-names", "feedback", "Branch names say what changed, with no \\\"T12\\\" IDs")
        self.claude_memory("build-status", "project", "Milestone 3 is half done")
        (self.memory / "MEMORY.md").write_text("- [x](plain-names.md)\n")
        code, out = self.run_(CHRONICLE, "list")
        self.assertEqual(code, 0, out)
        self.assertIn('plain-names [claude] Branch names say what changed, with no "T12" IDs', out)
        self.assertNotIn("Milestone", out)
        (self.memory / "plain-names.md").unlink()
        self.assertIn("no rule kept", self.run_(CHRONICLE, "list")[1])

    def test_a_worktree_reads_the_main_checkouts_claude_memory(self):
        self.claude_memory("plain-names", "feedback", "Branch names say what changed")
        tree = self.root.parent / "tree"
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(tree)], cwd=self.root, check=True)
        p = subprocess.run([sys.executable, str(CHRONICLE), "list"], cwd=tree, env=self.env, capture_output=True,
                           text=True)
        self.assertIn("plain-names [claude]", p.stdout)

    def test_added_rules_are_kept_per_user_or_per_project_and_can_be_forgotten(self):
        self.assertEqual(self.run_(CHRONICLE, "add", "Run the gate before saying done")[0], 0)
        self.assertEqual(self.run_(CHRONICLE, "add", "Never touch the vendored folder", "--project", "--id", "vendor")[0], 0)
        self.assertTrue((self.home / ".majesty" / "memory.jsonl").exists())
        self.assertEqual((self.root / ".majesty" / "state" / ".gitignore").read_text(), "*\n")
        out = self.run_(CHRONICLE, "list")[1].splitlines()
        self.assertEqual(out[0], "vendor [project] Never touch the vendored folder")
        self.assertEqual(out[1], "run-the-gate-before-saying-done [user] Run the gate before saying done")
        self.assertEqual(self.run_(CHRONICLE, "add", "again", "--id", "vendor")[0], 1)
        self.assertEqual(self.run_(CHRONICLE, "forget", "vendor")[0], 0)
        self.assertNotIn("vendor", self.run_(CHRONICLE, "list")[1])
        self.claude_memory("theirs", "feedback", "A Claude rule")
        code, out = self.run_(CHRONICLE, "forget", "theirs")
        self.assertEqual(code, 1)
        self.assertIn("Remove it there", out)

    def test_the_brief_shows_the_rules_to_other_agents_and_leaves_claudes_own_out_for_claude(self):
        self.claude_memory("no-dashes", "feedback", "Writing has no long dashes")
        self.run_(CHRONICLE, "add", "Run the gate before saying done")
        code, out = self.run_(REGENT, "brief")
        self.assertIn("**Your rules.** (1) Run the gate before saying done. (2) Writing has no long dashes.", out)
        hook = {"cwd": str(self.root), "session_id": "s1"}
        for agent, shown in (("codex", True), ("claude", False)):
            code, out = self.run_(REGENT, "hook", agent, "session-start", stdin=json.dumps(hook))
            self.assertEqual(code, 0, out)
            text = json.loads(out)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("Run the gate before saying done", text)
            self.assertEqual("long dashes" in text, shown, agent)

    def test_the_rules_line_stays_within_its_budget(self):
        for i in range(12):
            self.claude_memory(f"rule-{i:02d}", "feedback", f"Rule number {i} " + "word " * 25)
        out = self.run_(REGENT, "brief")[1]
        line = next(l for l in out.splitlines() if l.startswith("**Your rules.**"))
        self.assertLessEqual(len(line.encode()), 520 + 40)
        self.assertRegex(line, r"\d+ more in `chronicle list`\.$")
        self.assertLessEqual(len(out.encode()), 2048)


if __name__ == "__main__":
    unittest.main()
