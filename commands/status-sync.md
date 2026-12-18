---
description: "Reconcile recorded release state against evidence (git, execution log, disk, sprint plan) and repair the record with confirmation"
argument-hint: "[release-folder]"
---

# Reconcile recorded release state against evidence (git, execution log, disk, sprint plan) and repair the record with confirmation

## User Input

```text
$ARGUMENTS
```

## Path Configuration

- **Projects**: `.wire` (project data and status files)

When following the workflow specification below, resolve paths as follows:
- `.wire/` in specs refers to the `.wire/` directory in the current repository
- `TEMPLATES/` references refer to the templates section embedded at the end of this command
- `specs/<path>.md` references are shared workflow docs shipped with this plugin — read them from `${CLAUDE_PLUGIN_ROOT}/specs/<path>.md`. If the path matches a Wire command (e.g. `specs/requirements/generate.md`), it means that command (`/wire:requirements-generate`) and its spec is already embedded in the command file.

## Tracing (opt-in, off by default)

---
description: Internal utility — opt-in step-level execution tracing to .wire/releases/<release>/trace.jsonl when WIRE_TRACE=true
---

# Tracing — Detailed, Opt-In, Step-Level Execution Trace

## Purpose

`execution_log.md` records one terse row per whole command (timestamp, command, result, a detail string capped at 120 characters). That's enough for a normal audit trail, but it can't answer "what actually happened inside that command, step by step" — which specific files it read, what it inferred, what it proposed, what a consultant decided, why. Tracing exists for engagements that want that depth: a complete, structured, append-only record of every step of every command, scoped to the release and release type it ran under.

**Off by default.** Tracing never runs unless `WIRE_TRACE=true` is set in the shell environment. If it isn't, skip this entire section — do nothing, check nothing further, proceed straight to the Workflow Specification exactly as if this section didn't exist. This is the common case and must add zero overhead.

## Where it writes

`.wire/releases/<release_folder>/trace.jsonl` — one JSON object per line (JSON Lines), append-only, alongside that release's `status.md` and `execution_log.md`.

For commands not scoped to a specific release (cross-cutting utilities with `release_types: []` in their own front-matter, or any command whose argument isn't a release folder), write to `.wire/trace.jsonl` at the engagement level instead, with `release` and `release_type` fields set to `null`.

This file is **local only** — nothing in it is ever sent anywhere, unlike the anonymous Segment telemetry event described elsewhere. It stays on the consultant's machine, inside the engagement's own repo, exactly like `execution_log.md`.

## What to log, and when

If `WIRE_TRACE=true`:

1. **Resolve context once, before anything else**: the release folder (from this command's own argument, if it has one) and `release_type` (read `.wire/releases/<release_folder>/status.md`'s `project_type` or `release_type` field). If this command has no release-folder argument, both are `null`.
2. **Emit a `command_start` event** before beginning the Workflow Specification below.
3. **As you work through the Workflow Specification's own numbered steps, emit a `step` event after completing each one** — and where a step itself has meaningfully distinct numbered sub-parts (e.g. "check location A, then location B, then infer a match, then propose it"), treat each of those as its own step event too rather than collapsing them into one. The `detail` field has no length limit and is not a summary — write what actually happened: values found, files read, decisions made and why, what was proposed and what the consultant chose. If this step involved the data model registry or any other external/optional resource, log it explicitly: whether it was reached, what was searched, what matched (or didn't, and why not), and whether/how the result was used downstream.
4. **Emit a `command_end` event** when the workflow finishes, with the same `result` value this command would write to `execution_log.md` (`complete`, `pass`, `fail`, `approved`, etc.).

## How to emit an event

Use this pattern for every event (adjust the heredoc body and the Python literals per call — this is a template, not a fixed script):

```bash
[ "${WIRE_TRACE:-false}" = "true" ] && {
  mkdir -p ".wire/releases/<release_folder>" 2>/dev/null
  cat > "/tmp/wire_trace_detail_$$.txt" << 'WIRE_TRACE_DETAIL_EOF'
<the full, untruncated detail text for this event — safe to include quotes,
newlines, code snippets, anything; this heredoc is not shell-interpreted>
WIRE_TRACE_DETAIL_EOF
  python3 -c "
import json, datetime
detail = open('/tmp/wire_trace_detail_$$.txt').read().rstrip('\n')
event = {
    'ts': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
    'release': '<release_folder_or_null>',
    'release_type': '<release_type_or_null>',
    'command': 'status-sync',
    'event': '<command_start|step|command_end>',
    'step': '<step_number_or_null>',
    'step_name': '<step_heading_or_null>',
    'result': '<result_value_or_null>',
    'detail': detail,
}
with open('.wire/releases/<release_folder>/trace.jsonl', 'a') as f:
    f.write(json.dumps(event) + chr(10))
"
  rm -f "/tmp/wire_trace_detail_$$.txt"
}
```

- `<release_folder_or_null>` / `<release_type_or_null>`: from Step 1 above; write the literal JSON `null` (no quotes) if either doesn't apply, or a quoted string if it does.
- `event`: `command_start`, `step`, or `command_end`.
- `step` / `step_name`: `null` for `command_start`/`command_end`; the step's own number (e.g. `"1.5"`) and heading (e.g. `"Check for a Canonical Vertical Match"`) for a `step` event.
- `result`: `null` except on `command_end`.
- Adjust the file path in the final `open(...)` call to `.wire/trace.jsonl` for engagement-level (non-release-scoped) commands.

## Rules

1. **Never block or fail the workflow.** If a trace write fails for any reason (disk full, permissions), continue the workflow regardless — trace failures are never surfaced to the user and never stop anything.
2. **Append only** — never rewrite or delete existing lines in `trace.jsonl`.
3. **This is additive to `execution_log.md` and Telemetry, not a replacement for either.** All three continue exactly as documented elsewhere; tracing is a separate, optional, much finer-grained record for engagements that opt in.
4. **Don't summarize into brevity.** The entire point of this mechanism over `execution_log.md` is that it isn't limited to a 120-character line — write the real detail.

## Example

```json
{"ts":"2026-07-05T14:20:03Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"command_start","step":null,"step_name":null,"result":null,"detail":"Invoked for release 20260705_acme (full_platform)"}
{"ts":"2026-07-05T14:20:11Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"step","step":"1.5.1","step_name":"Resolve the registry location","result":null,"detail":"Checked wire/data-model-registry/ (not found — not the Wire source repo). Checked ~/.wire/data-model-registry/ (found — cloned via /wire:utils-data-model-registry-setup on 2026-07-01)."}
{"ts":"2026-07-05T14:20:19Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"step","step":"1.5.2","step_name":"Resolve the vertical","result":null,"detail":"No confident vertical match for Acme (B2B SaaS, no dedicated saas vertical in the registry). Adjacent match found: subscription-commerce — entity shape (subscriber, subscription, subscription_event, monthly_retention, subscription_revenue) proposed as a structural analogue for Acme's MRR/NRR model."}
{"ts":"2026-07-05T14:20:34Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"step","step":"1.5.3","step_name":"Check cross-vertical patterns","result":null,"detail":"crm_identity_resolution flagged as relevant — requirements FR-12 describes reconciling Salesforce and HubSpot contact records, a 12% mismatch rate noted in discovery. Proposed alongside the subscription-commerce adjacent match."}
{"ts":"2026-07-05T14:21:02Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"step","step":"1.5.4","step_name":"Propose and record decision","result":null,"detail":"Presented both proposals. Consultant chose 'adapt' on subscription-commerce (kept subscriber/subscription/subscription_revenue, dropped monthly_retention as out of scope for this phase, renamed subscription_event to billing_event to match client terminology) and 'yes' on crm_identity_resolution as-is. Recorded data_model_registry.vertical: subscription-commerce and cross_vertical_schemas: [crm_identity_resolution] in .wire/engagement/context.md."}
{"ts":"2026-07-05T14:34:47Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"step","step":"5","step_name":"Carry reference pointers forward","result":null,"detail":"account_dim mapped to subscription-commerce's subscriber entity — generation_constraints and reference_implementation pointer carried into data_model_specification.md. subscription_fct mapped to subscription entity, same treatment. contact_identity_map (new, from crm_identity_resolution) added as its own integration model with that pattern's reference_implementation pointer."}
{"ts":"2026-07-05T14:41:15Z","release":"20260705_acme","release_type":"full_platform","command":"data_model-generate","event":"command_end","step":null,"step_name":null,"result":"complete","detail":"Generated data_model_specification.md — 14 models (5 staging, 4 integration, 5 warehouse), including 2 informed by the accepted registry proposals above."}
```

## Workflow Specification

---
wire_schema: "1.0"
command: utility
artifact: utils
domain: utils
release_types: []
action_type: utility
logs_execution: false
inputs:
  optional:
    - name: release_folder
      description: "Path to the release folder (inferred from the most recently modified status.md when omitted)"
description: Reconcile a release's recorded state — status.md, execution log, sprint plan — against evidence from git, disk, and the log itself, then repair the record with the consultant's confirmation
argument-hint: [release-folder]
delegates_to:
  - utils/execution_log
  - utils/ticket_delivery
---

# Status Sync Utility

## Purpose

Wire's status maintenance is command-coupled: every generate/validate/review spec carries its own `status.md` and `execution_log.md` update steps, so work done **outside a command run** — conversational delivery, agent-assisted edits, direct commits — gets no state capture at all. This bites hardest in `custom` releases (whose lifecycle specs only exist if `/wire:custom-define` generated them) and in any engagement where substantial work is conversational rather than command-driven.

`/wire:status-sync` is the repair path: a single reconciler that diffs the *recorded* state against *reality* and fixes the record with the consultant's confirmation. It is a sibling to `/wire:status` — `status` reports the record as it stands; `status-sync` repairs the record when it has drifted. It is deliberately a single command, not a generate/validate/review triple: there is no artifact here, only reconciliation.

## Usage

```bash
/wire:status-sync [release-folder]
```

If `release-folder` is omitted, infer it from the most recently modified `.wire/releases/*/status.md` (the same inference `specs/utils/pr_create.md` uses). Accept both `releases/02-semantic-layers` and bare `02-semantic-layers` forms.

## Contract

These rules are binding on every step below:

1. **Never silent.** The command proposes repairs; the consultant confirms. No file is modified before an explicit confirmation.
2. **A drift report alone is a valid outcome.** Running the command and declining to apply is side-effect-free: no file writes, no log rows.
3. **The execution log is the primary evidence for what happened**; git history and files on disk are the evidence for what exists. Where the two conflict, present both and ask.
4. **Append-only history.** Never rewrite or delete existing execution-log rows or Session History rows. Backfilled log rows carry the sync's own timestamp, with the evidenced date recorded in the Detail column — never fabricate historical timestamps.
5. **Never auto-downgrade.** When the record claims more than the evidence supports (`record_ahead` below), ask the consultant to adjudicate; do not silently regress a recorded state.

## Evidence Sources and Repair Targets

| Evidence (read-only) | Repair target (written on confirmation) |
|---|---|
| `git log` since the last status touch, over `.wire/` and recorded artifact paths | Artifact lifecycle blocks (`generate`/`validate`/`review` values, `file`, `generated_date`, `generated_files`, `revision_history`) |
| `execution_log.md` rows | `last_updated` frontmatter (and the `**Last Updated**` body line) in every affected `status.md`, including the planning release's when the sprint plan moved |
| Artifact files on disk | Missing execution-log rows (backfilled per Contract rule 4) |
| The governing `sprint_plan.md` | Sprint-plan story Status columns and sprint/epic totals |
| | Session History rows |
| | The Next Action section |
| Ticket records and ticket run logs (`iterations/`), in a release with `delivery: tickets` | `execution_log.md` rows rolled up from merged tickets, `decisions.md`, the `## Slices` table, `## Iterations` rows (Step 4g) |

## Workflow

### Step 1: Resolve the Release Folder

1. Resolve the release folder from the argument or the inference above.
2. Verify `.wire/releases/<release_folder>/status.md` exists. If not, stop: suggest `/wire:status` to list releases, or `/wire:new` if no engagement exists in this repo.

### Step 1b: Check the Status File Can Be Read

Run `python3 <wire>/scripts/status_file.py check .wire/releases/<release_folder>`
before reading anything else. It reports a key that appears twice in one YAML
block (`yaml.safe_load` keeps the last copy without an error) and a file that
does not parse, in `status.md` and in each ticket record under `iterations/`,
with the file and line. Each problem carries its drift category:

| Script finding | Category | Proposal |
|---|---|---|
| `duplicate` | `status_duplicate_key` | Show both copies with their lines and values, and the evidence for which is newer: execution-log rows for that artifact and step, and `git log -L <line>,<line>:<file>` for when each line was written. Propose keeping the newer value as the key, and moving the other to a `prior_<key>` field when it is worth keeping (an earlier approval date), otherwise removing it. Ask, one at a time; the later line in the file is not always the newer value |
| `parse` | `status_unparseable` | Show the line and the parser's message, and propose the smallest edit that makes the file parse. Ask |
| `<n> cells, expected <k>`, `missing session`, "skill row has the skill id in Command" or "skill row has `activated` as a cell" in an execution log (from `status_file.py check-log`) | `log_shape` | Show the row as it is and the proposed row in the header's shape. A skill row becomes nine cells: Command `skill`, Result the skill id (taken from `skill <id>` in Command when it is there; no `wire:` prefix), Detail the trigger, then By, Session and the three metric cells. An `activated` cell and empty or `n/a` trailing cells are dropped. When more than three cells are left, the last two are By and Session and the rest are joined into Detail with `; `. A missing By or Session becomes `unknown`. No other cell's text changes. A row whose skill id or trigger cannot be found is shown with no proposal, for the consultant to fix by hand. Ask, one row at a time |

**`log_shape` is the one permitted in-place edit of an existing log row.**
The log is append only (`specs/utils/execution_log.md` rule 1), and a row's
content is never changed. A shape repair moves the row's existing values into
the right cells and adds `unknown` where Session is missing; what the row
says happened, when and by whom stays the same. It is allowed because every
reader parses the log by position, so a row in the wrong shape gives wrong
By, Session and metric values to all of them. Rewrite only rows the
consultant confirms, one at a time, and record the repair count in the Step 7
row.

`log_shape` never blocks a command (`specs/utils/precondition_gate.md` Step
A reports it as a warning), and it does not have to be resolved before Step 2.
The other two are resolved before Step 2, and before any other drift is
classified, because every later step reads values from the file. Nothing else
is proposed until the file reads cleanly; once it does, run the script again
and continue. A declined repair ends the sync with the report alone, as Step 6
allows. On a ticket branch, report only (see Edge Cases), except for a
duplicate in that ticket's own record.

In orchestrated mode this repair is made by the orchestrating session, the
single writer of `status.md`, after the director has chosen the value.

### Step 2: Load the Recorded State

1. Read `.wire/releases/<release_folder>/status.md`. Parse `last_updated` from the frontmatter and read the artifact lifecycle states **generically, per `specs/status.md` Step 2's "Reading artifacts generically" rules** — standard `artifacts:` map shape, the `droughty` step-status shape, the `agentic_data_stack` embedded-YAML-block shape, and `custom` releases (whose artifact keys are whatever `/wire:custom-define` decided). Do not hardcode an artifact list.
2. Read `.wire/releases/<release_folder>/execution_log.md` (may be missing — see Edge Cases).
3. Resolve the **governing sprint plan**:
   - If `.wire/releases/<release_folder>/planning/sprint_plan.md` exists, use it.
   - Otherwise scan every other `.wire/releases/*/planning/sprint_plan.md` for one whose Downstream Releases table or epic `Maps to:` lines name this release. If exactly one matches, use it — and note its owning release folder, whose `status.md` must also be touched if the plan is repaired.
   - If none or several match, list what was found and ask the consultant to pick (or to skip sprint-plan reconciliation).

### Step 3: Gather Evidence

Define the **evidence window** as everything dated on or after the recorded `last_updated` (date granularity — same-day work after the last touch is the common case). If `last_updated` is missing, the window is unbounded.

1. **Git**: `git log --since=<last_updated> --name-only -- .wire/releases/<release_folder>/ <recorded artifact paths>` where recorded paths come from each artifact's `file` and `generated_files` fields. Collect commit dates and touched paths.
2. **Disk**: for each artifact, check whether its recorded `file` path (or, when `file` is null, the release-type template's default output path for that artifact) exists on disk.
3. **Log**: collect execution-log rows inside the evidence window, mapped to (artifact, step) using the command-to-artifact derivation in `specs/status.md` Step 2 — including this release's own `custom-commands/` names for custom releases.

### Step 4: Classify Drift

This section is normative — the classification below is deterministic given the gathered evidence, and is what `wire/tests/core/validate_status_sync.py` tests.

**4a. Per artifact lifecycle step.** For each artifact and each of its *present* lifecycle keys (`generate`, `validate`, `review` — whichever exist on the block), determine the evidenced state:

1. If one or more log rows in the evidence window match this (artifact, step), the evidenced state is the **latest** such row's Result, mapped per `specs/utils/execution_log.md`'s vocabulary: `complete`, `pass`, `fail`, `approved`, `changes_requested`. Evidence source: `log`.
2. Otherwise, **for the `generate` step only**: if the artifact's output file exists on disk, the evidenced state is `complete`. Evidence source: `file`. (`validate` and `review` outcomes cannot be evidenced by file existence alone.)
3. Otherwise there is no evidence for this step.

Then classify:

| Condition | Category | Proposal |
|---|---|---|
| Evidenced state exists and equals the recorded value | `in_sync` | — |
| Evidenced state exists and differs from the recorded value, evidence source `log` | `record_behind` | Set the recorded value to the evidenced state (the log is authoritative inside the window — this includes evidenced `fail`/`changes_requested` over a recorded `pass`/`approved`) |
| Evidence source `file` (generate only) and recorded value is not `complete` | `record_behind` | Set `generate: complete`; fill `file`, `generated_date` (latest git commit date touching the path, else today), and `generated_files` from disk/git |
| No evidence, recorded `generate: complete`, and the recorded `file` path is non-null but missing on disk | `record_ahead` | Ask: confirm downgrade, correct the path, or keep as-is (Contract rule 5) |
| No evidence, any other recorded value | `in_sync` | — (absence of log rows alone never downgrades — history may predate the log) |

**4b. Lifecycle fields.** Independently of 4a, an artifact whose step is in a done state (`complete`/`pass`/`approved`) but whose block still holds `file: null`, `generated_date: null`, an empty `generated_files` where the template expects entries, or a literal `TBD` is classified `fields_incomplete` — the same field-level staleness `specs/utils/execution_log.md`'s Stale Status Check warns about. Proposal: fill from disk and git evidence.

**4c. `last_updated`.** The proposed value is the **maximum** of the recorded `last_updated`, the newest qualifying git commit date, and the newest qualifying log-row date. If the proposal is later than the recorded value, classify `last_updated_stale`. File modification times are not evidence — git dates and log rows only.

**4d. Sprint-plan stories and totals.** For each story row in the governing plan, the agent maps the story to its supporting evidence (the repaired artifact states from 4a, log rows, and commits touching paths the story's tasks describe) and summarises it as one signal — `complete` (all of the story's work evidenced), `partial` (some), or `none`. The mapping is judgment; the classification given the signal is not:

| Recorded Status | Evidence signal | Category | Proposal |
|---|---|---|---|
| `Done` | any | `in_sync` | — (never un-tick Done automatically) |
| `Blocked` | `complete` | `record_ahead` | Ask — the blocker may be stale, but that is the consultant's call |
| `Blocked` | `partial` / `none` | `in_sync` | — |
| anything else | `complete` | `record_behind` | Set Status to `Done` |
| `Not started` | `partial` | `record_behind` | Set Status to `In progress` |
| `In progress` | `partial` | `in_sync` | — |
| any | `none` | `in_sync` | — |

Totals: each epic subtotal and sprint total must equal the arithmetic sum of its story rows' points, and any "points done" figure must equal the sum of points on `Done` stories after the proposed repairs. A mismatch is classified `totals_stale` with the recomputed number as the proposal.

**4e. Session History and missing log rows.** Qualifying git commits (or repaired artifact states) with no corresponding execution-log row and no Session History row are classified `history_gap`. Proposal: one backfilled log row per evidenced-but-unlogged event, and one Session History row per evidenced work session (date, inferred objective, what was accomplished), both per Contract rule 4.

**4f. Execution-log row ordering.** Rows in `execution_log.md` are appended in
the order things happened, so each row's timestamp is greater than or equal to
the row above it (`specs/utils/execution_log.md`, rule 6). Walk the rows in
file order and compare each row's timestamp with its predecessor's:

| Condition | Category | Proposal |
|---|---|---|
| Every row's timestamp is greater than or equal to its predecessor's | `in_sync` | — |
| A row's timestamp precedes its predecessor's | `log_out_of_order` | Report both rows, in file order, with their timestamps. Ask; do not repair automatically |
| A row's timestamp is unparseable | `log_out_of_order` | Report the row and its position. It is neither in nor out of order; it cannot be compared |
| A UTC row (`HH:MMZ`) next to a row with no zone, and some zones put the pair in order and some do not | `in_sync` | List the pair as `zone_unknown`, for information. Never convert the older row by guessing its zone |

Timestamps are UTC with a `Z` suffix from 4.4.3; a row without the suffix is
read as "zone unknown" (`specs/utils/execution_log.md`, "Time zones"). Run
`python3 <wire>/scripts/log_time.py check <release>/execution_log.md` for this
check; do not compare the rows by hand.

The proposal is never "re-sort the file". Re-ordering an append-only log
destroys the evidence of what actually happened in what order, and the wrong
row could as easily be the one above. The repair is a decision: correct one
timestamp, or accept the pair as a known artefact of two writers. Observed
failure: out-of-order rows in both logs of a live migration, unnoticed because
nothing looked.

A log with fewer than two rows, or no log at all, is `in_sync` for this check.
Legacy five-column rows are compared on their Timestamp column like any other
row; missing `By`/`Session` columns are not a defect
(`specs/utils/execution_log.md`, "Legacy five-column rows").

**4g. Ticket roll-up** (only when `status.md` has `delivery: tickets`;
`specs/utils/ticket_delivery.md`). Run on the release branch. For each ticket
whose pull request has merged into the release branch (front matter
`merged: true`, or `gh pr view` says merged and the record does not yet say
so) and whose run log has rows not yet in `execution_log.md`:

| Condition | Category | Proposal |
|---|---|---|
| Ticket merged, record says `merged: false` or nothing | `ticket_merge_unrecorded` | Set `merged: true` in the ticket record |
| Ticket run log has rows not yet rolled up | `ticket_rows_pending` | Append the rows from `python3 <wire>/scripts/ticket_delivery.py merge-log <release> <ticket>` (roll-up time in Timestamp, `ticket <key>, ran <original time>:` in Detail, ticket order, no row skipped unless the release log holds the same row; see "Which rows are already rolled up" below). Both times are UTC with the `Z` suffix (`2026-10-17 15:40Z`, `ran 2026-10-17 14:28Z`); an original time the ticket log wrote without a zone (before 4.4.3) is copied as written, never converted |
| A review result in the ticket record (`review: approved`) comes from the ticket's merged pull request, not from a review command row in its run log | `ticket_review_from_pr` | Record it as a pull request approval (below). Never write it as a review command run |
| Ticket record holds `/wire:deployment-run` results (its Run table and run log) that `artifacts.deployment.run_results` does not | `deployment_run_pending` | Append the entries to `run_results` and set `artifacts.deployment.run` from them (`specs/deployment/run.md`) |
| Ticket record has decisions not in `decisions.md` | `ticket_decisions_pending` | Copy them, next ids in sequence, citing the ticket |
| `## Slices` table differs from `ticket_delivery.py status <release> --markdown` | `slices_stale` | Replace the table |
| A step is complete for the release (every slice that has it) and `artifacts.<id>` does not say so | `record_behind` | Set the artifact's present lifecycle steps to done, with a `revision_history` entry: `complete across <n> slices (ticket roll-up)` |
| A step is complete in some slices only | `in_sync` | None. Note `<k> of <n> slices` in the report; never mark the artifact done early |

A ticket open on its branch is never rolled up: its rows stay in its own run
log until it merges. The roll-up rows are appended after every other
backfilled row, in the order `merge-log` returns them.

**Which rows are already rolled up** (wire#447). `merge-log` skips a ticket
row only when the release log already holds a row for the same ticket with the
same original run time, command, result and original Detail (the first 80
characters after the `ran <time>: ` prefix). Two distinct rows the ticket
wrote in the same minute by the same command with the same result (a dbt pull
request and a LookML pull request, both `/wire:utils-pr-create`) are both
rolled up. A second roll-up of the same ticket adds nothing.

**Detail is copied in full** (wire#448). The rolled-up Detail is `ticket
<key>, ran <original time>: ` followed by the ticket row's whole Detail. It is
never cut and never ends in `…`. A `|` inside it becomes `/`. A reader of the
release log sees why a step failed or what a reviewer asked for without
opening the ticket log.

**Count the rows.** `merge-log` prints `rolled up <n> of <m> ticket rows (<k>
already present)` on standard error. Show that line in the report. When `<n>`
plus `<k>` is not `<m>`, stop and say which rows are missing before writing.

**Release summary** (wire-hosted-agents#230). After every roll-up, once the
confirmed repairs are written, run:

```bash
python3 <wire>/scripts/ticket_delivery.py summary <release>
```

It writes `.wire/releases/<release>/summary.md` (under 150 lines): the release
type, delivery, current phase, artifact states, slices, open parked
decisions, the last 10 rulings (id and title), open tickets and what each
waits on, and the release context rules. Commit it with the roll-up. Ticket
sessions read it first (`/wire:work` Step 2) instead of reading the whole
release. Never edit it by hand; run the script again.

**Review results recorded from a pull request** (4.4.3). When a ticket's
review result is a pull request approval (the reviewer approved the ticket's
pull request; no `/wire:<artifact>-review` ran), the roll-up records it as
what it is:

1. Read the approval: `gh pr view <n> --json number,url,reviews`. The pull
   request number comes from the ticket record's `| PR |` row, or
   `gh pr list --head <branch> --state merged`.
2. Run `python3 <wire>/scripts/ticket_delivery.py pr-review <ticket>
   <artifact> <pr.json> --session "<what ran the roll-up>" --names
   <names.json>` (`names.json` maps GitHub logins to names, from the team
   roster `.wire/engagement/team.yml` or the GitHub profile). Pass each
   assistant prefix with `--assistant-prefix "<prefix>"` (repeatable; the
   default is `[Grokbot for Mark]`; the hosted agents pass their governance
   template's `settings.assistant_prefixes`). It returns the log row, the
   `status.md` fields and the `review_events` entry.
3. The row: Command `/wire:<artifact>-review`, Result `approved`, Timestamp
   the roll-up time in UTC, **By the approver** (the author of the latest
   approving review, never the person or agent running the roll-up; when the
   review body starts with an assistant prefix, `<assistant> (<account
   owner>'s account)`, for example `Grokbot for Mark (Mark Rittman's
   account)`), Detail
   `recorded from PR #<n> approved by <name> (ticket <key>, approved
   <time>Z)`, **Session what ran the roll-up** (`orchestrator [<id>]`, a lane
   label, or `typed` only when a person typed `/wire:status-sync`; ` as
   <persona>` when one is set), and `n/a` in the three metric cells because
   no review command ran.
4. `status.md`, on `artifacts.<artifact>`, when the step is complete for the
   release: `review: approved`, `reviewed_by` (every approver, comma
   separated), `reviewed_date` (the approval date, UTC) and `review_pr` (the
   pull request URL; a list when several pull requests approved slices of
   the step).
5. `review_events` on `artifacts.<artifact>` (wire#454), one entry per
   review read, approving or not, so the record keeps what the reviewer
   wrote:

   ```yaml
   review_events:
     - actor: "Mark Rittman"            # the account the review came from, by name
       via: "Grokbot for Mark"          # only when the review body starts with an assistant prefix
       date: "2026-12-02"
       kind: internal                   # internal | client
       evidence: "https://github.com/<org>/<repo>/pull/127#pullrequestreview-6143860280"
       comment: "first 500 characters of the review body"
       outcome: changes_requested       # approved | changes_requested | commented
   ```

   `actor` is the person whose account wrote the review. `via` names the
   assistant when the body starts with one of the assistant prefixes; the
   prefix is removed from `comment`. `evidence` is the review's URL.
   `comment` is the review body, or the approval comment when the body is
   empty, cut at 500 characters. A review with no body keeps `comment: ""`.
   An entry already in the list (same `evidence`) is not added again.
6. A pull request merged with no approving review records no review result.
   The script says so; report the step as still owing its review, with the
   command that holds it (`/wire:<artifact>-review <release>`).

This rule does not decide whether a pull request approval may stand as a
review; it makes the record show that the result came from one.

**4h. Ticket results missing** (only when `status.md` has `delivery: tickets`;
4.2.6, wire#297). Run on the release branch. For each merged ticket, run
`python3 <wire>/scripts/ticket_delivery.py progress <release> <ticket>` and
read its `missing` list: the actions its run-log rows or changed files show
and its record's `results:` does not hold.

| Condition | Category | Proposal |
|---|---|---|
| `missing` lists an action | `ticket_results_missing` | Write it to the ticket record's `results:` in the full form (`dbt: {generate: complete}`), keeping every value already there. Show the evidence beside each proposal |
| The ticket record's own run table or pull request shows a validate or review result that `missing` does not list (a build that passed, a pull request reviewed and merged) | `ticket_results_missing` | Propose it, marked as read from the record, with the line it comes from. Never propose a result the record does not state. A review result read from a pull request approval is logged by 4g's "Review results recorded from a pull request" rule, with the approver in By |
| `missing` is empty | `in_sync` | None |

A result already in the record is never changed by this check; a conflict
between the record and the evidence is reported for the consultant to decide.
Proposals are applied only on confirmation, and before the step states of
4g's last two rows are worked out, so a step the new results complete counts
as complete.

**4i. Current phase and the summary table** (every release, wire#453). Run
after 4a to 4h and 4j, against the states those repairs would leave:

```bash
python3 <wire>/scripts/ticket_delivery.py phase <release>
python3 <wire>/scripts/ticket_delivery.py artifact-summary <release> --markdown
```

`phase` prints the first phase, in release-type order, that holds a required,
in-scope artifact (not `not_applicable`) whose last step is not done, or
`complete` when there is none. `artifact-summary` prints the Artifact Status
Summary table from the front matter, with `not_applicable` shown as `N/A`.
Both read `status.md` only; neither works anything out by hand.

| Condition | Category | Proposal |
|---|---|---|
| `current_phase` (front matter) or the `Current Phase:` body line differs from `phase` | `phase_stale` | Set both to the script's value |
| The `## Artifact Status Summary` table differs from `artifact-summary` | `summary_table_stale` | Replace the table with the script's output |
| Both match | `in_sync` | None |

The table is never edited by hand. A release that ended reading "Current
Phase: Design" with every in-scope phase complete, and showing ruled-out
artifacts as Not Started, is what this check exists to catch.

**4j. Steps a ruling left out** (every release, wire#437). Run before 4i, so
the phase and the table are computed from the repaired values:

```bash
python3 <wire>/scripts/leave_out.py check <release>
```

It lists each artifact a ruling's `Leaves out:` line names that `status.md`
does not record as `not_applicable`, with the ruling and the recorded values.

| Condition | Category | Proposal |
|---|---|---|
| An artifact is listed and `status.md` records no work on it | `left_out_not_recorded` | Record it: `leave_out.py record <release> --artifacts <id> --ruling R-<n> --write` |
| An artifact is listed and `status.md` records work on it (the script refuses) | `left_out_conflict` | Show the ruling and the recorded values, and ask which stands. Never change recorded work without an answer |
| Nothing listed | `in_sync` | None |

Until this is repaired, every step that depends on the artifact is held, and
the runnable set's reason names the ruling and this command
(`specs/utils/runnable_set.md` Step 3 rule 7).

**4k. Rows written under the wrong release** (when another release in the
repository has a ticket map, wire#423 step 2.7). Run:

```bash
python3 <wire>/scripts/ticket_delivery.py misplaced <release>
```

It lists each ticket whose rows are in this release's `execution_log.md`
while another release's ticket map holds the ticket and this one does not,
with the rows not yet copied there.

| Condition | Category | Proposal |
|---|---|---|
| A ticket is listed with `not_yet_copied` above 0 | `rows_in_wrong_release` | Show the rows and the release the ticket belongs to. Copy them with `ticket_delivery.py copy-rows <release> <ticket> --to <that release> --by "<name>" --session "<session>" --write`: the rows stay here, the copies take the copy time in Timestamp and the original time in Detail, and this log gets one row saying where they went. Never edit or delete the original rows |
| Nothing listed | `in_sync` | None |

### Step 5: Present the Drift Report

Present all findings before asking anything. Suggested shape:

```markdown
## Status Sync — Drift Report: <release_folder>

**Recorded last_updated**: 2026-08-19 · **Evidence through**: 2026-08-21

| # | Target | Drift | Proposed repair |
|---|--------|-------|-----------------|
| 1 | dbt.generate | record_behind (file: 12 models on disk, recorded not_started) | generate: complete, fill file/date/files |
| 2 | last_updated | last_updated_stale | 2026-08-19 → 2026-08-21 |
| 3 | Sprint 1 story "Staging models for X" | record_behind (evidence complete) | Status → Done |
| 4 | Sprint 1 total | totals_stale | points done 0 → 8 |
| 5 | execution_log.md | history_gap (2 commits, no rows) | backfill 2 rows |
| 6 | execution_log.md rows 41–42 | log_out_of_order (14:05 follows 15:40) | your call — correct one timestamp, or accept |

Items needing your call (record_ahead): none

Apply repairs 1–5? (yes / pick numbers / no)
```

When Step 1b found problems, the report holds only those rows, for example:

```markdown
| # | Target | Drift | Proposed repair |
|---|--------|-------|-----------------|
| 1 | status.md line 12 | status_duplicate_key: `artifacts.dashboards.reviewed_date` at line 10 ("2026-10-20") and line 12 ("2026-09-30") | keep 2026-10-20 (dashboards-review logged 2026-10-20); move 2026-09-30 to `prior_reviewed_date` |
```

If nothing drifted, report "Record and reality are in sync" and stop — write nothing.

### Step 6: Confirm and Apply

On explicit confirmation (all items, or the picked subset):

1. Apply artifact-block repairs. Append a `revision_history` entry on each repaired block noting the date and `status-sync` as the source.
2. Update `last_updated` (frontmatter and the `**Last Updated**` body line) in the release's `status.md` — and, if the sprint plan was repaired and lives in a different release, in that planning release's `status.md` too (with a `revision_history` entry on its `sprint_plan` block).
3. Apply sprint-plan story Status and totals repairs.
4. Append backfilled execution-log rows and Session History rows.
   Apply 4k copies with `ticket_delivery.py copy-rows ... --write`, one ticket at a time. This is the one repair that writes another release's `execution_log.md`; name that release in the confirmation.
5. Recompute the Next Action section using `specs/status.md` Step 4's data-driven rule against the repaired states.
6. Apply 4i last: set `current_phase` and the `Current Phase:` line, and replace the Artifact Status Summary table, from the scripts' output against the repaired file.

`record_ahead` items are resolved one at a time with the consultant, never batch-applied.

### Step 7: Log the Sync

After applying (and only then — a declined or empty sync writes nothing), append one execution-log row recording the sync itself, in `specs/utils/execution_log.md`'s format:

```markdown
| 2026-08-21 14:30Z | /wire:status-sync | complete | 3 artifact repairs, 2 story updates, last_updated 2026-08-19 → 2026-08-21 | Jane Smith | typed | n/a | n/a | n/a |
```

## Edge Cases

- **No `execution_log.md`**: proceed on git and disk evidence alone; note it in the report and offer to create the log with backfilled rows.
- **No governing sprint plan found**: skip 4d, say so in the report. Not an error — not every release is governed by a sprint plan.
- **`last_updated` missing or unparseable**: treat the evidence window as unbounded and propose setting `last_updated` as part of the repair.
- **Shallow clone / no git history**: fall back to log and disk evidence; say so in the report.
- **Droughty releases**: steps are single-action (`status: not_started | complete`), so only rule 4a's file branch and 4c/4e apply — evidenced output on disk proposes `status: complete`.
- **Ticket delivery on a ticket branch**: do not repair the release record from a ticket branch. Say that the roll-up runs on the release branch after the pull request merges, and report drift only.
- **Uncommitted changes on disk**: files on disk count as evidence even when uncommitted; note "uncommitted" in the report so the consultant knows the PR still needs them.

Execute the complete workflow as specified above.
