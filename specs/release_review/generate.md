---
wire_schema: "1.0"
command: generate
artifact: release_review
domain: release_review
release_types: []
action_type: artifact
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
mcp_contextual:
  - jira
  - linear
  - github
produces:
  - type: deck
    path: "release_review/sprint-review.html"
    description: "Release review deck covering every sprint of the release, with an evidence file behind every number and screenshot"
preconditions: []
auto_validate: true
valid_next:
  - validate
description: Generate a release review deck across every sprint of the release, in the sprint review format, with evidence for every number
argument-hint: "<release-folder>"

---

# Release Review Deck: Generate

## Purpose

Builds the review deck for a whole release: what the release set out to do, what closed across all its sprints, how each sprint went, what shipped (with real screenshots), where the release stands against its Wire artifacts, and what is left.

It is the sprint review for a release. Follow `specs/sprint_review/generate.md` step by step, including its Rules (evidence first, ask and record, deck-only changes never written to the tracker, real screenshots only, a reason on the slide for anything below target, the writing rules, keeping edits made elsewhere). This spec lists only what differs.

## Differences from the sprint review

### Output

```
.wire/releases/<release-folder>/release_review/
```

The same files as a sprint review folder. `review.yaml` has `scope: release` and `name: <release name>`; `sprint_review.py totals` then also writes `by_sprint` to `totals.json`.

### Step 1: Resolve the release (in place of the sprint)

1. Read `status.md` for the release name and the tracker block.
2. Find the release in the tracker, in this order: `jira.release` in `status.md`; `tracker_filter` in `tickets.yaml` (when `delivery: tickets`); a Linear project named in `status.md`. If none is set, list the tracker's releases (Jira fix versions or Linear projects) and ask:
   > "Which tracker release is this review for? I found: Orders release (12 tickets), Platform foundations (30 tickets)."
3. Read every sprint that holds a ticket of the release, with its dates. The review window runs from the first sprint's start to the last sprint's end. Show the sprint list and window and ask the consultant to confirm.

### Step 2: Extra framing question

| Id | Question | Recorded as |
|----|----------|-------------|
| `goal` | What did the release set out to deliver? Offer what the release brief, statement of work milestones or `status.md` say, and ask the consultant to confirm or correct it. | `goal` |

### Step 3: Read the tracker

Query the release, not a sprint: `project = <KEY> AND fixVersion = "<release>"`, or the `tracker_filter` from `tickets.yaml`, or the Linear project's issues. Each ticket's `sprint` is the sprint it is in now (the last one, for a ticket that moved). Ask about tickets with no sprint: count them in the release or leave them out of the deck (an override with `exclude: true` and the reason).

### Step 5: Pull requests

The window is the whole release.

### Step 6: Release progress from the Wire record

Read the release's Wire artifacts and their states with:

```bash
python3 <scripts>/ticket_delivery.py artifact-summary <release-dir> --markdown
```

Each artifact becomes a tile on the release progress slide (complete, or open with what is left). Each tile's state has an evidence entry with `source: wire`, `ref: status.md` and the time read. Read open parked decisions and open business rules from `status.md` and `decisions.md` for the decisions slide.

### Step 7: Screenshots

Earlier sprint review folders (`sprint_reviews/*/`) may already hold screenshots of work in this release. Offer to reuse each one that still shows the current state. A reused screenshot keeps its original evidence entry (`captured_at` unchanged) and its footer says when it was taken. Ask before reusing; take a new one when the consultant prefers.

### Step 8: Slides

| Part | Slide | Layout | When |
|------|-------|--------|------|
| 1. In numbers | Cover: release name in place of the sprint number, the window, three headline pills | `cover.html` | always |
| | Goal: what the release set out to deliver, as confirmed in Step 2 | `section.html` | always |
| | At a glance: percent of the release's points done, one square per ticket, four stat tiles (sprints, pull requests, tables, artifacts complete) | `glance.html` | always |
| | Points: one bar for the whole release | `points.html` | always |
| | Sprints: planned and done points for each sprint, one row per sprint (bar widths from `sprint_review.py widths`) | `sprints.html` | always |
| | Workstreams: one tile per epic or slice | `workstreams.html` | always |
| | Release progress: one tile per Wire artifact (Step 6) | `workstreams.html` | always |
| 2. Shipped | As in the sprint review | | |
| 3. What is left | Section break | `section.html` | always |
| | Left in the release: tickets not done, with status and next step | `carryover.html` | when any |
| | Decisions and risks: open parked decisions and business rules waiting on a person | `table.html` | when any |
| | Next steps to close the release, marked as a proposal | `next.html` | always |
| | Close | `close.html` | always |

Every sprint row's numbers carry `data-evidence` with `total: by_sprint.<sprint name>.points_done` (and `.points` for planned), so validate checks them against `totals.json`.

### Step 11: Update status

```yaml
release_review:
  generate: complete
  validate: not_started
  review: not_started
  file: release_review/sprint-review.html
  generated_date: <today>
```

### Step 12: Report

As in the sprint review, plus the sprint list and the window, and the artifacts still open. Next step: `/wire:release-review-validate <release-folder>`.
