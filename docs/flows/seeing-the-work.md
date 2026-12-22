# Seeing the work as a graph

Use this flow when a roadmap, a plan or a codebase is too much to hold in your head as text.

## A roadmap

A team roadmap is often a table, with one row per slice, an owner and a "Starts after" column. Read as text, it does not show what can run at the same time or what a late slice holds up.

```sh
atlas roadmap docs/ROADMAP.md --open
```

The page has one band per owner and one column per step. Each item is marked done, in progress, can start or waits. Select an item to light up everything before it and everything it unblocks. Under the graph, the same facts are listed as text, starting with what can start now.

Without a file, `atlas roadmap` draws `tasks/todo.md` with the dependencies from `tasks/plan.md`. Finished tasks are left out unless an open task waits on them (`--all` keeps them).

A table needs an ID column and a dependency column (Starts after, Depends on, Blocked by, Dépend de). Owner and Status are used when present, and every other column shows in the detail of an item. When a table has no Status column, the checked tasks of the task list count as done. A dependency that is not an item, such as a signature or another team, is shown as text, and the item waits.

## A map of the code

Ask your agent for it.

```
show me how a request goes from the page to the database
```

The agent reads the code, writes a small graph and runs `atlas draw`. Every node names the file or folder it stands for, and `atlas` refuses a map that cites a path that does not exist, has more than 40 nodes, or has boxes with no arrow. The `new-realm` quest draws one when you join a project.

## Finding the maps again

```sh
atlas list            # every map, and which ones are out of date
atlas open            # the index page
atlas open roadmap    # one map
atlas refresh         # draw them again from their sources
atlas mermaid roadmap # the same graph as Mermaid text, for an issue or a pull request
```

Maps are single HTML files in `.majesty/atlas/`. They load nothing from the network. The folder holds a `.gitignore` that ignores everything in it, so a map is never committed, on your repository or on someone else's. The start-of-session brief names the maps and says which are out of date.
