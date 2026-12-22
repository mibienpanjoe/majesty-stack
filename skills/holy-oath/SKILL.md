---
name: holy-oath
description: >-
  Prevents claiming success without listed checks. When `excalibur run` already
  proves a code change, its result line is enough. Load this skill for claims
  automated checks do not cover (UI, live flows, integrations, or manual checks).
---

# No false verification

Never claim verified / fixed / looks good / works unless you list what you checked and those checks actually ran against the **current** artifact.

One or two lines are enough, what you ran and what you saw. When a part could not be checked, name it and say why.

These still go wrong with a green suite.

- **Stale artifact.** Rebuild after the last edit, and know which process answered. Configuration has to reach the process under test, not only its wrapper.
- **Wrong target.** Another account, tenant, route, branch or device proves nothing about the one in question. Check again after switching.
- **Attempt, not outcome.** A click or a sent request proves an attempt. Read the settled state and what was persisted. When an outcome is unclear, look before repeating an operation that may have committed.
- **Mocks.** They prove simulated behaviour. A real integration claim needs the real producer, the stored effect and what the consumer received.
- **Screens.** Look at dense, long and narrow states too. Emulation is not a physical device.
- **Four different claims.** The controls work, the journey completes, the output is right, and it is useful to the user. Say which ones you checked. When the user disputes the experience, a passing test of the current layout does not answer them.

## Changes that move many outputs

When a change alters behaviour across a dataset — ranking, matching, extraction,
parsing rules, prompts, policies — a green suite and one good example do not
show the change is safe. Compare a fixed set of inputs before and after (see `oracle`) and account for every item that appeared or disappeared.

When the fixture is synthetic, run once on the real input too, and read the reasons for rejection, not only the success count.
