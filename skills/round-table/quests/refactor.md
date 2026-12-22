# Quest. Refactor

Use for a change to structure that must not change behaviour.

## Steps

1. Say what proves behaviour is unchanged. That is either the existing tests, or a before and after snapshot of outputs for a fixed set of inputs (`oracle`) when the tests are thin.
2. Capture the before state. Tests pass, snapshot taken.
3. Subtract before you add. Remove dead code and one-caller wrappers first.
4. Move in small steps. After each one, run only the tests that cover it.
5. Migrate every caller and delete the old API in the same change. No compatibility layer.
6. Compare after with before. Explain every difference, or revert it. Then run `excalibur run` once.

## Done when

- The snapshot or tests show no behaviour change, and every difference is explained.
- `excalibur` says verified.

## Report

Give the before and after comparison in one line, and what got simpler (lines, layers, files).
