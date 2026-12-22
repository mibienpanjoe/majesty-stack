<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/majesty-dark.svg">
    <img src=".github/assets/majesty.svg" alt="majesty logo, a letter M shaped like a crown above a gold line" width="128" height="128">
  </picture>
</p>

<h1 align="center">majesty</h1>

<p align="center"><strong>Coding agents that remember your rules, finish what you asked and prove it works.</strong></p>

majesty is a set of skills, hooks and small command line tools that you add to the coding agents you already use. It runs on your machine, with Python 3.10 and git.

| When | What majesty does |
|---|---|
| A session starts | Gives the agent a short brief on the state of the work, with as many of your saved rules as fit |
| During the work | Refuses commits and pull requests that break the project's format, carry unwanted files or skip the review. With `/round-table`, the agent also follows a short playbook for the task |
| The agent says it is done | Runs the project's checks on the exact files, and sends the agent back when they fail |
| Before a pull request | Has a second agent, which never saw the work, compare it with what you asked |
| Over time | Finds the corrections you keep repeating, so they can become checks, and measures what the skills and the checks cost |

It works with these agents.

| Agent | Skills, commands and git hooks | Refused commands and done-gate | Automatic session brief |
|---|---|---|---|
| Claude Code, Codex, Antigravity | Yes | Yes | Yes |
| Cursor | Yes | Yes | No, the agent runs `regent brief` |
| OpenCode, Gemini CLI | Yes | No, the agent runs `excalibur run` when asked | No, the agent runs `regent brief` |

[Quick start](#quick-start) · [Principles](PRINCIPLES.md) · [How it is built](docs/architecture.md) · [Contributing](CONTRIBUTING.md)

## The problem

Coding agents write good code. The work around the code still falls on you.

- You explain the project and your rules again in each session, and again in each tool.
- You check by hand whether "done" is true.
- You ask for the last steps, such as the tests, the review or the pull request.
- You find changes nobody asked for.
- You correct a mistake, and next week you correct it again.

A longer instruction file does not fix this. It costs tokens on every call, and an agent can still ignore it.

## The idea

A test, a lint or a hook costs no tokens until it fails, and an agent cannot argue with it. So majesty turns each lesson into a check whenever it can, and keeps prose for what no check can decide. [PRINCIPLES.md](PRINCIPLES.md) explains the ten rules it is built on.

It has four objectives.

1. **Less to repeat.** A new session starts from a short brief on the work and your rules, instead of from nothing.
2. **Trust.** What an agent reports as done was proved on the exact files it leaves behind.
3. **Known cost.** Each part is kept as small as it can be, and what it costs in tokens is measured.
4. **One stack.** The same skills and commands work in every agent you use, and the same hooks in those that support them.

## Quick start

```sh
git clone https://github.com/mibienpanjoe/majesty-stack
cd majesty-stack
./verify                                # the tests pass on this machine
scripts/coronation install --dry-run    # shows what it would change, writes nothing
scripts/coronation install
```

The commands land in `~/.local/bin`, which must be on your `PATH`. Codex runs new hooks only once you trust them, so open `codex` and choose "Trust all and continue".

Then set up a project.

```sh
cd your-project
forge init        # finds the project's checks and tries each one once
excalibur run     # runs them, prints failures only
```

Send prompts as usual after that. In an agent with hooks, a session that changed files is sent back until the checks pass on those files. In Claude Code, type `/round-table` before a task that needs more rigour.

Follow the guide that matches your project.

- [Adopting majesty on a project you own](docs/flows/adopting-on-an-existing-project.md)
- [Joining a project you do not own](docs/flows/joining-someone-elses-project.md)
- [Starting a new project from its documentation](docs/flows/starting-a-new-project.md)

## What it changes on your machine

| Where | What |
|---|---|
| `~/.claude/skills`, `~/.agents/skills` | Links to the skills in this clone |
| `~/.local/bin` | Links to the commands |
| Settings of Claude Code, Codex, Cursor and Antigravity (`~/.gemini/config/hooks.json`), when installed | Hooks at session start, before shell commands and when the agent stops |
| Claude Code settings | Its AI attribution setting is turned off ([you can keep it](#make-it-yours)) |
| Each project you run `forge init` in | A `.majesty/` folder, two git hooks, `tasks/` kept out of git, and a short `AGENTS.md` and `CLAUDE.md` when it has neither |

Anything in those folders that majesty did not create is reported and left alone. `scripts/coronation uninstall` removes the links and the agent hooks. It does not turn Claude Code's attribution back on, and the files and git hooks inside your projects stay.

**What leaves your machine.** majesty has no server and no telemetry. It reads your agents' transcripts where they are stored, to build the session brief and find repeated corrections. These parts reach outside.

- `squire` sends your requests and the diff to an agent installed on your machine (Claude Code, Codex, Cursor or Antigravity), for a review. Each review costs at least one model call. `heraldry` asks for one before a pull request opens, and `"review": false` in `.majesty/team.json` turns that off.
- `lorekeeper discover` sends some of your past messages to `claude`. It runs only when you type it.
- Several commands ask GitHub, through your own `gh` login, who owns a repository and what is new on it. `coronation status` fetches this repository to look for updates.
- The `glamour` skill sends search terms to the app stores of Apple and Google, and opens the sites it uses as references.

## What is inside

### The done-gate

`excalibur run` runs the project's checks and ties the result to the exact content of the files. Any later edit makes it stale. When an agent with hooks tries to stop with unverified changes, a hook sends it back, at most three times. After that it may stop, and you are told the work is **not verified**.

Old problems do not block new work. Errors that exist at setup are recorded as known debt, only new ones block, and the debt can only go down unless you accept more on purpose.

### The tools

| Command | What it does |
|---|---|
| `forge` | Sets up a project, finds its checks and records known debt |
| `excalibur` | The done-gate. It also asks for a screenshot when a screen changed |
| `regent` | Gives each new session a brief under 2 KB on where the work stands, and tracks tasks |
| `squire` | Has a separate agent, which never saw the work, review the diff against what you asked |
| `heraldry` | Holds the rules for commits and pull requests |
| `warden` | Keeps recordings, screenshots and large files out of commits |
| `chronicle` | Shares the rules you teach one agent with all of them |
| `lorekeeper` | Finds the corrections you keep repeating, so they can become checks |
| `atlas` | Draws a roadmap or a map of the code as a local web page |
| `scribe` | Checks that the requirements, invariants and design of a project agree |
| `hoard` | Measures what skills cost in tokens, and what the gate costs in minutes |
| `coronation` | Installs, updates and removes majesty |

Each one explains itself with `--help`.

### The skills

| Skill | Use it to |
|---|---|
| `round-table` | Start a task that needs rigour. It routes to one of nine short playbooks, such as bug fix, feature or refactor |
| `scribe` | Write a new project's founding documents before its code |
| `glamour` | Design a page or an app screen from real products |
| `illuminator` | Write or restyle a README |
| `atlas` | See a plan or a codebase as a graph |
| `wayfarer` | Have a fresh agent walk through your app as a first-time user |
| `pilgrimage` | Check a whole user journey, from intent to result |
| `clear-the-path` | Remove what blocks a user without adding clutter |
| `shapeshifter` | Review controls that depend on role, owner or state |
| `oracle` | Compare outputs before and after a change that moves many of them |
| `spellbook` | Change a prompt, schema or model without silently changing old answers |
| `cartographer` | Add a website as a data source |
| `holy-oath` | Back a claim that automated checks do not cover |
| `kings-word` | Treat a user's screenshot or log as the acceptance test |
| `one-quest-at-a-time` | Prove one unit of work before starting the next |
| `journeys-end` | Finish every step of a recipe, the last review included |
| `excalibur`, `regent`, `lorekeeper` | Handle the special cases of the tools with the same names |

The names come from legends. Each skill's description says in plain words what it does, and that is what agents read.

## Make it yours

Some rules are matters of taste. Put your own choices in `~/.majesty/preferences.json`.

```json
{
  "attribution": "allow",
  "writing_rules": false
}
```

| Setting | Default | Effect |
|---|---|---|
| `attribution` | Refused | `"allow"` lets AI tools sign commits and pull requests. Set it before `coronation install` to keep Claude Code's own setting |
| `writing_rules` | On | `false` turns off the punctuation rules (no long dashes, no colon in the middle of a sentence) |

A project can set its own rules in `.majesty/team.json`.

| Setting | Effect |
|---|---|
| `"commit"` | A pattern for commit subjects, or `null` for no rule. Without it, the format in CONTRIBUTING applies |
| `"draft_prs"` | Whether pull requests open as drafts |
| `"commit_on_default"` | `true` allows commits straight on the main branch |
| `"review"` | `false` opens pull requests without a `squire` review |

On a repository you own, the stop hook also reminds the agent once to commit verified work and open a pull request. Telling the agent not to commit yet holds it back.

`python3 scripts/decree.py` lists every enforced rule with its exceptions.

## What has been measured

These numbers come from one developer's use, on small samples. [What we learned](docs/what-we-learned.md) gives the detail and the limits.

- On tasks built to tempt an agent into stopping early, unaided agents left a failing test suite in 20 of 20 runs. With majesty it was 2 of 20.
- In six weeks of real use, when the stop hook sent an agent back to run the checks, 16 of 70 of those runs failed.
- On ordinary small tasks majesty roughly doubled the input tokens (71% and 105% more with two agents), for the same code quality. You pay that for the check at the end.
- For four common failures, a recent model passed without any skill text. That text was cut, and the checks stayed.

## Limits

- Cursor, Antigravity, OpenCode and Gemini CLI are less tested than Claude Code and Codex.
- majesty is developed on Linux. macOS should work and is not tested. Windows needs WSL.
- The gate is as good as your project's checks. A project with no tests is told its work is not verified.
- Correction patterns cover English and French only.

## Credits

- The order of trust behind majesty (codebase, static analysis, verification, prose) is Poteto's inverted pyramid, from [pstack](https://github.com/backnotprop/pstack).
- Addy Osmani's [agent-skills](https://github.com/addyosmani/agent-skills) was the starting point for many comparisons.
- The README style is inspired by [Anomaly](https://github.com/anomalyco)'s projects.

## License

[MIT](LICENSE)
