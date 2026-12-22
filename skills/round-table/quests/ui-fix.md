# Quest. UI fix

Use for anything the user sees or touches.

## Steps

1. Reproduce on the user's surface. That is the same device, viewport, browser or installed app (a home-screen app on a phone is not the desktop site), the same account and the same data. Their screenshot is the acceptance test (`kings-word`).
2. Look upstream before patching the screen. Check stored data, extraction, matching or filtering when a label, count, empty state or missing result looks wrong, and fix it where the cause lives.
3. Pick the lens. Use `clear-the-path` when the user is blocked or confused, `shapeshifter` when controls depend on state, owner or revision, and `pilgrimage` when a working flow keeps being rejected.
4. Make the fix.
5. Check populated, dense, long-content, narrow and empty states, not only the happy one. Walk from an adjacent page to this screen in the same browser session to catch stale caches, duplicate IDs or cross-screen state disagreements.
6. Prove it on the real surface with a screenshot or browser automation. Keep the screenshot path.
7. Run `excalibur run`, then `excalibur shot URL` (or `excalibur seen SHOT...` with your own screenshots). An app screen needs a screenshot test or the device, as the `glamour` skill shows. Read each shot. The stop hook blocks until then.

## Done when

- The same surface as the user's evidence shows the expected result, with a screenshot.
- `excalibur` says verified.

## Report

Show the before and after on the user's surface (screenshot paths), plus the states you checked.
