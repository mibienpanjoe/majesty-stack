---
name: wayfarer
description: Runs a blind end-to-end walkthrough of an app with a fresh agent that has no knowledge of the codebase, using a realistic persona, messy input and a phone or desktop viewport. Use at the end of a user-facing milestone before starting the next, before launch, or as a closing re-test after fixes land.
---

# Wayfarer

Automated tests and the builder's eyes miss contradictions across screens, dead ends, copy leaks and session-state bugs. A fresh agent walking the live app with no map of the code exposes them in one continuous pass.

## 1. Prepare the run (parent session)

1. Start the local stack on isolated ports, with a local sink for emails or outbound messages (for example a captured JSON file or fake provider) so nothing reaches real people.
2. Prepare a realistic persona, one messy real-world input (such as a fictional CV, invoice or form data) and the public entry URL.
3. Choose the viewport. Start with a phone-sized browser (`390x844`) for consumer web apps, and add desktop when the product is used there too.
4. Pick a local working folder excluded from git (for example `tasks/blind-test-YYYY-MM-DD/`) for screenshots and the friction journal.

## 2. Brief the blind agent

Launch a fresh agent (a separate subagent or clean session) given only the persona, the messy input, the viewport and the entry URL. Hand it these rules:

- Do not read the repository, specs, code, database or server logs.
- Do not use `browser_evaluate`, inspect DOM internals or run console hacks.
- Do not type internal URLs. Navigate only through links, buttons, tabs and search that a real user sees.
- Sign out first if the browser already holds an earlier session.
- Walk the whole journey from entry to final output in one continuous session, without resetting state between steps.
- Take a screenshot at every meaningful screen and whenever something looks wrong, slow or confusing.

## 3. Keep a friction journal

For every problem, write one short entry in the journal:

- **Severity.** Blocker (cannot finish), major (wrong result, contradiction, lost work or deep confusion), minor (rough copy, layout or extra effort).
- **Category.** Data, state, logic, copy, layout or speed.
- **Step and shot.** Where in the journey it happened and the screenshot path.
- **Expected vs seen.** What the persona expected and what the screen actually showed or did.

Pay special attention to contradictions across screens (counts, statuses or dates that disagree), lost edits after returning to a screen, internal IDs or untranslated strings, missing recovery paths and controls that behave differently after visiting another page.

## 4. Turn findings into slices and re-test

1. Read the journal in the parent session and trace each finding to its real cause (often upstream in data, extraction or domain logic, not only in the UI).
2. Group related findings into coherent fix slices in the task list.
3. Add a mandatory closing slice for a second `wayfarer` pass on the same persona and messy input once the fixes land.
4. Keep the journal and screenshots out of git.

## Verification

- The blind agent had no access to the repo, specs or DOM internals and navigated only through visible controls.
- The pass ran end to end from a signed-out entry to the final artifact in one session.
- Every finding has a severity, category, screenshot path and expected-vs-seen note.
- A closing re-test pass is scheduled (or completed, if this was the re-test).
