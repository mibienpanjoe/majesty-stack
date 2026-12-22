# Observed Anomaly README patterns

Inspected 2026-10-01. These links track moving branches; the dimensions and arrangements below describe the observed snapshot. Anomaly does not use one identical template across its repositories.

| Repository | Observed identity block | Body emphasis |
| --- | --- | --- |
| [HEX](https://github.com/anomalyco/hex/blob/main/README.md) | Local `.github/assets/hex-icon.png`, 96 × 96 px, centered; centered H1; bold slogan followed by a factual description; centered action links. No badge row in the inspected header. | Installation, core interaction, optional features, privacy, troubleshooting, platform caveats, contribution, license. |
| [OpenCode](https://github.com/anomalyco/opencode/blob/dev/README.md) | Centered linked wordmark in `picture`, repository-relative dark/light SVG sources; centered description; `flat-square` badges; translation links; linked product screenshot before installation. | Installation and platform variants, a few usage concepts, links to documentation and contribution. |
| [OpenTUI](https://github.com/anomalyco/opentui/blob/main/README.md) | Centered linked horizontal logo, width 270; centered package/build badges. The purpose and navigation continue in ordinary left-aligned content. | Brief library description, package map, development guidance, contribution, license. |

## Design inference

The shared approach is a compact branded entrance followed by practical content. Icon versus wordmark, badges, screenshot, translation navigation, and section order depend on the product. HEX is the most useful reference for an application icon; OpenCode for theme-aware branding and a visual preview; OpenTUI for a developer library.

The skill's 96–128 px icon range, suggested action-link count, and recommended body order are adaptations. Only HEX's 96 px icon and OpenTUI's 270 px logo are observed dimensions in this sample. Do not attribute all defaults to Anomaly.

## Portability

The entrypoint uses standard `name` and `description` frontmatter and relative supporting resources. Codex-specific display metadata is isolated in `agents/openai.yaml`; the core instructions do not depend on Codex tools.

[Cursor's skills documentation](https://cursor.com/docs/skills) documents user-level discovery from `~/.cursor/skills/` and `~/.agents/skills/`, plus compatibility with `~/.codex/skills/`. User-level installation is local to the machine, not automatic distribution to remote or cloud agents.
