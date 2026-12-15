---
wire_schema: "1.0"
command: review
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
  - fathom
  - jira
  - linear
preconditions:
  - artifact: release_review
    action: validate
    outcome: PASS
delegates_to:
  - utils/precondition_gate
  - utils/meeting_context
valid_next:
  - generate
description: Review a release review deck with the delivery lead, record approval and export it
argument-hint: "<release-folder>"

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# Release Review Deck: Review

## Purpose

The delivery lead checks the release review deck before it is shown to the client. Follow `specs/sprint_review/review.md` step by step, with these differences:

- The review folder is `.wire/releases/<release-folder>/release_review/`.
- Step 1 searches for meetings across the whole release window.
- Step 2's summary adds the sprints (planned and done points for each), the release goal, the Wire artifacts still open, and the open decisions and risks.
- Step 3 adds two questions: "Is the release goal stated right?" and "Are the open decisions and risks complete?"
- Step 4 and Step 5 set `release_review.review` (`approved` or `changes_requested`), `reviewed_by` and `reviewed_date` in `status.md`, and export to `release_review/sprint-review.pdf`.
- A changes request is applied with `/wire:release-review-generate <release-folder>`.
