# Quest. Feature

Use for new or changed behaviour.

## Steps

1. Find what owns the requirement. That is an `FR` in `docs/product/srs.md` when the project has scribe docs, otherwise the task or issue. Copy its acceptance facts into the todo list.
2. Name the data shape first (types, records, states). Make illegal states impossible to represent.
3. When it decides by rules over text, moves matching or stored data, or adds a new structure, write a 200 word brief and run `squire challenge BRIEF` before the first edit. When the answer is to rethink and the approach stays, say why in the report.
4. Cut the work into thin vertical slices. Build one, prove it, then start the next (`one-quest-at-a-time`).
5. Test what a user or caller can observe, not internals.
6. For UI, check the real surface and its states (see `ui-fix`). For a whole journey, open `pilgrimage`.
7. Update the document that owns the requirement (status, decisions). Never AGENTS.md or CLAUDE.md.
8. Run `excalibur run`.

## Done when

- Every acceptance fact has its own evidence.
- `excalibur` says verified.

## Report

List each acceptance fact with its evidence, labelled measured, inferred or guess.
