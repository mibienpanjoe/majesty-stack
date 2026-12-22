"""The registry of enforced rules (scripts/decree.py) matches the code that enforces them."""
import importlib.machinery
import importlib.util
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import decree as D  # noqa: E402
import hookconf  # noqa: E402

MARKER = re.compile(r"^\s*#\s*(rule|exception):\s*([\w.-]+(?:/[\w-]+)?)\s*$", re.M)
LOGGED = re.compile(r"""rule=["']([\w.-]+)["']|fire\(root, agent, ["']([\w.-]+)["']|\(["']([\w]+\.[\w-]+)["'], [A-Z_]*REASON\)""")


def module(name: str):
    if (REPO / "scripts" / f"{name}.py").is_file():
        return importlib.import_module(name)
    loader = importlib.machinery.SourceFileLoader(f"decree_{name}", str(REPO / "scripts" / name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(f"decree_{name}", loader))
    loader.exec_module(mod)
    return mod


def markers() -> set:
    found = set()
    for f in (REPO / "tests").glob("test_*.py"):
        for kind, name in MARKER.findall(f.read_text()):
            found.add((kind, name))
    return found


class DecreeTest(unittest.TestCase):
    def test_each_rule_is_well_formed(self):
        ids = [r.id for r in D.RULES]
        self.assertEqual(len(ids), len(set(ids)), "duplicate rule id")
        for r in D.RULES:
            self.assertTrue(r.id.startswith(r.script + "."), r.id)
            self.assertIn(r.surface, D.SURFACES, r.id)
            self.assertIn(r.level, D.LEVELS, r.id)
            self.assertTrue(r.says, r.id)
            names = [e.name for e in r.exceptions]
            self.assertEqual(len(names), len(set(names)), r.id)
            for e in r.exceptions:
                self.assertIn(e.kind, D.KINDS, f"{r.id}/{e.name}")
                # a fact or the user's word is checked by code; a limit or free text has nothing to call
                self.assertEqual(e.verifier is not None, e.kind in ("fact", "user"), f"{r.id}/{e.name}")

    def test_each_verifier_exists(self):
        for r in D.RULES:
            for e in r.exceptions:
                if e.verifier:
                    script, name = e.verifier.split(":")
                    self.assertTrue(hasattr(module(script), name), f"{r.id}/{e.name}: {e.verifier} is not defined")

    def test_each_rule_and_exception_has_a_test_that_names_it(self):
        found = markers()
        missing = [r.id for r in D.RULES if ("rule", r.id) not in found]
        missing += [f"{r.id}/{e.name}" for r in D.RULES for e in r.exceptions
                    if ("exception", f"{r.id}/{e.name}") not in found]
        self.assertEqual(missing, [], "add a `# rule: ID` or `# exception: ID/NAME` line to the test that proves it")

    def test_no_test_names_a_rule_the_registry_lacks(self):
        known = {("rule", r.id) for r in D.RULES} | {("exception", f"{r.id}/{e.name}") for r in D.RULES
                                                      for e in r.exceptions}
        self.assertEqual(sorted(markers() - known), [])

    def test_each_hook_rule_logs_its_id_where_it_fires(self):
        logged, silent = set(), []
        for r in D.RULES:
            if r.surface in ("stop", "pre-tool", "git") and f'"{r.id}"' not in (REPO / "scripts" / r.script).read_text():
                silent.append(r.id)
        for name in ("excalibur", "regent", "heraldry", "warden"):
            for groups in LOGGED.findall((REPO / "scripts" / name).read_text()):
                logged.update(g for g in groups if g)
        self.assertEqual(silent, [], "a hook rule fires without its decree id in the code that logs it")
        self.assertEqual(sorted(logged - set(D.by_id())), [], "the code logs a rule id the registry lacks")

    def test_each_hook_rule_reaches_the_agents_whose_hooks_run_its_script(self):
        for r in D.RULES:
            reach = D.agents_for(r, hookconf.SPECS)
            if r.surface in ("git", "gate"):
                self.assertEqual(reach, sorted(hookconf.SPECS), r.id)
            else:
                self.assertIn("claude", reach, f"{r.id} reaches no Claude Code hook")
        stop = D.by_id()["regent.ship"]
        self.assertEqual(D.agents_for(stop, {"claude": [("Stop", "regent", "stop", None)], "codex": []}), ["claude"])


def ev(ts, event, rule="excalibur.unverified", obj=None, project="/p", detail="d"):
    e = {"ts": ts, "project": project, "event": event, "detail": detail, "rule": rule}
    return dict(e, object=obj) if obj else e


LATE = D._seconds("2026-12-20T00:00:00Z")


class PrecisionTest(unittest.TestCase):
    def how(self, events, now=LATE):
        return [r["how"] for r in D.episodes(events, now)]

    def test_a_rule_that_stops_firing_settled(self):
        runs = D.episodes([ev("2026-12-10T10:00:00Z", "block"), ev("2026-12-10T10:05:00Z", "block")], LATE)
        self.assertEqual([(r["how"], r["fired"]) for r in runs], [("settled", 2)])

    def test_firings_hours_apart_are_two_episodes(self):
        self.assertEqual(self.how([ev("2026-12-10T10:00:00Z", "block"), ev("2026-12-10T17:00:00Z", "block")]),
                         ["settled", "settled"])

    def test_an_override_the_same_files_later_disproved_is_contradicted(self):
        events = [ev("2026-12-10T10:00:00Z", "block", obj="t1"), ev("2026-12-10T10:01:00Z", "waived", obj="t1"),
                  ev("2026-12-10T20:00:00Z", "block", obj="t1")]
        self.assertEqual(self.how(events), ["contradicted", "settled"])

    def test_an_override_nothing_disproved_stood_and_a_recent_one_is_pending(self):
        events = [ev("2026-12-10T10:00:00Z", "block", obj="t1"), ev("2026-12-10T10:01:00Z", "waived", obj="t1"),
                  ev("2026-12-10T20:00:00Z", "block", obj="t2")]  # later work on other files proves nothing
        self.assertEqual(self.how(events), ["stood", "settled"])
        self.assertEqual(self.how(events[:2], now=D._seconds("2026-12-10T12:00:00Z")), ["pending"])

    def test_an_override_logged_without_its_files_is_unknown_and_not_judged(self):
        runs = D.episodes([ev("2026-12-10T10:00:00Z", "block"), ev("2026-12-10T10:01:00Z", "waived")], LATE)
        self.assertEqual([r["how"] for r in runs], ["unknown"])
        self.assertIsNone(D.precision(runs)["excalibur.unverified"]["precision"])

    def test_precision_is_the_share_of_judged_episodes_where_the_rule_was_right(self):
        events = [ev("2026-12-10T01:00:00Z", "block"),
                  ev("2026-12-10T08:00:00Z", "block", obj="a"), ev("2026-12-10T08:01:00Z", "waived", obj="a"),
                  ev("2026-12-10T09:00:00Z", "block", obj="a"),
                  ev("2026-12-12T08:00:00Z", "block", obj="b"), ev("2026-12-12T08:01:00Z", "gave-up", obj="b")]
        row = D.precision(D.episodes(events, LATE))["excalibur.unverified"]
        self.assertEqual((row["settled"], row["contradicted"], row["stood"], row["precision"]), (2, 1, 1, 0.75))

    def test_events_from_before_rule_ids_are_read_by_their_detail(self):
        self.assertEqual(D.rule_of({"event": "block", "detail": "screen not looked at"}), "excalibur.screen")
        self.assertEqual(D.rule_of({"event": "block", "detail": "stale: files changed"}), "excalibur.unverified")
        self.assertIsNone(D.rule_of({"event": "run", "detail": "verified"}))


if __name__ == "__main__":
    unittest.main()
