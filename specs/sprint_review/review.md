---
wire_schema: "1.0"
command: review
artifact: sprint_review
domain: sprint_review
release_types: []
action_type: artifact
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
  optional:
    - name: review
      description: "--review <review-slug> to review a deck other than the last one generated"
mcp_contextual:
  - fathom
  - jira
  - linear
preconditions:
  - artifact: sprint_review
    action: validate
    outcome: PASS
delegates_to:
  - utils/precondition_gate
  - utils/meeting_context
valid_next:
  - generate
description: Review a sprint review deck with the delivery lead, record approval and export it
argument-hint: "<release-folder> [--review <review-slug>]"

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# Sprint Review Deck: Review

## Purpose

The delivery lead checks the deck before it is shown to the client. The review confirms the numbers, the deck-only changes and the proposed next-sprint focus, records approval, and exports the deck. It does not change the tracker unless the lead asks.

## Inputs

- The review folder (`sprint_review.last_review` in `status.md`, or `--review <review-slug>`)
- `validation.md` in that folder, with `Result: PASS`

## Workflow

### Step 1: Surface meeting context

Follow `specs/utils/meeting_context.md` and search for meetings in the review window (stand-ups, planning, client calls). Surface decisions or blockers that bear on the deck, for example a ticket the client said is out of scope, or a reply a blocked ticket was waiting on. If Fathom is not available, say so and go on.

### Step 2: Present the summary

```
SPRINT REVIEW: <review-slug>
Deck: <absolute path to sprint-review.html>   Published: <link or "not published">
Window: <start> to <end>

Tickets: <done> of <planned> closed      Points: <done> of <planned> (<pct>%)
Pull requests merged: <n>
Unestimated tickets: <keys or "none">

Deck differs from the tracker:
  <key>  tracker: <status>  deck: <status or excluded>  reason: <reason>  (by <name>, <date>)

Screenshots: <n>, each with source and time in evidence.yaml
Scores below target, with the reason shown: <list or "none">
Proposed next-sprint focus: <items>
```

### Step 3: Ask for the review

Ask, in chat:

1. Are the totals and the deck-only changes right?
2. Is each "Why not 100?" reason right?
3. Is the next-sprint focus right, or should it wait for planning?
4. Approved to show the client?

Record each answer under `questions:` in `review.yaml`.

### Step 4: Handle the answer

**Changes needed**: record the feedback word for word under `review_feedback` in `review.yaml`, set `sprint_review.review: changes_requested` in `status.md`, and say: "Run `/wire:sprint-review-generate <release-folder>` to apply the changes, then validate and review again."

**Approved**: set `sprint_review.review: approved`, with `reviewed_by` and `reviewed_date`.

### Step 5: Export (on approval)

Print the deck to PDF, one slide per page:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless \
  --print-to-pdf="<review-dir>/sprint-review.pdf" --print-to-pdf-no-header \
  "file://<review-dir>/sprint-review.html"
```

(Linux: `chromium --headless --no-sandbox` with the same flags. In a browser: Print, landscape, no margins, background graphics on.)

If the deck was published as a hosted artifact, remind the lead that it is private until they share it.

### Step 6: Offer to bring the tracker in line

If the deck differs from the tracker, list the differences again and ask whether to update the tracker to match (`/wire:utils-jira-sync` or `/wire:utils-linear-sync`, or by hand). Run nothing without a yes for each ticket.

## Status transitions

| Outcome | `sprint_review.review` |
|---------|------------------------|
| Approved | `approved` |
| Changes needed | `changes_requested` |
