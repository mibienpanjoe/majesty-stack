"""decree: every rule majesty's hooks and gates enforce, in one place.

Each rule names the script that enforces it, the surface it runs on, its level
and the exceptions that let it stand down. Each exception names the function
that verifies it, or says it is a limit or the user's own words, or a free-text
waiver the report must repeat.

Surfaces. "git" (a git hook, every agent and every person), "gate" (a run of
`excalibur run`, every agent), and the agent hooks "stop", "pre-tool" and
"prompt", whose reach per agent comes from hookconf.SPECS.

Cursor's headless `cursor-agent -p` fires no stop hook, so a stop rule reaches
Cursor in the editor only. `excalibur cursor` wraps headless runs for the gate.

Levels. "blocks" means the action cannot go on until the rule is met or an
exception holds. "nudges" means the agent is told, once or a few times, and
may go on. A rule kept only in prose is not listed here, which is the point.

tests/test_decree.py holds the registry to the code. Each verifier must exist,
each rule and exception must be named by a test (a `# rule: ID` or
`# exception: ID/NAME` line in tests/), and each rule's firing logs its id.
"""
import collections
import json
import re
from collections import namedtuple
from pathlib import Path

Rule = namedtuple("Rule", "id script surface level says exceptions")
Exception_ = namedtuple("Exception_", "name kind verifier says")

KINDS = ("fact", "user", "limit", "free-text")
SURFACES = ("git", "gate", "stop", "pre-tool", "prompt")
LEVELS = ("blocks", "nudges")
# the agent hook events each surface needs, by hookconf's event names
HOOK_EVENT = {"stop": "stop", "pre-tool": "pre-tool", "prompt": "prompt"}


def fact(name, verifier, says):
    return Exception_(name, "fact", verifier, says)


def user(name, verifier, says):
    return Exception_(name, "user", verifier, says)


def limit(name, says):
    return Exception_(name, "limit", None, says)


def free_text(name, says):
    return Exception_(name, "free-text", None, says)


WAIVED = free_text("waived", "`excalibur waive REASON` records why the gate cannot verify here, and the report says "
                             "NOT verified with that reason")

ATTRIBUTION_ALLOWED = user("allowed", "realms:attribution_allowed",
                           "the user set \"attribution\": \"allow\" in ~/.majesty/preferences.json")

RULES = [
    Rule("excalibur.unverified", "excalibur", "stop", "blocks",
         "a session that changed files ends only after a passing gate run on those exact files",
         [fact("unchanged", "excalibur:tree_is_clean", "nothing differs from where the session started"),
          fact("brought-in", "excalibur:brought_in_only", "the change came from a pull or a checkout, not an edit"),
          limit("max-blocks", "after MAX_BLOCKS blocks it warns instead, and the report says NOT verified"),
          WAIVED]),
    Rule("excalibur.screen", "excalibur", "stop", "blocks",
         "a changed screen is looked at (`excalibur seen SHOT`) before the session ends",
         [fact("not-yours", "excalibur:brought_from_base", "the file holds exactly what a remote default branch "
                                                           "holds, so it came in with others' work"),
          limit("max-blocks", "after MAX_BLOCKS blocks it warns instead"), WAIVED]),
    Rule("excalibur.line", "excalibur", "stop", "blocks",
         "when files changed and the gate verified them, the last message gives the gate's result line",
         [fact("question", "excalibur:line_owed", "the answer ends on a question, so it reports no result yet"),
          limit("no-transcript", "with no readable last message there is nothing to check"),
          limit("max-blocks", "after LINE_BLOCKS blocks it warns instead")]),
    Rule("excalibur.new-errors", "excalibur", "gate", "blocks",
         "a check fails the gate on any error that is not known debt",
         [fact("known-debt", "excalibur:load_baseline", "errors recorded at setup pass, and only new ones block"),
          fact("inherited", "excalibur:base_failures", "the same errors were recorded by a gate run on the commit "
                                                       "this branch starts from"),
          fact("elsewhere-only", "excalibur:elsewhere_only", "the check's script exists only on another branch")]),
    Rule("excalibur.conflict", "excalibur", "gate", "blocks",
         "an unresolved merge conflict fails the gate", []),
    Rule("excalibur.stale-pass", "excalibur", "gate", "blocks",
         "a pass counts only for the files it ran on",
         [fact("pruned-only", "excalibur:pruned_only", "only untracked files nothing names were deleted since")]),
    Rule("excalibur.tests-changed", "excalibur", "gate", "nudges",
         "existing tests that lost lines are named, and the report says why", []),
    Rule("excalibur.tests-added", "excalibur", "gate", "nudges",
         "a branch that adds five tests or more and removes none is named", []),
    Rule("regent.ledger", "regent", "stop", "blocks",
         "tasks/todo.md passes `regent check` before the session ends",
         [limit("max-blocks", "after LEDGER_BLOCKS blocks it stops asking for the rest of the session")]),
    Rule("regent.more", "regent", "stop", "blocks",
         "while `regent queue start` is active, the agent takes the next ready task until none can start or `regent queue stop` runs",
         [fact("question", "regent:asks_user", "the answer ends on a question to the user"),
          limit("stuck", "a task sent STUCK times and still open is left to the user")]),
    Rule("regent.ship", "regent", "stop", "nudges",
         "verified work edited in this turn on the user's own repository is committed and opened as a PR, once",
         [fact("not-this-turn", "regent:edited_this_turn", "no file changed during this turn, so it was not an editing turn"),
          user("hold", "regent:held_back", "the user said not to commit or push yet"),
          fact("question", "regent:asks_user", "the answer ends on a question to the user"),
          fact("not-mine", "realms:repo_ownership", "the repository is not the user's own"),
          fact("never-commit", "warden:forbidden", "the file is on the never-commit list"),
          fact("kept-local", "regent:uncommitted", "git ignores the file through .git/info/exclude, and the brief "
                                                 "shows that decision to the user")]),
    Rule("heraldry.attribution", "heraldry", "pre-tool", "blocks",
         "a commit message or PR text carries no AI attribution", [ATTRIBUTION_ALLOWED]),
    Rule("heraldry.planning-id", "heraldry", "pre-tool", "blocks",
         "branch names, commit subjects and PR titles carry no planning ids", []),
    Rule("heraldry.commit-format", "heraldry", "pre-tool", "blocks",
         "a commit subject follows the format CONTRIBUTING.md states", []),
    Rule("heraldry.draft", "heraldry", "pre-tool", "blocks",
         "a pull request opens ready for review unless CONTRIBUTING.md asks for drafts", []),
    Rule("heraldry.default-branch", "heraldry", "pre-tool", "blocks",
         "work reaches the default branch through a pull request, never a direct commit",
         [user("commit-on-default", "heraldry:team_rules", "the user set commit_on_default in .majesty/team.json")]),
    Rule("heraldry.review", "heraldry", "pre-tool", "blocks",
         "a pull request opens only after `squire review` recorded a review of its head",
         [user("team-off", "heraldry:team_rules", "the team turned review off in .majesty/team.json"),
          fact("settled", "heraldry:settled", "the branch had enough reviews, nothing in the last one blocks, and the "
                                              "commits since touch only files it read"),
          limit("max-rounds", "after 6 reviews of a branch its fixes need no other, and the PR lists what is left"),
          free_text("not", "`squire review --not REASON` records why no reviewer could run, and the PR says so")]),
    Rule("heraldry.strip", "heraldry", "git", "blocks",
         "the commit-msg hook removes AI attribution from every commit message", [ATTRIBUTION_ALLOWED]),
    Rule("warden.never-commit", "warden", "git", "blocks",
         "a staged file on the never-commit list stops the commit", []),
]


def by_id() -> dict:
    return {r.id: r for r in RULES}


def agents_for(rule: Rule, specs: dict) -> list:
    """The agents a rule reaches. git and gate rules reach every agent, a hook rule only those whose config
    installs its script on that event."""
    if rule.surface in ("git", "gate"):
        return sorted(specs)
    event = HOOK_EVENT[rule.surface]
    return sorted(agent for agent, rows in specs.items()
                  if any(script == rule.script and ours == event for _, script, ours, _ in rows))


def table(specs: dict) -> str:
    """One line per rule: its id, level, surface, the agents it reaches and its exceptions."""
    lines = []
    for r in RULES:
        reach = ",".join(agents_for(r, specs)) or "none"
        excepts = ", ".join(f"{e.name} ({e.kind})" for e in r.exceptions) or "-"
        lines.append(f"{r.id:28} {r.level:7} {r.surface:9} {reach:20} {excepts}")
    return "\n".join(lines)


# Precision from outcomes. A rule's firings in one project, each within EPISODE of the last, are one episode. An
# episode that ends without a waiver or a give-up settled: the rule stopped firing because the agent did what it
# asked. One that ends in an override is judged on its object, the tree fingerprint the event logged. The same rule
# firing again on that same object within JUDGE, in an episode that settles, contradicts the override: those very
# files could be proved after all. Otherwise it stood, and the rule fired where it should not have. An override
# younger than JUDGE is pending, and one logged without an object, before objects were logged, is unknown.
FIRES = ("block", "nudge")
OVERRIDES = ("waived", "gave-up")
EPISODE = 6 * 3600
JUDGE = 24 * 3600


def _seconds(ts: str) -> float:
    import datetime as dt
    try:
        return dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    except (TypeError, ValueError):
        return 0.0


def rule_of(e: dict):
    """The rule an event belongs to. Events logged before rule ids existed were all excalibur's stop hook, and their
    detail names the proof that was missing."""
    if e.get("rule"):
        return e["rule"]
    if e.get("event") not in FIRES + OVERRIDES:
        return None
    detail = str(e.get("detail", ""))
    if detail.startswith("screen not looked at"):
        return "excalibur.screen"
    return "excalibur.unverified"


def episodes(events: list, now: float) -> list:
    """[{"rule", "project", "start", "end", "fired", "how", "detail"}] where how is settled, stood, contradicted or
    pending or unknown. Events of another kind are left out."""
    chains = {}
    for e in sorted((e for e in events if e.get("event") in FIRES + OVERRIDES and rule_of(e)),
                    key=lambda e: e.get("ts", "")):
        key = (rule_of(e), e.get("project", ""))
        at = _seconds(e.get("ts"))
        runs = chains.setdefault(key, [])
        if not runs or at - runs[-1]["end"] > EPISODE or runs[-1]["closed"]:
            runs.append({"rule": key[0], "project": key[1], "start": at, "end": at, "fired": 0, "closed": False,
                         "how": "settled", "detail": "", "objects": set(), "object": None})
        run = runs[-1]
        run["end"] = at
        if e["event"] in FIRES:
            run["fired"] += 1
            if e.get("object"):
                run["objects"].add(e["object"])
        else:
            run.update(closed=True, how="override", detail=str(e.get("detail", ""))[:100], object=e.get("object"))
    out = []
    for runs in chains.values():
        for i, run in enumerate(runs):
            if run["how"] == "override":
                later = [r for r in runs[i + 1:] if r["start"] - run["end"] <= JUDGE]
                if not run["object"]:
                    run["how"] = "unknown"
                elif any(r["how"] == "settled" and run["object"] in r["objects"] for r in later):
                    run["how"] = "contradicted"
                elif now - run["end"] < JUDGE:
                    run["how"] = "pending"
                else:
                    run["how"] = "stood"
            run.pop("closed")
            run["objects"] = sorted(run["objects"])
            out.append(run)
    return sorted(out, key=lambda r: r["start"])


def precision(runs: list) -> dict:
    """{rule: {"episodes", "fired", "settled", "contradicted", "stood", "pending", "precision"}}. Precision is the
    share of judged episodes where the rule was right, settled or contradicted, and None with none judged."""
    out = {}
    for r in runs:
        row = out.setdefault(r["rule"], {"episodes": 0, "fired": 0, "settled": 0, "contradicted": 0, "stood": 0,
                                         "pending": 0, "unknown": 0})
        row["episodes"] += 1
        row["fired"] += r["fired"]
        row[r["how"]] += 1
    for row in out.values():
        judged = row["settled"] + row["contradicted"] + row["stood"]
        row["precision"] = round((row["settled"] + row["contradicted"]) / judged, 2) if judged else None
    return out


# The prose ledger. Every sentence of a skill that tells the agent never, always, must or do not is a rule, and
# skills/<name>/rules.json says what each one is, keyed by a hash of its text:
#   blocks or nudges  a rule of this registry enforces it ("by": its id)
#   test              a test of majesty decides it ("by": "tests/test_x.py::test_name")
#   open              a check could decide it and none does yet. Their count may only go down.
#   judgment          no check can decide it ("why": the reason)
#   fact              it describes, and asks nothing of the agent
#   restates          another sentence or a check already says it, so it can go
LEVELS_OF_PROSE = ("blocks", "nudges", "test", "open", "judgment", "fact", "restates")
RULE_WORDS = re.compile(r"\b(never|always|must|do not|don't|should not)\b", re.I)
FLOOR = "rules-floor.json"


def _skills() -> Path:
    return Path(__file__).resolve().parent.parent / "skills"


def rule_sentences(text: str) -> list:
    """The rule sentences of one markdown file, outside code blocks and front matter, in order."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    if text.startswith("---"):
        text = text.split("---", 2)[-1]
    out = []
    for para in re.split(r"\n\s*\n", text):
        para = " ".join(line.strip().lstrip("-*>0123456789. |") for line in para.splitlines())
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z`*\"])", para):
            if RULE_WORDS.search(sentence):
                out.append(sentence.strip())
    return out


def sentence_key(sentence: str) -> str:
    import hashlib
    return hashlib.sha1(" ".join(sentence.lower().split()).encode()).hexdigest()[:12]


def skill_rules(folder: Path) -> dict:
    """{key: (file, sentence)} for every rule sentence of one skill folder."""
    found = {}
    for f in sorted(folder.rglob("*.md")):
        for sentence in rule_sentences(f.read_text(encoding="utf-8")):
            found.setdefault(sentence_key(sentence), (str(f.relative_to(folder)), sentence))
    return found


def _test_exists(ref: str, root: Path) -> bool:
    path, _, name = ref.partition("::")
    try:
        return bool(name) and re.search(rf"^\s+def {re.escape(name)}\(", (root / path).read_text(), re.M) is not None
    except OSError:
        return False


def ledger_problems(skills: Path = None) -> list:
    """Every way the ledgers and the skills disagree, as sentences. Empty when they agree."""
    skills = skills or _skills()
    root, rules, problems = skills.parent, by_id(), []
    for folder in sorted(d for d in skills.iterdir() if d.is_dir()):
        found = skill_rules(folder)
        try:
            ledger = json.loads((folder / "rules.json").read_text())
        except (OSError, ValueError):
            problems.append(f"{folder.name} has no readable rules.json")
            continue
        for key, (path, sentence) in found.items():
            if key not in ledger:
                problems.append(f"{folder.name}/{path}: no ledger entry ({key}) for \"{sentence[:90]}\"")
        for key, entry in ledger.items():
            level, by = entry.get("level"), entry.get("by", "")
            if key not in found:
                problems.append(f"{folder.name}/rules.json: {key} names a sentence that is gone (\"{entry.get('text', '')}\")")
            elif level not in LEVELS_OF_PROSE:
                problems.append(f"{folder.name}/rules.json: {key} has level {level!r}")
            elif level in ("blocks", "nudges") and (by not in rules or rules[by].level != level):
                problems.append(f"{folder.name}/rules.json: {key} names {by!r}, not a rule that {level}")
            elif level == "test" and not _test_exists(by, root):
                problems.append(f"{folder.name}/rules.json: {key} names {by!r}, not an existing test")
            elif level in ("judgment", "restates") and not entry.get("why"):
                problems.append(f"{folder.name}/rules.json: {key} is {level} with no why")
    return problems


def coverage(skills: Path = None, specs=None) -> dict:
    """{"open": n, "enforced": n, "agents": {agent: share of enforceable rules a check reaches for that agent}}.
    A rule is enforceable when it is enforced or open. A test reaches every agent, since the gate runs it."""
    skills = skills or _skills()
    if specs is None:
        import hookconf
        specs = hookconf.SPECS
    rules, reach, open_, enforced = by_id(), collections.Counter(), 0, 0
    agents = sorted(specs)
    for folder in sorted(d for d in skills.iterdir() if d.is_dir()):
        try:
            ledger = json.loads((folder / "rules.json").read_text())
        except (OSError, ValueError):
            continue
        for entry in ledger.values():
            level = entry.get("level")
            if level == "open":
                open_ += 1
            elif level == "test":
                enforced += 1
                reach.update(agents)
            elif level in ("blocks", "nudges") and entry.get("by") in rules:
                enforced += 1
                reach.update(agents_for(rules[entry["by"]], specs))
    total = open_ + enforced
    return {"open": open_, "enforced": enforced,
            "agents": {a: round(reach[a] / total, 2) if total else 1.0 for a in agents}}


def ledger_report(skills: Path = None) -> str:
    """Coverage per agent and the count of each level, for `decree.py ledger`."""
    skills = skills or _skills()
    levels = collections.Counter()
    for folder in sorted(d for d in skills.iterdir() if d.is_dir()):
        try:
            levels.update(e.get("level") for e in json.loads((folder / "rules.json").read_text()).values())
        except (OSError, ValueError):
            pass
    cov = coverage(skills)
    lines = [", ".join(f"{level} {levels[level]}" for level in LEVELS_OF_PROSE if levels[level]),
             "enforced share of the rules a check could decide: " +
             ", ".join(f"{a} {share:.0%}" for a, share in cov["agents"].items())]
    return "\n".join(lines + ledger_problems(skills))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["ledger"]:
        print(ledger_report())
        sys.exit(1 if ledger_problems() else 0)
    import hookconf
    print(table(hookconf.SPECS))
