---
name: scribe
description: Writes the founding documentation of a new project before the code. The swe-docs chain (PRD, SRS, contract and invariants, transition, architecture, API, visual identity) with traceable IDs, inside the domain layout (documentation map, decision register, ADRs, domain folders). Use when the user starts a project from nothing, asks to document or scope a new project, or asks for the docs suite, a PRD, an SRS or a documentation map.
---

# Scribe

The docs come before the code, and each document constrains the next.

## Order

1. **Sources.** Look for project information that already exists, under any name or form (an overview, brief, spec, cahier des charges, notes, README, PDF). When it covers the overview's fields (`references/layout.md`), build from it directly and write no separate overview. Interview the user only for what is missing, in small batches. Write `docs/product/project-overview.md` only when no source exists.
2. **Analysis.** Write `docs/product/project-analysis.md`. List the sources read, critique them, and list the ambiguous contracts and the decisions they need.
3. **The chain.** Write these in order, each from the documents before it. Open only the matching section of `references/document-guide.md`.
   1. `product/prd.md`
   2. `product/srs.md`
   3. `architecture/contract-invariants.md`
   4. `architecture/transition.md`
   5. `architecture/system-architecture.md`
   6. `api/api-specification.md`
   7. `design/visual-identity.md`, only when there is a UI, with brand assets in `assets/brand/`. Read `glamour` first. The document records its references (the domain's apps studied and what is borrowed), the platform's system and the direction. For any core screen that produces, edits or shows a real-world artifact (a CV, invoice, dossier or record sheet), record a concrete specimen so screens build around the finished artifact instead of raw database forms.
4. **Decisions.** Record each decision in `product/decision-register.md` (`DEC-nn`, with a status). Give a decision with lasting consequences its own `adr/NNNN-title.md`.
5. **Domains.** Add a folder only when a domain needs its own contract (`data/`, `pipeline/`, `channels/` ...).
6. **Map.** Write `docs/documentation-map.md`. The reading order is the chain order, and the status line is dated.
7. **Clean up.** Once the docs carry a source's content, delete the source in the same commit, so git history keeps it. Ask first when a source was never committed or lives outside the repo.
8. **Check.** Run `scribe check`, then `excalibur run`.

## IDs are sacred

- Requirements live in `srs.md` as `### FR-030. Title` groups with `- **FR-031.** The system MUST ...` items, plus `BR-nn` and `ERR-nn`.
- Each `FR` carries its acceptance facts. They become the acceptance list of the `feature` quest.
- Invariants live in `contract-invariants.md` as `**INV-01. Title**`, plus `FRB-nn` and `EXC-nn`.
- An ID is defined once and never renumbered. Every reference uses the same ID and meaning.

## Rules

- **No hallucination.** Every decision comes from the overview or the user, or is marked `(assumption)`.
- **Traceability.**
  - Every `INV` gets exactly one owner in `transition.md` and an enforcement point in `system-architecture.md`.
  - Every `FR` group appears in the architecture's traceability matrix.
  - Every endpoint has an owning component.
- **Out of scope stays out.** Nothing listed as out of scope in the PRD appears in the architecture or the API.
- **Write for the engineer at 2am.** Be specific, use concrete values, and say why.
- **The language follows the audience.** French when the team works in French.
- Follow the writing rules in `round-table` (by default no long dashes, no mid-sentence colons).

`scribe check` enforces the traceability rules and the links. `forge check` runs it whenever `docs/documentation-map.md` exists, so it is part of the done-gate.
