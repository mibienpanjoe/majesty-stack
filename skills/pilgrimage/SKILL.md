---
name: pilgrimage
description: >-
  Define and validate a product journey from user intent to a useful result.
  Use for substantial workflow changes or repeated rejection of a technically
  working experience. Complements debugging and UI checks; skip for isolated
  styling edits and routine fixes with an already clear acceptance path.
---

# User journey validation

A working interface can implement the wrong journey. Tie the user's goal, the first useful output and the evidence together.

## The acceptance path

Name the actor, their context, the first output they can use and what they do with it next. Reuse what the user already decided. When a material gap remains, ask one question that carries your own hypothesis.

Write the normal journey in a few lines, from input to useful result. Separate the choices only the user can make from what the system can derive or do by itself. Fewer setup steps never mean weaker ownership or permission checks.

When feedback rejects the overall flow, revisit the assumed result or order before another local patch. When it accepts the direction and questions details, keep the direction.

## Show it early

For a large or uncertain change of interaction, build the smallest prototype or working slice that shows the transitions, with representative content and the waiting, partial, correction, failure and returning states. Skip this for a fix that is already understood. Say what is simulated.

## Validate against the journey, not the layout

Derive checks from the agreed result, not from the components just built. When the complaint depended on data, use the original case or say why it could not be used.

Report these four apart, and only what was reached.

- The controls and contracts work.
- The normal journey and its recovery paths complete.
- The output is right against source material or domain criteria.
- The user, or research with users, says it is useful.

Keep the result to a short acceptance note, or an update to the spec that already owns these facts.
