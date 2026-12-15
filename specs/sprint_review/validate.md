---
wire_schema: "1.0"
command: validate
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
      description: "--review <review-slug> to check a review other than the last one generated"
produces:
  - type: report
    path: "sprint_reviews/<review-slug>/validation.md"
    description: "PASS/FAIL report: totals, evidence, screenshots, writing, open questions and layout"
preconditions:
  - artifact: sprint_review
    action: generate
    outcome: complete
delegates_to:
  - utils/precondition_gate
valid_next:
  - review
  - generate
description: Validate a sprint review deck against the tracker totals and its evidence file
argument-hint: "<release-folder> [--review <review-slug>]"

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# Sprint Review Deck: Validate

## Purpose

Checks that every number on the deck matches the tracker read, that every number and screenshot has evidence behind it, that the writing rules hold, that no question is left open, and that every slide fits its frame. Produces a PASS/FAIL report. A FAIL goes back to `/wire:sprint-review-generate`.

## Inputs

- `.wire/releases/<release-folder>/status.md` (`sprint_review.last_review`, or `--review <review-slug>`)
- The review folder, as written by `/wire:sprint-review-generate`
- `wire/scripts/sprint_review.py` (plugin install: `scripts/sprint_review.py`)

If the review folder does not exist, stop: "Run `/wire:sprint-review-generate` first."

## Workflow

### Step 1: Recompute the totals

```bash
python3 <scripts>/sprint_review.py totals <review-dir>
```

Exit 2 (a status with no bucket) is a FAIL: the status map is incomplete.

### Step 2: Run the deck checks

```bash
python3 <scripts>/sprint_review.py check <review-dir>
```

It exits 1 on any finding and prints one line per finding. The checks:

| Check | Fails when |
|-------|-----------|
| `order` | `deck.json` lists a slide with no file, or a slide file is not in the order |
| `evidence_ref` | an element's `data-evidence` names an id not in `evidence.yaml` |
| `evidence_fields` | an evidence entry has no `source`, `ref` or `captured_at` |
| `evidence_total` | an entry's `value` differs from `totals.json` at its `total:` path |
| `evidence_value` | the text of an element with `data-evidence` differs from the entry's `value` |
| `image_evidence` | an `<img>` has no `alt` or no `data-evidence`, other than the logos in `assets/` |
| `shot_file` | a screenshot entry's `file` does not exist |
| `notes` | a slide has no `<aside>` speaker notes |
| `placeholder` | a slide still holds `{{` or `TODO` |
| `em_dash` | slide text holds an em dash |
| `banned_word` | slide text holds a word from `style.banned_words` |
| `open_question` | `review.yaml` has a question with `status: open` |
| `override_reason` | an override has no `reason`, `by` or `date` |

It also prints, without failing, the differences between the deck and the tracker (the overrides), so the review can confirm them.

### Step 3: Check the tracker has not moved

Read the tracker again with the query in `tickets.json` `source.query` and compare with `sprint_review.py diff`. If anything changed since `read_at`, the result is FAIL with the list of changes: "The tracker changed since the deck was built. Re-run `/wire:sprint-review-generate` to sync." Skip this step only if the tracker cannot be reached, and say so in the report.

### Step 4: Check the layout

Open `sprint-review.html` in the browser tool at 1920 by 1080 and step through every slide. FAIL a slide if:
- content overlaps the footer band or runs off the slide;
- a number or label in a tile wraps onto a second line by accident;
- a screenshot is too small to read at full screen.

If no browser tool is available, use the consultant's answer recorded as question `layout` in `review.yaml`. With no answer, ask them to open the file and confirm. Do not mark this check PASS without a look by the browser tool or the consultant.

### Step 5: Write the report

Write `validation.md` in the review folder:

```markdown
# Sprint review validation: <review-slug>

Result: PASS | FAIL
Checked: <UTC time>

| Check | Result | Detail |
|-------|--------|--------|
| Totals | PASS | 34 tickets, 98 points, 85 done (87%) |
| Deck checks | PASS | 19 slides, 41 evidence entries |
| Tracker unchanged | PASS | read 2026-11-30T12:00:00Z, no changes |
| Layout | PASS | browser, 19 slides |

## Deck differs from the tracker
| Ticket | Tracker | Deck | Reason | By |
```

### Step 6: Update status

Set `sprint_review.validate` in `status.md` to `pass` or `fail`.

## Output

PASS: "Sprint review deck passed validation. Next: `/wire:sprint-review-review <release-folder>`."
FAIL: the findings, one line each, and "Fix them with `/wire:sprint-review-generate <release-folder>`, then validate again."
