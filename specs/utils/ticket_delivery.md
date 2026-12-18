---
description: Shared convention for releases built ticket by ticket from Linear or Jira (wire#279). The ticket map, slices, the --slice option, per-slice status and runnable set, the ticket branch write rule, the roll-up on merge, and where a slice's table design comes from
---

# Utils: Ticket Delivery

A shared convention, not a command. It is cited by `/wire:tickets-import`,
`/wire:work`, `/wire:status`, `/wire:status-sync`, `specs/utils/runnable_set.md`,
`specs/utils/precondition_gate.md` and every command that accepts `--slice`.

## Purpose

Wire's default is to build a release artifact by artifact, each artifact for
the whole release. Most delivery teams build a release ticket by ticket from a
tracker instead. Each ticket covers one part of the release, runs on its own
branch and merges back by pull request. Before 4.2.0 Wire tracked the whole
release only, so finishing a ticket did not change the release status, the
list of what can start next was wrong, and ticket branches clashed on
`status.md` and `execution_log.md`.

This convention adds a second way of working, chosen per release with
`delivery: tickets` in `status.md`. The default, `delivery: artifacts` (or the
field absent), is unchanged.

The deterministic parts are implemented by `scripts/ticket_delivery.py` (plain
script, no AI call). Run it; do not work these rules out by hand. Behavioural
tests: `wire/tests/core/validate_ticket_delivery.py`.

## Words

| Word | Meaning |
|---|---|
| Release | A Wire release folder, for example `.wire/releases/02-customer-core`. Usually matches one tracker project |
| Ticket | One Linear or Jira issue |
| Slice | The part of the release a ticket covers: one table, one source, one layer, one deliverable, one batch, or `whole_release` |
| Ticket map | `tickets.yaml` in the release folder: every ticket with its kind, slices and Wire steps |
| Ticket record | `iterations/<ticket>.md`, as written by `/wire:work`, with a front matter block for its progress |
| Ticket run log | `iterations/<ticket>.execution_log.md`, the ticket's own execution log, same format as `execution_log.md` |
| Design source | Where a slice's table design comes from: Wire's `data_model` document (default) or the client's Modality physical model |

## Who sets it up

The lead consultant runs `/wire:tickets-import` once the platform design is
agreed and the tracker project for the release is cut. Discovery produces the
design; the design is split into releases; each release is split into tickets,
one per deliverable. The import reads that split. It does not plan a release
from a statement of work: statement-of-work deliverables are usually broader
promises than a ticket, and a release planned from them skips the design.

Ticket delivery works for every release type, `custom` included. For a `custom`
release the Wire steps are the artifact keys `/wire:custom-define` recorded;
a ticket that matches no artifact key is plain work.

## The ticket map: `tickets.yaml`

```yaml
schema: 1
release: 02-customer-core
tracker: linear                 # linear | jira
tracker_project: "Customer Core 1.0"
tracker_filter: {kind: release, value: "Customer Core 1.0"}   # optional: release | label | jql (wire#423)
imported: "2026-10-10 14:00"
imported_by: "<lead consultant>"
design_source: modality         # wire | modality, from status.md model_source

slices:
  - id: whole_release
    kind: release
  - id: source_crm
    kind: source
  - id: core.organisation
    kind: entity
    modality_object: core.organisation      # with Modality only
    depends_on: [source_crm]                # slices this one is built from
  - id: core.legal_entity
    kind: entity
    modality_object: core.legal_entity
  - id: derivations.customer_master
    kind: derived
    depends_on: [core.organisation, core.legal_entity]

tickets:
  - key: CUS-8
    title: Build Organisation
    url: https://linear.app/example/issue/CUS-8
    kind: build                 # requirements | business_rules | design | build | test | review | milestone_exit | plain
    slices: [core.organisation]
    steps: [dbt, data_quality]  # Wire artifact ids; "<artifact>.review" for a review step
    blocked_by: [CUS-6]         # the tracker's links, as read
    record: iterations/CUS-8.md
```

Rules:

1. The ticket map is Wire's record. Hand-kept link files (a `linear_map.json`,
   a `jira:` block filled in by hand) can be generated from it or dropped.
2. A ticket may cover several slices (a design ticket for four tables) and a
   slice may be covered by several tickets (a build ticket and a review
   ticket).
3. A step is a Wire artifact id from the release type's graph, or for a
   `custom` release an artifact key from `status.md`. `<artifact>.review`
   names that artifact's review step only. `milestone_exit` is the one step
   outside the graph. Any other step the graph does not know is an import
   error, not a guess.
4. A ticket with no steps is **plain work**. It is tracked in the map and has a
   ticket record, but no Wire command runs for it and it has no cell in the
   status table. The record says so.
5. Slice `depends_on` comes from the design: one table built from another. The
   tracker's `blocked_by` links are recorded as read and compared, never
   trusted in place of the design.

## One tracker release per Wire release (wire#423)

When one tracker project holds the tickets of more than one Wire release, each
release records which tickets are its own.

- **The marker.** `jira.release` in the release's `status.md` names the Jira
  release (Fix versions) that is this Wire release's own. It is the source.
  `jira.epic_key` keeps its meaning and is never the marker.
- **The saved filter.** `tracker_filter` in `tickets.yaml` is the filter the
  last import used: `{kind: release, value: "<Jira release>"}`, `{kind:
  label, value: "<label>"}` or `{kind: jql, value: "<clause>"}`. A release
  that owns its whole tracker project has none.
- **`ticket_delivery.py filter <release>`** compares the two and prints the
  JQL to run: `ok` (use it, no prompt), `marker_only` (use the marker),
  `unset` (ask), `differs` (stop and ask).
- **`ticket_delivery.py holder <release> <ticket>`** reads every release's
  ticket map and says where the ticket is: `here`, `other` (another release
  holds it), `several` (two releases hold it) or `none`.
- **`ticket_delivery.py overlap <release> [--keys <file>]`** lists tickets
  another release already holds, for the import to ask about before it maps
  a ticket twice.
- **`ticket_delivery.py marker <release>`** gives what `/wire:status` and
  Studio's Tickets view show: the marker, the saved filter and whether they
  agree, and each ticket another release's map also holds.
- **`ticket_delivery.py backfill <release> <tracker.json>`** is for a release
  imported before it had a Jira release. From each mapped ticket's Fix
  versions as the tracker holds them now, it lists the tickets to add to the
  marker (with the full Fix versions list to write, because an edit replaces
  the list), the tickets another Wire release's Jira release already holds,
  and the tickets that already have it. `/wire:tickets-import` asks once for
  the whole list.
- **`ticket_delivery.py misplaced <release>`** lists tickets whose rows are in
  this release's `execution_log.md` while another release's ticket map holds
  them and this one does not, with the rows not yet copied.
- **`ticket_delivery.py copy-rows <release> <ticket> --to <release> --by
  "<name>" --session "<session>" [--write]`** copies those rows to the release
  the ticket belongs to. The log is append-only, so the rows are not moved:
  each copy takes the time of the copy in Timestamp and starts its Detail
  `copied from <release>, ran <original time>:`, and the release they were
  written in gets one row, `ticket <key>: <n> rows copied to <release>, where
  the ticket belongs (wire#423)`. A second run copies nothing. Run it on the
  release branch, after the consultant confirms; never edit the rows by hand.

Wire writes to the tracker (a Jira release, Fix versions on a ticket) only
after the consultant confirms. A list of tickets is confirmed once, not
ticket by ticket. Creating a Jira release is `executeDestructive` with `name:
manageJiraProjectVersion` (`action: create`, `projectIdOrKey`, `name`); check
first with `executeRead`, `name: getJiraProjectVersions` (`projectIdOrKey`,
`query: <name>`), and use the version that exists rather than creating a
second. Fix versions is set with `editJiraIssue`, `fields: [{"name": "Fix
versions", "value": [{"name": "<version>"}, ...]}]`; the list replaces the
ticket's own, so it always holds the ticket's existing versions too. The filter for Linear (a project or milestone) is not
built yet; a Linear release that shares its project uses a label.

## Ticket kinds

| Kind | Steps it covers |
|---|---|
| `requirements` | `requirements` |
| `business_rules` | `business_rules` |
| `design` | `data_model` (or `conceptual_model`, `logical_model`, `pipeline_design` when the ticket says so) |
| `build` | From the slice kind, below |
| `test` | `data_quality` (or `uat` when the ticket says so) |
| `review` | `<artifact>.review`, named from the ticket text. Never guessed |
| `milestone_exit` | `milestone_exit`: runs `/wire:utils-milestone-exit <release> <milestone-id>` (`specs/utils/milestone_exit.md`) |
| `plain` | None |

A `milestone_exit` ticket is not plain work, and `milestone_exit` is not a
release-type artifact: it has no column in the status table and no
dependencies in the graph. It waits on the tickets its tracker links name.
Before wire#452 these tickets were plain work and logged their sign-off as a
`/wire:work` row.

## Slice kinds and their recipes

A deliverable type gives the steps needed to finish it. A `build` ticket
covers these steps for its slice:

| Slice kind | Example | Steps |
|---|---|---|
| `source` | Stage the CRM | `dbt`, `data_quality` |
| `ingestion` | Load the returns export with an Airflow DAG | `pipeline`, plus `orchestration` when the ticket changes a schedule |
| `entity` | Organisation table | `data_model`, `dbt`, `data_quality` |
| `derived` | Customer master | `data_model`, `dbt`, `data_quality` |
| `metric` | Three agreed metrics | `semantic_layer` |
| `report` | Customer master semantic model | `semantic_layer` |
| `dashboard` | Sales overview | `dashboards` |
| `layer`, `deliverable`, `batch` | dbt build of a feature, D04, batch 3 | From the ticket text, confirmed by the consultant |
| `app`, `other` | A notebook page, a nightly load | None: plain work unless the consultant names steps |

Where a `design` ticket already covers a slice's `data_model` step, the build
tickets for that slice leave `data_model` out.

An `ingestion` slice is a load built in the client's own pipeline code (an
Airflow DAG, for one), where a `source` slice is the dbt staging of data
that has already landed. The import proposes `ingestion` when the ticket is
about loading data in (an extract, a DAG, a connector) rather than modelling
it, and marks it for checking like any proposed slice. When the ticket also
changes when a load runs (a new or changed schedule, trigger or dependency
between DAGs), the import sets `changes_schedule: true` on its entry and the
recipe adds `orchestration`. Both are proposals the consultant confirms.

The import asks, rather than guesses, in three cases: a `review` ticket, whose
reviewed steps come from its text; a `layer`, `deliverable` or `batch` slice
whose steps the ticket does not name; and a ticket with no steps, which is
offered as plain work.

## Where a slice comes from

| Release has | Slice comes from |
|---|---|
| No design model (default) | Wire's proposal, from the ticket's title and text. Any wording works. Every proposed slice is marked for the consultant to check |
| `model_source: modality` | The Modality object the ticket builds. Wire uses the model's own ticket links where they exist and does not ask about them. Otherwise it proposes a match, marked for checking. A ticket with no object gets a plain-text slice, also marked |

Slice kind from a Modality object: `entity` from `type = entity`; `derived` from
`derived`, `derivation` or `aggregate`; `metric` from `metric`; `report` from a
`data_product`; `source` from a `source` block (`specs/utils/mml_import.md`).

## The ticket record's front matter

`/wire:work` writes the iteration file it always has. In a ticket-built
release the file starts with a front matter block that holds the ticket's
progress, so the status can be worked out without reading prose:

```yaml
---
ticket: CUS-216
state: awaiting_owner     # planned | open | awaiting_review | awaiting_owner | closed | escalated | cancelled
merged: true              # its pull request has merged into the release branch
blocked: null             # or the reason, e.g. "no access to the existing dbt project"
branch: feature/cus-216-legal-entity   # optional; else the record's Branch row or the Iterations table
results:                  # one entry per step, one value per action, written as each action reports
  data_model: {generate: complete, validate: pass, review: approved}
  dbt: {generate: complete, validate: pass}
  data_quality: pass      # the short form still reads
---
```

`planned` is new: the import created the record and nobody has opened it yet.
The other states are `/wire:work`'s.

**Results.** The full form (4.2.6) holds one value per action: `generate:
complete`, `validate: pass | fail`, `review: approved | changes_requested`.
The short form `dbt: pass` names the furthest action reached, and the actions
before it count as done (`pass` means generate complete and validate pass).
A step counts as done for the status table when the record holds at least one
action for it and every action it holds is done. A step done by a direct edit
under a skill, rather than by its command, records its result too: without
it the status table and Wire Studio cannot see the work.

## A ticket's progress: `ticket_delivery.py progress`

`python3 <wire>/scripts/ticket_delivery.py progress <release> <ticket>` reports,
read only, what Wire Studio shows on the Tickets page and what status sync
proposes (Step 4h):

| Part | Rule |
|---|---|
| Progress | For each Wire step the ticket covers and each action the step has, `recorded` (the ticket record holds it), `found` (the evidence below shows it and the record does not) or `not_done` |
| Evidence from logs | A run-log row `/wire:<step>-<action>` (for `dbt` also `dbt-staging`, `dbt-integration`, `dbt-warehouse`) gives that action's result; the latest row wins |
| Evidence from files | A file the ticket's branch changed shows that the step's generate was done: `models/**.sql` for `dbt`, `models/**.yml` or `tests/` for `data_quality`, `design/data_model_specification.md` or a Modality physical file for `data_model`, `seeds/*.csv` for `seed_data`, LookML or cube files for `semantic_layer`, the requirements and business rules documents for those steps. Validate and review results are never taken from files |
| Files changed | The files the branch changed since it left its base, grouped (Wire record, design model, dbt models, tests and docs, seeds, semantic layer, other). A merged branch is found from the merge commit that names it, so it still works after the branch is deleted; an open branch is compared with `release/<release>`, then `main` |
| Activity | The ticket's own run log; if it has none (work done before the import), the release log rows that name the ticket |
| Missing | The `found` actions, each with its evidence: the proposals for Step 4h |

The branch comes from `branch:` in the front matter, else the record's
`| Branch |` row, else the release's Iterations table. Every git command is
read only.

## The status table, per slice

`ticket_delivery.py status <release> --markdown` prints it. One row per slice,
one column per step, each cell the step's state and the tickets covering it.
Nobody edits it by hand.

| Cell | Rule |
|---|---|
| ✅ complete | Every live ticket covering the cell has merged and recorded `complete`, `pass` or `approved` for the step |
| ⚠️ blocked | Not complete, and a covering ticket records a blocker |
| 🔄 in progress | Not complete or blocked, and a covering ticket is `open`, `awaiting_review` or `awaiting_owner` |
| ⏸️ not started | Otherwise |

Cancelled and escalated tickets do not count. A step is **complete for the
release** when it is complete in every slice that has it; otherwise it is
`partial` (some slices complete, reported as `<k> of <n> slices`) or `none`.

The table is written to `status.md` under `## Slices`, after
`## Artifact Status Summary`. The `artifacts:` block keeps its shape so every
reader of it (the runnable set, the precondition gate, Wire Studio) still
works: `/wire:status-sync` proposes `artifacts.<id>` as done only when the step
is complete for the release, and notes `<k> of <n> slices` in the
`revision_history` until then.

## What can start next, per slice

`ticket_delivery.py runnable <release>` applies `specs/utils/runnable_set.md`
to each slice. For each ticket, each step it covers, and each `depends_on`
entry of that step in the release type's graph (profile applied):

1. A dependency on a step the same ticket covers for the same slice is
   ignored. The ticket runs its own steps in order.
2. The dependency resolves to the first of: the same slice's cell; the cells of
   the slice's upstream slices that have the step; the `whole_release` cell.
   If other slices have the step but none of these do, the step does not
   apply to this slice and the dependency is met: the confirmed ticket map
   gives a source slice no design step, so staging a source does not wait for
   the tables' designs. If no slice has the step, the release-level state in
   `status.md`'s `artifacts:` block decides, compared as the runnable set
   compares it.
3. A cell meets the dependency only when it is complete **and** the action
   the graph entry names has reached the outcome it names. A dependency with
   no action or outcome means `generate` `complete`, which a complete cell
   always holds. For any other action (`validate` `pass`, `review`
   `approved`) a ticket covering the cell must record that action at that
   outcome in its `results:` (full or short form), or the release status
   (`artifacts.<id>.<action>` in `status.md`) must hold it, as when the
   review ran on the release branch. A requirements ticket merged with
   `{generate: complete, validate: pass}` does not meet a dependency on
   `requirements` `review` `approved`: the ticket waits, with the reason
   `whole_release.requirements: requirements.review required approved, was
   not_started`. The same rule applies to the same slice's cell, to upstream
   slices and to `whole_release` (Wire 4.4.3). The build for one table waits
   for that table's design to be approved, not for every table's.
4. A build step (`pipeline`, `seed_data`, `dbt`, `semantic_layer`,
   `dashboards`) also waits for the same step in each upstream slice, because
   it reads their tables. The customer master's dbt build waits for the
   Organisation and legal entity dbt builds. Design and test steps do not.
5. Advisory entries park for a ruling once per release, as in the runnable
   set. A ruling covers every slice. A blocking entry is never met by a ruling.
6. A dependency on an artifact in a profile-disabled phase is met.
7. A dependency on a step the release left out is met
   (`specs/utils/runnable_set.md` Step 3 rule 7): the release-level entry in
   `status.md` records the action, or the whole artifact, as
   `not_applicable`; or every ticket covering the cell has merged with the
   step recorded as `not_applicable` (short form `conceptual_model:
   not_applicable`, or the full form). A ticket record that holds
   `not_applicable` for an action counts that action as done. When the
   release-level state decides and a ruling's `Leaves out:` line names the
   artifact but `status.md` does not record it, the reason ends "(left out
   by R-<n> but not recorded as not_applicable: run /wire:status-sync)";
   `ticket_delivery.py runnable` reads `decisions.md` for this.

Each ticket gets one state: `done`, `in_progress`, `blocked` (with the
blocker), `waiting` (with the tickets and steps it waits on), `parked` (needs
a ruling), `can_start`, or `plain` (plain work: no Wire steps to wait for).
A ticket waiting on an action no open ticket covers (a review not yet held)
has an empty ticket list and the unmet step in its reason; the next step is
that action's command (`/wire:requirements-review <release>`), or a
precondition override recorded by a person.

**Link check.** For each ticket that is not done, Wire compares the tickets it
depends on (by the rules above, not done yet) with the tracker's `blocked_by`
links. A missing link is reported with the reason from the design and an offer
to add it in the tracker. A link the tracker has and Wire's order does not is
reported as information. Wire never changes tracker links without asking.

## The `--slice` option

Commands that make or check release documents and code take
`--slice <slice>`. With it, the command reads and writes only that slice:

| Command | With `--slice core.legal_entity` |
|---|---|
| `data_model-generate` / `-validate` | The `legal_entity` table's section of `design/data_model.md` only. Other sections are left as they are |
| `dbt-generate` / `-validate` (and the `dbt-staging`, `dbt-integration`, `dbt-warehouse` variants) | The models, seeds, tests and `schema.yml` entries for that table only. `dbt build --select` limited to them |
| `data_quality-generate` / `-validate` | Tests for that table only |
| `semantic_layer-generate` / `-validate` | The views, explores or measures for that slice only |
| `dashboards-generate` / `-validate` | The named dashboard or tiles only |

Rules:

1. Without `--slice`, every command works as before.
2. A slice the ticket map does not hold is an error: name the valid slices.
3. A sliced generate never regenerates the whole document. It adds or replaces
   the slice's section and leaves every other line alone.
4. The precondition gate evaluates the slice's dependencies by the rules in
   "What can start next, per slice" (`specs/utils/precondition_gate.md`,
   "Sliced runs").
5. In a ticket-built release the command writes its progress to the ticket
   record and its log row to the ticket run log, not to `status.md` and
   `execution_log.md` (next section).

## One record per ticket, added to the release on merge

On a ticket branch the Wire session writes only:

- the ticket record, `iterations/<ticket>.md` (front matter and body);
- the ticket run log, `iterations/<ticket>.execution_log.md`;
- the files the plan's commands produce (code, the slice's document sections).

It does not write `status.md`, `execution_log.md`, `tickets.yaml` or
`decisions.md` on the ticket branch. A decision made during the ticket is
written to the ticket record's "Decisions made during the work" section and
copied to `decisions.md` at roll-up. Ticket branches therefore never clash on
the shared record files.

**Roll-up.** When the pull request merges into the release branch,
`/wire:status-sync <release>` (Step 4g) on the release branch:

1. Runs `ticket_delivery.py merge-log <release> <ticket>` and shows the rows.
   Each row keeps its command, result, by, session and metric cells. Its
   Timestamp is the time of the roll-up, and its Detail starts
   `ticket <key>, ran <original time>:`. `execution_log.md` is append-only and
   its timestamps never go backwards (`specs/utils/execution_log.md` rules 1
   and 6), so the original time goes in Detail, as for any backfilled row.
   Both times are UTC with the `Z` suffix (`2026-10-17 15:40Z`,
   `ran 2026-10-17 14:28Z`), as is every time in a ticket run log
   (`specs/utils/execution_log.md`, "Time zones"); a time a ticket log wrote
   without a zone before 4.4.3 is copied as written, never converted.
   The Detail after that prefix is the ticket row's Detail in full, with `|`
   replaced by `/`; it is never cut (wire#448).
   Rows are added in the order the ticket ran them. A row is skipped only
   when the release log already holds the same ticket, original run time,
   command, result and original Detail (first 80 characters); two rows from
   the same minute with the same command and result are both added
   (wire#447). The script prints `rolled up <n> of <m> ticket rows (<k>
   already present)` on standard error; the roll-up shows it and checks the
   numbers add up.
1a. Records each review result that came from the ticket's merged pull
   request rather than a review command with
   `ticket_delivery.py pr-review` (`specs/utils/status_sync.md` Step 4g,
   "Review results recorded from a pull request"): By is the approver from
   the pull request review, Detail `recorded from PR #<n> approved by
   <name>`, Session what ran the roll-up, and `status.md` gets `reviewed_by`
   and `review_pr` on the artifact, and a `review_events` entry per review
   with the reviewer's comment, its URL and, for a review an assistant wrote
   from a person's account, `via` (wire#454). A pull request merged with no
   approving review records no review result.
2. Copies the ticket's decisions to `decisions.md`, next ids in sequence.
3. Rewrites the `## Slices` table and the `## Iterations` row, sets
   `current_phase` from `ticket_delivery.py phase <release>` and replaces the
   Artifact Status Summary table with `ticket_delivery.py artifact-summary
   <release> --markdown` (status-sync Step 4i, wire#453).
4. Proposes `artifacts.<id>` changes for steps now complete for the release.
5. Proposes the results a merged ticket's evidence shows and its record does
   not hold (Step 4h).
6. Writes nothing until the consultant confirms (status-sync's contract).
7. After the confirmed writes, runs `ticket_delivery.py summary <release>`,
   which rewrites `summary.md` in the release folder: the short view of the
   release each ticket session reads first (wire-hosted-agents#230).

The Wire session stays the single writer of the release record
(`specs/utils/director_operating_model.md`). On the ticket branch it writes
the ticket's own files; on the release branch it writes the release record.

**No release claim** (wire#455). A release with `delivery: tickets`
coordinates through the tracker and holds no claim:
`agents.coordinator_session` stays `null`, and no ticket session claims,
joins or takes over the release. The runnable set still decides what can
start, and the roll-up on the release branch is the single writer of the
release record (`specs/utils/director_operating_model.md`, "The release
claim").

## Where a slice's table design comes from

`ticket_delivery.py design-source <release> [--slice <slice>]`:

| Release has | Table design used by `/wire:dbt-generate` |
|---|---|
| No design model (default) | `wire_data_model`: Wire's `data_model` document, as now, written one slice at a time |
| `model_source: modality` and the slice's table in `modality/models/physical/` | `modality_physical`: the Modality physical model. `/wire:data_model-generate` reads it and records it as the slice's design, listing any gaps against Wire's naming rules. It does not design the table again. `/wire:data_model-validate` checks it against Wire's rules |
| `model_source: modality` but no tables in `modality/models/physical/` (or not this slice's) | `wire_data_model_from_modality`: Wire's `data_model` document, designed from the Modality conceptual and logical layers, as now |

Wire never writes Modality files. A ticket that changes the Modality model
(a physical design ticket) stays outside Wire commands; what it produces is a
design Wire can read, so the build and its checks run through Wire.

## Relation to migration batches

Platform migrations already keep a status, a tracker key and their own checks
per batch. Ticket delivery reuses that shape (state per part of the release,
tracker key per part, checks scoped to the part) but not the batching
commands, which carry migration rules (checks between batches, a cutover per
batch) that do not fit a table or a layer.

## Gemini CLI

Gemini has no mod and no skills. The import, the map, the script and the
roll-up work the same; the consultant types each command.
