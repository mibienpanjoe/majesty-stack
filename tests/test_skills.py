import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"
LEGACY = json.loads((SKILLS / "legacy-names.json").read_text())


def frontmatter(text: str) -> dict:
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    out, key = {}, None
    for line in m.group(1).splitlines():
        kv = re.match(r"([A-Za-z_-]+):\s*(.*)", line)
        if kv:
            key = kv.group(1)
            out[key] = kv.group(2).strip()
        elif key and line.startswith(" "):
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


class SkillsTest(unittest.TestCase):
    def skill_dirs(self):
        return sorted(d for d in SKILLS.iterdir() if d.is_dir())

    def test_every_folder_has_a_skill_file(self):
        for d in self.skill_dirs():
            self.assertTrue((d / "SKILL.md").is_file(), d.name)

    def test_name_matches_folder_and_description_is_set(self):
        for d in self.skill_dirs():
            fm = frontmatter((d / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual(fm.get("name"), d.name, f"{d.name}: name field")
            desc = fm.get("description", "").lstrip(">-| ").strip()
            self.assertGreater(len(desc), 20, f"{d.name}: description")

    def test_names_are_lowercase_kebab(self):
        for d in self.skill_dirs():
            self.assertRegex(d.name, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_no_skill_mentions_an_old_name(self):
        pat = re.compile(r"(?<![A-Za-z0-9-])(" + "|".join(map(re.escape, LEGACY)) + r")(?![A-Za-z0-9-])")
        for f in SKILLS.rglob("*"):
            if f.is_file() and f.name != "legacy-names.json" and f.suffix in {".md", ".yaml", ".json", ".py"}:
                hits = pat.findall(f.read_text(encoding="utf-8"))
                self.assertEqual(hits, [], f"{f.relative_to(REPO)} mentions {hits}")

    def test_skills_stay_within_their_token_budget(self):
        # A skill's text is re-sent on every model call while it is in context
        # (re-sent with every model call). Majesty's own skills: 4 KB. The
        # renamed ones: 6 KB, down from 8 when the advice current models follow unasked was cut (12-skill-text.md).
        own = set(LEGACY.values())
        for d in self.skill_dirs():
            size = (d / "SKILL.md").stat().st_size
            budget = 6144 if d.name in own else 4096
            self.assertLessEqual(size, budget, f"{d.name}/SKILL.md is {size} bytes, budget {budget}")

    def test_no_skill_asks_for_the_whole_gate_after_each_step(self):
        # The gate runs every check. Asked for after each edit, it took 151 minutes over 174 runs in a month of
        # sessions. A step gets the test that covers it, and the gate runs once per unit.
        often = re.compile(r"after (each|every)|each (one|step|edit)|every (step|edit)", re.I)
        for f in sorted(SKILLS.rglob("*.md")):
            for n, line in enumerate(f.read_text().splitlines(), 1):
                if "excalibur run" in line:
                    self.assertIsNone(often.search(line), f"{f.relative_to(REPO)}:{n} runs the gate too often")

    def test_quests_are_routed_shaped_small_and_name_real_things(self):
        quests_dir = SKILLS / "round-table" / "quests"
        quests = {f.stem for f in quests_dir.glob("*.md")}
        router = (SKILLS / "round-table" / "SKILL.md").read_text()
        routed = set(re.findall(r"\| `([a-z-]+)` \|", router))
        self.assertEqual(quests, routed, "quests on disk and in the router's table differ")
        known = {d.name for d in self.skill_dirs()} | quests | {"heraldry", "forge", "hoard", "coronation"}
        for name in sorted(quests):
            f = quests_dir / f"{name}.md"
            text = f.read_text()
            self.assertIn("## Steps", text, name)
            self.assertIn("## Done when", text, name)
            self.assertLessEqual(f.stat().st_size, 3072, f"{name}.md is over 3 KB")
            for ref in re.findall(r"`([a-z]+(?:-[a-z]+)*)`", text):
                self.assertIn(ref, known, f"{name}.md names `{ref}`, which is not a skill, quest or majesty command")

    def test_files_a_skill_names_in_its_folder_exist(self):
        for d in self.skill_dirs():
            text = (d / "SKILL.md").read_text(encoding="utf-8")
            # "`oracle`'s `scripts/field_flips.py`" names a file in another skill's folder.
            for owner, ref in set(re.findall(r"(?:`([a-z-]+)`'s `)?(?<![\w./-])(?:\$SKILL/)?((?:references|scripts|assets|quests)/[\w./-]+\.\w+)", text)):
                folder = SKILLS / owner if owner else d
                self.assertTrue((folder / ref).is_file(), f"{d.name}/SKILL.md names {ref}, which is not in {folder.name}")

    def test_every_new_name_exists(self):
        for old, new in LEGACY.items():
            self.assertTrue((SKILLS / new / "SKILL.md").is_file(), f"{old} -> {new}")


if __name__ == "__main__":
    unittest.main()
