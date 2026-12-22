# Contributing

Bug reports, false alarms and questions are welcome as issues. A false alarm is a very useful report, because a rule that fires on the wrong case is a bug.

## Reporting a problem

Include the command or the agent you used, what happened, what you expected, and the output. Remove anything private first. Transcripts and `.majesty/state/` can hold your own messages and code.

## Changing something

1. Read [PRINCIPLES.md](PRINCIPLES.md). It says what gets accepted and why.
2. Create a branch with a name that says what changes.
3. Make one change per pull request, with a test that fails without it.
4. Run `./verify`. It needs Python 3.10 and git, and calls no model.
5. Open the pull request and say what you ran and what it showed.

For a new feature, open an issue first.

## What a change needs

| Change | Needs |
|---|---|
| A new enforced rule | An entry in `scripts/decree.py` and a test with a `# rule: ID` line |
| A new exception | The false alarm that happened, a fact that proves it, and a test with an `# exception: ID/NAME` line |
| New advice in a skill | Evidence that an agent fails without it, and an entry in the skill's `rules.json` |
| A new dependency | Another idea. The commands use only Python's standard library |

## Style

- Comments say why, and name no private project or person.
- Documents have no long dashes and no colon in the middle of a sentence. `tests/test_prose.py` checks this.
- Commits carry no AI attribution. You may use AI tools, and you answer for what you send.

## How changes are merged

Development happens in a private repository, because the work majesty is tested on is private. A script copies the public files here. An accepted pull request is applied there first and comes back in the next export, and its author is credited in the commit.
