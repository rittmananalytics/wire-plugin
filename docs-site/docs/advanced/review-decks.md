---
sidebar_position: 31
title: Sprint and Release Review Decks
---

# Sprint and release review decks

Two command sets build the review deck a team shows at the end of a sprint or a release (wire#462):

| Command | What it does |
|---------|-------------|
| `/wire:sprint-review-generate <release-folder> [--sprint <name>]` | Deck for one tracker sprint |
| `/wire:sprint-review-validate <release-folder>` | Checks the deck against the tracker and its evidence |
| `/wire:sprint-review-review <release-folder>` | Delivery lead review, approval and PDF export |
| `/wire:release-review-generate <release-folder>` | The same deck across every sprint of the release |
| `/wire:release-review-validate <release-folder>` | The same checks, plus one row per sprint and the Wire artifact states |
| `/wire:release-review-review <release-folder>` | Review, approval and PDF export |

Both run in any release type. They read Jira or Linear, merged pull requests (`gh`) and, for screenshots and the layout check, a browser tool.

## What the deck shows

1. **In numbers**: the sprint or release, points and tickets done, one square per ticket, points by state, progress by workstream. A release review adds the release goal, planned and done points for each sprint, and one tile per Wire artifact.
2. **What shipped**: one slide per shipped item with a real screenshot (warehouse tables, catalogue, lineage, checks on pull requests including the BI tool's validators, the semantic layer). A score below target carries a "Why not 100?" box.
3. **What is next**: carry-over (or, for a release, what is left and the open decisions), the proposed focus, close.

The deck is one HTML file, `sprint-review.html`, in Rittman Analytics styling. Arrow keys move between slides, `N` shows the speaker notes, and printing gives one slide per page. Where the session has a hosted slides type (for example Claude Slides), generate offers to publish it there as a private artifact.

## Evidence

Every number and screenshot on a slide has an entry in `evidence.yaml`: what it claims, its value, its source (tracker, GitHub, screenshot, Wire record or a person), a reference and the time it was read. The slide element carries `data-evidence="<id>"`. Validate fails a number with no entry, a value that differs from the totals worked out from the tracker, a screenshot file that is missing, and an image with no evidence.

## When it asks

The commands ask the consultant, and record the answer in `review.yaml`, whenever they are not sure:

- which sprint or tracker release the review is for, and its dates;
- which Jira field holds story points, when it is not obvious;
- which state a tracker status counts as, when it is not a standard one;
- whether any ticket is out of the sprint, or in a different state, for the deck only;
- the slide and screenshot plan, before any screenshot is taken;
- what to do when a screenshot cannot be taken as planned (for example the production dataset does not exist yet);
- why a score is below target;
- the release goal (release review);
- whether every slide fits, when no browser tool is available.

An unanswered question fails validate.

## Deck-only changes

A ticket can be shown as blocked, or left out of the sprint, on the deck without changing the tracker. Each such change is recorded with its reason, who said so and the date. Validate and review list every difference between the deck and the tracker, and review offers to bring the tracker in line. Nothing is written to the tracker without a yes.

## Re-running

Running generate again re-reads the tracker and reports what changed: tickets added or removed, new statuses and new estimates. Only the affected slides are updated, and edits made to the deck since are kept.

## The script

`scripts/sprint_review.py` holds the fixed rules, with no AI call:

| Sub-command | What it does |
|-------------|-------------|
| `totals <dir>` | Maps statuses to states, applies deck-only changes, writes `totals.json`; exit 2 on a status it cannot map |
| `widths <dir> [--score <n>]` | Bar widths, ticket squares and the score ring length |
| `check <dir>` | Evidence, slide order, screenshots, speaker notes, placeholders, em dashes, banned words, open questions |
| `diff <old> <new>` | Tracker changes between two reads; exit 3 when anything changed |
| `bundle <dir>` | Writes `sprint-review.html` and copies fonts and logos |

Test: `wire/tests/core/validate_sprint_review.py`.
