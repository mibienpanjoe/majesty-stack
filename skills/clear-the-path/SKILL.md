---
name: clear-the-path
description: >-
  Fixes real user friction (can't act, unclear state, wrong defaults) without
  adding decorative hints, jargon, or control clutter. Use when the user says
  they are lost, confused, or blocked, or asks to polish UX without extra
  navigation noise.
---

# Minimal friction fix

Make the **primary action obvious and possible** instead of explaining the UI. Name the friction in one line first (input gets no keys, focus in the wrong place, state that looks like a control, wrong copy for the state, truncated data).

## Is the control needed at all?

Find the first useful result and the shortest permitted path to it. For each required input, ask whether it carries the user's intent or work the system can do itself, such as reading a file's metadata or resolving an alias. Automate when the evidence supports it, and ask when a wrong guess has consequences. Moving the same fields into a dialog, a sidebar or a chat removes nothing. Removing setup does not remove ownership or permissions.

## Fix order

1. **Behaviour.** Focus, key routing, defaults, state transitions.
2. **Hierarchy.** What is primary.
3. **Copy.** Short, accurate, aware of the state.
4. One persistent hint, only when the first three did not solve it.

No jargon and no decorative hints in what the user reads.

## Controls match the current state

The label, the inputs asked for, the effect and the receipt describe the same operation for this actor and object. Remove a control with no useful outcome here, and keep a disabled one only when its reason helps. A useful action with a bad label gets a better label. After a transition, check an old tab, message or form too. For a wider review, use `shapeshifter`.

When the user keeps rejecting the whole flow, question its assumptions. When they question a detail, fix the detail.

After the fix, replay the named friction. It passes only when that is gone.
