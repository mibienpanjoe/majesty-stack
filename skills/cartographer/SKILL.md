---
name: cartographer
description: Checklist and workflow for adding a new website as a data source to a crawler, scraper, collector or ingestion pipeline, from permission (robots.txt, terms) to a live run with its rejections read. Use whenever the user wants to add, evaluate or debug a source site, listing page, RSS feed or portal, even if they only paste a URL and ask "can we use this?". Also use it when a collected source misses what its site shows, such as missing items, fewer items than listed, or a visible date or deadline that comes out unknown.
---

# Web Source Onboarding

## Why

Every site breaks a collector in its own way, and most of those ways are invisible from the page you first look at. The pager is in the menu that the content extractor strips. The link wraps the whole card, so the "title" includes a date and a label. Page 2 goes back to 2014. The site serves a 503 one hour and a 200 the next. A checklist catches these before they become silent gaps in the data.

## 1. Permission

- **robots.txt**: fetch it. A 2xx means read and obey it. A 4xx (missing) means everything is allowed. A 5xx or timeout means the site is unavailable — wait and retry later, do not treat it as permission. A matching Disallow blocks the source.
- **Terms of use / legal notice**: read them. Restrictive reuse terms usually still allow storing facts, a short quote (keep it short, e.g. ≤500 characters) and a link back to the source; republishing full text is a different matter. Record what you found.
- Decide with the user if the terms are unclear; never route around a refusal.

## 2. Structure — look at the real HTML

Fetch the actual listing and one item page and inspect the markup, not the rendered view:

- Where are the items? A stable selector or URL pattern for item links, and what to exclude (tags, categories, share links).
- **Title**: is the link text the clean title, or does the link wrap a card (`News 12/05/2026 Events …`)? If so, add a pattern that extracts the title part.
- **Pagination**: where is the "next" link? If it sits in `<nav>`, `<aside>` or a footer, a main-content extractor will drop it. Prefer `<link rel="next">` in the head, or a URL pattern (`/page/2/`).
- **Dates**: listing dates vs. item dates vs. deadlines inside the text; weekday names that pin the year.
- Is the content rendered server-side or does it need JS?
- **Pager links to other versions**: a language switch or a sort order can carry `?page=` too (`catalogue_fr?page=1`). Follow only links on the listing's own path.
- **Every date spelling the site uses**: list them from the real pages before writing patterns. Two-digit years (`15/01/27`), day or month first (find the site's order on an unambiguous date), no year (`Deadline: 15 January`), ordinals with a dot (`January 4th., 2027`, `4. January 2027`), offsets (`GMT+1` is not UTC), periods (`1 Nov 2026 to 12 Feb 2027` closes on its last day). Durations like `12/24/36 months` are not dates.
- **Where the fact lives**: the deadline may sit in the footer or a site banner (stripped as page furniture), only on the home page, or on a linked registration page. Check that this line reaches the extractor.
- **Linked documents**: which attachments are read with an item? An organisation's own policy, charter or annual report is not part of a call, and its old dates drown the real one.

Save trimmed copies of the real listing and item markup as test fixtures, keeping the wrapping elements and nesting. A hand-written fixture encodes your assumption about the input, so the test agrees with the bug.

## 3. Scope

- **History bound**: archives go back years. Stop at the newest year minus one (or a stated cutoff) so old items don't flood the pipeline.
- **Implicit restrictions**: who is the publisher? A national office or local branch often relays offers only for its own nationals or residents even when the item text doesn't say so. Encode it as a source-level restriction, not left to the extractor.
- **Duplicates**: does the same item appear on another source already collected? Decide which one is canonical.
- **Item kind**: separate calls/offers from results, shortlists and news ("winners", "results announced").
- **Item state**: find the site's wording for "not offered this cycle" ("closed this year", "no event planned for 2027", an opening date with no deadline) and turn it into no item, not an item with an unknown date.
- **Bundles**: one portal page covering many events becomes one item per event when each has its own page and dates.

## 4. Configure and test

- Add the source config (listing URL, item pattern, exclusions, title pattern, pagination, history bound, restrictions).
- Unit tests on the real fixtures: item links found, titles clean, next page followed, old pages skipped.
- Mutation-check the new tests (remove the config line, the test must fail).

## 5. Live run

Run the collector for real once, then read the outcome, not just the count:

- how many items found, collected, rejected — and **why** each rejection (unparseable date, missing quote, title mismatch, out of scope)
- open two or three collected items and compare against the site
- check that page 2 was actually visited
- compare the count with what the site states ("198 events"), and find two or three items the user expects (the one they asked about first) among those collected
- an empty run is a fetch problem (rate limit, refused requests) until a second run says otherwise

Rejection reasons are where the remaining structure problems show up. Fix, re-run, repeat until the rejections are ones you accept.

## 6. Activate and document

Activate through the project's normal path (CLI, admin action, config) so it is audited, and note the source in the project's source coverage doc: what it covers, restrictions, known gaps.

A parser fix only reaches users when the deployed pipeline reads the source again. Check that it does (some re-read only when a page changes), then look at the item on the deployed side.
