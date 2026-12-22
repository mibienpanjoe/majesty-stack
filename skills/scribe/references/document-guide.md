<!-- Adapted from the swe-docs document guide (mibienpanjoe/swe-docs). The chain, the sections and the IDs are kept. File paths follow the domain layout, and IDs are written as `FR-030.` and `**INV-01. Title**`. -->

# Document guide. Engineering mindset, structure and examples

Each section below covers one document in the chain. For each:
- **Why it exists.** The engineering problem it solves.
- **Mindset.** How to think when writing it.
- **Section structure.** What must be present.
- **Example.** An excerpt for an invented product (Stallo, an assistant that answers customers of small shops in their chat app).

---

## 01. Product requirements (`docs/product/prd.md`)

### Why it exists
Before a single line of code is written, everyone must agree on _what_ is being built and _for whom_. The PRD is that agreement. It is non-technical, so it can be read by a founder, a designer, or an investor. It anchors all later technical decisions to user value.

### Mindset
Write for clarity and alignment, not for completeness. The PRD is not a spec. It is a contract between the product team and the builder about scope. Its most important section is "Out of Scope", because it prevents feature creep, debates, and scope disagreements during implementation.

Ask yourself. _If someone reads only this document, will they understand what we're building, who it's for, and what success looks like?_

### Section structure
```
# [Product Name]. Product Requirements Document
Version: v1.0, YYYY-MM-DD

## 1. Problem Statement
## 2. Personas
   - Primary / Secondary / Tertiary users
## 3. Solution Overview
   - One-paragraph summary of what the product does
## 4. MVP Scope
   - Feature list, grouped by capability
## 5. Out of Scope (for MVP)
   - Explicit list of what is NOT being built
## 6. Success Criteria
   - Measurable outcomes (not features)
```

### Example (Stallo)

```markdown
## 1. Problem Statement
Small shops rely on a chat app as their primary sales channel. Without automation, merchants manually respond to every customer query,
leading to slow response times, missed leads, and merchant burnout.

## 4. MVP Scope
### Product Q&A
- AI responds to customer questions about products in natural language
- Grounded exclusively in the merchant's catalog
- Response language: English

### Lead Capture
- Detects purchase intent during conversation
- Collects: customer name + phone number
- Surfaces captured leads in merchant dashboard

### Merchant Dashboard
- Catalog CRUD (create, edit, delete products with images)
- Lead list with status tracking
- Conversation history browser

## 5. Out of Scope (for MVP)
- Payment processing or checkout flows
- Multilingual support (French, Spanish)
- Vector database / RAG (full catalog fits in prompt)
- Chat group management or broadcast messages
- Mobile app (web dashboard only)
- Advanced analytics or reporting

## 6. Success Criteria
- ≥1 merchant successfully onboarded end-to-end
- Lead capture works reliably (no silent failures)
- Merchants report meaningful time savings
- Infrastructure stable under normal load
- Merchant onboarding ≤ 15 minutes
- AI accuracy ≥ 90% on catalog questions
```

---

## 02. Software requirements specification (`docs/product/srs.md`)

### Why it exists
The PRD says _what_. The SRS says _how precisely the system must behave_. It is the normative technical contract. Every functional requirement in the SRS is a test case waiting to be written. Every non-functional constraint is a benchmark to be measured.

### Mindset
Use RFC 2119 normative language. Every requirement is either a MUST (the system fails if this is violated), a SHOULD (strong preference with justified exceptions), or a MAY (optional capability). Avoid ambiguous language like "should handle" or "may sometimes". Make the level of obligation explicit.

Organize by actor and capability, not by component. The SRS answers "what must happen", not "how it happens".

Ask yourself. _Could a QA engineer write test cases directly from this document without asking any clarifying questions?_

### Section structure
```
# [Product Name]. Software Requirements Specification
Version: v1.0, YYYY-MM-DD

## Normative Vocabulary
## Actors
## Functional Requirements (FR)
   FR-010 to FR-01N: [Capability Group 1]
   FR-020 to FR-02N: [Capability Group 2]
   ...
## Business Rules (BR)
## Non-Functional Constraints
   - Performance
   - Availability
   - Security
   - Data Privacy
   - Scalability
   - Portability
## Error Cases (ERR)
```

### Example (Stallo)

```markdown
## Normative Vocabulary
- **MUST / REQUIRED.** Absolute requirement. The system fails if not met.
- **SHOULD.** Recommended. Deviation is permitted with documented justification.
- **MAY.** Optional capability.

## Actors
| Actor | Description |
|-------|-------------|
| Customer | End buyer sending messages in the chat app |
| Merchant | Business owner using the dashboard |
| AI Assistant | System component handling conversations |
| Chat Platform | External messaging infrastructure |

## Functional Requirements

### FR-030. Chat Message Handling
- **FR-031.** The system MUST expose a webhook endpoint for inbound chat messages.
- **FR-032.** The system MUST validate webhook signatures on every inbound request.
- **FR-033.** The system MUST deduplicate messages using `message_id`.
- **FR-034.** The system MUST acknowledge webhook requests with HTTP 200 within 5 seconds.
- **FR-035.** The system MUST reply to every customer message, including fallback on AI failure.

## Non-Functional Constraints

### Performance
- Webhook acknowledgment: < 5 seconds (platform requirement)
- AI response delivery: < 10 seconds
- Dashboard LCP: < 3 seconds on 3G
- Concurrent webhook throughput: ≥ 100 simultaneous requests

### Security
- Passwords MUST be hashed with bcrypt (cost ≥ 12)
- All transport MUST use HTTPS with TLS 1.2+
- Webhook MUST validate X-Signature-256 headers
- All database queries MUST be scoped to authenticated merchant_id

## Error Cases
| ID | Trigger | Required Behavior |
|----|---------|-------------------|
| ERR-031 | Invalid webhook signature | Return HTTP 403, discard payload |
| ERR-033 | Duplicate message_id | Silently ignore, return HTTP 200 |
| ERR-041 | LLM provider timeout | Send hardcoded fallback reply to customer |
| ERR-051 | Lead capture DB failure | Log error, do NOT interrupt conversation |
```

---

## 03. Contract and invariants (`docs/architecture/contract-invariants.md`)

### Why it exists
The SRS says what must happen in normal operation. The Contract says what must _always_ be true, regardless of failure modes, edge cases, race conditions, or future changes. Invariants are the properties that no refactor, no new feature, and no incident response can be allowed to violate.

### Mindset
Think defensively. Ask yourself. _What is the worst thing that could happen if this property were violated?_ An invariant that doesn't protect against a real failure scenario is not worth the ink. An invariant that is violated in production means the system has a design flaw.

The prohibitions section is equally important. Explicitly listing what the system must NEVER do prevents well-intentioned developers from "helpfully" adding features that break the architecture.

Ask yourself. _If I handed this to an engineer three years from now who had never seen this codebase, would they know exactly where the guardrails are?_

### Section structure
```
# [Product Name]. System Contract & Invariants
Version: v1.0, YYYY-MM-DD

## Actors & Allowed Actions
   - What each actor is permitted to do
## System Guarantees (Invariants)
   - INV-01 through INV-NN, grouped by concern:
     - Data Isolation
     - AI Behavior
     - Processing
     - Security
     - Availability
## Absolute Prohibitions (FRB)
   - What the system MUST NEVER do
## Exception Handlers (EXC)
   - For each invariant: what happens when it's threatened
```

### Example (Stallo)

```markdown
## System Guarantees

### Data Isolation
**INV-01. Tenant Isolation**
Every data read and write operation MUST be scoped to the authenticated merchant's ID.
No query may return data belonging to a different merchant, regardless of how it is constructed.

**INV-02. Conversation Scope**
A conversation and all its messages belong to exactly one merchant. This association
is established at conversation creation and is immutable.

### AI Behavior
**INV-04. Catalog Grounding**
The AI assistant MUST only make claims about products that exist in the merchant's
current catalog. Fabricated products, prices, or availability are a contract violation.

**INV-05. No Transactional Authority**
The AI assistant MUST NOT initiate, confirm, or promise any transaction, order, payment,
or commitment on behalf of the merchant.

**INV-06. Prompt Confidentiality**
The system prompt, including the full catalog, MUST NOT be revealed to customers,
even if they explicitly request it.

## Absolute Prohibitions

| ID | The system MUST NEVER... |
|----|--------------------------|
| FRB-01 | Return product data belonging to a different merchant |
| FRB-02 | Allow the AI to fabricate product names, prices, or descriptions |
| FRB-03 | Store passwords in plain text or with reversible encryption |
| FRB-04 | Confirm a purchase or financial commitment in the chat app |
| FRB-05 | Block the chat webhook response while waiting for AI |
| FRB-06 | Silently drop a customer message without any reply |

## Exception Handlers

| ID | Trigger | Contracted Recovery |
|----|---------|---------------------|
| EXC-04 | LLM returns response about non-catalog product | Discard response, send fallback reply |
| EXC-07 | Duplicate webhook message received | Return HTTP 200, take no action |
| EXC-09 | Lead capture fails | Log error, continue conversation uninterrupted |
```

---

## 04. Transition from requirements to architecture (`docs/architecture/transition.md`)

### Why it exists
The Contract defines 16 invariants. The Architecture has 7 components. Someone must answer _who enforces each invariant?_ This document is the bridge. Without it, invariants float. Everyone assumes someone else is handling it, and no one is.

The transition document prevents diffusion of responsibility. After writing it, you can point to any system failure and immediately know which component was responsible.

### Mindset
The key rule is that **every invariant must be assigned to exactly one component owner**. Not a technology. Not a library. A conceptual responsibility.

If two components both claim ownership of an invariant, that's a design smell. Either the invariant needs to be split, or one component should delegate to the other.

Ask yourself. _If INV-01 is violated in production, which on-call engineer do I wake up and what codebase do they open?_

### Section structure
```
# [Product Name]. Transition from Requirements to Architecture
Version: v1.0, YYYY-MM-DD

## Method
## Component Definitions (one paragraph per component)
## Invariant Assignments
   - For each component: list of owned invariants with rationale
## Invariant Coverage Table (all INV-NN → Component)
## Coupling & Cohesion Decisions
   - Why certain responsibilities are grouped or separated
```

### Example (Stallo)

```markdown
## Method
Every guarantee from 03_design_contract_invariant.md must be assigned to exactly one owner.
Not a technology. Not a library. A conceptual responsibility.

## Components

**Store.** All persistence. Every query it executes requires a `merchant_id` parameter.
It knows nothing about HTTP, AI, or the chat platform.

**Conversationalist.** Owns LLM orchestration. It constructs the system prompt from
the catalog, calls the LLM provider, and validates that the response is catalog-grounded
before delivering it.

**MessageGateway.** Receives inbound chat webhooks and delivers outbound replies.
Responsible for the 5-second acknowledgment SLA and for ensuring every message gets a reply.

## Invariant Assignments

### Store (owns: INV-01, INV-02, INV-03)
Every data read/write is scoped to merchant_id. Tenant isolation is enforced by Store
because it is the only component that touches the database. No other component can
bypass this. They have no direct database access.

### Conversationalist (owns: INV-04, INV-05, INV-06)
Catalog grounding, no transactional authority, prompt confidentiality. These are all
properties of LLM interaction. Conversationalist is the only component that calls
the LLM, so it is the only valid enforcer.

### MessageGateway (owns: INV-07, INV-10, INV-11, INV-15)
Idempotent webhook processing (INV-07), always-reply guarantee (INV-10), webhook
authentication (INV-11), and webhook SLA (INV-15). All of these are properties of
the inbound/outbound chat interface.

## Invariant Coverage Table
| Invariant | Owner | Enforcement Point |
|-----------|-------|-------------------|
| INV-01 Tenant isolation | Store | merchant_id required parameter on every query |
| INV-04 Catalog grounding | Conversationalist | Response validation before delivery |
| INV-07 Idempotent webhooks | MessageGateway | ProcessedMessage deduplication table |
| INV-11 Webhook auth | MessageGateway | Signature verification before processing |
| INV-15 Webhook SLA | MessageGateway | Sync HTTP 200 before async AI processing |
```

---

## 05. System architecture (`docs/architecture/system-architecture.md`)

### Why it exists
This is the blueprint. Everything before it is preamble. The architecture document describes how the system is actually constructed. That means its components, their boundaries, the data they own, how they communicate, how data flows through them, and how they deploy.

A good architecture document lets a new engineer understand the full system in one read. A bad one leaves them guessing about where to add code, who owns what, and whether their change will break something.

### Mindset
Be specific. Architectural style must be a named pattern (modular monolith, microservices, event-driven, etc.) with a justification for why it was chosen over alternatives. Component boundaries must be crisp. If two responsibilities could reasonably be combined or separated, document the decision.

The data model is not an afterthought. Entity relationships, uniqueness constraints, and data integrity rules belong here. They are architectural decisions, not implementation details.

Flows matter. A sequence diagram in prose ("Customer message → MessageGateway → Conversationalist → LLM → MessageGateway → Customer") is worth more than a vague description of the components.

Ask yourself. _Could a new engineer clone the repo and understand where to add a feature after reading this?_

### Section structure
```
# [Product Name]. System Architecture
Version: v1.0, YYYY-MM-DD

## Architectural Style
   - Named pattern + justification
## Component Architecture
   - For each component:
     - Responsibility (one sentence)
     - Owned invariants
     - Inputs / Outputs
     - Key behaviors
     - What it MUST NOT do
## Data Architecture
   - Entity-relationship model
   - Key constraints and rules
## Flow Architecture
   - Primary flows (e.g., inbound message, dashboard operation)
   - Latency budgets
## Technology Mapping
   - Framework → Component mapping
## Deployment Architecture
   - Where each component runs
## Project Structure (directory layout)
## Invariant Traceability Matrix
## Architectural Constraints & ADRs
```

### Example (Stallo)

```markdown
## Architectural Style
**Modular monolith.** A single Node.js process with 7 clearly bounded internal modules,
deployed as one unit on Railway.

Chosen over microservices because:
- MVP scale does not justify distributed system complexity
- All components share the same database (Supabase), and network overhead between services adds latency with no benefit
- Railway's always-on process model eliminates cold-start issues critical for webhook SLA (INV-15)

## Component Architecture

### MessageGateway
**Responsibility.** Receive inbound chat webhooks; deliver outbound replies.

**Owned invariants.** INV-07 (idempotent), INV-10 (always-reply), INV-11 (webhook auth), INV-15 (5s SLA)

**Behavior:**
1. Validate X-Signature-256 header. Reject with HTTP 403 if invalid (INV-11)
2. Return HTTP 200 immediately (INV-15). Acknowledgment is synchronous
3. Check ProcessedMessage table for duplicate `message_id`. Silently ignore it if found (INV-07)
4. Mark message as processed, hand off to Conversationalist asynchronously
5. On Conversationalist timeout or error: send hardcoded fallback reply (INV-10)

**Must NOT.** Block the HTTP response while waiting for the LLM

### Store
**Responsibility.** All database reads and writes. Single source of truth for persistence.

**Owned invariants.** INV-01 (tenant isolation), INV-02 (conversation scope), INV-03 (lead ownership)

**Key rule.** Every public method accepts `merchant_id` as a required parameter.
This is enforced by signature, not by convention.

**Must NOT.** Expose any query that does not filter by merchant_id

## Flow Architecture

### Inbound Customer Message
```
Customer → Chat Platform → POST /webhook
    │
    ├─► MessageGateway.validateSignature()   → HTTP 403 if invalid
    │       ↓ (valid)
    ├─► MessageGateway.deduplicateMessage()  → silent ignore if duplicate
    │       ↓ (new message)
    ├─► HTTP 200 returned to platform          ← SLA checkpoint (< 5s)
    │
    └─► [async] Conversationalist.respond()
            │
            ├─► Store.getCatalog(merchant_id)
            ├─► LLM.complete(systemPrompt + catalog + history)
            ├─► validateCatalogGrounding(response)    ← INV-04
            └─► MessageGateway.sendReply(customer, response)
                    └─► [on failure] send hardcoded fallback   ← INV-10
```

**Latency budget.** < 100ms sync path, < 5s LLM, < 7s total (target 10s max)
```

---

## 06. API specification (`docs/api/api-specification.md`)

### Why it exists
The architecture defines components. The API spec defines the contracts between them, specifically the HTTP interface between the frontend and backend. Without this document, frontend and backend engineers make incompatible assumptions, leading to integration failures, breaking changes, and wasted debugging time.

### Mindset
Every endpoint is a contract. Document the full request (method, path, headers, body schema), the full success response, and every possible error response. Error responses are not an afterthought. They determine how the frontend handles failures and what the user sees.

Group endpoints by resource (auth, products, leads, conversations, etc.). Include a conventions section at the top (base URL, content-type, auth format, common error shapes).

Ask yourself. _Can a frontend engineer implement the full UI without asking a single clarifying question?_

### Section structure
```
# [Product Name]. API Specification
Version: v1.0, YYYY-MM-DD

## Conventions
   - Base URL
   - Content type
   - Authentication format
   - Common error envelope
## Endpoint Groups
   For each group (Auth, Resources, Webhooks, System):
   ### Endpoint
   - Method and path
   - Description
   - Auth required (yes/no)
   - Request body schema
   - Success response schema
   - Error responses (with status codes and error codes)
## Outbound API Calls
   - External APIs the backend calls (with retry policies)
## Type Reference
   - Shared object schemas
## Endpoint Summary Table
```

### Example (Stallo)

````markdown
## Conventions

**Base URL.** `https://api.stallo.example/api/v1`
**Content-Type.** `application/json` for all requests and responses
**Authentication.** Bearer token in `Authorization` header
**Error envelope:**
```json
{
  "error": {
    "code": "PRODUCT_NOT_FOUND",
    "message": "Human-readable description",
    "details": {}
  }
}
```

## Auth Endpoints

### POST /api/v1/auth/register
Register a new merchant account.
Auth required: No

**Request:**
```json
{
  "email": "string (valid email, required)",
  "password": "string (min 8 chars, required)",
  "storeName": "string (required)"
}
```

**Success (201 Created):**
```json
{
  "merchant": { "id": "uuid", "email": "string", "storeName": "string" },
  "token": "string (JWT)"
}
```

**Errors:**
| Status | Code | Trigger |
|--------|------|---------|
| 409 | EMAIL_ALREADY_EXISTS | Email already registered |
| 422 | VALIDATION_ERROR | Missing or invalid fields |

## Product Endpoints

### GET /api/v1/products
List all products for the authenticated merchant.
Auth required: Yes

**Success (200 OK):**
```json
{
  "products": [
    {
      "id": "uuid",
      "name": "string",
      "description": "string",
      "price": "number",
      "imageUrl": "string | null",
      "createdAt": "ISO 8601"
    }
  ],
  "total": "number"
}
```
````

---

## 07. Visual identity (`docs/design/visual-identity.md`)

### Why it exists
UI decisions made ad hoc lead to inconsistent interfaces that look unfinished and communicate low quality. The visual identity document defines a design system, meaning the palette, typography, spacing, components, and interaction patterns that all UI work must follow. It eliminates the need for case-by-case design decisions during development.

### Mindset
This is not a Figma replacement. It is a specification for engineers. The goal is to give developers enough information to implement consistent UIs without a designer present. Prefer concrete values (hex codes, pixel sizes, milliseconds) over vague descriptions ("warm colors", "fast animations").

The brand section grounds the technical choices in product identity. Colors and typography are not arbitrary. They communicate personality, trustworthiness, and cultural context.

When a screen produces, edits or presents a real-world artifact that users recognize (a CV, letter, invoice, dossier or product sheet), design around a real specimen of the finished artifact. Show the artifact itself and let people edit it directly rather than exposing raw database rows, internal field names or per-section system controls.

Ask yourself. _Can a frontend engineer who has never spoken to a designer implement a new page that fits seamlessly into the existing UI?_

### Section structure
```
# [Product Name]. Visual Identity Guide
Version: v1.0, YYYY-MM-DD

## Brand Essence
   - Name meaning and origin
   - Brand personality traits
   - Design principles
## References
   - Three successful products of the domain, with the screens studied
   - What they agree on (kept as convention) and what is ours
   - The platform's system (Material 3, Human Interface Guidelines, or the web component library)
## Color System
   - Primary palette (with hex values)
   - Secondary palette
   - Semantic colors (success, warning, error, info)
   - Neutral scale
   - Dark mode variants
   - Tokens (CSS custom properties, or the app theme's colour roles)
## Typography
   - Display font (name, weights, use cases)
   - Body font
   - Monospace font (code and identifiers people copy, never times, sizes or prices)
   - Type scale (sizes + line heights, or the platform's type roles)
## Spacing & Layout
   - Base grid unit
   - Responsive breakpoints
## Component Styling
   - Buttons (variants + states)
   - Cards
   - Inputs & Forms
   - Navigation
   - Icons (set, size, which actions carry one)
   - Tables
## Motion & Animation
   - Timing tokens
   - Key animations
## Page-Level Patterns
   - Landing page structure
   - Dashboard structure
   - Artifact screens (concrete specimen for each core artifact produced or edited, preview-first layout and direct editing)
## Accessibility Checklist
## Language & Tone Guidelines
```

### Example (Stallo)

```markdown
## Brand Essence
**Name.** Stallo, from "stall", the market stand a small seller runs alone. Signals
something simple that is open for business.

**Personality.** Empowering, trustworthy, effortless, warm, modern

**Design principles:**
- Clarity over cleverness, since merchants are not technical users
- Mobile-first. The dashboard must work on a phone screen
- Grounded in its setting. Market-stall warmth, not generic SaaS blue
- Progressive disclosure. Show complexity only when needed

## Color System

### Primary Palette
| Token | Name | Hex | Use |
|-------|------|-----|-----|
| `--color-primary` | Awning Green | `#2F6F4F` | Primary actions, highlights |
| `--color-background-dark` | Charcoal | `#23201C` | Sidebar, headers |
| `--color-background` | Canvas | `#F7F5F0` | Page backgrounds |

### Semantic Colors
| Token | Hex | Use |
|-------|-----|-----|
| `--color-success` | `#16A34A` | Confirmed leads, saved states |
| `--color-warning` | `#D97706` | Pending items, caution |
| `--color-error` | `#DC2626` | Destructive actions, errors |

## Typography

| Role | Font | Weights | Use |
|------|------|---------|-----|
| Display | Outfit | 600, 700 | Page titles, hero text |
| Body | Inter | 400, 500, 600 | All body copy, labels |
| Monospace | JetBrains Mono | 400 | Code, IDs, technical values |

### Type Scale
| Name | Size | Line Height | Use |
|------|------|-------------|-----|
| xs | 12px | 1.4 | Labels, captions |
| sm | 14px | 1.5 | Secondary text |
| base | 16px | 1.6 | Body copy |
| lg | 18px | 1.5 | Subtitles |
| xl | 20px | 1.4 | Section headers |
| 2xl | 24px | 1.3 | Page headers |
| 4xl | 36px | 1.2 | Hero titles |

## Component Styling

### Buttons
**Primary.** Background `#2F6F4F`, white text, `border-radius: 8px`, `padding: 10px 20px`
Hover: `#25583F` (darken 10%), `transform: translateY(-1px)`
Focus: `box-shadow: 0 0 0 3px rgba(47, 111, 79, 0.3)`

**Secondary.** Transparent background, `border: 1.5px solid #2F6F4F`, green text
**Destructive.** Background `#DC2626`, white text

### Navigation (Dashboard Sidebar)
Width: 240px (desktop), collapsible on mobile
Background: `#23201C` (Charcoal)
Active item: Left border `3px solid #2F6F4F`, background `rgba(47, 111, 79, 0.1)`

## Motion & Animation
| Token | Value | Use |
|-------|-------|-----|
| `--duration-fast` | 100ms | Hover states |
| `--duration-base` | 200ms | Button clicks, small transitions |
| `--duration-slow` | 300ms | Modal open/close, page transitions |
| `--easing-out` | `cubic-bezier(0, 0, 0.2, 1)` | Elements entering the screen |
| `--easing-in-out` | `cubic-bezier(0.4, 0, 0.2, 1)` | Elements moving on screen |

## Accessibility Checklist
- [ ] All text meets WCAG 2.1 AA contrast ratios (4.5:1 body, 3:1 large text)
- [ ] All interactive elements have visible focus indicators
- [ ] Touch targets are ≥ 44×44px
- [ ] Color is never the sole indicator of state
- [ ] `prefers-reduced-motion` is respected for all animations
- [ ] Semantic HTML elements used throughout (button, nav, main, etc.)
```

---

## Cross-Document Consistency Rules

After generating all documents, verify:

1. **Invariant IDs** used in `contract-invariants`, `transition`, `system-architecture` are consistent (same number, same description)
2. **Component names** used in `transition` match exactly the component names in `system-architecture`
3. **Functional Requirement IDs** (FR-xxx) from `srs` are referenced in `system-architecture` (traceability matrix)
4. **API endpoints** in `api-specification` align with the components in `system-architecture` (each endpoint has a clear owner)
5. **Tech stack** mentioned in `docs/product/project-overview.md` appears in `system-architecture` (technology mapping)
6. **Out-of-scope items** from `prd` (PRD) are NOT referenced anywhere in `system-architecture` or `api-specification`
