# What we learned

majesty was used daily on private projects before it was published. This page keeps the findings that shaped it. The projects are not named and the raw data is not published, so read the numbers as one developer's experience.

## A gate changes the outcome more than advice does

Two trap tasks asked for a small change that breaks a test in a file the request never mentions. Stopping after the obvious edit leaves the suite failing.

| | Ended with a failing suite |
|---|---|
| Agent alone | 20 of 20 runs |
| Agent with majesty | 2 of 20 runs |

These tasks were made to catch agents out, so they flatter the gate.

The gate is not free. On ordinary small tasks majesty added about two model calls per run, and input tokens went up by 71% with one agent and 105% with another. Code quality was the same within noise. With the first agent nearly all of that cost is the gate, and with the second the skill text cost more. On a small throwaway task it may not be worth it.

In real use, over about six weeks, 70 gate runs followed a block by the stop hook, and 16 of them failed.

## Newer models need less text

Four failures that skills claimed to prevent were given to a recent model, with and without the skills. It passed 3 of 3 tasks either way, and the skills added cost. Those skills were cut to what a model cannot know by itself.

The sample is one run per case. It says the text was not needed there, and nothing about older models.

## Loaded text keeps costing

A skill is not paid for once. Its text is sent again with every model call until the context is compacted. Across several months of sessions with one agent, skill text was about 10% of all input tokens. The largest skills, at 9 to 18 KB each, made up most of it. This is why playbooks here stay under 3 KB.

## Long review loops do not converge

In 241 automated reviews of 45 pieces of work, most needed two rounds. Twelve of them took 179 of the reviews. Late rounds kept finding problems, about half in code that earlier fixes had written.

Both of the longest loops patched text patterns against sentences the reviewer had invented. Three rules came from this.

- From the third review on, a finding needs a proof or a real input to block.
- Reviews of a branch end after the sixth.
- `squire challenge` questions the approach before the code is written.

The challenge was right on two of three tasks that had looped and wrong on one of three that had not. That is good enough to advise and not to block.

## Parallel agents were removed

One goal split across several agents, each in its own worktree, was built and worked in tests. On a goal cut in four parts it finished 35% sooner, and used 4 times the input tokens and 1.9 times the money of one agent. On a small subscription, usage runs out before time does, so it was removed.

## Rules that are wrong get ignored

Most waivers in the gate's log were cases where the agent was right. A failure came from the main branch, or a file had arrived with someone else's work. Each of these became an exception that git can confirm, instead of an excuse the agent writes.
