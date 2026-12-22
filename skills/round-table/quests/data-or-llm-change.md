# Quest. Data or LLM change

Use for a change that can move many results at once. Examples are ranking, matching, scoring, extraction or parsing rules, prompts, schemas, models, thresholds and data re-imports.

## Steps

1. For an LLM pipeline (prompt, schema, model, re-runs over stored data), open `spellbook` first. It keeps answers from re-rolling for no reason.
2. Open `oracle`. Fix the cohort (personas, users, documents, queries) and snapshot the outputs before the change.
3. Write the approach in 200 words, run `squire challenge BRIEF`, then make the change.
4. Snapshot after, then diff the two with `oracle`'s `cohort_diff.py`. Explain every item gained or lost, either as expected by the change, a side effect to fix, or known variance.
5. Run the change once on real input, not only fixtures, and read the rejections as well as the successes.
6. Run `excalibur run`.

## Done when

- Every difference in the cohort is explained.
- `excalibur` says verified.

## Report

Give the cohort size, how many items moved, and the explanation for each group of moves.
