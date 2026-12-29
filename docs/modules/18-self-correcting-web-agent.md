# Module 18: Self-correcting web control

## What it does
Makes the Butler's web automation reliable on real, heavy sites (feeds, long application forms) by giving it feedback
on its own actions instead of acting blind. Two upgrades, both in `backend/services/browser_tools.py` and wired into
`backend/services/butler_agent.py`, and both work in either browser (your own Chrome via the Bridge, or Chotuu's own
Chrome window).

## 1. Type-readback (know if your text actually landed)
After every `browser_type`, Chotuu reads the field back and is told plainly:
- `✓ Your text landed in [N] — it now shows: "..."`, or
- `⚠️ Your text did NOT land in [N] ... that element is almost certainly a BUTTON, not a text field — find the real
  editor and type there.`

The check is whitespace-insensitive and bidirectional, so a field that reformats input (a phone box, a trimmer)
isn't a false miss. This closes the most common failure mode: typing into the wrong element and never noticing.

## 2. `browser_find` (jump to a control by text)
On a big, busy page, reading every element is slow and easy to get lost in. `browser_find "Start a post"` (or
`"Submit application"`, `"Phone"`, …) scrolls the first match into view and returns just the matches with fresh
numbers, so the agent goes straight to the control it needs.

## 3. Click-effect check (notice when a click did nothing)
A cheap page signature (URL, title, open-dialog count, element count) is taken just before and just after every
`browser_click`. If nothing meaningfully changed, Chotuu is told:
- `note: that click did NOT visibly change the page ... do NOT just click it again; try a different element, scroll,
  or re-read.`

This stops the classic re-click loop (hammering an inert "Apply"/"Start a post" button that isn't navigating) and
completes the per-action feedback trilogy: **read → type → click**, each now self-checking.

## Where it fits
These sit alongside the existing reliability loops (module 14): the loops catch repeats and grade the final result,
while this layer gives per-action feedback so the agent corrects itself step by step. Together they're what let the
Butler drive real sites without a human babysitting every click.
