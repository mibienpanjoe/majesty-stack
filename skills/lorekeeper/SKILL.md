---
name: lorekeeper
description: Finds the corrections the user keeps making to agents and turns the most frequent one into a check, so it stops costing words in every session. Use when the user asks to learn from past sessions, find repeated mistakes, "correct" the agents, or turn a recurring complaint into a rule, lint, test or hook.
---

# Lorekeeper

A lesson written as prose costs tokens in every session and an agent can ignore it. A lesson enforced by a check costs nothing and cannot be ignored.

## Steps

1. Run `lorekeeper mine`. Add `--project <name>` for one project and `--since YYYY-MM-DD` for a period.
2. Read the examples under each class. Matching is a heuristic, so set aside hits that are instructions or first bug reports rather than corrections. `false-done` already counts only a message that follows the agent's claim of done.
3. Pick the class marked "prose only, next lever" with the most distinct sessions after that reading.
4. Fix it at the highest layer that works, in this order.
   1. **Codebase.** Make the mistake impossible (a type, a structure, a removed option).
   2. **Check.** Use a test, lint, git hook, agent hook or CI step that fails on the mistake.
   3. **Verification.** Add a check to `.majesty/checks.json` or an `oracle` cohort.
   4. **Prose.** Change a skill or quest, only when nothing above can catch it.
5. Prove the check. Show it failing on the old mistake (a fixture or a mutation) and passing on correct work.
6. Record it in majesty's `lore/rules.json`. Add an `enforced_by` entry with its layer and what enforces it, and say it was built from this class. A lesson that only applies to one project stays in that project (its tests or hooks) and is not added to `rules.json`.
7. Later, run `lorekeeper mine --compare <the day it shipped>` and check the class drops after that day.

A **Lessons** line in the session brief means `lorekeeper watch` saw a threshold crossed. It is a pointer, not an order. Start from step 1 when the user asks, and open a PR for them to merge.

The classes are written by hand, so a new kind of mistake matches none. When the user asks what the classes miss, run `lorekeeper discover` (it costs one model call, and `--dry-run` shows what would be sent). Read the examples of each proposed class with the user before adding its entry to `lore/rules.json`.

## Report

Give the class, its count and sessions before the change, two of the user's own quotes, the layer chosen and why no higher layer fits, and the proof that the check fails on the old mistake.

## Example

The `unwanted-action` class showed the user correcting agents for committing screenshots, videos and working notes. `warden` (a pre-commit hook driven by `.majesty/never-commit`) now refuses them at the check layer.
