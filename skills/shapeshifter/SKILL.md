---
name: shapeshifter
description: >-
  Review or refine workflows whose controls depend on actor, ownership, object
  state or revision. Use for confusing actions, approval and onboarding flows,
  stale messages or forms, retries and multi-role interactions in web apps,
  bots, desktop apps and CLIs. Focus on workflow coherence, not static visual
  styling or unrelated product redesign.
---

# Stateful interaction review

An action should make sense for this actor, on this object, in its current state. The label, form, authoritative effect and receipt must agree.

## Scope

Read the requirements and the existing state and permission rules first. Keep accepted rules, implementation choices and open product decisions apart. A missing policy (cancellation, reopening, expiry, approval) is a question for the user, not something to invent for consistency. A review-only request stays read-only.

## Map the flow

| Actor and object | State or revision | Visible action and prerequisite | Expected effect | Receipt and next useful action |
| --- | --- | --- | --- | --- |

Cover the states the change touches and the transitions next to them. For each control, ask:

- Does the label match the operation and the data its form asks for?
- Can this actor do it to this object now, with a useful outcome? If not, is it hidden, or disabled with a reason that helps?
- When editing, are inputs prefilled without passing old values off as current?
- Does the receipt say what was committed?
- Is the next useful action in reach?

Repeat submissions, history and review actions can be legitimate even when another product would call them redundant.

## Freshness is checked where the write happens

A message, tab or form can outlive the state it describes. The operation itself enforces identity, ownership, valid transitions and revision, with the project's existing guards, when the form opens and again on commit. A stale request must not silently act on a different object or revision. Tell the user what changed, give a way to the current view and keep their input.

- Retire or refresh consumed controls where the platform allows it. Old ones stay safe even when that cleanup fails.
- Respect the platform's acknowledgment deadline with a mechanism that fits the response (a modal may need the first response).
- Send the main result before cosmetic cleanup. A failed cleanup is not a failed operation.

## Exercise transitions

- Walk the successful path through the real interface and read the persisted result.
- After a transition, go back to an old view or a form that was already open.
- Try the invalid states, ownership boundaries and revisions that matter, and check that a refusal changed nothing.
- For retries, tell delayed, committed and failed apart. Never repeat an ambiguous live action to see what happens.
- Look at long content when it affects a decision, including messages split in two.

Pick cases from [references/review-cases.md](references/review-cases.md). They are examples, not rules for every product.

Then replay the confusing case on the same surface, and update the contract that owns the behaviour in the same change.
