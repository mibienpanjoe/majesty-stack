---
name: spellbook
description: Changes an LLM-backed extraction, classification or generation pipeline (prompts, instructions, output schema, questions asked, model, passages fed) without silently re-rolling every answer. Use whenever adding, rewording or removing a field or question an LLM answers, bumping a prompt or schema version, switching models, changing what context is passed, re-running a batch over stored documents, or when a re-run shows facts flipping on documents that did not change.
---

# LLM Pipeline Change

## Why

A model asked the same question twice does not reliably give the same answer — even at temperature 0, and certainly with reasoning models that ignore temperature. If a pipeline keys its cache on one global prompt version, any edit (adding one question) re-asks every question on every document. The answers drift: on unchanged texts, dozens of fields go from known to unknown or to a different value. The change you made looks like it broke things it never touched, and every downstream consumer (matching, search, UI) shifts with it.

The goal: **only the answers whose question or evidence changed are re-asked.** Everything else is reused byte-for-byte.

## Design the cache per question

Key each stored answer on exactly what determines it:

- a hash of that field's own spec (name, type, allowed values, its instruction text)
- a hash of the shared instructions it depends on
- the passages actually given for that field (sorted, so order does not matter)
- model id and pass (first reading, second check)

Store the answer with its evidence quotes keyed by passage text, not by passage position, so they survive re-labelling when other passages move.

When moving from a whole-prompt cache to a per-question one, write a **bridge**: on a per-question miss, look up the old whole-pass entry under the old version and old field list, and copy the field's answer forward. Without a bridge the migration itself re-rolls everything. If the list of fields asked in a pass changed, the bridge may need to try several candidate lists.

## Before you run

1. Write down which questions changed and which documents they apply to. That is the expected blast radius.
2. Estimate the cost (documents × changed questions × price) and say it to the user before a paid run.
3. Snapshot current answers (`{doc: {field: value}}`) for the flip audit.

## After you run

1. Count flips per field with `oracle`'s `scripts/field_flips.py`. Any flips outside the expected blast radius mean the cache leaked — find out why before going further (a shared instruction hash changed, passage selection moved, the bridge missed).
2. Run the downstream cohort diff (`oracle`) and explain each change.
3. Delete or invalidate only the cache entries you mean to replace; never wipe the whole cache to "start clean".
4. Report the cache hits and misses, the flips per field and what the run cost.

## Ask the model less

Each fact the model reads is a fact that can drift. Prefer deterministic code where the rule is clear:

- derive facts from other facts (a named weekday plus a date fixes the year; a relay office implies a nationality restriction; a list of origin countries implies who is excluded)
- pick the right passage with code (strip boilerplate blocks — dates tables, contact sections — before passing text)
- read near-identical pages once (pages that differ only by a URL parameter share one reading)
- validate answers: quotes must appear in the passage; values must belong to the allowed set

Ask the model for the judgement; let code do the bookkeeping.

## Schema shape

Before adding a workaround like "if several values, return null", ask three questions. One or many? If many, make it a list. Does the constraint come from the item or from the channel it reached you through? Does it depend on today? If so, give it an explicit `today` input. Single-valued fields on multi-valued reality either lose information or overcorrect.
