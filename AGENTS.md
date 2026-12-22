# AGENTS.md

majesty is a skill stack for Claude Code, Codex, Cursor, Antigravity, OpenCode and Gemini CLI. The last two get the skills and git hooks, without agent hooks. Read `PRINCIPLES.md` for why it works this way and `docs/architecture.md` for how the parts fit.

## Commands

- `./verify` runs every test, one process per test file. It prints failures only, and one line on success. While working, run one file with `python3 -m unittest discover -s tests -p test_NAME.py`.
- `scripts/excalibur run` is the done-gate. This repository's `.majesty/verify` runs `forge check` and then `./verify`.
- Every command in `scripts/` explains itself with `--help`. Read that instead of the source when you only need to use one.
- `bench/` measures majesty. All of it except `setup_proof.py` costs model calls, so run it on purpose, with a `--max-cost` where there is one.

## Limits

- `scripts/regent brief` stays read-only and under 2 KB, and so does everything it calls. Reads of `tasks/` never create files.
- `scripts/coronation install` with `--dry-run` writes nothing.
- `scripts/` uses the Python 3.10 standard library only.

## Layout

- `skills/<name>/SKILL.md` holds one skill per folder, and its `name:` field equals the folder name.
- `skills/round-table/quests/` holds the playbooks. Each stays in the router's table, has Steps and Done when, and stays under 3 KB.
- `skills/<name>/rules.json` has an entry for each rule sentence of the skill. `python3 scripts/decree.py ledger` prints the coverage.
- `scripts/decree.py` lists every enforced rule. A new rule or exception goes there, with a test that names it.
- `tests/` runs against a temporary `HOME` and never touches real skill folders.

## Rules

- Never add AI attribution to commits or pull requests.
- Branch names, commit messages and pull request titles say what changed in plain words, with no planning ID.
- Edit skills in `skills/`, never through the installed links.
- A lesson becomes a check when it can. Prose comes last.
- Writing has no long dashes and no mid-sentence colons. `tests/test_prose.py` checks it.
