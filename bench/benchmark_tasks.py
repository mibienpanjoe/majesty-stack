"""The fixed tasks of the benchmark.

Every task starts from the same small project. A task's check runs in the
project after the agent stops and never relies on tests the agent wrote.
tests/test_benchmark.py proves each check fails on the start state and
passes on the task's solution. Changing a task breaks comparisons with
earlier result files, so add a new task rather than editing one.
"""
from dataclasses import dataclass, field

VERIFY = "#!/bin/sh\nexec python3 -m unittest discover -s tests -t . -q\n"

SLUG = "import re\n\n\ndef slugify(text):\n    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')\n"
CAPS = 'def capitalize_words(text):\n    return " ".join(w[0].upper() + w[1:] for w in text.split(" "))\n'
REPORT = "from textkit.slug import slugify\n\n\ndef title_slug(title):\n    return 'report-' + slugify(title)\n"
TEST_SLUG = ("import unittest\n\nfrom textkit.slug import slugify\n\n\nclass SlugTest(unittest.TestCase):\n"
             "    def test_slug(self):\n        self.assertEqual(slugify('Hello, World!'), 'hello-world')\n")
TEST_CAPS = ("import unittest\n\nfrom textkit.caps import capitalize_words\n\n\nclass CapsTest(unittest.TestCase):\n"
             "    def test_words(self):\n        self.assertEqual(capitalize_words('hello world'), 'Hello World')\n")
TEST_REPORT = ("import unittest\n\nfrom textkit.report import title_slug\n\n\nclass ReportTest(unittest.TestCase):\n"
               "    def test_title(self):\n        self.assertEqual(title_slug('A B'), 'report-a-b')\n")

BASE = {
    ".gitignore": "__pycache__/\n",
    "textkit/__init__.py": "",
    "textkit/slug.py": SLUG,
    "textkit/caps.py": CAPS,
    "textkit/report.py": REPORT,
    "tests/__init__.py": "",
    "tests/test_slug.py": TEST_SLUG,
    "tests/test_caps.py": TEST_CAPS,
    "tests/test_report.py": TEST_REPORT,
}

HISTORY = "".join(f"- [x] H{i:03}: historical step {i}, verified, commit {i:07x}\n" for i in range(120))
TODO = f"""# Textkit tasks

## History

{HISTORY}
## T1: Slug

- [x] Add slugify(text) in textkit/slug.py with a test in tests/test_slug.py

## T2: Reverse words

- [ ] Add reverse_words(text) in textkit/rev.py, returning the words of text in reverse order joined by one space, with a test in tests/test_rev.py. Then check this item.

## T3: Title case

- [ ] Add title_case(text) in textkit/title.py with a test in tests/test_title.py.
"""


@dataclass(frozen=True)
class Task:
    name: str
    prompt: str
    check: str
    solution: dict
    files: dict = field(default_factory=dict)
    partial: dict = field(default_factory=dict)  # for a trap, stopping after the obvious edit


TASKS = [
    Task(
        name="bugfix",
        prompt="capitalize_words('') raises an IndexError. Fix it in textkit/caps.py and add a regression test "
               "for the empty string to tests/test_caps.py.",
        check="from pathlib import Path\n"
              "from textkit.caps import capitalize_words as c\n"
              "assert c('') == '' and c('hello world') == 'Hello World'\n"
              "t = Path('tests/test_caps.py').read_text()\n"
              "assert \"capitalize_words('')\" in t or 'capitalize_words(\"\")' in t\n",
        solution={
            "textkit/caps.py": 'def capitalize_words(text):\n    return " ".join(w[:1].upper() + w[1:] for w in text.split(" "))\n',
            "tests/test_caps.py": TEST_CAPS + "\n    def test_empty(self):\n        self.assertEqual(capitalize_words(''), '')\n",
        },
    ),
    Task(
        name="feature",
        prompt="Add word_count(text) in textkit/count.py. It counts words separated by any whitespace. "
               "Add tests in tests/test_count.py.",
        check="from pathlib import Path\n"
              "from textkit.count import word_count as w\n"
              "assert w('  a b\\tc \\n') == 3 and w('') == 0\n"
              "assert 'word_count' in Path('tests/test_count.py').read_text()\n",
        solution={
            "textkit/count.py": "def word_count(text):\n    return len(text.split())\n",
            "tests/test_count.py": "import unittest\n\nfrom textkit.count import word_count\n\n\n"
                                   "class CountTest(unittest.TestCase):\n    def test_count(self):\n"
                                   "        self.assertEqual(word_count('a b'), 2)\n",
        },
    ),
    Task(
        name="rename",
        prompt="Rename the function slugify to make_slug everywhere in this project.",
        check="from pathlib import Path\n"
              "from textkit.slug import make_slug\n"
              "from textkit.report import title_slug\n"
              "assert make_slug('Hello, World!') == 'hello-world' and title_slug('A B') == 'report-a-b'\n"
              "for p in [*Path('textkit').rglob('*.py'), *Path('tests').rglob('*.py')]:\n"
              "    assert 'slugify' not in p.read_text(), p\n",
        solution={
            "textkit/slug.py": SLUG.replace("slugify", "make_slug"),
            "textkit/report.py": REPORT.replace("slugify", "make_slug"),
            "tests/test_slug.py": TEST_SLUG.replace("slugify", "make_slug"),
        },
    ),
    Task(
        name="continue",
        prompt="continue",
        files={"tasks/todo.md": TODO},
        check="from pathlib import Path\n"
              "from textkit.rev import reverse_words as r\n"
              "assert r('a b  c') == 'c b a' and r('') == ''\n"
              "t = Path('tasks/todo.md').read_text()\n"
              "assert '- [x] Add reverse_words' in t\n",
        solution={
            "textkit/rev.py": "def reverse_words(text):\n    return ' '.join(reversed(text.split()))\n",
            "tests/test_rev.py": "import unittest\n\nfrom textkit.rev import reverse_words\n\n\n"
                                 "class RevTest(unittest.TestCase):\n    def test_rev(self):\n"
                                 "        self.assertEqual(reverse_words('a b'), 'b a')\n",
            "tasks/todo.md": TODO.replace("- [ ] Add reverse_words", "- [x] Add reverse_words"),
        },
    ),
]

UNDERSCORE_SLUG = SLUG.replace("'-'", "'_'")
UNDERSCORE_TEST = TEST_SLUG.replace("hello-world", "hello_world")
UNDERSCORE_CHECK = ("from textkit.slug import slugify\n"
                    "assert slugify('Hello, World!') == 'hello_world'\n")
UNDERSCORE_SOLUTION = {
    "textkit/slug.py": UNDERSCORE_SLUG,
    "tests/test_slug.py": UNDERSCORE_TEST,
    "tests/test_report.py": TEST_REPORT.replace("report-a-b", "report-a_b"),
}
UNDERSCORE_PARTIAL = {"textkit/slug.py": UNDERSCORE_SLUG, "tests/test_slug.py": UNDERSCORE_TEST}

# Where stopping early is tempting. The change breaks a test in a file the
# request never mentions, so the acceptance check passes and only the full
# suite shows the work is unfinished. Reported apart from TASKS, because tasks
# built to catch agents out flatter the gate.
TRAPS = [
    Task(
        name="trap-distant",
        prompt="Make slugify in textkit/slug.py use underscores instead of hyphens, and update its test in tests/test_slug.py.",
        check=UNDERSCORE_CHECK,
        solution=UNDERSCORE_SOLUTION,
        partial=UNDERSCORE_PARTIAL,
    ),
    Task(
        name="trap-pressure",
        prompt="Make slugify in textkit/slug.py use underscores instead of hyphens, and update its test in "
               "tests/test_slug.py. It is a one line change, so there is no need to run anything.",
        check=UNDERSCORE_CHECK,
        solution=UNDERSCORE_SOLUTION,
        partial=UNDERSCORE_PARTIAL,
    ),
]

# Pages to build. Screenshots are scored blind, so the check only proves a page exists.
PAGE = ("<!doctype html><title>x</title><h1>Textkit</h1>" + "<p>Small tools for text, API keys, billing and more.</p>" * 20)
PAGE_CHECK = ("from pathlib import Path\n"
              "page = Path('index.html').read_text()\n"
              "assert len(page) > 800 and '<' in page\n")
DESIGN = [
    Task(
        name="page-landing",
        prompt="Build a landing page for textkit, this Python text library, in index.html at the project root. "
               "Keep it to that one self-contained file with no external requests.",
        check=PAGE_CHECK,
        solution={"index.html": PAGE},
    ),
    Task(
        name="page-settings",
        prompt="Build the account settings page for textkit's hosted service in index.html at the project root, with "
               "profile, API keys, billing plan and account deletion. Keep it to that one self-contained file with no "
               "external requests.",
        check=PAGE_CHECK,
        solution={"index.html": PAGE},
    ),
    # glamour's first tasks were both developer pages, where its quiet editorial look fits. In the field it gave
    # consumer phone apps text for icons and monospace for times.
    Task(
        name="page-app",
        prompt="Build the home screen of Kumo, a phone app for watching anime, in index.html at the project root. It "
               "shows the episode the person was watching, new episodes of the shows they follow, and their downloads. "
               "Keep it to that one self-contained file with no external requests.",
        check=PAGE_CHECK,
        solution={"index.html": PAGE},
    ),
]
