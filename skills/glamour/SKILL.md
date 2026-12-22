---
name: glamour
description: >-
  Direction and seeing for anything people look at, on web and phone apps. Use
  whenever you build or restyle a page, screen or component (landing pages,
  Compose, SwiftUI, Flutter, settings, dashboards, forms, tables), even if the
  request never mentions design. For fixing an existing UI, ui-fix comes first.
---

# Glamour

Generated screens look like templates or terminals when built from taste alone. Design from products this audience already uses, on the platform's system, then look.

In an existing project, use its tokens and components. If its rules force text over icons, monospace data or no pictures on a consumer screen, propose a change.

## 1. Who, on what, in which domain

One sentence. Audience, surface (phone app, web app, public page, dev tool), domain and the one thing they remember.

## 2. References before the first file

Look at real screens of three successful products in that domain first, the user's named apps first. `$SKILL` is this folder.

```sh
python3 $SKILL/scripts/refs.py play "anime streaming"    # Android, top store apps
python3 $SKILL/scripts/refs.py appstore "lost and found" # iOS, most rated apps
python3 $SKILL/scripts/refs.py web https://example.com   # a site, 390 and 1280 px
```

Open every image. For navigation, core screen, density, colour, imagery, icons and motion, note the shared convention (keep it) and what is ours. Borrow patterns, never logos, art or text. Only if the tool fails, work from memory and say so.

## 3. The platform's system

- Android uses Material 3, iOS the Human Interface Guidelines. Read `references/native.md` before native screens.
- Web apps follow domain leaders and the project's component library.
- Known actions (play, back, search, share, download, settings) show icons.
- Items with pictures (episodes, posts, products) show them.
- Monospace is for copied code and IDs. Times, sizes and prices use tabular figures.
- One brand colour marks the main action, selection and progress. States use colour and words.

## Numbers

- Spacing on a 4 grid (4, 8, 12, 16, 24, 32, 48, 64). Touch targets at least 48 dp (44 pt iOS).
- One size dominates each screen. Web type from 13, 15, 17, 22, 32, 48, 72, width 960 to 1120. Apps use platform type roles.
- Body contrast at least 4.5 to 1. One filled main action per screen.

## Public page

Voice comes from the domain's best sites. Refuse today's generated look (cream background, italic accent words in headlines, 01/02/03 section labels, pill buttons, three equal cards). Show the product large and early. Spend boldness in one place, end with one action, and skip testimonials and logos you do not have.

## Screens

- Labels above fields. Destructive actions come last and name what is lost.
- Artifact first. For screens creating, editing or showing a real artifact (CV, letter, invoice, dossier), show the finished artifact for direct editing instead of raw database rows or system labels.
- Smart controls. Use pickers, chips or searchable full vocabularies for dates, years and known lists; free text only for open answers. Put likely choices first rather than trimming choices to save taps.
- Realistic fictional data at example.com. Write empty, loading and error states.
- Dense settings and admin screens may use rows split by rules instead of cards.
- Phone first. Below 700px on web, one column, full-width inputs, grid children `min-width: 0`. Apps go edge to edge and fit at 200% font scale.

## Look until it passes

Web, `excalibur shot index.html` or a dev URL (or headless Chrome `--screenshot` at 390 and 1280). Apps, a screenshot test or device (`references/native.md`). Finding text in a test is not a look.

Compare shots beside the references. Fix all you see in one pass, shoot again, stop when all four hold.

1. Nothing overflows, overlaps or clips on the phone.
2. The main thing is obvious at a glance.
3. Without the name, you can tell the product.
4. Beside the references it belongs with them, not a terminal or wireframe.

If you cannot view images, say the result was not looked at.
