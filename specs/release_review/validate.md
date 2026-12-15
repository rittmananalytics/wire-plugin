---
wire_schema: "1.0"
command: validate
artifact: release_review
domain: release_review
release_types: []
action_type: artifact
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
produces:
  - type: report
    path: "release_review/validation.md"
    description: "PASS/FAIL report: totals, evidence, screenshots, writing, open questions and layout"
preconditions:
  - artifact: release_review
    action: generate
    outcome: complete
delegates_to:
  - utils/precondition_gate
valid_next:
  - review
  - generate
description: Validate a release review deck against the tracker totals and its evidence file
argument-hint: "<release-folder>"

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# Release Review Deck: Validate

## Purpose

Runs the sprint review checks on the release review deck. Follow `specs/sprint_review/validate.md` step by step, with these differences:

- The review folder is `.wire/releases/<release-folder>/release_review/`. If it does not exist, stop: "Run `/wire:release-review-generate` first."
- Step 1 must find `scope: release` in `review.yaml` and `by_sprint` in `totals.json`. Either missing is a FAIL.
- Step 3 re-reads the release query in `tickets.json` `source.query` (the fix version or ticket filter, not a sprint).
- Extra check: every sprint in `totals.json` `by_sprint` has a row on the sprints slide whose numbers carry `data-evidence` with a `by_sprint.<sprint>` total. A missing sprint is a FAIL.
- Extra check: every release progress tile has an evidence entry with `source: wire`, and its state matches `ticket_delivery.py artifact-summary` now. A tile that no longer matches is a FAIL: "The release record changed since the deck was built."
- Step 5 writes the report to `release_review/validation.md`, with a row for each extra check.
- Step 6 sets `release_review.validate` in `status.md`.

## Output

PASS: "Release review deck passed validation. Next: `/wire:release-review-review <release-folder>`."
FAIL: the findings, one line each, and "Fix them with `/wire:release-review-generate <release-folder>`, then validate again."
