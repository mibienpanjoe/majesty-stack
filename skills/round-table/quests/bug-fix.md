# Quest. Bug fix

Use when something that should work does not.

## Steps

1. Reproduce it on the surface the user reported (same screen, device, account, data). Their screenshot or log is the acceptance test (`kings-word`). Write down the exact repro.
2. Widen it. The report is one case of a class, and one miss usually hides others. Name the class, meaning every input, user, list or screen that goes through the same code. Write down a set of cases from it, the user's own first, then the variants other users would hit (other wording, language, typo, device, state). Count how many fail.
3. Find the root causes the failing cases share, the first place the system went wrong for each. Fix them there. A guard is a fix only when the state it handles is legitimate.
4. Lock it. The case set becomes a test that fails before the fix. When no cheap test path exists, script the set.
5. Make the smallest change that makes most of the set pass. When a cause cannot be fixed at its root, add a fallback so no case ends in a dead end.
6. Run `excalibur run`, then replay the user's repro on the same surface and the set again.
7. A case that still fails, or needs a product choice, is reported with its count, not hidden.

## Done when

- The user's repro passes on their surface, with evidence (output, screenshot path, values).
- The case set passes, or what still fails is listed with its count.
- A test or scripted check would catch the bug again.
- `excalibur` says verified.

## Report

Add the class and the root causes in a sentence each, and the failing count before and after, for example 47 of 118 searches before and 0 after.
