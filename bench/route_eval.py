#!/usr/bin/env python3
"""Routing eval: does an agent reading round-table pick the right quest?

The cases follow the shape of real requests (English and French). All of
them go in one call, so the eval costs one model call, not one per case.

  bench/route_eval.py [--model haiku]

Prints each miss and a score line. Exit 0 only when every case routes right.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CASES = [
    ("the shortcut alt+l is not working with kitty, even when the app is launched", "bug-fix"),
    ("the export crashes when the title contains an emoji", "bug-fix"),
    ("on phone screens we should put the navigation at the bottom instead of a sidebar", "ui-fix"),
    ("la coche des conditions d'utilisation est grise, les gens pensent que ca ne marche pas, mets-la en vert", "ui-fix"),
    ("apres le changement du prompt d'extraction, la persona de test a perdu 3 resultats. pourquoi ?", "data-or-llm-change"),
    ("switch the classification step from gpt-4.1 to gpt-5-mini and re-run it, without labels churning", "data-or-llm-change"),
    ("refactor the ranking module into smaller functions without changing behaviour", "refactor"),
    ("how do we cancel runs? do we have an n+1 when we look up every run?", "investigation"),
    ("why is this feature flag not on yet?", "investigation"),
    ("j'ai ete assigne un lot de taches sur ce projet existant, voici le fichier de repartition", "new-realm"),
    ("someone started this feature on a draft PR, read it and continue the work", "new-realm"),
    ("add this news site as a source for the collector", "new-source"),
    ("implement human escalation: notify the seller when the agent cannot answer a question", "feature"),
    ("add a CSV export to the dashboard", "feature"),
    ("open the pull request for this branch", "open-pr"),
    ("j'ai une idee d'agence web pour les PME, documentons le projet avant de coder", "scribe"),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="haiku")
    args = ap.parse_args()
    skill = (REPO / "skills" / "round-table" / "SKILL.md").read_text()
    tasks = "\n".join(f"{i}. {task}" for i, (task, _) in enumerate(CASES, 1))
    prompt = (f"Here is a routing skill.\n\n<skill>\n{skill}\n</skill>\n\n"
              f"For each task below, give the quest name from the skill's Route table that applies, "
              f"or \"scribe\" for a new project that starts with its docs. Do not use any tools. "
              f"Answer with only a JSON array of {len(CASES)} strings, in order.\n\n{tasks}")
    p = subprocess.run(["claude", "-p", prompt, "--model", args.model], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=300)
    m = re.search(r"\[.*\]", p.stdout, re.S)
    if not m:
        print(f"no JSON answer. stdout: {p.stdout[:300]} stderr: {p.stderr[:300]}")
        return 2
    answers = [str(a).strip().strip("`") for a in json.loads(m.group(0))]
    hits = 0
    for (task, want), got in zip(CASES, answers + [""] * len(CASES)):
        if got == want:
            hits += 1
        else:
            print(f"  miss: {task[:70]!r} wanted {want}, got {got or 'nothing'}")
    print(f"routing: {hits}/{len(CASES)} correct ({args.model})")
    return 0 if hits == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
