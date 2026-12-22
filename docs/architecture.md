# How majesty is built

majesty is a folder of skills, a folder of commands and a table of hooks that connects them to each agent. Nothing runs in the background.

## A task, from start to end

1. **The session starts.** A hook runs `regent brief`, and the agent receives under 2 KB on the current task, your rules, the state of the code and your open pull requests.
2. **The agent works.** With `/round-table`, it follows one short playbook. Without it, it works as usual.
3. **The agent runs a shell command.** `heraldry` reads commits and pull requests before they happen and refuses those that break a rule.
4. **A commit is made.** Two git hooks run, whoever commits. `warden` refuses files that should never be committed, and `heraldry` removes AI attribution.
5. **The agent tries to stop.** `excalibur` compares the files with the last passing run. If they differ, the agent is sent back with the reason.
6. **A pull request opens.** It needs a recorded review from `squire`, or a stated reason why none could run.

## Folders

| Folder | Holds |
|---|---|
| `skills/` | One folder per skill, each with a `SKILL.md` |
| `skills/round-table/quests/` | The nine playbooks |
| `scripts/` | The commands and the modules they share, in Python with no dependency |
| `lore/` | The patterns `lorekeeper` uses to recognise corrections and waivers |
| `tests/` | One file per command, each run in its own process |
| `bench/` | Experiments that measure majesty. Most of them cost model calls |

## Where rules live

| Surface | Runs | Reaches |
|---|---|---|
| Git hooks | On every commit | Every agent, and people too |
| The gate | On `excalibur run` | Every agent |
| Agent hooks | At session start, before a command, at the end | Agents that support hooks |
| Skills | When loaded | Every agent, as advice |

A rule goes on the surface that reaches the most agents. `scripts/decree.py` is the registry. It gives each enforced rule an id, a surface, a level (blocks or nudges) and its exceptions. A test fails when a rule has no test of its own.

`skills/<name>/rules.json` does the same for prose. It lists each rule sentence of a skill with the check that enforces it, or why no check can.

## What a project holds

| Path | In git | Content |
|---|---|---|
| `.majesty/checks.json` | Yes | The checks the gate runs |
| `.majesty/baseline.json` | Yes | The known debt |
| `.majesty/never-commit` | Yes | Patterns of files to keep out |
| `.majesty/team.json` | Yes | The project's own rules, when it has some |
| `.majesty/state/` | No | The last run, the last review and the session log |
| `.majesty/atlas/` | No | Maps drawn by `atlas` |
| `tasks/` | No, unless already tracked | The task list and the plan |

On a repository you do not own, all of it stays out of git.

## Names on disk

The program is called majesty everywhere, so its folders are `.majesty/` in a project, `~/.majesty/` for your preferences and rules, and `~/.local/share/majesty/` for logs. Only the repository is called `majesty-stack`.
