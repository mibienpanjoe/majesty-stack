# Quest. Investigation

Use for a question that needs an answer, not a change. Examples are how X works, why Y was built this way, and whether we are sure about Z. Changes nothing.

## Steps

1. Restate the question in one sentence.
2. Gather evidence from the code (file and line), the docs, the history (`git log`, `git blame`, PRs) and, if needed, a run. Prefer one targeted search over reading whole files.
3. Label each fact measured, inferred or guess.
4. When a check could settle a guess, run it instead of guessing.
5. When the answer exposes a gap, ask the same question of its class before proposing a fix (the other inputs, lists or users that go through the same code), and count the cases that fail. Propose the fix for the class, not the one case. Do not apply it.

## Done when

- The question has a direct answer, and each claim cites where it comes from.

## Report

Answer first, in one or two sentences. Then the evidence, then what stays unknown.
