import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ATLAS = REPO / "scripts" / "atlas"
sys.path.insert(0, str(REPO / "scripts"))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(REPO / "scripts" / name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


A = load("atlas")

ROADMAP = """# Delivery roadmap

| Slice | Content | Owner | Ops | Starts after |
|---|---|---|---|---|
| S1 | API core: DB pool, `/readyz` | Awa | Koffi | none |
| S2 | Auth | Awa | Koffi | S1 |
| S3 | Web shell | Moussa | Koffi | |
| S4 | Catalogue | Moussa | Koffi | S1, S3 |
| S5 | Checkout | Ines | Koffi | S2 and S4, provider contract signed |
| S10 | Launch | Awa | Koffi | S5 |

```
| Slice | Starts after |
|---|---|
| S99 | S1 |
```
"""
TODO = """# Tasks

- [x] S1: API core
- [x] S3: Web shell
- [ ] S2: Auth
"""
LEDGER = """# Backlog

## Phase 1

- [x] T01: Runtime
- [x] T02: Old work nobody waits on
- [ ] T03: Contract. Depends on T01.
- [ ] T04: Bootstrap. Depends on T03.
"""
MAP = {"title": "How a request is served",
       "nodes": [{"id": "web", "label": "Web app", "group": "Front", "source": "web"},
                 {"id": "api", "label": "HTTP API", "group": "Back", "note": "Validates <input>", "source": "api/main.py"},
                 {"id": "db", "label": "Database", "group": "Back"}],
       "edges": [{"from": "web", "to": "api", "label": "calls"}, {"from": "api", "to": "db"}, {"from": "db", "to": "web"}]}


class AtlasTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "proj"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "web").mkdir()
        (self.root / "api").mkdir()
        (self.root / "api" / "main.py").write_text("")
        (self.root / "docs" / "ROADMAP.md").write_text(ROADMAP)
        self.env = {**os.environ, "HOME": str(Path(self._tmp.name))}
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.root, check=True, env=self.env)

    def tearDown(self):
        self._tmp.cleanup()

    def run_atlas(self, *args, stdin=None):
        return subprocess.run([sys.executable, str(ATLAS), *args], cwd=self.root, env=self.env,
                              capture_output=True, text=True, input=stdin)

    def spec(self, name="roadmap"):
        return json.loads((self.root / ".majesty" / "atlas" / f"{name}.json").read_text())["spec"]

    def states(self, name="roadmap"):
        return {n["id"]: n["state"] for n in self.spec(name)["nodes"]}

    def test_a_table_becomes_a_roadmap_with_owners_and_dependencies(self):
        p = self.run_atlas("roadmap", "docs/ROADMAP.md")
        self.assertEqual(p.returncode, 0, p.stderr)
        spec = self.spec()
        self.assertEqual([n["id"] for n in spec["nodes"]], ["S1", "S2", "S3", "S4", "S5", "S10"])  # not the one in code
        edges = {(e["from"], e["to"]) for e in spec["edges"]}
        self.assertEqual(edges, {("S1", "S2"), ("S1", "S4"), ("S3", "S4"), ("S2", "S5"), ("S4", "S5"), ("S5", "S10")})
        by = {n["id"]: n for n in spec["nodes"]}
        self.assertEqual(by["S4"]["group"], "Moussa")
        self.assertEqual(by["S1"]["label"], "API core: DB pool, /readyz")
        self.assertEqual(by["S1"]["fields"], {"Ops": "Koffi"})
        self.assertEqual(by["S5"]["also"], "provider contract signed")
        self.assertIn("Start with S1, S3", p.stdout)
        self.assertIn("provider contract signed", p.stdout)

    def test_states_follow_what_is_done(self):
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "todo.md").write_text(TODO)
        self.run_atlas("roadmap", "docs/ROADMAP.md")
        self.assertEqual(self.states(), {"S1": "done", "S3": "done", "S2": "ready", "S4": "ready",
                                         "S5": "waiting", "S10": "waiting"})

    def test_an_unknown_reference_keeps_an_item_waiting(self):
        text = ROADMAP.replace("| S2 | Auth | Awa | Koffi | S1 |", "| S2 | Auth | Awa | Koffi | legal sign-off |")
        (self.root / "docs" / "ROADMAP.md").write_text(text)
        self.run_atlas("roadmap", "docs/ROADMAP.md")
        self.assertEqual(self.states()["S2"], "waiting")

    def test_a_status_column_and_an_id_remark_are_read(self):
        (self.root / "plan.md").write_text(
            "| ID | Task | Status | Depends on |\n|---|---|---|---|\n| A | One | Done | |\n| B | Two | In progress | A |\n"
            "| C (merged) | Three | | A |\n| D | Four | | B, C |\n")
        self.run_atlas("roadmap", "plan.md", "--name", "Plan B")
        self.assertEqual(self.states("plan-b"), {"A": "done", "B": "doing", "C": "ready", "D": "waiting"})

    def test_a_status_that_says_not_yet_is_not_progress(self):
        for cell, want in (("Not started", ""), ("not done", ""), ("Pas fait", ""), ("Non terminé", ""), ("To do", ""),
                           ("Not yet started", ""), ("Started", "doing"), ("En cours", "doing"), ("Done", "done"), ("Terminé", "done"),
                           ("Done, no blockers", "done"), ("Terminé, pas de régression", "done"),
                           ("Merged (no follow-up)", "done"), ("", "")):
            self.assertEqual(A.status_of(cell), want, cell)

    def test_a_cell_loses_its_emphasis_and_keeps_its_underscores(self):
        self.assertEqual(A.plain("**S1** adds `user_id` to _the_ users_table, see [doc](x.md)"),
                         "S1 adds user_id to the users_table, see doc")
        self.assertEqual(A.plain("T_01"), "T_01")

    def test_an_empty_task_list_does_not_hide_the_roadmap_file(self):
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "todo.md").write_text("# Notes\n\nNothing yet.\n")
        p = self.run_atlas("roadmap")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(self.spec()["nodes"]), 6)

    def test_the_task_list_is_the_default_roadmap(self):
        (self.root / "tasks").mkdir()
        (self.root / "tasks" / "todo.md").write_text(LEDGER + "\n| Dependency | State |\n|---|---|\n| Vendor | late |\n")
        p = self.run_atlas("roadmap")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.states(), {"T01": "done", "T03": "ready", "T04": "waiting"})
        self.run_atlas("roadmap", "--all")
        self.assertIn("T02", self.states())

    def test_without_a_task_list_a_roadmap_file_is_found(self):
        p = self.run_atlas("roadmap")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(self.spec()["nodes"]), 6)
        (self.root / "docs" / "ROADMAP.md").unlink()
        p = self.run_atlas("roadmap")
        self.assertEqual(p.returncode, 1)
        self.assertIn("no roadmap found", p.stderr)

    def test_maps_are_never_committed(self):
        self.run_atlas("roadmap")
        self.assertTrue((self.root / ".majesty" / "atlas" / "roadmap.html").is_file())
        self.assertTrue((self.root / ".majesty" / "atlas" / "index.html").is_file())
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True, env=self.env)
        staged = subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=self.root, capture_output=True, text=True).stdout
        self.assertNotIn("atlas", staged)
        self.assertIn("docs/ROADMAP.md", staged)

    def test_the_page_is_one_file_with_no_outside_request(self):
        self.run_atlas("roadmap")
        page = (self.root / ".majesty" / "atlas" / "roadmap.html").read_text()
        self.assertIsNone(re.search(r"https?://|<link|src=", page))
        self.assertIn("Can start now", page)             # the same facts as text
        self.assertEqual(page.count("class=\"node"), 6)
        self.assertIn("/readyz", page)

    def test_a_map_is_drawn_from_a_graph_and_escaped(self):
        p = self.run_atlas("draw", "-", "--name", "request", stdin=json.dumps(MAP))
        self.assertEqual(p.returncode, 0, p.stderr)
        page = (self.root / ".majesty" / "atlas" / "request.html").read_text()
        self.assertIn("Validates &lt;input&gt;", page)
        self.assertNotIn("Validates <input>", page.split("<script type=\"application/json\"")[0])
        self.assertIn("class=\"back\"", page)             # the edge that closes the loop
        self.assertIn("api/main.py", page)

    def test_a_map_that_cites_what_does_not_exist_is_refused(self):
        bad = {"nodes": [{"id": "a", "label": "A", "source": "nope.py"}, {"id": "a", "label": "Twin"},
                         {"id": "b", "label": "B"}], "edges": [{"from": "a", "to": "ghost"}]}
        p = self.run_atlas("draw", "-", "--name", "bad", stdin=json.dumps(bad))
        self.assertEqual(p.returncode, 1)
        for part in ("nope.py, which does not exist", "two nodes have the id a", "an edge goes to ghost, which is not a node"):
            self.assertIn(part, p.stderr)
        self.assertFalse((self.root / ".majesty" / "atlas" / "bad.html").exists())

    def test_a_map_too_big_or_without_edges_is_refused(self):
        many = {"nodes": [{"id": str(i), "label": str(i)} for i in range(41)], "edges": [{"from": "0", "to": "1"}]}
        self.assertTrue(any("more than a reader can follow" in p for p in A.check_spec(many, self.root)))
        loose = {"nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]}
        self.assertTrue(any("no edge" in p for p in A.check_spec(loose, self.root)))

    def test_list_says_which_map_is_out_of_date_and_refresh_draws_it_again(self):
        self.run_atlas("roadmap")
        self.run_atlas("draw", "-", "--name", "request", stdin=json.dumps(MAP))
        self.assertNotIn("out of date", self.run_atlas("list").stdout)
        f = self.root / "docs" / "ROADMAP.md"
        f.write_text(f.read_text() + "| S11 | Party | Awa | Koffi | S10 |\n")
        (self.root / "api" / "main.py").unlink()
        out = self.run_atlas("list").stdout
        self.assertIn("docs/ROADMAP.md changed", out)
        self.assertIn("api/main.py is gone", out)
        self.assertIn("roadmap (out of date)", A.brief_line(self.root))
        p = self.run_atlas("refresh", "roadmap")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("ROADMAP.md changed", self.run_atlas("list").stdout)
        self.assertEqual(self.run_atlas("refresh", "request").returncode, 1)  # its source is gone

    def test_mermaid_text(self):
        self.run_atlas("roadmap")
        out = self.run_atlas("mermaid", "roadmap").stdout
        self.assertTrue(out.startswith("flowchart LR\n"))
        self.assertIn('subgraph g0["Awa"]', out)
        self.assertIn("n0 --> n1", out)

    def test_layout_puts_each_item_after_what_it_waits_on_and_never_overlaps(self):
        spec, _ = A.build_roadmap(self.root, "docs/ROADMAP.md")
        lay = A.layout(spec)
        self.assertEqual(lay["depth"], {"S1": 0, "S3": 0, "S2": 1, "S4": 1, "S5": 2, "S10": 3})
        boxes = list(lay["pos"].values())
        self.assertEqual(len(set(boxes)), len(boxes))
        for x, y in boxes:
            self.assertLessEqual(x + A.W, lay["width"])
            self.assertLessEqual(y + A.H, lay["height"])

    def test_a_long_chain_does_not_hit_the_recursion_limit(self):
        n = 3000
        spec = {"kind": "map", "nodes": [{"id": str(i), "group": ""} for i in range(n)],
                "edges": [{"from": str(i), "to": str(i + 1)} for i in range(n - 1)]}
        self.assertEqual(A.layout(spec)["cols"], n)

    def test_the_brief_line_reads_only(self):
        self.assertEqual(A.brief_line(self.root), "")
        self.assertFalse((self.root / ".majesty").exists())


if __name__ == "__main__":
    unittest.main()
