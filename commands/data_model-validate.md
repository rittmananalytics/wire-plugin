---
description: "Validate data model conventions"
argument-hint: "<project-folder>"
---

# Validate data model conventions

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
    'command': 'data_model-validate',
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
command: validate
artifact: data_model
domain: design
release_types:
  - full_platform
  - dbt_development
  - dashboard_first
  - pipeline_only
  - dashboard_extension
  - enablement
action_type: artifact
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
  optional:
    - name: slice
      description: "--slice <slice>. In a release built from tickets, work on one slice of the release only (specs/utils/ticket_delivery.md)"
preconditions:
  - artifact: data_model
    action: generate
    outcome: complete
delegates_to:
  - utils/precondition_gate
description: Validate data model specification and physical ERD
argument-hint: <project-folder> [--slice <slice>]

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# Data Model Validation Command

## Purpose

Validate the generated data model specification and embedded Physical ERD against quality standards:
- All conceptual model entities are represented as warehouse models
- Every new warehouse dimension and fact maps to one agreed conceptual entity, and every new extended aggregate records why it exists
- dbt naming conventions are followed throughout
- Every model has a defined grain, surrogate key, and test coverage plan
- The Physical ERD is present, complete, and consistent with the model specs
- All FK relationships in the ERD have corresponding join definitions in the model specs
- Cross-system joins are documented

## Usage

```bash
/wire:data_model-validate YYYYMMDD_project_name
```

## Prerequisites

- `data_model`: `generate: complete`

## Sliced runs (`--slice`)

In a release built from tickets (`delivery: tickets` in `status.md`), this
command takes `--slice <slice>` and checks the slice's table section of `design/data_model.md` only
(`specs/utils/ticket_delivery.md`, "The `--slice` option"). Without
`--slice`, the workflow below runs as written.

1. The slice must be in `tickets.yaml`. If it is not, stop and list the valid
   slices.
2. Run every check below against the slice's part. A check that needs the
   whole release (a cross-model consistency check) runs against the slice and
   the parts it depends on, and says so in the report.
3. On a ticket branch, write the result (`pass` or `fail`) to the ticket
   record's front matter (`results:`) and the log row to the ticket run log
   (`iterations/<ticket>.execution_log.md`), not to `status.md` and
   `execution_log.md`.

**Design source.** A slice whose design is recorded from the Modality physical
model (a **Source: Modality** line) is checked against Wire's rules like any
other. Every gap the generate step listed must be resolved in the design
section (adopted, or kept with a recorded decision and reason) for a PASS. An
unresolved gap is a FAIL naming the table and column. The Modality file is
never written.

## Workflow

### Step 1: Verify Data Model Exists

1. Check `data_model.generate == complete` in `status.md`
2. Check that `design/data_model_specification.md` exists

If not found:
```
Error: Data model not yet generated.
Run: /wire:data_model-generate <project_id>
```

### Step 2: Read Inputs

1. Read `design/data_model_specification.md`
2. Read `design/conceptual_model.md` (for entity coverage cross-check)
3. Read `design/pipeline_architecture.md` (for source table cross-check)

### Step 3: Run Validation Checks

**Accepted naming forms.** The checks below accept both the current form and the older form. A design is never failed for singular staging or integration names, unprefixed columns, `tests:` as the test key, `_<source>__sources.yml` file names, `ephemeral` intermediate models, or existing `_agg`/`<subject>_summary` aggregates. These are different forms, not defects. Where the project's `.wire/conventions/dbt.yml` or the release's `decisions.md` records a `form_choices:` ruling, report (Info) any new model that follows neither the ruling nor the current form.

| Area | Current form | Older form, still accepted |
|------|--------------|----------------------------|
| Staging and integration names | plural: `stg_source_a__users`, `int_core__users` | singular: `stg_source_a__user` |
| Warehouse names | singular: `wh_core__user_dim` | same |
| Column prefixes | `user_name`, `user_is_active`, `order_user_natural_key` | `name`, `is_active` |
| Booleans | `<entity>_is_/has_/was_<x>` | `is_/has_/was_<x>` |
| Test key | `data_tests:` | `tests:` (never both on one resource) |
| Source file name | `_sources.yml` | `_<source>__sources.yml` |
| Warehouse aggregate | `wh_<group>__<entity>_xa` (extended aggregate) | `_agg`, `<subject>_<grain>`, `<subject>_summary` |
| Seed names | `seed__<description>.csv`, `seeds` schema | existing names and schema |

**Naming Convention Checks**:

| Check | Rule | Severity |
|-------|------|----------|
| Staging naming | All staging models follow `stg_<source>__<entity>` (double underscore), plural or singular entity name | Critical |
| Base model naming | Base models follow `base_<source>__<entity>` and sit with the staging models of their source | Major |
| Warehouse fact naming | All fact tables follow `wh_<group>__<entity>_fact` | Critical |
| Warehouse dimension naming | All dimension tables follow `wh_<group>__<entity>_dim` | Critical |
| Extended aggregate naming | New aggregate or denormalised warehouse models follow `wh_<group>__<entity>_xa`; existing aggregates keep their names | Major |
| Integration naming | Integration models follow `int_<group>__<entity>`; intermediate models follow `int_<group>__<entity>__<verb>` | Major |
| Snapshot naming | New snapshots follow `snapshot_<source>__<source_table>` | Major |
| Seed naming | New seeds in a new release follow `seed__<description>.csv`; existing seeds keep their names | Major |
| Surrogate key naming | Surrogate key columns follow `<entity>_pk` pattern | Critical |
| Foreign key naming | Foreign key columns follow `<referenced_entity>_fk` pattern | Major |
| Boolean naming | Boolean columns follow `<entity>_is_/has_/was_<x>` or `is_/has_/was_<x>` | Major |
| Column suffixes | Measures in new models use `_amount`, `_amount_<currency>`, `_<measure>_<unit>`, `_count`, `_rank`, `_pct` or `_ratio`; dates `_dt`, timestamps `_ts` | Info |
| No reserved words | No model or column names use SQL reserved words (e.g. `date`, `order`, `group`) | Major |
| snake_case columns | All column names are `lower_snake_case` | Major |

**Model Completeness Checks**:

| Check | Rule | Severity |
|-------|------|----------|
| Entity coverage | Every entity from conceptual_model.md appears as at least one warehouse model | Critical |
| Entity mapping | Every new `_dim` and `_fact` names exactly one **Conceptual entity**, and that entity is in the conceptual model's Entity Inventory (not in Section 4, out of scope). See "Entity Mapping" below | Critical |
| Extended aggregate reason | Every new `_xa` records a **Reason**: `summary: <name>` naming a row of the conceptual model's Agreed Summaries, or `performance:` followed by what it makes faster or cheaper | Major |
| Grain defined | Every model (staging and warehouse) has a grain statement | Critical |
| Key defined | Every warehouse model has a surrogate key specified. Every staging and integration model has a natural key (current form) or a surrogate key (older designs, accepted) | Critical |
| Source defined | Every staging model references a source table from the pipeline architecture | Critical |
| FK → PK traceability | Every foreign key in a warehouse model references a defined PK in another model | Critical |
| Test coverage | Every warehouse model has at minimum `unique` and `not_null` on its primary key; every staging and integration model has them on its key | Critical |
| `at_least_one` placement | Where `dbt_utils.at_least_one` is specified, it sits alongside `not_null`, never in place of it on a key column | Major |
| FK tests | Every foreign key column has a `relationships` test defined | Major |
| Audit column | Every warehouse model includes `dbt_updated_at: current_timestamp()` | Major |
| Materialisation specified | Staging, base, intermediate and integration = view (existing `ephemeral` accepted), Warehouse = table (or justified exception) | Major |
| Source definitions | `_sources.yml` content is present for each source system | Major |
| Source content | New source declarations: one source per `stg_<source>/` directory named for the directory without `stg_`; `schema` and `loader` set; each table description opens `Grain:` and ends with a `Use it for` sentence; every column of a declared table declared, inline descriptions, no doc blocks; personal data columns say "Personal data." | Major |
| Source tests | `freshness` is the only test in new `_sources.yml` content (existing source files with column tests are reported as Info, not failed) | Major |
| Freshness thresholds | Freshness `warn_after` / `error_after` set for each source table with a live feed | Major |
| Natural keys not lowercased | No natural key or source identifier is specified as lowercased | Major |

**Physical ERD Checks**:

| Check | Rule | Severity |
|-------|------|----------|
| ERD present | Section 7 exists and contains a Mermaid `erDiagram` block | Critical |
| All warehouse models in ERD | Every fact, dimension, and aggregate defined in the spec appears as an entity in the ERD | Critical |
| Columns in ERD match spec | Column names in ERD entities match column names defined in the model specs | Critical |
| PK marked | Surrogate key columns are marked `PK` in the ERD | Critical |
| FK marked | Foreign key columns are marked `FK` in the ERD | Critical |
| Relationships match joins | Every FK → PK relationship in the ERD has a corresponding join path defined in the model specs | Critical |
| Relationship labels | All relationship lines have a label (the FK column name) | Major |
| Types specified | All columns have a type (`string`, `int`, `float`, `bool`, `date`, `timestamp`) | Major |
| Mermaid syntax valid | No malformed entity definitions, unclosed braces, or syntax errors | Critical |
| No staging in ERD | Staging models are not included in the ERD (warehouse only) unless explicitly justified | Info |

**Cross-System Checks**:

| Check | Rule | Severity |
|-------|------|----------|
| Cross-system joins documented | Section 6 (Cross-System Join Keys) is present and non-empty if multiple sources are joined | Major |
| Join key types compatible | Left and right join columns have compatible types | Major |
| Reference legibility | Every reference code cited from other artifacts (e.g. FR-n, D-n, PD-n) is expanded at first mention or resolved in a Reference key table — run the `reference_legibility` check per `specs/utils/reference_legibility.md` | Major |

**Canonical Vertical Comparison** — read `.wire/engagement/context.md`'s `data_model_registry.vertical` and `data_model_registry.cross_vertical_schemas`. If both are unset/`null`/empty, skip this entirely (no section appears in the report). Otherwise run whichever of the two below apply — they're independent, since a cross-vertical pattern (e.g. `crm_identity_resolution`) can be accepted with no vertical match at all:

- If `vertical` is set (confident or adjacent match — both recorded the same way): diff the generated warehouse-model list against `<registry_root>/verticals/<vertical>/schemas/*/*.yml`'s `standard_marts` (one directory per schema, so the YAML is a level deeper than `schemas/`; `<registry_root>` resolves the same way as in `generate`'s Step 1.5: `wire/data-model-registry/`, then `~/.wire/data-model-registry/`). List any `standard_marts` entries with no corresponding generated model, any generated model whose grain notably diverges from its canonical counterpart's documented grain, and any `generation_constraints` flagged during generation as deliberately not followed. If the registry's own README or the schema notes the match was adjacent rather than confident (a different industry, structurally similar shape), say so in the report rather than comparing as if it were an exact fit.
- **If `status.md` has `model_source: modality`, say which source each divergence favours.** The entity set and grain came from the client's own model, so a generated model that diverges from the registry may be correct precisely because it follows the client. Report the divergence either way, and name whether the generated model followed the client's model, the requirements, or the registry — a divergence that follows the client's authoritative model is a recorded decision, not a finding against the model. Where `design/logical_model.md` exists, check the generated keys and cardinality against the decisions it records and report any that disagree: `logical_model` is authoritative for those, and a silent disagreement means one of the two was re-derived.
- If `cross_vertical_schemas` is non-empty: for each accepted schema, check that its entities are represented in the generated model the way `generate`'s Step 1.5 proposed. Report gaps the same way — advisory, informational.

**This entire subsection is advisory. It never affects the Critical/Major severity checks above, never changes the overall PASS/FAIL result, and never blocks `data_model-review`.** A generated model legitimately differing from the canonical pattern is an expected, normal outcome — client sources vary — not a defect.

### Step 4: Generate Validation Report

```
## Data Model Validation: [PROJECT_NAME]

**Status**: PASS | FAIL
**Validated**: [date]

### Naming Convention Checks

| Check | Status | Notes |
|-------|--------|-------|
| Naming form | ℹ️ | [current / older form / form_choices ruling followed] |
| Staging naming (stg_source__entity) | ✅/❌ | |
| Fact naming (_fact) | ✅/❌ | |
| Dimension naming (_dim) | ✅/❌ | |
| Extended aggregate naming (_xa) | ✅/⚠️ | |
| Surrogate key naming (_pk) | ✅/❌ | |
| Foreign key naming (_fk) | ✅/⚠️ | |
| Boolean naming | ✅/⚠️ | |
| snake_case columns | ✅/⚠️ | |

### Model Completeness Checks

| Check | Status | Notes |
|-------|--------|-------|
| Entity coverage | ✅/❌ | [e.g. "Enrolment from conceptual model has no warehouse model"] |
| Entity mapping | ✅/❌/➖ | [e.g. "wh_sales__order_status_history_fact names no conceptual entity"; ➖ with the reason when skipped] |
| Extended aggregate reason | ✅/⚠️ | [e.g. "wh_sales__order_summary_xa: summary 'OrderSummary' is not in Agreed Summaries"] |
| Grain defined (all models) | ✅/❌ | |
| Surrogate keys defined | ✅/❌ | |
| FK → PK traceability | ✅/❌ | |
| Test coverage (PK) | ✅/❌ | |
| FK relationship tests | ✅/⚠️ | |
| Audit columns | ✅/⚠️ | |
| Materialisations | ✅/⚠️ | |
| Source definitions | ✅/❌ | |
| Source content and tests | ✅/⚠️ | |
| Freshness thresholds | ✅/⚠️ | |

### Physical ERD Checks

| Check | Status | Notes |
|-------|--------|-------|
| ERD present | ✅/❌ | |
| All warehouse models in ERD | ✅/❌ | [e.g. "student_risk_summary missing from ERD"] |
| Columns match spec | ✅/❌ | |
| PK/FK marked correctly | ✅/❌ | |
| Relationships match joins | ✅/❌ | |
| Mermaid syntax valid | ✅/❌ | |

### Cross-System Checks

| Check | Status | Notes |
|-------|--------|-------|
| Cross-system joins documented | ✅/⚠️ | |
| Join key type compatibility | ✅/⚠️ | |

[Only include this section if data_model_registry.vertical OR .cross_vertical_schemas is set — omit entirely otherwise:]
### Canonical Vertical Comparison (Advisory — informational only, not part of PASS/FAIL)

[If vertical is set:]
**Vertical**: [vertical] ([confident / adjacent — note if adjacent]) — **Schema(s)**: [schema name(s)]

| Comparison | Finding |
|------------|---------|
| Missing standard marts | [list, or "None — full coverage"] |
| Grain divergence | [list, or "None noted"] |
| generation_constraints not followed | [list with rationale, or "None"] |

[If cross_vertical_schemas is non-empty:]
**Cross-vertical patterns**: [list]

| Pattern | Finding |
|---------|---------|
| [schema name] | [entities represented as proposed, or gaps noted] |

### Issues Found

[List each Critical and Major issue with location and specific fix instruction]

### Next Steps

[If PASS]:
  /wire:data_model-review <project_id>

[If FAIL]:
  Fix issues in design/data_model_specification.md, then re-run:
  /wire:data_model-validate <project_id>
```

### Step 5: Update Status

```yaml
data_model:
  validate: pass | fail
  validated_date: [today]
```

### Step 6: Sync to Jira (Optional)

Follow the Jira sync workflow in `specs/utils/jira_sync.md`:
- Artifact: `data_model`
- Action: `validate`
- Status: the validate state just written to status.md (pass/fail)

## Edge Cases

### ERD and Spec Inconsistency

If an ERD entity has columns that do not appear in the corresponding model spec (or vice versa), list each discrepancy specifically:
```
❌ ERD entity ATTENDANCE_FACT has column 'session_type' but this column is not defined
   in the wh_core__attendance_fact model spec in Section 4.
   → Add 'session_type' to the model spec, or remove it from the ERD.
```

### Missing Entity in Warehouse

If a conceptual model entity has no warehouse model, this is a Critical failure — it means that entity cannot be queried in the BI layer. Options to resolve:
1. Add a warehouse model for it
2. Explicitly document it as out of scope in the data model spec (with justification)
3. Flag it as a future phase item

### Entity Mapping

Coverage checks one direction: every conceptual entity has a warehouse model. Entity mapping checks the other: every new warehouse model traces back to an agreed entity. Without it, a design can pass with extra tables that copy the source systems rather than the business.

- Check new models only. A model marked `existing` is never reported.
- Match entity and summary names to the conceptual model ignoring case, spaces and underscores (`OrderLine`, `order_line` and `Order Line` are the same name).
- A `_dim` or `_fact` with no **Conceptual entity**, with more than one, or naming an entity the inventory does not hold, fails. The fix is in the conceptual model first (add and agree the entity), or in the design (merge the model into the entity it describes as columns).
- A `_dim` or `_fact` naming an entity listed in Section 4 (out of scope) fails.
- A junction fact recording `relationship: ...` is not failed. List it in the report for `data_model-review` to decide whether the relationship should be an entity of its own; this check does not settle that.
- An `_xa` with no **Reason**, with `summary:` naming a summary not in Agreed Summaries, or with `performance:` and nothing after it, fails at Major severity.
- If the release has no `design/conceptual_model.md` (a `dashboard_first` release can design its data model without one), report both checks as skipped with that reason. A check that cannot run has not passed.

### Existing Models in the Design

A design that extends an existing dbt project lists existing models alongside new ones. Never report a finding that would require renaming an existing model, column, seed, snapshot or schema. Apply the source content, column suffix and extended aggregate checks to new models only.

### Provisional Column Names

If staging models contain provisional column names (flagged during data_model:generate because source schema was unavailable), validate will note these as Major warnings rather than failures, since they are acknowledged placeholders.

## Output

- Validation report (displayed to user)
- Updates `.wire/<project_id>/status.md` with validate result and date

Execute the complete workflow as specified above.

## Execution Logging

After completing the workflow, append a log entry to the project's execution_log.md:

---
description: Internal utility — appends a log entry to the project's execution log after any generate/validate/review workflow or skill activation
---

# Execution Log — Command and Skill Logging

## Purpose

After completing any generate, validate, or review workflow (or a project management command that changes state), append a single log entry to the project's execution log file. Skills also append an entry on activation, making the log a unified trace of all agent activity — both explicit commands and auto-activated skills.

## Log File Location

```
<DP_PROJECTS_PATH>/<project_folder>/execution_log.md
```

Where `<project_folder>` is the project directory passed as an argument (e.g., `20260222_acme_platform`).

## Format

If the file does not exist, create it with the header:

```markdown
# Execution Log

| Timestamp | Command | Result | Detail | By | Session | Duration | Tokens | Cost (USD) |
|-----------|---------|--------|--------|----|---------|----------|--------|------------|
```

Then append one row per execution:

```markdown
| YYYY-MM-DD HH:MMZ | /wire:<command> | <result> | <detail> | <by> | <session> | <duration> | n/a | n/a |
```

### Field Definitions

- **Timestamp**: Current date and time **in UTC**, written `YYYY-MM-DD HH:MMZ`
  (24-hour, a literal `Z` after the minutes, no `T`, no seconds, no offset):
  `2026-10-17 14:05Z`. Get it with `date -u +"%Y-%m-%d %H:%MZ"` (or
  `python3 <wire>/scripts/log_time.py now`), never from the local clock. The
  same form is used for every time written into a log row, including an
  original time quoted in Detail (`ran 2026-10-17 14:28Z`), in the release log
  and in ticket run logs. From Wire 4.4.3; see "Time zones" below.
- **Command**: Either the `/wire:*` command invoked, or `skill` for a skill activation entry
- **Result / Skill name**: For commands, the outcome; for skills, the skill identifier (no `wire:` prefix). Use one of:
  - `complete` — generate command finished successfully
  - `pass` — validate command passed all checks
  - `fail` — validate command found failures
  - `approved`: review command, stakeholder approved. Also `/wire:utils-milestone-exit`: a person signed the milestone off
  - `changes_requested`: review command, stakeholder requested changes. Also `/wire:deployment-run`: a QA finding on production after a run (never logged as `/wire:deployment-review`)
  - `created` — `/wire:new` created a new project
  - `archived` — `/wire:archive` archived a project
  - `removed` — `/wire:remove` deleted a project
  - `override` — `specs/utils/precondition_gate.md` recorded a consultant overriding an unmet precondition, or an advisory gate satisfied by a director's ruling
  - `mode` — the director handed control over or took it back ("you drive" / "I'll drive"), per `specs/utils/director_operating_model.md`
  - `blocked` — `specs/utils/precondition_gate.md` Step 2 stopped the command on an unmet blocking precondition and the consultant chose not to override; Detail is `gate: <dep_artifact>.<dep_action> required <outcome>, was <actual>` and the Command cell carries the command in full. The Wire mod's commands band shows these rows as `Not run: <command>, gate: <...>`
- **Detail**: A concise one-line summary of what happened. Include:
  - For generate: number of files created or key output filename
  - For validate: number of checks passed/failed
  - For review: reviewer name and brief feedback if changes requested
  - For new: project type and client name
  - For archive/remove: project name
  - For skill activations: what triggered the skill (never the word `activated` on its own)
  - For override: the unmet precondition, who overrode it, and their reason
  - For a ruling-satisfied advisory gate: the precondition and the ruling id
- **By**: the git user (`git config user.name`), or `unknown` if git has no
  user configured. Who the run is attributable to, regardless of what typed it.
- **Session**: what invoked the run. One of:
  - `typed` — a person typed the command
  - `orchestrator` — the orchestrating session dispatched it, followed by its
    session id in brackets where one is available: `orchestrator [a1b2c3]`
  - a lane label — the lane that ran it, e.g. `dbt-developer [staging 1/2]`
  - `autopilot` — `/wire:autopilot` ran it

  When a persona is set for the run (`specs/utils/personas.md`), add
  ` as <persona>` to the value: `typed as delivery-manager`,
  `orchestrator [a1b2c3] as delivery-manager`. No persona: the value alone.

  This is the same value the `invoked_by` telemetry property carries
  (`specs/utils/telemetry.md`), read from `WIRE_INVOKED_BY` and defaulting to
  `typed`. The log records it per row so the record on disk answers the same
  question telemetry answers in aggregate.
- **Duration**: Wall-clock time the workflow took. As the first action of the
  workflow, run `date +%s` and note the value as the start time. When
  appending the log row, run `date +%s` again and format the difference as
  `42s`, `4m 12s`, or `1h 03m`. If the start time was not captured, write
  `n/a`. Skill activation entries write `n/a`.
- **Tokens**: Total model tokens the run consumed (input + output, including
  cache reads and writes). Write the literal `n/a` — a model cannot measure
  its own token usage, and an estimated figure must never be written. On
  Claude Code, the Wire plugin's metrics hook backfills this cell with the
  measured value from the session transcript after the turn ends (see
  Metrics Backfill below). On runtimes without the hook (e.g. Gemini CLI)
  the cell stays `n/a`.
- **Cost (USD)**: Estimated cost of the measured tokens, e.g. `$0.42`. Same
  rule as Tokens: write `n/a`; the metrics hook backfills it where token
  usage can be measured. Never compute or guess this yourself.

## Skill Activation Entries

When a skill activates, it appends a row in the same nine-cell form as commands (wire#446):

```markdown
| YYYY-MM-DD HH:MMZ | skill | <skill-id> | <trigger> | <by> | <session> | n/a | n/a | n/a |
```

| Cell | Value |
|---|---|
| Command | `skill` |
| Result | The skill identifier from the table below, with no `wire:` prefix |
| Detail | What triggered the skill, for example `iteration WIREGSC-90 step 3` |
| By | The git user, as for a command row |
| Session | What invoked the run, as for a command row. Never empty, never `n/a` |
| Duration, Tokens, Cost (USD) | `n/a` |

`activated` is never a cell of its own, and the skill identifier never goes in
the Command or Detail cell. A row with ten cells pushes the session into
Duration, and a row with the identifier in Detail is counted as an unknown
skill by every reader that parses the log by position.

Skill identifiers:

| Skill | Identifier |
|-------|-----------|
| Engagement Context | `engagement-context` |
| Research Persistence | `research-persistence` |
| dbt Development | `dbt-development` |
| LookML Content Authoring | `lookml-authoring` |
| dbt Analytics QA | `dbt-analytics-qa` |
| dbt Migration | `dbt-migration` |
| dbt Troubleshooting | `dbt-troubleshooting` |
| dbt Semantic Layer | `dbt-semantic-layer` |
| dbt Unit Testing | `dbt-unit-testing` |
| dbt DAG | `dbt-dag` |
| Dagster | `dagster` |
| Fivetran | `fivetran` |
| Project Review | `project-review` |
| Looker Dashboard Mockup | `looker-dashboard-mockup` |

This makes skill activations visible in the same log that captures command invocations, enabling full activity tracing across both explicit commands and automatic skill triggers.

## Stale Status Check

Immediately after appending a **command** row (this does not apply to skill activation entries), perform a quick freshness check against the project's `status.md`. This is additive to the logging behavior above — it never blocks the calling command and never modifies `status.md`.

**Process**:
1. Derive `artifact_id` from the command just logged: strip the `/wire:` prefix and the trailing `-generate`, `-validate`, or `-review` suffix (e.g. `/wire:migration-inventory-generate` → `migration_inventory`). If the command doesn't map to a recognizable artifact (e.g. `/wire:new`, `/wire:status`, `/wire:archive`), skip this check entirely.
2. Read the artifact's own block in `status.md`: `artifacts.<artifact_id>`.
3. Check whether that artifact has already passed its review/approval gate — its `review` field (or equivalent approval field) shows `pass`, `approved`, or `complete`.
4. If the gate has passed, scan every field in the `artifacts.<artifact_id>` block for a value that is still the literal string `TBD`, or an empty list (`[]`) / `null` where the artifact's own template expects a populated value (i.e. the field is not legitimately optional).
5. For each stale field found, emit a one-line warning in the command's output:
   ```
   ⚠ status.md still shows `<field>: TBD` for `<artifact_id>` despite review: pass — status may be stale
   ```
   Emit one warning per stale field — do not suppress after the first.
6. After the last warning (only when at least one was emitted), add one closing line offering the repair path:
   ```
   Run /wire:status-sync <release-folder> to reconcile the record (see specs/utils/status_sync.md).
   ```
   The offer is informational only — never block the calling command and never run the sync automatically.
7. If no stale fields are found, the review/approval gate has not yet passed, or `artifact_id` could not be derived: no output, proceed silently.

This check is self-contained within this utility, so every caller gets it automatically without any caller-side changes.

## Rules

1. **Append only** — never modify or delete existing log entries, and never
   re-order them. A row is appended at the bottom, always. Rewriting the file
   to insert a row in timestamp order is a modification, not an append. One
   exception: the metrics hook (see Metrics Backfill below) may rewrite the
   Duration, Tokens, and Cost cells of the most recent row, and nothing else.
2. **One row per command execution** — even if a command is re-run, add a new row (this creates the revision history)
3. **Always log after status.md is updated** — the log entry should reflect the final state
4. **Pipe characters in detail.** If the detail text contains `|`, replace it with `/` to keep the table intact.
5. **Keep detail under 120 characters** when writing a row: be concise. A roll-up copies a ticket row's Detail in full and never cuts it (`specs/utils/status_sync.md` Step 4g, wire#448)
6. **Timestamps must not go backwards.** Because rows are appended in the order
   things happened, each row's timestamp is greater than or equal to the row
   above it. A row whose timestamp precedes its predecessor's means either the
   clock moved or a row was inserted out of order; both are record defects.
   `/wire:status-sync` flags them, naming both rows. This does not block any
   command — the log is written either way, and the flag is a repair prompt.
   Rows are compared as "Time zones" below says.
7. **Single writer in orchestrated mode.** When
   `specs/utils/director_operating_model.md`'s operating model is in force,
   only the orchestrating session appends to this file. Lanes write their own
   state files and the orchestrator writes the log rows from them (rule 6 of
   the operating model). Outside orchestrated mode, every command writes its
   own row as it always has.
8. **Update `status.md` keys in place, then check the file.** When a command
   records a result in `status.md`, it changes the existing key; it never adds
   a second copy of a key in the same block. A value worth keeping (an earlier
   approval date) moves to a `prior_<key>` field or stays in this log, never
   in a duplicate key, because YAML keeps only the last copy and ignores the
   first without an error (wire-plugin#2). The same applies to anyone editing
   the file by hand or by script. After writing `status.md` and before
   appending the row, run `python3 <wire>/scripts/status_file.py check
   .wire/releases/<release_folder>`. If it reports a problem in a line this
   command just wrote, fix it now. If the problem was there before, leave it,
   say so in the output and point to `/wire:status-sync <release_folder>`
   (`specs/utils/status_sync.md` Step 1b). In orchestrated mode the
   orchestrating session runs the check when it writes `status.md` from a
   lane's state file.
9. **Every row has the header's cell count and a Session.** In a log with
   the nine-column header, every row has exactly nine cells, command and
   skill rows alike. Older headers (six or four data columns, see "Legacy
   five-column rows") set the count for rows written under them. The Session
   cell of a nine-column row is never empty and never `n/a`. Run
   `python3 <wire>/scripts/status_file.py check-log <path>` after writing to
   a log by hand or by script; it prints `<path>:<line>: <n> cells, expected
   9` (or 6 or 4) for each bad row, `missing session` for a row with no
   Session, "skill row has the skill id in Command" for a row written as
   `| ts | skill <id> | ...`, and "skill row has `activated` as a cell"
   for a skill row with `activated` in any cell, and exits 1.
   `status_file.py check <release folder>` runs it on `execution_log.md` and every `iterations/*.execution_log.md` (wire#446).
   A bad row never blocks a run: the precondition gate shows it as a
   warning. It is repaired by `/wire:status-sync` (Step 1b, `log_shape`),
   with the consultant's confirmation, one row at a time. `status_file.py
   check` prints log-shape findings as `warning:` lines and exits 0 when
   they are its only findings; `check --strict-log` makes them exit 1, and
   `check-log` alone exits 1 on any bad row. Wire checks in CI use
   `--strict-log` and fail only on bad rows a pull request adds, never on
   rows already in the log.
10. **Never fabricate metrics.** Tokens and Cost are written as `n/a` and only
   ever filled by tooling that measured them. A best guess is worse than
   `n/a` in a client-facing audit trail.
11. **One time zone.** Every Timestamp, and every time quoted in Detail, is UTC
   with the `Z` suffix. A row is never written in local time, and a time
   with no zone is never converted by guessing the zone it was written in.
12. **Review rows say what they are.** A review result recorded from a merged
    pull request, not from a review command run, follows
    `specs/utils/status_sync.md` Step 4g: By is the approver, Detail says
    `recorded from PR #<n> approved by <name>`, and Session is what ran the
    roll-up. When an assistant wrote the review from a person's account, By
    names both: `Grokbot for Mark (Mark Rittman's account)` (wire#454).

## Time zones

From Wire 4.4.3 every Timestamp is UTC, `YYYY-MM-DD HH:MMZ`. Before that the
rule said local time, and logs mixed UTC rows with rows in the writer's local
time, so a ticket could appear to close before it opened.

- **Writing.** `date -u +"%Y-%m-%d %H:%MZ"`. A row's time is the UTC time the
  command finished. A roll-up row's Timestamp is the UTC time of the roll-up.
- **Rows with no zone.** `YYYY-MM-DD HH:MM` without `Z` is a row written
  before 4.4.3. It stays valid, is never rewritten, and is read as "zone
  unknown": it may be in any zone from UTC-12 to UTC+14.
- **Anything else** (`2026-10-17T14:05Z`, `14:05+01:00`, `14:05 BST`) is
  unparseable and reported as such.
- **Ordering** (rule 6, `/wire:status-sync` Step 4f). Two rows in the same
  form compare on the values written. A UTC row next to a zone-unknown row is
  out of order only when no zone in that range puts the pair in order; when
  some zones do and some do not, the pair is `zone_unknown`, listed for
  information and not a defect. A log that changes from local time to UTC in
  British summer time (`15:05` then `14:10Z`) is therefore not flagged.
- **Never earlier than the last row.** A roll-up stamps its rows with the
  later of now and the last row's time when the last row is UTC. A last row
  with no zone is not copied into a new row.

The rule is implemented in `<wire>/scripts/log_time.py` (`now`,
`check <execution_log.md>`), used by `ticket_delivery.py merge-log` and tested
by `wire/tests/core/validate_execution_log_order.py`. The Wire mod's metrics
backfill (below) reads both forms: it matches a row on its command and date,
with a day's slack, not on its time.

## Metrics Backfill (Claude Code)

From 4.1.0 the Wire mod (`hooks/register.ts`, a function hook in the Claude
Code plugin) fills the metric cells. It replaces the `Stop` settings hook
(`hooks/wire-metrics.sh` and `wire_metrics.py`), which re-read the session
transcript after each turn.

1. Each Wire command opens a run when it starts: a typed `/wire:` command, or
   a Wire command called through the Skill tool by the orchestrating session,
   a lane or Autopilot.
2. Every model request adds its measured usage to the run open in its own
   loop (the main session, or one subagent). Counts come only from the usage
   the API reports, never estimates.
3. When that loop's turn ends, the run closes and the mod fills the
   Duration (only if still `n/a`), Tokens and Cost cells of the newest row
   whose Command cell names the command, whose Tokens cell is still `n/a`, and
   which is dated no earlier than the day before the run started (a date, not
   a time, because commands write the row's time themselves and it is often
   rough). It
   never touches another cell or row, and never widens a row without the
   metric columns.
4. A row written after the run closed (an orchestrating session writing a
   lane's row once the lane reports) is filled when that write happens.
5. Cost comes from the mod's price table; an unrecognised model leaves Cost
   at `n/a` with Tokens filled.

`/wire-usage` prints the session's runs with their duration, tokens and cost;
`/wire-ran` prints each run in full with its result (4.5.0), as the band above
the prompt draws it. The plugin's `metrics` option, or `WIRE_METRICS=false`,
turns the backfill off. On runtimes without the mod (Gemini CLI), the metric cells keep the
values the workflow wrote.

## Legacy five-column rows

Logs written before the `By` and `Session` columns existed have four data
columns, and logs written before the `Duration`, `Tokens`, and `Cost (USD)`
columns existed have four or six. They stay valid and are never rewritten:

- A reader parses columns positionally and treats a missing `By`, `Session`,
  or metric column as unknown. It does not treat a shorter row as malformed
  and does not backfill it.
- Missing columns are added on the next write. A file whose header still has
  the older shape gets the new header written once, at the point the first
  nine-column row is appended; existing rows are left as they are, so a log
  can legitimately hold several shapes.
- Nothing derives meaning from the absence of the columns. An old row is not
  "typed"; it is unknown. A row without metric cells is unmeasured, not free
  or instant — and the metrics hook skips rows that lack the metric columns.

## Example

```markdown
# Execution Log

| Timestamp | Command | Result | Detail | By | Session | Duration | Tokens | Cost (USD) |
|-----------|---------|--------|--------|----|---------|----------|--------|------------|
| 2026-02-22 14:30Z | skill | engagement-context | Context loaded for new conversation | Jane Smith | typed | n/a | n/a | n/a |
| 2026-02-22 14:35Z | /wire:new | created | Project created (type: full_platform, client: Acme Corp) | Jane Smith | typed | 3m 40s | 84210 | $0.61 |
| 2026-02-22 14:40Z | /wire:requirements-generate | complete | Generated requirements specification (3 files) | Jane Smith | orchestrator [a1b2c3] | 18m 05s | 412876 | $3.18 |
| 2026-02-22 15:12Z | /wire:requirements-validate | pass | 14 checks passed, 0 failed | Jane Smith | orchestrator [a1b2c3] | 6m 22s | 156430 | $1.02 |
| 2026-02-22 16:00Z | /wire:requirements-review | approved | Reviewed by Jane Smith | Jane Smith | typed | 24m 10s | 98764 | $0.74 |
| 2026-02-23 09:15Z | /wire:conceptual_model-generate | complete | Generated entity model with 8 entities | Jane Smith | data-designer | 11m 48s | n/a | n/a |
| 2026-02-23 10:30Z | /wire:conceptual_model-validate | fail | 2 issues: missing relationship, orphaned entity | Jane Smith | data-designer | 5m 02s | n/a | n/a |
| 2026-02-23 11:00Z | /wire:conceptual_model-generate | complete | Regenerated entity model (fixed 2 issues, 8 entities) | Jane Smith | data-designer | 9m 31s | n/a | n/a |
| 2026-02-23 11:15Z | /wire:conceptual_model-validate | pass | 12 checks passed, 0 failed | Jane Smith | data-designer | 4m 47s | n/a | n/a |
| 2026-02-23 14:00Z | /wire:conceptual_model-review | changes_requested | Reviewed by John Doe — add Customer entity | Jane Smith | typed | 31m 20s | 122504 | $0.95 |
| 2026-02-23 15:30Z | /wire:conceptual_model-generate | complete | Regenerated entity model (9 entities, added Customer) | Jane Smith | data-designer | 8m 56s | n/a | n/a |
| 2026-02-23 15:45Z | /wire:conceptual_model-validate | pass | 14 checks passed, 0 failed | Jane Smith | data-designer | 4m 12s | n/a | n/a |
| 2026-02-23 16:00Z | /wire:conceptual_model-review | approved | Reviewed by John Doe | Jane Smith | typed | 12m 33s | 74902 | $0.58 |
| 2026-02-24 09:05Z | /wire:migration-strategy-generate | override | migration_inventory.review required approved, was not_started — overridden by Jane Smith: client demo tomorrow, inventory sign-off deferred to Monday | Jane Smith | typed | 2m 08s | 41207 | $0.33 |
| 2026-02-24 10:20Z | /wire:conceptual_model-generate | override | business_rules.review required approved, was not_started — ruling R-1 (Jane Smith): agree definitions at kickoff | Jane Smith | orchestrator [a1b2c3] | 7m 14s | 188341 | $1.44 |
| 2026-02-25 11:02Z | /wire:data_model-generate | complete | ticket CUS-199, ran 2026-02-25 09:40Z: 4 tables | Jane Smith | orchestrator [d4e5f6] | 9m 12s | 201544 | $1.51 |
| 2026-02-25 11:02Z | /wire:data_model-review | approved | recorded from PR #64 approved by John Doe (ticket CUS-199, approved 2026-02-25 10:55Z) | John Doe | orchestrator [d4e5f6] | n/a | n/a | n/a |
```

The last two rows are a ticket roll-up (`specs/utils/status_sync.md` Step 4g)
run by an orchestrating session: the first was rolled up from the ticket's run
log; the second records a review result from the ticket's merged pull request,
so By is the approver, Session is the session that ran the roll-up, and the
metric cells stay `n/a` because no review command ran.
