---
name: atlas
description: Draws a roadmap, a plan or a map of the code as a graph the user opens in a browser, kept local and never committed. Use when the user wants to see something visually, asks for a graph, diagram or map, finds a roadmap, plan or task list hard to follow, asks who does what or what can start now, or wants to understand how a project they joined works.
---

# Atlas

A table of slices or a long task list hides the order of the work. `atlas` draws it from the file itself, so the picture cannot say more than the source does. Maps go to `.majesty/atlas/`, a folder that ignores itself in git.

## A roadmap

```sh
atlas roadmap                      # tasks/todo.md, or the first roadmap file with a dependency table
atlas roadmap docs/ROADMAP.md      # a table with an ID column and a "Starts after" or "Depends on" column
```

Owner and Status columns are used when present. Each owner gets a band, each step a column, and every item is marked done, in progress, can start or waits. A dependency that is not an item of the roadmap (a signature, another team) is printed, and the item waits.

Never rewrite the user's roadmap to make it parse. When a column is not recognised, say which, and let the user decide.

## A map of the code

Write a graph of what you read, then draw it.

```sh
atlas draw map.json --name request-flow
```

`atlas --help` gives the format. Rules for a map worth opening.

- One question per map, such as "how is a request served" or "what talks to the database". Put the question in `title`.
- A node is something the reader can open, so give it a `source` (a file or folder). A node you did not read does not go in.
- 6 to 15 nodes read well. `atlas` refuses more than 40, a source that does not exist, and boxes with no arrow.
- Labels use the project's own words. The detail goes in `note`.
- `group` is a layer or an owner (Web, API, Data), and an edge `label` is a verb (calls, reads, publishes).

Write the graph file in a scratch folder, not in the repository.

## After drawing

Give the user the path that `atlas` printed, the one-line count and what can start now. `atlas open NAME` opens the page for them. Do not paste the graph as text into the chat. `atlas mermaid NAME` prints it for an issue or a pull request when the user asks.

Look at the page once when you can take a screenshot, and redraw when arrows hide the story (too many nodes, a wrong group).

## Keeping maps true

`atlas list` marks a map out of date when its source file changed or a cited file is gone. `atlas refresh` draws it again. The session brief names the maps, so read `.majesty/atlas/NAME.json` before mapping the same thing twice.
