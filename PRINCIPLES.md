# Principles

majesty exists so that a person can hand work to a coding agent without repeating the rules, chasing the last step or checking every claim. Every tool and skill in it follows the ten principles below. When two of them conflict, the earlier one wins.

## 1. Checks over prose

Trust in an agent's work comes from several layers. From the strongest to the weakest, they are

1. the codebase, with clear structure and types,
2. static analysis, with lints, type checks, tests and CI,
3. verification of the real result,
4. prose, meaning skills, rules and `AGENTS.md`,
5. human review.

A lesson goes in the strongest layer that can hold it. Prose is for what no check can decide, because it costs tokens each time it loads and an agent can ignore it.

**In practice.** Every sentence in a skill that says never, always or must has an entry naming the check that enforces it, or the reason none can.

## 2. Evidence before "done"

A claim needs proof on the thing it is about. Passing tests prove what they test. They do not prove that a screen looks right or that a deployment works.

**In practice.** `excalibur` ties each result to the exact files it ran on, so an edit made afterwards cancels it. A changed screen needs a screenshot taken after the last edit.

## 3. Honest failure

An agent that cannot verify its work says so. A tool that hides a gap is worse than no tool.

**In practice.** The gate blocks a few times, then lets the agent stop and reports the work as not verified. A waiver needs a reason, and the reason shows in the report.

## 4. The user's words are the specification

The steps a person gives are done in their order, in their words, down to the last one. Their screenshot or log defines what "fixed" means. Work nobody asked for is a defect, even when it is good work.

**In practice.** `squire` gives the original requests and the diff to a separate agent, which looks for what is missing and what was added.

## 5. Act on what can be undone, ask about the rest

An agent that asks about everything is as tiring as one that asks about nothing. It decides reversible things itself and reports them. It asks before deploying, deleting, publishing, spending money or contacting people.

## 6. Strict rules, proven exceptions

A rule that fires on the wrong case teaches agents to argue with it. So each exception rests on a fact that git or the user can confirm, never on the agent's opinion. When the fact is unknown, the rule holds.

**In practice.** `python3 scripts/decree.py` lists each rule with its exceptions, and each of them has a test. A new exception needs a real false alarm behind it.

## 7. Old problems do not block new work

A project should be able to adopt checks on the day it has a hundred failing ones.

**In practice.** Errors found at setup are recorded as known debt. New errors block. Debt goes down by itself as errors are fixed, and goes up only when a person accepts it.

## 8. Small context, read from the source

Text given to an agent is sent again with every call. A short brief built from git and the task list beats a long memory file, because it costs less and cannot go stale.

**In practice.** The session brief stays under 2 KB, instruction files under 8 KB, and playbooks load only when a task needs them.

## 9. A repeated correction is a bug

When a person corrects agents twice for the same thing, the setup is at fault. The correction becomes a test, a lint or a hook, and then someone checks that it stopped coming back.

**In practice.** `lorekeeper` finds repeated corrections in local transcripts and shows which are still held only by prose.

## 10. Measure, then keep or remove

A feature that sounds useful is a guess until it is measured. What does not help is removed, even when it was hard to build.

**In practice.** Running several agents in parallel was built, worked, and was removed because it cost too much. Skill text that recent models did not need was cut. [What we learned](docs/what-we-learned.md) has the numbers.

## What majesty does not try to be

- **A replacement for review.** It makes a pull request worth reading. A person still decides.
- **An agent.** It runs inside the one you already use.
- **A style guide.** Its few matters of taste can be [turned off](README.md#make-it-yours).
