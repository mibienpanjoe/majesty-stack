---
name: illuminator
description: Creates, restyles, restructures or reviews a README with a presentation inspired by Anomaly projects (HEX, OpenCode, OpenTUI). Use when the user asks to write, rediger, modifier, mettre a jour or revoir a README, or when a task needs a new README or a reworked one. A factual fix of a line or two needs no skill.
---

# Anomaly-inspired README

Identity first, a concrete purpose, an easy next action, then useful documentation. These are defaults adapted from observed projects, so the project's own brand wins over them, and nothing of Anomaly's (names, icons, slogans, badges) goes in.

Keep the scope of the request. An update of a few facts keeps the existing layout.

## Content

Every claim and command comes from the repository (manifests, releases, scripts, license file), never from what such a project usually has. Say what is released, experimental or planned, and put platform limits next to the download. A source build is not a packaged release. Keep the README's language, and the support, accessibility, privacy and compatibility notes it already has.

## First screen

One identity treatment, with the markup in [the header patterns](assets/header-patterns.md).

- **Application icon.** Centered, square, 96 x 96 px (up to 128 when the asset has padding), then one centered `<h1>`.
- **Wordmark.** Centered, about 270 px wide, linked to the official site if there is one. No second title of the same weight.
- **No asset.** A centered text title. Do not invent a logo.

Then, in order:

1. A short promise and one factual line that says what the product does.
2. A centered row of 3 to 5 links separated by ` · `, the download or quick start first.
3. Badges only for state a reader needs (version, build), `flat-square`, each naming its real workflow and branch. No technology or star badges.
4. Translation links, only for files that exist.
5. For a visual product, one real screenshot. A library goes straight to its example.

To choose between variants, read [what was observed](references/anomaly-patterns.md).

## GitHub rendering

- HTML only in the centered block (`p`, `a`, `picture`, `source`, `img`, `h1`, `strong`, `br`), with a blank line before Markdown starts again.
- Images are files already in the repository, by relative path. New ones go in `.github/assets/`.
- Light and dark logos use `<picture>` with `(prefers-color-scheme: dark)` and an `<img>` fallback that reads on both. An external SVG that switches theme by itself may not do so through GitHub's proxy.
- Set width and height on square icons, and width alone on anything else.

## Body

Left-aligned Markdown, in the order readers need it.

1. Purpose, with 3 to 5 concrete capabilities when they help.
2. Install or quick start. One recommended route that works, with the first useful action and what it shows. Alternatives after.
3. Basic usage, with limits next to the path they affect.
4. What this kind of product needs (platform table, package map, key settings), linking to deep reference instead of copying it.
5. Troubleshooting and docs, contributing, the actual license.

## Finish

Check paths, links, anchors and commands against the repository. Look at the page rendered in light, dark and narrow, and say so when no preview of GitHub's own rendering was possible.
