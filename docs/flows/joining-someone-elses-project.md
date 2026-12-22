# Joining a project you do not own

Use this flow when you clone a repository that belongs to a team, a client or another person, or when you work on a fork.

## 1. Set up the gate

```sh
cd the-project
forge init
excalibur run
```

`forge init` asks `gh` who owns the repository. When the owner is not you, or the repository is a fork, it does the following.

- It finds the project's checks, tries each once and writes `.majesty/checks.json`. A check that already fails becomes known debt, so only new errors block you.
- It keeps `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.majesty/`, `.agents/`, `.playwright-mcp/`, `.worktrees/` and `tasks/` out of git through `.git/info/exclude`. Nothing of majesty lands in the team's repository.
- It installs the commit hooks, which remove AI attribution and refuse the files in `.majesty/never-commit`.
- It lists what CI runs that no local check covers.

When the checks are slow, run `forge init --later`. The first `excalibur run` then tries them.

## 2. Let the agent map the project

Open your agent in the project and type this.

```
/round-table I just joined this project, map it
```

The request goes to the `new-realm` quest, which changes no file. The agent reads the README, CONTRIBUTING and the docs, then finds your assigned tasks, the team's rules (branches, pull request timing, who merges, commit style), what blocks on other people, and where the docs disagree with the code. It draws a map of how the code fits together, and the team's roadmap when there is one (see [seeing the work](seeing-the-work.md)). It ends with a brief and waits for your go-ahead.

## 3. Work

Send prompts as usual. The hooks hold these rules without being asked.

- The gate must say `verified` before the agent stops.
- A commit subject follows the format in CONTRIBUTING, and a pull request is not opened as a draft unless CONTRIBUTING asks for drafts. `.majesty/team.json` overrides both.
- A changed screen needs a look, taken with `excalibur shot URL` or recorded with `excalibur seen SHOT...`.
- No AI attribution and no planning ID appears in a branch name, a commit or a pull request.

## 4. Pull requests

Before opening it, the agent runs `squire review`. A separate agent run that sees only your requests and the diff looks for bugs, missing parts, work nobody asked for and needless text, and the pull request cannot open until that review is recorded, or a stated reason why none could run (`squire review --not`), which the PR body then repeats. The agent opens the pull request and leaves it open. `coronation land` does not merge on a repository you do not own, so the reviewer merges.

When you review a teammate's pull request, the brief names it with its open threads, and `squire threads PR` shows which threads a later commit touched, which got only a reply, and which were resolved with no change to their lines, so you know which ones to check again. To post your own review, save the findings with the commit the review read and run `squire post PR FINDINGS`. It shows what it would send and holds back any finding a later commit touched. It posts only with `--yes`, once you agreed.

When you ask what is next, `squire inbox` lists what waits for you on GitHub, most urgent first. That covers a failed check on your PR (with the run whose log to read), threads to fix, reviews asked of you, new commits since your review (with the range to read), and assigned issues with no PR yet. Each row names its next step, and the command runs none of them.

## One limit

The ownership check needs `gh` logged in. When `gh` cannot answer, the files are not excluded yet, and the question is asked again at the next session or gate run.
