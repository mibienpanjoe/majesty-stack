# Adopting majesty on a project you already own

Use this flow when the project is yours, has code, history and perhaps old failures, and you want the gate and the brief there from now on.

## 1. Set up the gate without fixing the past

```sh
cd my-project
forge init
excalibur run
```

`forge init` uses the gate the project already declares (a `verify`, `ci` or `check` target in the `Makefile`, or a `verify` or `ci` script in `package.json`). Otherwise it finds the checks from the manifests, at the root and up to three levels down.

It tries each check once. What already fails is recorded in `.majesty/baseline.json` as known debt, so old errors never block new work and new errors of the same kind still do. The debt can only go down.

```sh
forge debt        # what is recorded, and how to see it
```

Read what `forge init` prints at the end. It lists the commands CI runs that no local check covers. Add the ones that can run on your machine to `.majesty/checks.json`.

When a check takes minutes, run `forge init --later` and let the first `excalibur run` try them. Run that first gate before you edit anything, since it records the debt.

## 2. Commit the setup

The repository is yours, so commit `.majesty/checks.json`, `.majesty/baseline.json`, `.majesty/never-commit`, and the `AGENTS.md` and `CLAUDE.md` that `forge init` wrote when the project had neither. Existing instruction files are left as they are. `forge check` holds each of them under 8 KB, because they load in every session.

## 3. Bring your tasks

When the project has `tasks/todo.md` and `tasks/plan.md`, keep them in the format you already use. The ledger reads them as they are, and reading never creates a file.

```sh
regent check      # tasks checked while a dependency is open, and duplicate IDs
regent archive    # moves finished work out when todo.md passes 16 KB
regent brief      # what the next session will be told
```

`forge init` keeps `tasks/` out of git unless the repository already tracks it.

## 4. Tell the gate what the checks cannot see

- **Screens.** Nothing to set up. A changed screen file blocks the stop until `excalibur shot URL` takes screenshots with a headless Chrome, or `excalibur seen SHOT...` records ones taken after the last edit.
- **Commits.** A commit format in CONTRIBUTING is enforced as written. Without one, set `"commit"` in `.majesty/team.json` to a pattern for the subject.
- **Files never to commit.** Edit `.majesty/never-commit` for this project's recordings, exports and large files.

## 5. Work

Send prompts as usual, or start with `/round-table` for a task that needs rigour. It routes to a quest (bug-fix, feature, refactor, data-or-llm-change, ui-fix, investigation, open-pr). To pay the debt down, ask an agent to fix the known debt.

## 6. Watch what it costs

```sh
hoard --gate      # runs, minutes, blocks and waivers of the gate per project
lorekeeper mine   # the corrections you keep making, by class
```

Many minutes or many blocks mean a check is too slow or wrong for the gate. Each waiver is a bug report about the setup. A correction that keeps coming back is the next check to build.

## 7. Pull requests

Before a pull request opens, `squire review` has a separate agent run read your requests and the diff with fresh eyes, at the cost of one model call, or two for a large first review. Set `"review": false` in `.majesty/team.json` to skip it. On your own repository `coronation land` waits for CI, merges, and updates the clone.
