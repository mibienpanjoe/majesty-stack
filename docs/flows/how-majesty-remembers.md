# How majesty remembers

Every session starts with an agent that knows nothing about you or the project. majesty gives it a memory without a big store the agent fills itself, because such a store grows, goes stale and costs tokens in every session. The memory is built on a few rules instead.

- **Read from the source, not copied.** What a session needs is read where it already lives (git, the task list, transcripts, Claude's memory folder) at the moment it is needed. A copy can go stale, and the source cannot.
- **Small on purpose.** The start-of-session brief stays under 2 KB. When it runs over, the least important lines are dropped first, and the task and its current item are always kept.
- **The same for every agent.** Claude Code, Codex, Cursor and Gemini read the same brief, so what one agent learned reaches the others.
- **A lesson ends as a check.** A rule written in prose is a first step. When the same correction keeps coming back, it becomes a test, a lint or a hook, and the prose can go.
- **Measured.** Each layer can be counted, so a part that does not help can be removed.

## What a new session gets

`regent brief` runs at session start (in Cursor the agent runs it itself). In about 2 KB it gives

- the task and the current item from `tasks/todo.md`, and the next two,
- your last requests from the previous session on this project, in whichever agent it ran,
- your rules, the ones you taught any agent,
- what the last session proposed to do next, so the new one keeps that scope or says why not,
- the state of the code, with the gate's verdict and uncommitted files,
- your open pull requests and what changed on GitHub,
- the latest notes, open questions, maps and lessons.

The agent works from this instead of reading the whole todo, plan or history.

## Your rules

When you correct an agent once ("never merge my PRs", "no long dashes"), you should not have to say it again in another tool.

```sh
chronicle list                                   # the rules every agent gets for this project
chronicle add "Run the gate before saying done"  # for every project
chronicle add "Never touch vendor/" --project    # for this project only
chronicle forget ID
```

Claude already keeps such rules in its own memory folder. chronicle reads them there at each brief, the feedback and user kinds only, and copies nothing, so a rule you delete in Claude is gone everywhere. Rules added with `chronicle add` live in `~/.majesty/memory.jsonl` or, for one project, in `.majesty/state/memory.jsonl`, which git ignores. The brief gives them at most 520 bytes and leaves Claude's own out for Claude, which loads them already.

## What the project remembers

Each of these lives in `.majesty/state/`, which git ignores, except the gate's memory named after the table.

| What | Where | What it is for |
|---|---|---|
| Notes, proposals and open questions | `regent.jsonl` | `regent note` at the end of a unit, read by the next brief |
| Trees that passed the gate | `verified.json` | going back to a tree that passed needs no new run while the checks are unchanged, in any worktree |
| The last gate run | `evidence.json` | its result bound to the exact tree, so any later edit makes it stale |
| The last review | `review.json` | `heraldry` refuses to open a PR until HEAD has one, or until one said the branch needs no other |
| Every review's findings | `squire.jsonl` | `squire stats` counts the findings a later commit acted on, proven by a test or not |
| What GitHub showed | `github-seen-*.json` | each message says only what changed on GitHub since the last one |

The gate's memory of trees that passed, the passes of path-scoped checks, the failures recorded on clean commits and each check's duration live in `majesty/` inside git's common dir instead. Every worktree of a repository reads them there, so a tree or a set of files proved in one worktree is not run again in another.

Maps drawn with `atlas` are kept in `.majesty/atlas/`, and the brief names them so an agent opens a map before drawing it again.

## How it improves itself

The memory above helps one session. This part makes the next sessions better.

1. `lorekeeper mine` reads your own messages in every agent's transcripts and groups your corrections into the classes of `lore/rules.json`, with the layer that enforces each today.
2. `lorekeeper watch`, run by the stop hook once a day, flags a class held only by prose that came back in 2 or more sessions, and a gate that took 30 minutes or more in a week. The brief shows one line when something crossed.
3. The flagged correction becomes a check. `warden` refusing screenshots and working notes in commits, and the stop hook sending an agent back when it asks for a go ahead you already gave or for access it has, came from this loop.
4. `lorekeeper mine --compare DAY` shows whether a class dropped after the day a fix landed. If it did not drop, the fix did not work.

`hoard` reports the token cost of each skill and the gate's time per project, so the memory and the skills that load each session stay cheap.

## What is not remembered

majesty keeps nothing on a server. Transcripts are read where the agents keep them. Two commands send part of them to a model. `squire` sends your requests with the diff to the reviewing agent, and `lorekeeper discover`, which you run on purpose, sends past messages. Nothing in `.majesty/state/` or `.majesty/atlas/` is committed. And majesty does not keep a free-form diary of sessions, since what was done is in git and what is next is in the task list.
