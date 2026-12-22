"""Prose rules for majesty's own writing.

1. No long dashes (U+2014 em dash, U+2013 en dash).
2. No colon in the middle of a sentence. A colon that ends a line, to
   introduce a list or a code block, is fine.

Code (fenced blocks and `inline`), URLs, YAML frontmatter and times like
20:04 are ignored. The skills renamed from older ones are
not checked (skills/legacy-names.json lists them).
"""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OWN_SKILLS = set(json.loads((REPO / "skills" / "legacy-names.json").read_text()).values())

DASHES = re.compile("[–—]")
MID_COLON = re.compile(r":(?=\s*\S)")  # a colon followed by more text on the same line


def checked_files():
    files = [*sorted(REPO.glob("*.md")), *sorted((REPO / "docs").rglob("*.md"))]
    for d in sorted((REPO / "skills").iterdir()):
        if d.is_dir() and d.name not in OWN_SKILLS:
            files += sorted(d.rglob("*.md"))
    return [f for f in files if f.is_file()]


def prose_lines(text: str):
    """(line number, line) for prose, with code, URLs and frontmatter removed."""
    lines = text.splitlines()
    i, fence = 0, None  # the open fence, e.g. "````", or None outside code
    if lines and lines[0] == "---":
        i = lines.index("---", 1) + 1
    for n, line in enumerate(lines[i:], start=i + 1):
        m = re.match(r"\s*(`{3,}|~{3,})(.*)$", line)
        if m:
            if fence is None:
                fence = m.group(1)
            elif m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None  # a fence closes only with the same character, at least as long, and nothing after
            continue
        if fence:
            continue
        line = re.sub(r"`[^`]*`", "", line)
        line = re.sub(r"\]\([^)]*\)", "]", line)       # markdown link targets
        line = re.sub(r'\b(media|src|srcset|href)="[^"]*"', "", line)  # attributes nobody reads, unlike alt
        line = re.sub(r"https?://\S+", "", line)
        line = re.sub(r"\b\d{1,2}:\d{2}\b", "", line)   # times
        yield n, line


def violations(path: Path):
    out = []
    for n, line in prose_lines(path.read_text(encoding="utf-8")):
        if DASHES.search(line):
            out.append(f"{path.relative_to(REPO)}:{n}: long dash")
        if MID_COLON.search(line.rstrip().rstrip("*_")):  # "**Label:**" ending a line is fine
            out.append(f"{path.relative_to(REPO)}:{n}: mid-sentence colon")
    return out


class ProseTest(unittest.TestCase):
    def test_no_long_dashes_and_no_mid_sentence_colons(self):
        found = [v for f in checked_files() for v in violations(f)]
        self.assertEqual(found, [], "\n" + "\n".join(found))

    def test_detector_catches_and_allows_the_right_things(self):
        bad = ["Done — mostly.", "Goal: one sentence.", "**Why:** because.", '<img src="a.png" alt="Goal: one">']
        good = ["Steps:", "**Then:**", "Run `a: b` now.", "At 20:04 it passed.", "See [x](http://a.b/c:d).", '<source media="(prefers-color-scheme: dark)">',
                "```\nkey: value\n```", "````md\n```json\n{\"a\": 1}\n```\nx: y\n````"]
        for t in bad:
            self.assertTrue(any(True for n, l in prose_lines(t)
                                if DASHES.search(l) or MID_COLON.search(l.rstrip())), t)
        for t in good:
            self.assertFalse(any(True for n, l in prose_lines(t)
                                 if DASHES.search(l) or MID_COLON.search(l.rstrip().rstrip("*_"))), t)


if __name__ == "__main__":
    unittest.main()
