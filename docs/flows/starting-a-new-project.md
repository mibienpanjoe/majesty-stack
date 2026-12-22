# Starting a new project from its documentation

Use this flow when the project is yours and nothing exists yet, or only a brief, a spec or notes. The documentation comes before the code.

## 1. Create the repository

```sh
mkdir my-project && cd my-project
git init
```

Put whatever already describes the project in the folder, under any name (a brief, a spec, a cahier des charges, notes, a PDF).

## 2. Write the founding docs

Open your agent in the folder and type this.

```
/round-table start this project with its docs
```

The request goes to the `scribe` skill. It works in this order.

1. It reads the sources that exist and asks you only for what is missing, in small batches.
2. It writes the analysis, then the chain, each document from the ones before it. The chain is the PRD, the SRS, the contract and invariants, the transition, the architecture, the API, and the visual identity when there is a UI.
3. It records each decision in the decision register, and gives a decision with lasting consequences its own ADR.
4. It writes `docs/documentation-map.md` and runs `scribe check`.

Requirements get IDs (`FR-031`, `INV-01`) that are defined once and never renumbered. Each `FR` carries its acceptance facts, and those become the acceptance list when the feature is built.

## 3. Set up the gate

```sh
forge init
excalibur run
```

With no code yet, `forge init` finds no project check. Until one exists the gate reports NOT verified and never blocks, which is the honest answer when nothing can be proved. The docs are still checked. `forge check` runs `scribe check` because the documentation map exists, so run it after each change to the docs.

```sh
forge check
```

The repository is yours, so `.majesty/` and `AGENTS.md` are committed with the rest.

Once the first code and its tests exist, run `forge init --force` so the gate picks up the project's checks. From then on an unverified change blocks the stop.

## 4. Plan the tasks

Ask the agent to cut the SRS into tasks in `tasks/plan.md` and `tasks/todo.md`, with dependencies. `forge init` keeps `tasks/` out of git unless you commit it. From then on each new session opens with the `regent` brief, which names the next task whose dependencies are done.

```sh
regent ready      # tasks that can start now
regent task ID    # one task's plan and todo sections
```

## 5. Build

Ask for one task at a time. The `feature` quest finds the `FR` that owns the requirement, copies its acceptance facts, builds in thin slices and proves each fact. When the code goes past a document, the agent updates that document, never `AGENTS.md`.

## 6. Pull requests

One milestone gets one branch and one pull request, with the evidence in its body. Before it opens, `squire review` has a separate agent run read your requests and the diff with fresh eyes. On your own repository `coronation land` waits for CI and merges.

## Later

- Write a CONTRIBUTING with your commit format when someone joins. The commit hook then holds everyone to it, agents included.
