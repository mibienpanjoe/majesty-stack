"""What the agent proposed at the end of a session, carried into the next brief.

A session that ends on a recommendation ("start S4 now, in two PRs", "To start, type `/start-slice S4`") loses it
at /clear, since the brief only carried the user's requests. The stop hook saves the proposal and the brief shows it.
"""
import re

MAX = 420

# strongest first: a message that says "the plan had..." and later "what I'd do" proposes the second
LEADS = [re.compile(r"^\W*(what i'?d do|i'?d (pick|do|start|go|take|recommend)|i recommend|my recommendation|"
                    r"recommendation)\b", re.I),
         re.compile(r"^\W*(next steps?|plan)\b\W", re.I)]
ITEM = re.compile(r"^\s*(\d+[.)]|[-*])\s+")
COMMAND = re.compile(r"\b(?:type|run)\s+`(/[\w:-]+(?: [^`]{0,40})?)`", re.I)
MARKUP = re.compile(r"[*_>|]+|^\s*#+\s+", re.M)


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", MARKUP.sub("", text)).strip()


def short(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 3].rstrip() + "..."


def proposal(text: str):
    """The recommendation a message ends on, in at most MAX characters, or None."""
    if not text:
        return None
    lines = text.splitlines()
    parts = []
    at = next((i for lead in LEADS for i, line in enumerate(lines) if lead.match(plain(line)) and len(plain(line)) > 12),
              None)
    for i, line in enumerate(lines):
        if i == at:
            parts.append(short(plain(line), 160))
            for nxt in lines[i + 1:i + 12]:
                if ITEM.match(nxt):
                    parts.append(short(plain(ITEM.sub("", nxt)), 130))
                elif parts[1:] and not nxt.strip():
                    break
                elif nxt.strip() and not ITEM.match(nxt) and parts[1:]:
                    break
            break
    cmd = COMMAND.findall(text)
    if not parts and not cmd:
        return None
    if not parts:  # a bare "type /x" is a proposal only with the sentence around it
        m = COMMAND.search(text)
        parts.append(short(plain(text[max(0, m.start() - 120):m.start()].split(".")[-1] or ""), 120))
    out = " ".join(p.rstrip(".") + "." for p in parts if p)
    if cmd:
        out += f" Next command `{cmd[-1]}`."
    return short(out, MAX)
