# Quest. New realm

Use when the user joins an existing codebase or team project, or picks up work someone else started. Read-only until the brief is accepted.

## Steps

1. Map the code. Read README, CONTRIBUTING, AGENTS.md or CLAUDE.md and the docs map, then the structure. Index the code with a code-memory tool when one is available.
2. Read only the relevant pages of the business documents the user hands over (spec, strategy, cahier des charges).
3. Find the user in the team's assignment (task list, lot, issue tracker). List their tasks and nothing else.
4. Learn the team's rules before any commit. Note branch naming, PR template and timing, who merges, review and CI state, and the commit style.
5. List the user's personal working files (task notes, drafts) and add them to `.git/info/exclude`, so they cannot be committed.
6. Find what blocks on other people (another lot, an external validation, a missing contract) and who owns it.
7. Compare docs and plans with the code that exists. List where they disagree.
8. Draw what you found with `atlas`. One map of how the code fits together, and the roadmap when the team has one.
9. Write the brief and stop for the user's go-ahead.

## Brief

- **Project.** What it is, in three sentences.
- **Your scope.** The assigned tasks, in the team's own words and IDs.
- **Team rules.** Branches, PRs, who merges, CI.
- **Never commit.** The excluded paths.
- **Blocked on others.** Each item with its owner.
- **Docs versus code.** The disagreements found.
- **Maps.** The paths `atlas` printed.
- **Next step.** The first task you would take, and why.

## Done when

- The brief is written, every claim in it cites its source, and the user has said to go ahead.

## Afterwards

Stay inside the assigned scope. Use the team's vocabulary in branches, commits and PRs, not agent-internal IDs. Work around blocked tasks instead of waiting.
