---
name: round-table
description: Majesty's entry point for rigorous work. A recipe from the user's request, proof with excalibur, and a short report. Runs only when the user types /round-table.
disable-model-invocation: true
---

# Round table

## On every task

- The user's steps go into the todo list in their words and order, before yours. A step you skip stays there as `skip: <reason>`, and the last one runs too.
- While working, run only the test that covers the edit. Run `excalibur run` once per unit, after its last edit. When a pull request follows, that is after the last review, so a quest's `excalibur run` step waits for `open-pr`.
- The user's screenshots, logs and repro steps define "fixed" (`kings-word`). A claim about behaviour the checks don't cover needs its own evidence on the real surface (`holy-oath`).

## Autonomy

Proceed and report. Decide reversible calls yourself and list them in the report.

A gap, limit or small bug you find is work, not a closing remark or a question. Fix each one this task can fix, then name the ones you leave and why.

Pause and ask only before:
- an irreversible action, such as a deploy, a force-push, deleting data or publishing;
- anything that reaches people, such as messages, comments or emails;
- spending money;
- a product choice that no experiment can settle.

## Route

Match the task to one quest, and open `quests/<name>.md` next to this file. Its steps follow the user's own.

| The task | Quest |
|---|---|
| Something that should work does not | `bug-fix` |
| New or changed behaviour | `feature` |
| Structure changes, behaviour must not | `refactor` |
| A change that moves many results (ranking, extraction, prompts, models) | `data-or-llm-change` |
| Anything the user sees or touches | `ui-fix` |
| A question about how or why the code works, no change | `investigation` |
| Joining an existing codebase or team project, or picking up others' work | `new-realm` |
| A website or feed as a new data source | `new-source` |
| A new page or app screen, or a visual restyle | the `glamour` skill |
| A blind end-to-end walkthrough as a fresh user | the `wayfarer` skill |
| Opening a pull request | `open-pr` |
| A new project, starting with its docs | the `scribe` skill |

When no quest fits, say so and work from your own plan.

## Instruction files

Never append status, history or fix notes to `AGENTS.md` or `CLAUDE.md`. They load in every session. Put details in `docs/` and link them. `forge check` enforces a size budget.

## Writing

Replies, docs, commits and PRs follow three rules. In `~/.majesty/preferences.json`, `"attribution": "allow"` turns off the second and `"writing_rules": false` the other two, here and wherever a skill repeats them.

- No long dashes (`—` or `–`). Use a period, a comma or parentheses.
- No AI attribution. No `Co-Authored-By` trailer for an AI tool and no "Generated with" line in a commit or a PR body. `heraldry` refuses them by default.
- No colon in the middle of a sentence. A colon may only end a line that introduces a list or a code block. Write `**Goal.** One sentence`, not `**Goal**: one sentence`.

## Report

A small change gets two lines, what changed and the `excalibur` line. Say each thing once, omitting edit lists and unasked next steps.

Larger work ends with five short parts.

- **Goal.** One sentence.
- **Changed.** What changed, and for whom.
- **Evidence.** The `excalibur` result line, plus any other check you ran, each labelled measured, inferred or guess.
- **Decisions.** The calls you made on your own.
- **Open.** What the user must decide or check, or "nothing".
