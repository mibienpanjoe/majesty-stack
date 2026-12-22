# Layout and templates

Open only the template for the document you are writing.

## The tree

```
README.md  CONTRIBUTING.md  SECURITY.md  AGENTS.md (short, under 8 KB)
assets/brand/                     logo variants (light, dark, accent, mono), icons,
                                  asset-manifest.md, generation-prompts.md
docs/
  documentation-map.md            reading order = chain order, dated status line
  product/
    project-overview.md           only when no source document exists
    project-analysis.md           critique of the overview
    prd.md                        01  scope, personas, out of scope, success criteria
    srs.md                        02  FR / BR / ERR, each FR with its acceptance facts
    decision-register.md          DEC-nn with a status
    implementation-roadmap.md     build order and completion gates (when planning starts)
  architecture/
    contract-invariants.md        03  INV / FRB / EXC
    transition.md                 04  every INV assigned to one component
    system-architecture.md        05  components, flows, technology mapping, traceability matrix
  api/api-specification.md        06  every endpoint owned by a component
  design/visual-identity.md       07  only when there is a UI
  adr/NNNN-<decision>.md          one decision each
  data/                           canonical-model.md, data-dictionary.md
  <domain>/                       one folder per domain contract (pipeline, ingestion, channels ...)
  operations/                     development setup, access and data handling, models and costs
  testing/acceptance-strategy.md  which evidence proves which kind of claim
  research/                       evidence behind ADRs
```

Domain folders are chosen per project. Create one only when a domain needs its own contract.

## project-overview.md (only without sources)

These are the fields the chain needs. First look for them in existing documents (brief, spec, notes, README). Write this file only when nothing covers them. Interview in small batches. Use what the user already said and ask only for what is missing. Mark anything unconfirmed as `(assumption)` or `TBD`. Show the draft and get a yes before writing it.

```markdown
# [Product Name]. Project overview
Version v1.0, YYYY-MM-DD

## Product
Name, meaning and what it is, in one paragraph.

## Problem
The pain today, for whom, and why current solutions fall short.

## Personas
- **Primary.** Who, context, technical level.
- **Secondary.** ...

## Solution overview
What the product does, in one paragraph.

## Core capabilities (MVP)
Grouped by capability area. Concrete.

## Out of scope (MVP)
Explicit exclusions. Push the user to name them. This is the most valuable section.

## Tech stack
Languages, frameworks, datastores, services. Say so when undecided.

## Deployment
Where and how it runs.

## Monetization
If any.

## Success criteria
Measurable outcomes, not features (for example, onboarding in 15 minutes or less).

## UI
Yes or no, plus one line of context.
```

## project-analysis.md

A critique of the sources, written before requirements are fixed.

```markdown
# [Product Name]. Initial analysis

## Sources read
Each source with its path or origin. Sources absorbed into the docs are deleted afterwards.

## Goal and value
## Main journey to document
## Positions already stated, and proposals
## Solid points
## Incomplete or ambiguous contracts
One subsection per open question, each ending with the decision it needs.
```

## documentation-map.md

```markdown
# Documentation map

**Status.** <what is implemented and proven>, YYYY-MM-DD. <what is not proven yet>.

## Recommended reading order

| Order | Owning document | What it answers |
|---|---|---|
| 1 | [Project analysis](product/project-analysis.md) | The sources, and what they leave open |
| 2 | [PRD](product/prd.md) | What it does, for whom, and what it will not do |
| 3 | [SRS](product/srs.md) | What the system must do, precisely |
| 4 | [Contract and invariants](architecture/contract-invariants.md) | What can never be false |
| 5 | [Transition](architecture/transition.md) | Who owns each guarantee |
| 6 | [System architecture](architecture/system-architecture.md) | How it is built |
| 7 | [API specification](api/api-specification.md) | The exact interfaces |
| 8 | [Visual identity](design/visual-identity.md) | How it looks and feels |

Supporting owners, one line each (decision register, ADRs, data, domain contracts, operations, testing).

## Authority and status
Which document wins when two disagree, and how decisions flow into the specs.
```

## decision-register.md

```markdown
# [Product Name]. Decision register

## Product positions
## Technical decisions and open choices

| ID | Decision | Status | Date | Owner document |
|---|---|---|---|---|
| DEC-01 | ... | selected / proposed / open / deferred | YYYY-MM-DD | product/srs.md |

## Recording a resolution
Change the status, date it, and update the owner document in the same change.
```

## adr/NNNN-title.md

```markdown
# ADR-0001. <Decision>

## Context
## Decision
## Alternatives and exclusions
## Consequences
```

## testing/acceptance-strategy.md

List each kind of claim and the evidence that proves it. Examples are fixture tests, live-model runs, browser checks on a real viewport and device checks. Say which limits remain unproven. Local proof does not establish production readiness.
