# Quest. Open a PR

Use at the end of every other quest that changed code. When the user started the work ("now s2", "continue the task"), a passing gate means commit, push the branch and open the PR without asking. Ask first only when the commit would carry files outside the work, or the user or project said not to.

## Steps

1. Follow the project's CONTRIBUTING.md and PR template (branch name, title style, timing). `heraldry` refuses a commit outside its format, and a draft it did not ask for. If there is none, use a short branch per unit of work and conventional commit titles.
2. Keep commits small and ordered so the sequence tells the story.
3. Check that no personal or generated file is staged (`git status`, `.git/info/exclude`).
4. Run `squire review`, and `excalibur run` once on the final tree after the last review. Squire tries Claude, Codex and Cursor in turn and skips one whose limit is spent until its reset, so do not retry it by hand, and use `--not` only when it says no reviewer can run. Fix each finding, or keep it with `squire answer N "<reason>"` and say so in the body. Fix the findings of one review together, with targeted tests. When squire says a file came back three times, change the approach instead of patching it. A pattern over open text never settles, so take the fact where it is known. A proven bug comes with a test that fails on the change, so add it with the fix as the regression test. `heraldry` refuses `gh pr create` until a review is recorded for HEAD, or squire said the branch needs no other and only files it read changed since.
5. Write the body in the team's vocabulary, without agent-internal IDs, using these parts.
   - **Why.** The user's goal.
   - **What changed.** For whom.
   - **Evidence.** The `excalibur` line and any other check.
   - **Not verified.** What was not checked, and why.
   - **Decisions.** Calls made without asking.
6. Open it. Never merge unless the user says so.

## Done when

- The PR exists, its CI state is known, and its body carries the evidence.

## Rules

The writing rules of `round-table` apply, with the user's preferences (by default no AI attribution, no long dashes, no mid-sentence colons). No task, requirement or milestone ID in branch names, commits or the title. People read these without the plan, so say what changed (`heraldry` refuses these).
