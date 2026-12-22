import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIBE = REPO / "scripts" / "scribe"

SUITE = {
    "documentation-map.md": "# Map\n\n- [SRS](product/srs.md)\n- [Contract](architecture/contract-invariants.md)\n"
                            "- [Transition](architecture/transition.md)\n- [Architecture](architecture/system-architecture.md)\n"
                            "- [Decisions](product/decision-register.md)\n- [ADR](adr/0001-monolith.md)\n",
    "product/srs.md": "# SRS\n\n### FR-030. Messages\n- **FR-031.** The system MUST reply.\n\n"
                      "- **BR-01.** One merchant per store.\n- **ERR-01.** Unknown product.\n",
    "architecture/contract-invariants.md": "# Contract\n\n**INV-01. Tenant isolation**\nScoped by merchant.\n\n"
                                           "**INV-02 — Conversation scope**\nOld form still reads.\n",
    "architecture/transition.md": "# Transition\n\n### Store (owns: INV-01, INV-02)\nStore is the only DB user.\n",
    "architecture/system-architecture.md": "# Architecture\n\n## Store\nEnforces INV-01 and INV-02.\n\n"
                                           "## Traceability\n| FR-030 | Store |\n\nSee ADR-0001 and DEC-01.\n",
    "product/decision-register.md": "# Decisions\n\n| ID | Decision | Status |\n|---|---|---|\n| DEC-01 | Monolith | selected |\n",
    "adr/0001-monolith.md": "# ADR-0001. Modular monolith\n",
}


class ScribeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for name, text in SUITE.items():
            f = self.root / "docs" / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)

    def tearDown(self):
        self._tmp.cleanup()

    def edit(self, name, old, new):
        f = self.root / "docs" / name
        text = f.read_text()
        self.assertIn(old, text)
        f.write_text(text.replace(old, new))

    def check(self):
        p = subprocess.run([sys.executable, str(SCRIBE), "check", "--root", str(self.root)],
                           capture_output=True, text=True)
        return p.returncode, p.stdout

    def assert_problem(self, fragment):
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(fragment, out)

    def test_valid_suite_passes(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_nothing_to_check_without_a_map(self):
        (self.root / "docs" / "documentation-map.md").unlink()
        code, out = self.check()
        self.assertEqual(code, 0)
        self.assertIn("nothing to check", out)

    def test_duplicate_definition(self):
        self.edit("product/srs.md", "- **BR-01.**", "- **FR-031.** Again.\n- **BR-01.**")
        self.assert_problem("FR-031 is defined twice")

    def test_dangling_reference(self):
        self.edit("architecture/system-architecture.md", "See ADR-0001", "Also FR-099. See ADR-0001")
        self.assert_problem("references FR-099, which is not defined")

    def test_missing_adr(self):
        self.edit("architecture/system-architecture.md", "ADR-0001", "ADR-0002")
        self.assert_problem("docs/adr/0002-*.md does not exist")

    def test_invariant_without_owner_or_enforcement(self):
        self.edit("architecture/contract-invariants.md", "Old form still reads.\n", "Old form still reads.\n\n**INV-03. New**\nx\n")
        self.assert_problem("INV-03 has no owner in architecture/transition.md")
        self.assert_problem("INV-03 has no enforcement point")

    def test_fr_group_missing_from_architecture(self):
        self.edit("architecture/system-architecture.md", "| FR-030 | Store |", "| | Store |")
        self.assert_problem("FR-030 is not in the traceability matrix")

    def test_component_missing_from_architecture(self):
        self.edit("architecture/transition.md", "### Store (owns:", "### Gateway (owns:")
        self.assert_problem('component "Gateway" from transition.md is not in system-architecture.md')

    def test_broken_link_and_unreachable_doc(self):
        self.edit("documentation-map.md", "(adr/0001-monolith.md)", "(adr/0001-gone.md)")
        self.assert_problem("links to adr/0001-gone.md, which does not exist")
        self.assert_problem("adr/0001-monolith.md is not reachable from documentation-map.md")


    def test_status_table_may_repeat_decision_ids(self):
        self.edit("product/decision-register.md", "| DEC-01 | Monolith | selected |\n",
                  "| DEC-01 | Monolith | selected |\n\n## Status\n\n| ID | Status |\n|---|---|\n| DEC-01 | resolved |\n")
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_project_prefixed_ids(self):
        self.edit("product/decision-register.md", "| DEC-01 |", "| DEC-01 |\n| APP-DEC-002 | Prefixed | open |\n|")
        self.edit("architecture/system-architecture.md", "and DEC-01.", "and DEC-01 and APP-DEC-002.")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.edit("architecture/system-architecture.md", "APP-DEC-002.", "APP-DEC-003.")
        self.assert_problem("references APP-DEC-003, which is not defined")

    def test_unprefixed_shorthand_resolves_only_when_unique(self):
        self.edit("product/decision-register.md", "| DEC-01 |", "| DEC-01 |\n| APP-DEC-002 | A | open |\n|")
        self.edit("architecture/system-architecture.md", "and DEC-01.", "and DEC-01 and DEC-002.")
        self.assertEqual(self.check()[0], 0)
        self.edit("product/decision-register.md", "| APP-DEC-002 |", "| OPS-DEC-002 | B | open |\n| APP-DEC-002 |")
        self.assert_problem("references DEC-002, which is not defined")

    def test_url_encoded_link(self):
        (self.root / "docs" / "adr" / "Icon direction.png").write_text("png")
        self.edit("adr/0001-monolith.md", "# ADR-0001. Modular monolith\n", "# ADR-0001. Modular monolith\n\n![icon](Icon%20direction.png)\n")
        code, out = self.check()
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
