import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ledger as L  # noqa: E402

STYLED_TODO = """# Checklist

## Phase 1

- [x] T01: Runtime choices
- [ ] T02: Contract decisions. Depends on T01.
- [x] T03: Corpus. Depends on T02.
- [ ] T04: Bootstrap. Depends on T01.
"""
STYLED_PLAN = """# Plan

### T02: Contract decisions

**Dependencies:** T01. **Scope:** M.
**Primary files:** `api/contract.py`,
`api/tests/test_contract.py`.

**Acceptance:**

- contracts are versioned
- errors are typed

### T04: Bootstrap

**Dependencies:** T01–T01. **Primary files:** `api/main.py`.
**Acceptance:** the API starts
"""
FRENCH_TODO = """# Checklist locale

- [x] T01 Contrat de campagne — vérifié et committé : `50cefd3`.
- [ ] T02 Politiques et barèmes
"""
FRENCH_PLAN = """### T02 — Politiques et barèmes

**Dépendances :** T01. **Portée :** tranche focalisée.

**Livrable et acceptation :** Définir les barèmes des deux domaines.

**Emplacements probables :** docs/policy.md ; api/policy.py
"""
HEADING_TODO = """# Backlog

## T12 — Google producer wiring

- [x] Complete

## T13 — Imported contact

**Dependencies:** T12.

**Acceptance:**

- the contact appears in the desk

- [ ] Complete
"""


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "tasks").mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def load(self, todo, plan=None):
        (self.root / "tasks" / "todo.md").write_text(todo)
        if plan:
            (self.root / "tasks" / "plan.md").write_text(plan)
        return L.load(self.root)

    def test_blocked_marker_and_titles(self):
        t = self.load("# C\n\n- [ ] A1 Sign-in (bloqué : attend le test Twilio)\n- [ ] A2 Show blocked users\n"
                      "- [x] A3 Done (blocked: old)\n")
        self.assertEqual((t["A1"].blocked, t["A1"].title), ("attend le test Twilio", "Sign-in"))
        self.assertEqual(t["A2"].blocked, "")
        self.assertEqual(t["A3"].blocked, "")
        self.assertEqual([x.id for x in L.ready(t)], ["A2"])
        self.assertEqual([x.id for x in L.blocked(t)], ["A1"])
        t = self.load("# C\n\n- [ ] A1 Add a (blocked users) screen\n- [ ] A2 Keys (blocked: waits on the key (prod) access)\n"
                      "- [ ] A3 Later (blocked)\n")
        self.assertEqual((t["A1"].blocked, t["A1"].title), ("", "Add a (blocked users) screen"))
        self.assertEqual(t["A2"].blocked, "waits on the key (prod) access")
        self.assertEqual(t["A3"].blocked, "blocked")
        t = self.load("# C\n\n- [ ] A1 Add the (blocked) badge to the user list\n- [ ] A2 x (blocked: y) (commit abc1234)\n"
                      "- [ ] A3 z. Depends on A1. (blocked: waits on the key).\n")
        self.assertEqual((t["A1"].blocked, t["A2"].blocked, t["A3"].blocked), ("", "y", "waits on the key"))

    def test_checklist_style_with_plan(self):
        t = self.load(STYLED_TODO, STYLED_PLAN)
        self.assertEqual(t["T02"].deps, ["T01"])
        self.assertEqual(t["T02"].files, ["api/contract.py", "api/tests/test_contract.py"])
        self.assertEqual(t["T02"].acceptance, ["contracts are versioned", "errors are typed"])
        self.assertEqual(t["T04"].acceptance, ["the API starts"])
        self.assertEqual([x.id for x in L.ready(t)], ["T02", "T04"])

    def test_needs_in_parentheses_is_a_dependency(self):
        # Blind-test items, where regent ready listed BT2, BT6 and BT8 before BT1 was done
        t = self.load("- [ ] BT1 The profile keeps the photo — L\n- [ ] BT2 The page follows the theme — L (needs BT1)\n"
                      "- [ ] BT3 Recommendations follow the field — L\n"
                      "- [ ] BT8 Second blind pass — M (needs BT1, BT2, BT3)\n- [ ] BT9 A key (needs a test account)\n")
        self.assertEqual(t["BT2"].deps, ["BT1"])
        self.assertEqual(t["BT8"].deps, ["BT1", "BT2", "BT3"])
        self.assertEqual(t["BT9"].deps, [])
        self.assertEqual([x.id for x in L.ready(t)], ["BT1", "BT3", "BT9"])
        # a parenthesis inside "Depends on" does not end it, and every phrasing on a line counts
        t = self.load("- [ ] T01 A\n- [ ] T02 B\n- [ ] T03 X. Depends on T01 (the API), T02.\n"
                      "- [ ] T04 Y (needs a test account). Depends on T02.\n")
        self.assertEqual(t["T03"].deps, ["T01", "T02"])
        self.assertEqual(t["T04"].deps, ["T02"])
        self.assertEqual(self.load("- [ ] T05 Document what this depends on\n")["T05"].deps, [])
        t = self.load("- [x] T04 Schema. Depends on T01. The export, T05, depends on it and on T06.\n")
        self.assertEqual(t["T04"].deps, ["T01"])
        self.assertEqual(self.load("- [ ] T1 Upload (needs S3 bucket)\n")["T1"].deps, [])
        self.assertEqual(self.load("- [ ] H1 Login\n- [ ] H2 Rate limit (needs H1)\n")["H2"].deps, ["H1"])

    def test_problems_catch_a_task_done_before_its_dependency(self):
        t = self.load(STYLED_TODO, STYLED_PLAN)
        probs = L.problems(t)
        self.assertEqual(len(probs), 1)
        self.assertIn("T03 is checked but depends on T02", probs[0])

    def test_lines_sharing_an_id_are_steps_and_sub_ids_are_tasks(self):
        t = self.load("- [x] J12 : build it\n- [ ] J12 : verify it\n- [x] J12-A : variant\n- [x] J13 : next. Depends on J12-A.\n")
        self.assertEqual(sorted(t), ["J12", "J12-A", "J13"])
        self.assertFalse(t["J12"].done)  # one step still open
        self.assertTrue(t["J12-A"].done)
        self.assertEqual(t["J13"].deps, ["J12-A"])
        self.assertEqual(L.problems(t), [])

    def test_french_plan_fields_and_titles(self):
        t = self.load(FRENCH_TODO, FRENCH_PLAN)
        self.assertEqual(t["T01"].title, "Contrat de campagne")
        self.assertTrue(t["T01"].done)
        self.assertEqual(t["T02"].deps, ["T01"])
        self.assertEqual(t["T02"].files, ["docs/policy.md", "api/policy.py"])
        self.assertEqual(t["T02"].acceptance, ["Définir les barèmes des deux domaines."])

    def test_heading_tasks_own_their_items_and_fields(self):
        t = self.load(HEADING_TODO)
        self.assertEqual(sorted(t), ["T12", "T13"])
        self.assertTrue(t["T12"].done)
        self.assertEqual(t["T13"].deps, ["T12"])
        self.assertEqual(t["T13"].acceptance, ["the contact appears in the desk"])
        self.assertEqual([x.id for x in L.ready(t)], ["T13"])

    def test_ranges_expand(self):
        self.assertEqual(L.expand_ids("T12, T21, T27–T29; resolve D3"), ["T12", "T21", "T27", "T28", "T29", "D3"])
        self.assertEqual(L.expand_ids("Q07a and G0"), ["Q07a", "G0"])


class RealmTest(unittest.TestCase):
    """regent on a real git repository with tasks."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.root = tmp / "proj"
        (self.root / "tasks").mkdir(parents=True)
        (self.root / "tasks" / "todo.md").write_text(STYLED_TODO.replace("- [x] T03", "- [ ] T03"))
        (self.root / "tasks" / "plan.md").write_text(STYLED_PLAN)
        (self.root / "app.txt").write_text("v1\n")
        (self.root / ".gitignore").write_text("tasks/\n")
        for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@e.com"], ["config", "user.name", "t"],
                  ["add", "-A"], ["commit", "-q", "-m", "init"]):
            subprocess.run(["git", *c], cwd=self.root, check=True)
        self.env = dict(os.environ, MAJESTY_STRONGHOLDS=str(tmp / "forts"), MAJESTY_OFFLINE="1", HOME=str(tmp / "home"))

    def tearDown(self):
        self._tmp.cleanup()

    def run_tool(self, tool, *args, cwd=None):
        p = subprocess.run([sys.executable, str(REPO / "scripts" / tool), *args], cwd=cwd or self.root,
                           env=self.env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def todo(self):
        return (self.root / "tasks" / "todo.md").read_text()

    def test_read_commands_create_nothing(self):
        for args in (["brief"], ["ready"], ["check"], ["task", "T02"], ["status"], ["prs"]):
            self.run_tool("regent", *args)
        self.assertFalse((self.root / ".majesty").exists())
        self.assertEqual(list((self.root / ".git").glob("majesty-*")), [])

    def test_task_prints_only_that_task(self):
        code, out = self.run_tool("regent", "task", "T02")
        self.assertIn("squire challenge BRIEF", out)  # before the first edit of a task still open
        self.assertEqual(code, 0, out)
        self.assertIn("Depends on T01 (done).", out)
        self.assertIn("contracts are versioned", out)
        self.assertNotIn("### T04", out)

    def test_done_checks_off_with_commit_and_evidence_and_respects_deps(self):
        code, out = self.run_tool("regent", "done", "T03")
        self.assertNotEqual(code, 0)
        self.assertIn("depends on T02", out)
        code, out = self.run_tool("regent", "done", "T02", "--commit", "abc1234", "--evidence", "contract tests pass")
        self.assertEqual(code, 0, out)
        self.assertIn("- [x] T02: Contract decisions. Depends on T01. (commit abc1234)", self.todo())
        self.assertIn("contract tests pass", (self.root / "tasks/evidence/T02.md").read_text())

    def test_a_blocked_task_is_never_now_until_it_is_unblocked(self):
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Phase 1. T02: Contract decisions", out)
        code, out = self.run_tool("regent", "block", "T02", "waits on the vendor's test account (sandbox)")
        self.assertEqual(code, 0, out)
        self.assertIn("- [ ] T02: Contract decisions. Depends on T01. (blocked: waits on the vendor's test account [sandbox])",
                      self.todo())
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Phase 1. T04: Bootstrap", out)
        self.assertIn("**Blocked.** T02 (waits on the vendor's test account [sandbox])", out)
        code, out = self.run_tool("regent", "ready")
        self.assertNotIn("T02", out)
        code, out = self.run_tool("regent", "task", "T02")
        self.assertIn("Blocked: waits on the vendor's test account [sandbox].", out)
        self.run_tool("regent", "block", "T04", "waits on the design review")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Nothing can start. Every open task is blocked or waits on one that is.", out)
        code, out = self.run_tool("regent", "unblock", "T02")
        self.assertEqual(code, 0, out)
        self.assertIn("- [ ] T02: Contract decisions. Depends on T01.\n", self.todo())
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Phase 1. T02: Contract decisions", out)

    def test_task_details_come_from_the_file_its_todo_heading_links_to(self):
        (self.root / "tasks" / "todo.md").write_text(
            "# Checklist\n\n## Second review\n\nFull description: [review.md](review.md).\n\n"
            "- [ ] A3 Sign-in by code (proposal) — M\n- [ ] A4 Item linked itself, see [other](notes/other.md#a4)\n")
        (self.root / "tasks" / "review.md").write_text(
            "# Review\n\n### Task A2: Earlier\nnot this one\n\n### Task A3: Sign-in by code\n**Do.** Send a code.\n\n"
            "### Task A4: Elsewhere\nwrong file\n")
        (self.root / "tasks" / "notes").mkdir()
        (self.root / "tasks" / "notes" / "other.md").write_text("## A4 — Linked item\n**Do.** The linked one.\n")
        code, out = self.run_tool("regent", "task", "A3")
        self.assertEqual(code, 0, out)
        self.assertIn("## From tasks/review.md", out)
        self.assertIn("**Do.** Send a code.", out)
        self.assertNotIn("not this one", out)
        self.assertNotIn("wrong file", out)
        code, out = self.run_tool("regent", "task", "A4")
        self.assertIn("## From tasks/notes/other.md", out)
        self.assertIn("The linked one.", out)

    def test_blocked_items_without_task_ids(self):
        todo = self.root / "tasks" / "todo.md"
        todo.write_text("# C\n\n- [ ] Sign-in (blocked: waits on Twilio)\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Nothing can start.", out)
        self.assertIn("**Blocked.** Sign-in (waits on Twilio)", out)
        self.assertIn("remove its (blocked: ...) mark", out)
        todo.write_text("# C\n\n- [ ] A1 Sign-in (blocked: x)\n- [ ] Write the docs\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Write the docs", out)
        self.assertIn("**Blocked.** A1 (x)", out)

    def test_a_blocked_item_waits_with_its_steps_and_its_heading_is_named_once(self):
        todo = self.root / "tasks" / "todo.md"
        todo.write_text("# C\n\n- [ ] A1 Sign-in (blocked: x)\n  - [ ] Send the code\n- [ ] Write the docs\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Write the docs", out)
        self.assertNotIn("Send the code", out)
        todo.write_text("# C\n\n## T08 — Heading task\n\n- [ ] Complete\n\nDetails: [d](d.md)\n")
        (self.root / "tasks" / "d.md").write_text("### T08: Heading task\n**Do.** The details.\n")
        code, out = self.run_tool("regent", "task", "T08")
        self.assertIn("The details.", out)
        self.run_tool("regent", "block", "T08", "why")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Blocked.** T08 (why). Start", out)
        todo.write_text("## T08 — Export the data\n\n- [ ] Complete (blocked: why)\n")  # no title
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Blocked.** T08 (why)", out)
        self.assertIn("**Now.** Nothing can start.", out)
        todo.write_text("# C\n\n## Task T13 — Export the data\n\n- [ ] Complete\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Task T13 — Export the data\n", out)

    def test_blocked_scope_status_done_and_reasons(self):
        todo = self.root / "tasks" / "todo.md"
        todo.write_text("# C\n\n- [ ] Sign-in (blocked: x)\n  - [ ] Send the code\n## Docs\n- Writing\n  - [ ] Write the docs\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Docs. Write the docs", out)
        todo.write_text("# C\n\n- [ ] Parent\n  - [ ] Child (blocked: x).\n    - [ ] Grandchild\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Parent", out)
        self.assertNotIn("Grandchild", out)
        todo.write_text("# C\n\n- [x] Sign-in (blocked: x)\n  - [ ] Send the code\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Send the code", out)
        todo.write_text("# C\n\n- [ ] A1 x (blocked: y)\n- [ ] A2 z. Depends on A1.\n  - [ ] Draft the page\n- [ ] Plain one\n")
        code, out = self.run_tool("regent", "brief")
        self.assertIn("**Now.** Plain one", out)
        self.assertNotIn("Draft the page", out)
        todo.write_text("# C\n\n- [ ] Sign-in (blocked: x)\n  - [ ] Send the code\n## Docs\n- Writing\n  - [ ] Write the docs\n")
        code, out = self.run_tool("regent", "status")
        self.assertIn("3 open item(s)", out)
        todo.write_text("# C\n\n- [ ] T01 First\n- [ ] T02 Second. Depends on T01.\n")
        self.run_tool("regent", "block", "T02", "waits on S3 access and T09")
        code, out = self.run_tool("regent", "task", "T02")
        self.assertIn("Depends on T01 (open).", out)
        self.assertNotIn("T09 (", out)
        self.run_tool("regent", "done", "T01")
        self.run_tool("regent", "unblock", "T02")
        self.run_tool("regent", "block", "T01", "x")  # refused, it is done
        self.run_tool("regent", "block", "T02", "y")
        self.run_tool("regent", "done", "T02")
        self.assertNotIn("blocked", todo.read_text())

    def test_a_subsection_inherits_its_sections_links(self):
        (self.root / "tasks" / "todo.md").write_text(
            "# C\n\n## Second review\n\nSee [review.md](review.md).\n\n### High priority\n\n- [ ] A3 Sign-in\n"
            "\n## Other\n\n- [ ] A4 Elsewhere\n")
        (self.root / "tasks" / "review.md").write_text("### Task A3: Sign-in\n**Do.** Send a code.\n\n### A4: x\nnot linked\n")
        code, out = self.run_tool("regent", "task", "A3")
        self.assertIn("Send a code.", out)
        code, out = self.run_tool("regent", "task", "A4")
        self.assertNotIn("not linked", out)
        (self.root / "tasks" / "todo.md").write_text(
            "# C\n\n## Review\n\n- [ ] A3 Sign-in\n  Full description: [review.md](review.md)\n- [ ] A4 Elsewhere\n"
            "\n## Later\n\n- [ ] A5 Below\n\nDetails below the items: [later.md](later.md).\n")
        (self.root / "tasks" / "later.md").write_text("### A5: Below\n**Do.** Found below.\n")
        code, out = self.run_tool("regent", "task", "A3")
        self.assertIn("Send a code.", out)
        code, out = self.run_tool("regent", "task", "A4")
        self.assertNotIn("not linked", out)
        code, out = self.run_tool("regent", "task", "A5")
        self.assertIn("Found below.", out)

    def test_block_refuses_a_task_with_no_checkbox(self):
        (self.root / "tasks" / "todo.md").write_text("# C\n\n## T08 — Heading task\n\nNotes only.\n")
        code, out = self.run_tool("regent", "block", "T08", "why")
        self.assertNotEqual(code, 0)
        self.assertIn("no checkbox line", out)

    def test_a_link_out_of_the_project_is_not_read(self):
        outside = self.root.parent / "secret.md"
        outside.write_text("### A3: Secret\nprivate\n")
        (self.root / "tasks" / "todo.md").write_text("# C\n\n- [ ] A3 Title, see [x](../../secret.md)\n")
        code, out = self.run_tool("regent", "task", "A3")
        self.assertNotIn("private", out)

    def test_status_write_replaces_only_the_marked_block(self):
        (self.root / "tasks" / "todo.md").write_text(self.todo().replace("# Checklist\n", "# Checklist\n\n<!-- regent:status --><!-- /regent:status -->\n"))
        code, out = self.run_tool("regent", "status", "--write")
        self.assertEqual(code, 0, out)
        self.assertIn("**Status.** 1/4 tasks done", self.todo())
        self.assertIn("- [ ] T04: Bootstrap", self.todo())

if __name__ == "__main__":
    unittest.main()
