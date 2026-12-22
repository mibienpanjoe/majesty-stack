---
name: excalibur
description: The done-gate. Run `excalibur run` once after your last edit and quote its result line. Only load this skill when a stop hook blocks you, when waiving or handling known debt, or when setting up verification (`forge init`).
---

# Excalibur

Only the worthy pass. A change is done when `excalibur run` says `verified` for the current files.

## Rule

Before you say done, fixed, works or verified about a change:

1. Run `excalibur run` from anywhere in the project.
2. Quote its last line in your report, word for word.
3. If it failed, fix the cause and run it again. Never weaken a check, skip a test, or edit `.majesty/checks.json`, `.majesty/baseline.json` or `.majesty/verify` to get green without telling the user.
4. If it noted that existing tests changed, name each test in your report and say why the old assertion was wrong. A pass reached by changing the test proves less.

## When to run

The gate runs every check, so it is the slowest command you have. Run it once per unit of work, after the last edit. Any later edit makes the evidence `stale`.

- While you work, run only the test that covers what you just changed (one file or one test name).
- Finish the edits you already know are coming before you run the gate, not after each one.
- After a failure, rerun the failing test alone until it passes, then run the gate once.
- Files that already passed are not checked again, so a second run returns at once. Add `--force` only when something outside the files changed (a dependency, a service, an environment variable).

## States

| `excalibur check` | Meaning | Do |
|---|---|---|
| `verified` | Checks passed on these exact files, apart from any known debt it names | Report it |
| `failed` | A check failed | Read the printed failure, fix, rerun |
| `stale` | Files changed since the run | Rerun |
| `missing` | Never run | Run it |
| `waived` | Verification impossible, recorded | Tell the user it is NOT verified, and why |

## No verify command yet

Run `forge init`, then `excalibur run`. It prints each check as it tries it. When the checks are slow, `forge init --later` writes the setup at once and the first `excalibur run` tries them. That first run records what already fails as known debt and says NOT verified, so run it before you edit.

## Known debt

A check that already failed at setup keeps running, and its errors are recorded as known debt. Only new errors block, so a failure saying `on top of its known debt` is yours to fix. When no check passed and known debt is all that ran, the gate reports NOT verified, so say that instead of done. If it says the baseline looks outdated, ask the user before anything else. The debt goes down by itself as errors get fixed. `forge debt` lists it. Run `forge accept NAME` only when the user asks, since it hides what the check reports now.

## Cannot verify here

When a check cannot run in this environment (no device, no credentials, no network), run `excalibur waive "<reason>"` and tell the user plainly that the change is NOT verified and what is missing. A waiver is never a pass.

When a tool is not installed or the project has no checks yet, `excalibur run` records the same state by itself and names what is missing. Report that it is NOT verified. Do not install tools or invent checks unless the user asked.

## Screens

When a screen changed, the gate asks for a look. Do what it says (`excalibur seen`).

## Scope

Excalibur proves the project's checks pass on the current files. A claim about behaviour the checks do not cover (a screen, a device, a live flow) still needs its own evidence. Follow `holy-oath`.

In Claude Code, Codex and Cursor, a stop hook enforces this rule in projects that have a `.majesty/` folder. Headless Cursor (`cursor-agent -p`) never fires its stop hook. Start it as `excalibur cursor -p ...` and the gate resumes the chat until the work is verified. Started directly, the gate only records an unverified ending.
