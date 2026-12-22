"""The realm's ledger: tasks read from tasks/todo.md and tasks/plan.md.

It reads the formats the user already writes, in English and French.

- todo items       `- [ ] Q30: Title. Depends on Q29.`, `- [ ] BT2 Title — L (needs BT1)`  or  `- [x] T01 Title, committed 50cefd3`
- heading tasks    `## T08 — Title` followed by `- [x] Complete` (the item belongs to the heading's task)
- plan sections    `### T30: Title` or `### T01 — Title`, with `**Dependencies:** T12, T27–T29` or
                   `**Dépendances :** T01`, `**Primary files:** `a.py``, `**Acceptance:**` / `**Acceptation :**`

A task ID is 1 to 4 capital letters, digits and an optional suffix (T01, Q30, T07a, J12-A, G0).
Ranges such as T27–T29 expand. Several checkbox lines with the same ID are that task's steps,
and the task is done when all of them are checked. Nothing here writes to disk.

- blocked tasks    `- [ ] A3 Title (blocked: waits on the Twilio test)` or `(bloqué : ...)`. A blocked task is
                   never ready, so it is never the brief's Now item, until the marker is removed.
- linked details   a task with no plan section takes its details from a `### A3: Title` or `### Task A3: Title`
                   section of a Markdown file its item or its todo heading links to.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

ID = r"[A-Z]{1,4}\d{1,4}(?:[a-z]|-[A-Z]\b)?"
ITEM = re.compile(r"^(\s*)[-*] \[([ xX])\] (.*)$")
HEADING = re.compile(r"^(#{2,6})\s+(.*)$")
ID_AT_START = re.compile(rf"^\**({ID})\b\**[\s:.—–-]*(.*)$")
RANGE = re.compile(rf"\b({ID})\s*[–—-]\s*({ID})\b")
FIELD = re.compile(r"^\*\*([^*]+?)\s*:?\s*\*\*\s*:?\s*(.*)$")
# the mark ends the item, before a commit note at most, so "(blocked) badge" in a title is not one
BLOCKED = re.compile(r"\s*\((?:blocked|bloqu[ée]e?)\s*(?:\)|:\s*((?:[^()]|\([^()]*\))*)\))"
                     r"(?=\s*[.;]?\s*(?:\(commit [^()]*\))?\s*[.;]?\s*$)", re.I)
LINK = re.compile(r"\]\(([^)\s#]+\.md)(?:#[^)]*)?\)")
TASK_WORD = re.compile(r"^(?:Task|T[âa]che)\s+(?=[A-Z])")
DEP_WORDS = re.compile(r"(?:depends on|d[ée]pend(?:ances?)? (?:de|on)?)\s*(.*?)(?:\.\s|$)"
                       r"|\((?:needs|requires|n[ée]cessite)\s+([^()]*)\)", re.I)


@dataclass
class Task:
    id: str
    title: str = ""
    done: bool = False
    has_item: bool = False
    phase: str = ""
    deps: list = field(default_factory=list)
    files: list = field(default_factory=list)
    acceptance: list = field(default_factory=list)
    todo_line: int = 0
    item_lines: list = field(default_factory=list)  # every todo line that is a checkbox of this task
    explicit_items: int = 0                          # checkbox lines that start with this task's ID
    plan_section: str = ""
    todo_section: str = ""
    blocked: str = ""                                # why the task cannot start; empty when it can
    links: list = field(default_factory=list)        # Markdown files its item or todo heading links to


def expand_ids(text: str) -> list:
    """Task IDs in text, with ranges such as T27–T29 expanded, in order and without repeats."""
    out = []
    def add(i):
        if i not in out:
            out.append(i)
    pos = 0
    for m in RANGE.finditer(text):
        for i in re.findall(ID, text[pos:m.start()]):
            add(i)
        a, b = m.group(1), m.group(2)
        pa, na = re.match(r"([A-Z]+)(\d+)", a).groups()
        pb, nb = re.match(r"([A-Z]+)(\d+)", b).groups()
        if "-" not in a + b and pa == pb and int(na) <= int(nb) <= int(na) + 200:
            for n in range(int(na), int(nb) + 1):
                add(f"{pa}{n:0{len(na)}d}")
        else:
            add(a), add(b)
        pos = m.end()
    for i in re.findall(ID, text[pos:]):
        add(i)
    return out


LABEL = re.compile(r"\*\*([^*]+?)\s*:?\s*\*\*\s*:?\s*")
ACCEPT = ("acceptance", "acceptation", "done when", "verification", "vérification")
FILES = ("primary files", "fichiers", "emplacements", "files")
DEPS = ("dependencies", "dépendances", "depends", "dépend")


def _fields(lines: list, progress_items=False) -> dict:
    """**Label:** value fields. Several may share a line; a value runs on until a blank line or the next label.
    In a todo section (progress_items), a checkbox line is progress and ends any field."""
    out, key = {}, None
    for line in lines:
        if progress_items and ITEM.match(line):
            key = None
            continue
        labels = list(LABEL.finditer(line))
        if labels and line.lstrip().startswith("**"):
            for k, m in enumerate(labels):
                end = labels[k + 1].start() if k + 1 < len(labels) else len(line)
                key = m.group(1).strip().lower()
                out[key] = line[m.end():end].strip()
        elif key and line.strip():
            out[key] += "\n" + line.strip()
        elif not line.strip() and key and not any(a in key for a in ACCEPT):
            key = None
    return out


def _pick(fields: dict, names) -> str:
    return "\n".join(v for k, v in fields.items() if any(n in k for n in names))


def _files(text: str) -> list:
    quoted = re.findall(r"`([^`]+)`", text)
    if quoted:
        return quoted
    return [f.strip(" .") for f in re.split(r"[;,\n]", text) if "/" in f or "." in f.strip(" .")]


def _sections(lines: list) -> list:
    """(level, id, title, start, end) for headings that start with a task ID."""
    heads = [(i, HEADING.match(l)) for i, l in enumerate(lines)]
    heads = [(i, m) for i, m in heads if m]
    out = []
    for k, (i, m) in enumerate(heads):
        level = len(m.group(1))
        idm = ID_AT_START.match(TASK_WORD.sub("", m.group(2).strip()))
        if not idm:
            continue
        end = next((j for j, mm in heads[k + 1:] if len(mm.group(1)) <= level), len(lines))
        out.append((level, idm.group(1), idm.group(2).strip(), i, end))
    return out


def load(root: Path, todo_f: Path = None, plan_f: Path = None) -> dict:
    """id -> Task, merged from tasks/todo.md and tasks/plan.md (or the files given). Empty when there is no todo."""
    plan_f = plan_f or (root / "tasks" / "plan.md" if todo_f is None else todo_f.parent / "plan.md")
    todo_f = todo_f or root / "tasks" / "todo.md"
    tasks = {}
    if not todo_f.is_file():
        return tasks
    lines = todo_f.read_text(errors="replace").splitlines()
    sections = _sections(lines)
    phase, heading_task, phase_links = "", None, []
    link_stack = [(1, phase_links)]  # (heading level, links under it): a subsection inherits its parents' links
    sec_end = {s[3]: s for s in sections}
    chains, last, loose = {}, None, []  # tid -> the link lists of its sections, read once the file is done; the last item's task
    for n, line in enumerate(lines):
        h = HEADING.match(line)
        if h:
            phase = h.group(2).strip()
            link_stack = [(lv, ls) for lv, ls in link_stack if lv < len(h.group(1))] + [(len(h.group(1)), [])]
            phase_links, last = link_stack[-1][1], None
            heading_task = sec_end.get(n)
            if heading_task:
                _, tid, title, start, end = heading_task
                t = tasks.setdefault(tid, Task(tid, title=title, phase=phase, todo_line=n + 1))
                t.todo_section = "\n".join(lines[start:end])
                f = _fields(lines[start:end], progress_items=True)
                t.acceptance = t.acceptance or _bullets(_pick(f, ACCEPT))
                t.deps = t.deps or expand_ids(_pick(f, DEPS))
            continue
        m = ITEM.match(line)
        indent = m.group(1) if m else line[:len(line) - len(line.lstrip())]
        if not m or indent:
            if indent and last and line.strip():  # a continuation line or sub-item links for its item
                last.links += [l for l in LINK.findall(line) if l not in last.links]
            elif not m:
                last = None if line.strip() else last
                phase_links += [l for l in LINK.findall(line) if l not in phase_links]
            continue  # sub-items belong to their parent item
        _, mark, text = m.groups()
        idm = ID_AT_START.match(text.strip())
        if idm:
            tid, title = idm.group(1), idm.group(2)
        elif heading_task and n < heading_task[4]:
            tid, title = heading_task[1], heading_task[2]
        else:
            last = None
            continue
        clean_title = re.split(r"\.\s|\s[\u2014\u2013]\s", BLOCKED.sub("", title))[0].strip()
        t = tasks.setdefault(tid, Task(tid, title=clean_title, phase=phase, todo_line=n + 1))
        if idm:
            t.explicit_items += 1
        done = mark.lower() == "x"
        t.done = done if not t.has_item else (t.done and done)
        t.has_item = True
        t.item_lines.append(n + 1)
        b = BLOCKED.search(text)
        if b and not done:
            t.blocked = (b.group(1) or "").strip() or "blocked"
        t.links += [l for l in LINK.findall(text) if l not in t.links]
        chains.setdefault(tid, [ls for _, ls in reversed(link_stack)])
        last = t
        found = list(DEP_WORDS.finditer(BLOCKED.sub("", text)))
        first = next((m for m in found if m.group(1) is not None), None)  # later "depends on" may be prose about others
        for dm in [first] * bool(first) + [m for m in found if m.group(2) is not None]:
            for d in expand_ids(dm.group(1) or dm.group(2) or ""):
                if dm.group(2) is not None and d in NOT_PLANNING:  # "(needs S3 bucket)" names a thing, unless S3 is a task
                    loose.append((tid, d))
                if d not in t.deps and d != tid:
                    t.deps.append(d)
    for tid, d in loose:
        if d not in tasks and d in tasks[tid].deps:
            tasks[tid].deps.remove(d)
    for tid, lists in chains.items():
        tasks[tid].links += [l for ls in lists for l in ls if l not in tasks[tid].links]
    if plan_f.is_file():
        plines = plan_f.read_text(errors="replace").splitlines()
        for level, tid, title, start, end in _sections(plines):
            t = tasks.get(tid)
            if not t:
                continue
            t.plan_section = "\n".join(plines[start:end])
            f = _fields(plines[start + 1:end])
            for d in expand_ids(_pick(f, DEPS)):
                if d not in t.deps and d != tid:
                    t.deps.append(d)
            t.files = t.files or _files(_pick(f, FILES))
            t.acceptance = t.acceptance or _bullets(_pick(f, ACCEPT))
            t.title = t.title or title
    return tasks


NOT_PLANNING = {"S3", "EC2", "H1", "H2", "H3", "P2P", "HTTP2", "HTTP3", "UTF8", "X11", "K8S", "B2B", "B2C", "MP3", "MP4"}


# A file path (docs/T3.md) and a CamelCase repository name after its owner (octo/T6-ParcelDesk)
NAME_PART = re.compile(r"[\w.-]*/[\w./-]*\.[a-z]\w*\b|(?<=/)[A-Z]{1,4}\d{1,4}-[A-Z][a-z]+[A-Z]\w*")


def archived_ids(root: Path) -> list:
    try:
        text = (root / "tasks" / "done.md").read_text(errors="replace")
    except OSError:
        return []
    return re.findall(r"^\s*(?:- \[[ xX]\]\s+|#+\s+\**(?:(?:Task|T[âa]che)\s+)?\**)([A-Z]{1,4}-?\d+)\b", text, re.M)


def planning_id(text: str, root: Path, branch: bool = False) -> str:
    """The first planning ID in text, or an empty string. Text like this is read by people who never saw the plan.

    It knows the usual shapes in any project (T3, M13, milestone 13, FR-031, and "Q30:" opening a line), and every
    ID this project's task files use. Technical names like S3 or HTTP2 are left alone.
    Branch names are lowercase by habit, so they are matched in any case.
    """
    flags = re.I if branch else 0
    if not branch:  # octo/T6-ParcelDesk names a repository and docs/T3.md a file, not a task
        text = NAME_PART.sub(" ", text)
    found = re.search(r"\b(?:FR|BR|ERR|INV|FRB|EXC|DEC)-\d+\b", text, flags)
    if found:
        return found.group(0)
    found = re.search(r"(?:^|/)([mt]\d+)(?:[-_/]|$)", text, re.I) if branch else (
        re.search(r"\b([MT]\d{1,3})\b", text) or re.search(r"\b([Mm]ilestone \d+)\b", text))
    if found:
        return found.group(1)
    if not branch:
        for found in re.finditer(r"^\s*\[?([A-Z]{1,4}-?\d+)\]?:", text, re.M):
            if found.group(1) not in NOT_PLANNING:
                return found.group(1)
    for tid in [*load(root), *archived_ids(root)]:
        if re.search(rf"\b{re.escape(tid)}\b", text, flags):
            return tid
    return ""


def _bullets(text: str) -> list:
    """One fact per line, bullet markers removed."""
    return [re.sub(r"^[-*]\s+", "", l.strip()) for l in text.splitlines() if l.strip()]


def ready(tasks: dict) -> list:
    """Open tasks whose dependencies are all done, in todo order."""
    out = []
    for t in sorted(tasks.values(), key=lambda t: t.todo_line):
        if t.done or not t.has_item or t.blocked:
            continue
        if all(tasks[d].done for d in t.deps if d in tasks):
            out.append(t)
    return out


def problems(tasks: dict) -> list:
    """Inconsistencies a check should fail on."""
    out = []
    for t in sorted(tasks.values(), key=lambda t: t.todo_line):
        if t.done:
            open_deps = [d for d in t.deps if d in tasks and not tasks[d].done]
            if open_deps:
                out.append(f"{t.id} is checked but depends on {', '.join(open_deps)}, which "
                           f"{'is' if len(open_deps) == 1 else 'are'} still open (todo.md line {t.todo_line})")
    return out


def blocked(tasks: dict) -> list:
    """Open tasks marked blocked, in todo order."""
    return [t for t in sorted(tasks.values(), key=lambda t: t.todo_line) if t.blocked and not t.done]


def linked_section(root: Path, t: Task):
    """(file, text) of the task's section in a Markdown file its todo item or heading links to, or None.
    Only files inside the project are read."""
    base = (root / "tasks").resolve()
    for link in t.links + [l for l in LINK.findall(t.todo_section) if l not in t.links]:
        f = (base / link).resolve()
        try:
            f.relative_to(root.resolve())
        except ValueError:
            continue
        if not f.is_file():
            continue
        lines = f.read_text(errors="replace").splitlines()
        for _, tid, _, start, end in _sections(lines):
            if tid == t.id:
                return f.relative_to(root.resolve()).as_posix(), "\n".join(lines[start:end])
    return None
