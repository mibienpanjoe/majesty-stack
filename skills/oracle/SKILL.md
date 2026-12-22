---
name: oracle
description: Audits a behaviour change by snapshotting outputs for a fixed set of reference inputs (personas, users, documents, queries) before and after, diffing them, and explaining every item gained or lost. Use whenever a change can shift many results at once — recommendation, matching, ranking, search, eligibility, extraction or parsing rules, prompt or model changes, scoring weights, policy thresholds, data re-imports — and before reporting such a change as done, even if all tests pass and the user only asked for the fix.
---

# Golden Cohort Regression

## Why

Unit tests check the cases someone thought of. A change to a rule, prompt, weight or parser moves results for cases nobody thought of: one user loses three good matches, another gains an irrelevant one. These shifts are invisible in a green suite and only show up when a real user complains. A small, fixed cohort of reference inputs, diffed before and after every change, catches them while the change is still in your head.

The diff alone is not the point. The discipline is **explaining every difference**. "Fewer results" is not a finding; "persona B lost product X because the new rule reads its 'S or M' as unknown" is.

## The cohort

Pick 5–10 reference inputs that span the space, not the happy path:

- different segments (country, level, language, plan, role)
- at least one sparse input (few facts known) and one dense input
- at least one edge case the domain keeps getting wrong
- fictional data, never real users' personal data

Keep the cohort stable across changes so diffs stay comparable. Store it in the repo (fixtures, seed script) and keep the snapshot outputs out of git, in a local working folder that survives sessions — not a temp directory that gets wiped.

## The loop

1. **Snapshot before.** Run the real pipeline (not a mock) for each cohort member and write the outputs to JSON: `{member: {bucket: [item, ...]}}`. Buckets are whatever the product shows (recommended / optional / upcoming, top-10, accepted / rejected). Include a short key per item (id or title plus a distinguishing attribute such as a date). When the change is already made, take this snapshot in a `git worktree` of the commit before it.
2. **Make the change.**
3. **Snapshot after**, same command, same data, same date if the logic depends on today.
4. **Diff.** `python scripts/cohort_diff.py before.json after.json` prints, per member and bucket, the items added (`+`) and removed (`-`).
5. **Explain each line.** For every added or removed item, find the cause — open the item, its source facts, the rule that decided it. Classify:
   - **intended** — the change was meant to do this
   - **side effect** — a real regression; fix it and go back to step 3
   - **variance** — nondeterminism (model sampling, ordering ties); confirm by re-running and record it
6. **Report** the diff with the classification, not just the counts.

When the change touches a data pipeline (re-extraction, re-import), also diff the records themselves: `python scripts/field_flips.py old.json new.json` counts per field how many records went known → unknown (LOST), unknown → known (GAINED) and value → other value (CHANGED). A spike in LOST on records whose source did not change points at the pipeline, not the data.

## Writing explanation helpers

Expect to need one small script per question you keep asking: "why does member M get / not get item I?" (print each condition and its verdict), "what facts changed for item I between versions?". Write them once in the local working folder and reuse them; they pay for themselves on the second change.
