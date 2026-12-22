---
name: kings-word
description: >-
  Treats user-provided evidence (screenshots, recordings, logs, quotes, repro
  steps) as acceptance criteria until the same surface is re-proven fixed. Use
  when the user attaches images, pastes UI/error text, points at a specific
  broken part, or says "still broken", "as shown", or "same bug".
---

# User evidence as acceptance

The user's screenshot, log or repro defines **done**. Re-check the **same** surface (view, device, account, data, command) and compare it with what they showed.

- **Same object.** For a failure that depends on data, reproduce with the object, state and input they reported. A synthetic copy guards the fix but does not show their case works. When their case is out of reach, say so and name the reduced case you checked.
- **What comes behind it.** Rerun their exact steps to the end. A second failure often hides behind the first.
- **Partial fix.** Say what still matches their evidence.
- **"Still broken", "still confusing", "not the intended flow".** Stop patching. Compare the current journey with the result and order the user wants, and find out whether the goal, the required choices, the interaction or the output quality is what they reject.
