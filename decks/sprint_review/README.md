# Sprint review deck template

Used by `/wire:sprint-review-generate` and `/wire:release-review-generate` (specs: `wire/specs/sprint_review/` and `wire/specs/release_review/`).

| File | What it is |
|------|-----------|
| `deck.css` | Rittman Analytics palette, type and slide classes. Copied into each review folder. |
| `layouts/*.html` | One layout per slide kind. `{{...}}` marks what to fill in; `data-evidence` marks a number or screenshot that needs an entry in `evidence.yaml`. The comment at the top of each says how to size it. |
| `viewer.css`, `viewer.js` | The viewer `sprint_review.py bundle` puts in `sprint-review.html`: one slide at a time scaled to the window, arrow keys, `N` for speaker notes, print gives one slide per page. |

Fonts (Google Sans Regular and Bold) and the two logos are not duplicated here. `sprint_review.py bundle` copies them from `decks/kickoff/` into the review folder's `assets/`.

## Slide kinds

| Layout | Use |
|--------|-----|
| `cover.html` | Sprint number, dates, three headline pills |
| `glance.html` | Percent of points done, one square per ticket, four tiles |
| `points.html` | Points by state on one bar |
| `sprints.html` | Release review only: planned and done points per sprint |
| `workstreams.html` | One tile per epic |
| `section.html` | Section break |
| `screenshot.html` | One screenshot with callouts |
| `screenshot-pair.html` | Two screenshots side by side |
| `flow.html` | Counts from source to the BI layer |
| `score.html` | Score ring with the "Why not 100?" box |
| `table.html` | Up to seven rows |
| `carryover.html` | Tickets moving to the next sprint |
| `next.html` | Up to four proposed focus items |
| `close.html` | Thank you and links |

## Sizes

`python3 scripts/sprint_review.py widths <review-dir> [--score <n>]` prints the bar widths, the ticket squares and the ring length from `totals.json`. Do not work them out by hand.

Layout rules that each fixed a real overflow:

- Slides are 1920 by 1080; keep content above the footer (160px bottom padding).
- Keep tile numbers short; "of 12" goes in the line below.
- No text below 24px.
- Do not add classes named like the template's (`.grow` is a layout helper; the animation is `.pop`).
