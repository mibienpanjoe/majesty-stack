"""Every rule sentence in a skill has a ledger entry, and coverage only goes up (scripts/decree.py)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import decree as D  # noqa: E402

SPECS = {"claude": [("Stop", "excalibur", "stop", None)], "cursor": []}


class LedgerTest(unittest.TestCase):
    def test_every_skill_rule_has_its_entry_and_every_entry_its_sentence(self):
        self.assertEqual(D.ledger_problems(), [])

    def test_coverage_never_goes_down_and_open_rules_never_grow(self):
        floor = json.loads((REPO / "skills" / D.FLOOR).read_text())
        now = D.coverage()
        self.assertLessEqual(now["open"], floor["open"], "a new rule a check could decide has no check")
        for agent, share in floor["agents"].items():
            self.assertGreaterEqual(now["agents"].get(agent, 0), share, f"coverage went down for {agent}")


class LedgerFixtureTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_x.py").write_text("class T:\n    def test_real(self):\n        pass\n")
        self.skill = self.root / "skills" / "squire-x"
        self.skill.mkdir(parents=True)
        self.write("---\nname: squire-x\n---\nRead the brief. Never merge a PR alone.\n\n```\nnever in code\n```\n")

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text):
        (self.skill / "SKILL.md").write_text(text)

    def ledger(self, **entries):
        (self.skill / "rules.json").write_text(json.dumps(entries))

    def problems(self):
        return D.ledger_problems(self.root / "skills")

    def key(self, sentence="Never merge a PR alone."):
        return D.sentence_key(sentence)

    def test_only_rule_sentences_outside_code_count(self):
        self.assertEqual(list(D.skill_rules(self.skill).values()), [("SKILL.md", "Never merge a PR alone.")])

    def test_a_new_rule_with_no_entry_fails(self):
        self.ledger()
        self.assertIn("no ledger entry", " ".join(self.problems()))

    def test_an_entry_whose_sentence_is_gone_fails(self):
        self.ledger(**{self.key(): {"level": "judgment", "why": "w"}, "0123456789ab": {"level": "fact", "text": "old"}})
        self.assertEqual(len(self.problems()), 1)
        self.assertIn("is gone", self.problems()[0])

    def test_an_entry_naming_a_check_that_does_not_exist_fails(self):
        for entry in ({"level": "blocks", "by": "heraldry.no-such"}, {"level": "nudges", "by": "excalibur.unverified"},
                      {"level": "test", "by": "tests/test_x.py::test_gone"}, {"level": "judgment"}, {"level": "maybe"}):
            self.ledger(**{self.key(): entry})
            self.assertEqual(len(self.problems()), 1, entry)
        for entry in ({"level": "blocks", "by": "excalibur.unverified"}, {"level": "test", "by": "tests/test_x.py::test_real"},
                      {"level": "open", "why": "a hook could"}):
            self.ledger(**{self.key(): entry})
            self.assertEqual(self.problems(), [], entry)

    def test_coverage_counts_a_hook_rule_only_for_the_agents_it_reaches(self):
        self.write("Never merge a PR alone. Always run the gate. Do not paste graphs.\n")
        self.ledger(**{self.key(): {"level": "blocks", "by": "excalibur.unverified"},
                       self.key("Always run the gate."): {"level": "test", "by": "tests/test_x.py::test_real"},
                       self.key("Do not paste graphs."): {"level": "open", "why": "a hook could"}})
        cov = D.coverage(self.root / "skills", SPECS)
        self.assertEqual((cov["open"], cov["enforced"]), (1, 2))
        self.assertEqual(cov["agents"], {"claude": 0.67, "cursor": 0.33})


if __name__ == "__main__":
    unittest.main()
