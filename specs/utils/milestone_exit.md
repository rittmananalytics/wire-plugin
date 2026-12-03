---
wire_schema: "1.0"
command: utility
artifact: utils
domain: utils
release_types: []
action_type: utility
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
    - name: milestone_id
      description: "The milestone's id as the SoW or requirements name it, e.g. R4"
  optional:
    - name: signoff
      description: "--signoff approved|changes_requested --by \"<name>\" [--evidence <url>]. Records a person's sign-off on evidence already gathered"
produces:
  - type: document
    path: "milestones/<milestone-id>.md"
    description: "The milestone's exit criteria, the evidence for each, and the sign-off"
  - type: status_update
    description: "The milestone's entry in the milestones: list in status.md"
delegates_to:
  - utils/execution_log
description: Check a statement-of-work milestone's exit criteria against named evidence, write the milestone record, and record a person's sign-off as approved or changes_requested under this command's own name
argument-hint: <release-folder> <milestone-id> [--signoff approved|changes_requested --by "<name>" [--evidence <url>]]
---

# Milestone Exit Utility

## Purpose

A statement of work often sets milestones (R1, R2, ...) with exit criteria a
client signs off. Before this command, milestone exits ran as plain tickets
under `/wire:work`: each wrote its own evidence in its own format and logged
the sign-off as a `/wire:work` row with Result `approved`, outside the review
vocabulary (wire#452).

This command reads the milestone's exit criteria, checks each against named
evidence, writes one record per milestone, and records the sign-off as its own
result. The sign-off is always a person's decision.

## Usage

```bash
/wire:utils-milestone-exit 12-linkedin-ads-marketing-roi R4
/wire:utils-milestone-exit 12-linkedin-ads-marketing-roi R4 --signoff approved --by "Mark Rittman" --evidence https://example.atlassian.net/browse/WIREGSC-103?focusedCommentId=1
/wire:utils-milestone-exit 12-linkedin-ads-marketing-roi R4 --signoff changes_requested --by "Mark Rittman"
```

## The record

### `status.md`

```yaml
milestones:
  - id: R4
    state: evidence_ready     # not_started | evidence_ready | approved | changes_requested
    approved_by: null
    approved_date: null
    record: milestones/R4.md
```

Update the entry in place (`specs/utils/execution_log.md` rule 8). Add the
`milestones:` block the first time this command runs on a release.

### `milestones/<milestone-id>.md`

```markdown
# Milestone R4: <name from the SoW>

| Field | Value |
|---|---|
| Source | .wire/engagement/sow.md, section 5.4 |
| State | evidence_ready |
| Evidence gathered | 2026-12-01 22:30Z by <name> |
| Sign-off | pending / approved by <name> on <date> / changes requested by <name> on <date> |
| Sign-off evidence | <comment or message URL> |

## Exit criteria

| # | Criterion (as written) | Evidence | Result |
|---|---|---|---|
| 1 | LinkedIn spend reconciles to within 1% | test/reconciliation_linkedin.md | met |
| 2 | Dashboards live in production | /wire:deployment-run row 2026-12-01 23:10Z; deploy/run/2026-12-01_run.md | met |

## Changes requested
<only after a changes_requested sign-off: what the approver asked for>
```

## Workflow

### Step 1: Resolve the milestone and its criteria

1. Resolve the release folder. Read `status.md`.
2. Find the milestone's exit criteria, in this order, and stop at the first
   source that holds them:
   1. `.wire/engagement/sow.md` (or the path `context.md` records as the SoW);
   2. the release's requirements documents (`requirements/*.md`).
3. The criteria are the numbered or bulleted items under the heading that
   names the milestone id with "exit", "acceptance" or "criteria", or in the
   table row for that milestone. Copy each criterion as written.
4. No criteria found: say where you looked and ask for them. Never write
   criteria the documents do not hold.

### Step 2: Check each criterion against evidence

For each criterion, name one piece of evidence: a file in the release, an
execution-log row (command and time), a merged pull request, a query and its
result, or a test report. Then give a result:

| Result | When |
|---|---|
| `met` | The named evidence shows the criterion holds |
| `not met` | The evidence shows it does not, or the work has not been done |
| `can't tell` | No evidence, or evidence that does not settle it. `met` without evidence is `can't tell` |

Never mark a criterion `met` from a ticket's Done status or a pull request
approval alone.

### Step 3: Write the record

1. Write `milestones/<milestone-id>.md` as above. A later run rewrites the
   criteria table and keeps the sign-off section.
2. Every criterion `met`: set the milestone's `state: evidence_ready` in
   `status.md`. Otherwise leave the state as it was and list what is not met.
3. Log one row: Command `/wire:utils-milestone-exit`, Result `complete` with
   Detail `<id>: <n> of <n> criteria met, evidence ready` when every
   criterion is met, else Result `fail` with Detail `<id>: <k> of <n>
   criteria met; not met: <criterion numbers>`.

### Step 4: Record the sign-off (`--signoff`)

The sign-off is a person's decision: the approver the SoW names for the
milestone, else the release director. An agent never signs off and never
records a sign-off it has not seen.

1. The state must be `evidence_ready` (or `changes_requested`, with the
   evidence gathered again since). Otherwise stop and run Step 1 to 3 first.
2. `--by` names the person. When the sign-off came from a comment or message,
   `--evidence` is its URL; keep it in the record. Under `/wire:work` or the
   hosted agents, the sign-off is read from the person's own comment on the
   ticket.
3. `approved`: set `state: approved`, `approved_by`, `approved_date` (UTC
   date). `changes_requested`: set `state: changes_requested` and write what
   the person asked for under "Changes requested".
4. Log one row: Command `/wire:utils-milestone-exit`, Result `approved` or
   `changes_requested`, By the approver (as for a review recorded from a pull
   request, `specs/utils/execution_log.md` rule 12), Detail `<id> signed off
   by <name>` or `<id> changes requested by <name>: <one line>`, Session what
   recorded it.

## Ticket delivery

A ticket with `Kind: milestone_exit` and `Wire step: milestone_exit` runs this
command (`specs/utils/ticket_delivery.md`, "Ticket kinds"). On a ticket branch
the command writes the milestone record and the ticket's own files only; the
`milestones:` entry in `status.md` and the log rows reach the release record
at roll-up (`/wire:status-sync` Step 4g).

## Output

End with: the milestone, each criterion with its result and evidence, the
state, who the sign-off waits on, and the command that records it, in full.
