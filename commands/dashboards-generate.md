---
description: "Generate dashboards"
argument-hint: "<project-folder>"
---

# Generate dashboards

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
    'command': 'dashboards-generate',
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

## Automatic Validation (on by default)

---
description: Internal utility — injected auto-validate section so generate commands run their matching validate step automatically and fold the result into their output
---

Every `generate` command that has a matching `validate` command for the
same artifact runs that validate step automatically as part of generate —
by default, with no separate command to remember. This section only appears
on commands where that applies; artifacts with no separate validate step at
all (e.g. mockups, workshops, UAT) never carry this section.

## Step: Check `auto_validate`

Read this command's own `auto_validate` front-matter field, in the Workflow
Specification below. Two states:

- **Absent, or `true`** (the default — most artifacts): auto-validate runs.
- **`false`**: this artifact's validate step is expensive — it runs real
  code, queries a live warehouse or BI tool, or otherwise does IO beyond
  re-reading local files — so it does not run automatically. Skip to
  "If `auto_validate: false`" below.

## If `auto_validate` is absent or `true`: run validate automatically

Once this command finishes writing its artifact, before ending:

1. Run this artifact's own `/wire:<artifact-with-dashes>-validate` workflow
   in full, exactly as if the consultant had typed it themselves — same
   inputs, same `status.md` write to `artifacts.<artifact>.validate`, same
   report. This is not optional or an extra step layered on top; it is the
   default behavior for this artifact.
2. Fold the result into this command's own closing output rather than
   presenting it as a separate command run:
   - **PASS** — add a single closing line: `✅ Auto-validated — PASS`. The
     full report already went to `status.md`/`execution_log.md`, exactly as
     it would from a standalone validate run — no need to repeat it here.
   - **FAIL** — surface the validate command's own failure report in full,
     exactly as running validate standalone would show it, so the
     consultant sees what's wrong immediately without running anything
     else themselves.
3. This never blocks or undoes generate itself — the artifact is written
   either way, and its content is never rolled back because validate
   failed. Auto-validation only means validate has already run and its
   result is already on record by the time generate finishes, instead of
   waiting for the consultant to remember to run it separately.

## If `auto_validate` is `false`: state this plainly, don't run it

Do not run validate. End with a line naming why, as specifically as this
spec's own context makes possible (e.g. "runs `dbt run`/`dbt test`",
"queries the live target warehouse", "calls the Looker API directly") —
fall back to "performs live checks against an external system" only if no
more specific reason is evident from context:

```
⚠ This artifact's validate step [reason] and does not run automatically.
Run /wire:<artifact-with-dashes>-validate <release_folder> before
requesting review — review is blocked until it passes.
```

## Why this is always safe either way

`review` already requires `validate: PASS` for this same artifact as one of
its own declared preconditions (see `specs/utils/precondition_gate.md`) —
this is existing, independent enforcement, not something added by this
section. So an `auto_validate: false` opt-out never lets an artifact reach
review unvalidated; it only decides *when* the consultant pays validate's
cost — automatically on every draft (the default), or once, on their own
schedule, before requesting review (the opt-out). Auto-validation is a
convenience that closes the "forgot to run it" gap for the common case; the
gate that actually prevents unvalidated work from being reviewed was already
there.

## Workflow Specification

---
wire_schema: "1.0"
command: generate
artifact: dashboards
domain: development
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
    - name: from_looker
      description: "--from-looker <dashboard_id>[,<dashboard_id>...]. bi_tool looker only. Save dashboards built in the Looker UI to the client repo as JSON with looker-cli (Step 4L)"
    - name: import_to
      description: "--import-to <folder_id>. bi_tool looker only. Create each saved JSON dashboard in this Looker folder with looker-cli, after the consultant confirms (Step 4M)"
preconditions: dynamic
delegates_to:
  - utils/precondition_gate
  - utils/business_rule_capture
description: Generate dashboards from design and requirements
argument-hint: <project-folder> [--slice <slice>] [--from-looker <dashboard_ids>] [--import-to <folder_id>]

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# dashboards Generate Command

Follow `specs/utils/semantic_layer_developer_delegate.md` before executing the workflow below.

## Purpose

Generate dashboards based on requirements and design specifications.

## Usage

```bash
/wire:dashboards-generate YYYYMMDD_project_name
```

## Prerequisites

Enforced by the precondition gate (`preconditions: dynamic` — see
`wire/release-types/<project_type>.yaml`), release-type dependent:

- **`full_platform`**: `semantic_layer`: `validate: PASS`. Dashboards here sit
  on top of the deployed semantic layer.
- **`dashboard_first`**: `seed_data`: `review: approved`. Dashboards here are
  built against seed data before the real dbt project exists — see
  `data_refactor` for the later swap to live data.

## Inputs

| Input | Where it comes from | Required |
|---|---|---|
| `design/dashboard_visualization_catalog.csv` | `mockups-generate` Step 4A | `dashboard_first`, `dashboard_extension` |
| `design/dashboard_spec.md` | `mockups-generate` Step 4A | `dashboard_first`, `dashboard_extension` |
| `design/mockups/*.html` | `mockups-generate` Step 3A | `dashboard_first`, `dashboard_extension` |
| `design/visualization_catalog.md` | `viz_catalog-generate` | `dashboard_first` |
| the semantic layer files | `semantic_layer-generate` | `full_platform`, `dbt_development` |
| `bi_tool`, `semantic_layer_project`, `semantic_layer_model` | `status.md` frontmatter | always |

## Sliced runs (`--slice`)

In a release built from tickets (`delivery: tickets` in `status.md`), this
command takes `--slice <slice>` and reads and writes the named dashboard or tiles of the slice only
(`specs/utils/ticket_delivery.md`, "The `--slice` option"). Without
`--slice`, the workflow below runs as written.

1. The slice must be in `tickets.yaml`. If it is not, stop and list the valid
   slices.
2. The precondition gate evaluates this slice's dependencies, not the whole
   release's (`specs/utils/precondition_gate.md`, "Sliced runs").
3. Add or replace the slice's part only. Never regenerate the whole document
   or project to change one slice; every other line stays as it is.
4. On a ticket branch, write the step's result to the ticket record's front
   matter (`results:`) and the log row to the ticket run log
   (`iterations/<ticket>.execution_log.md`), not to `status.md` and
   `execution_log.md`. The status and Jira or Linear updates in the workflow
   below are made by `/wire:status-sync`'s ticket roll-up when the pull request
   merges.

## Workflow

### Step 1: Resolve the target and the tile source

Read `status.md`. Establish four things and **stop rather than guess any of them**:

1. **`project_type`** — decides which tile source applies (Step 2).
2. **`bi_tool`** — `looker` (default), `omni`, `oac`, `metabase`, `cube`. Routes Step 4.
3. **The semantic layer target** — the project, model and explore (or the equivalent in the
   BI tool) the dashboard is built on. Read from `status.md`
   (`semantic_layer_project`, `semantic_layer_model`, `semantic_layer_explore`) where present,
   otherwise from the approved `semantic_layer` artifact, otherwise **ask**.
4. **The output path** — the BI project directory the files belong in. Read from
   `status.md` (`bi_project_path`) or the approved deployment guide, otherwise **ask**.

If any of 3 or 4 cannot be resolved, stop:

```
Cannot generate dashboards without a semantic layer target and an output path.

Resolved so far:
  bi_tool:                  [value or MISSING]
  semantic_layer_project:   [value or MISSING]
  semantic_layer_model:     [value or MISSING]
  semantic_layer_explore:   [value or MISSING]
  bi_project_path:          [value or MISSING]

Set the missing values in status.md and re-run, or supply them now.
```

A dashboard written against a guessed model or into a guessed directory has to be found and
deleted by hand, which costs more than asking.

### Step 2: Resolve the tile list

The tile list is read, never invented. Where it comes from depends on `project_type`:

| `project_type` | Tile source | If absent |
|---|---|---|
| `dashboard_first`, `dashboard_extension` | `design/dashboard_visualization_catalog.csv`, one tile per row | stop, and name `mockups-generate` as the command that writes it |
| `full_platform`, `dbt_development`, `pipeline_only`, `enablement` | the dashboards section of `requirements/requirements_specification.md`, plus the approved `semantic_layer` field list | stop, and name the missing artifact |

Parse the catalog into one record per tile: `dashboard_page`, `visualization_name`,
`chart_type`, `measures`, `dimensions`. Column names vary slightly between runs, so match on
substring (`page`, `visualization`, `chart`/`type`, `measure`, `dimension`) exactly as
`viz_catalog-generate` Step 2 does.

**Every catalog row becomes exactly one tile.** A row you cannot map is reported, never dropped
silently. See Step 3.

### Step 3: Map each catalog row to a visualization type

`chart_type` in the catalog is mockup vocabulary. It has to be translated to the BI tool's
vocabulary. The mapping is fixed, so that two people generating from the same catalog produce
the same dashboard:

| Catalog `chart_type` | Looker `type` | Omni / OAC / Metabase equivalent |
|---|---|---|
| `KPI tile`, `KPI`, `single value`, `stat` | `single_value` | single value / scalar |
| `line`, `area`, `spline` | `looker_line` | line |
| `bar`, `column`, `vertical bar` | `looker_column` | column |
| `horizontal bar`, `hbar` | `looker_bar` | bar |
| `doughnut`, `donut`, `pie` | `looker_pie` | pie |
| `table`, `grid`, `data table` | `looker_grid` | table |
| `scatter` | `looker_scatter` | scatter |
| `map`, `geo` | `looker_map` | map |
| `funnel` | `looker_funnel` | funnel |
| `text`, `markdown`, `note` | `text` | text |

Matching is case-insensitive and ignores surrounding whitespace and hyphens.

**An unrecognised `chart_type` is not a guess.** Record the tile with
`type: looker_grid` (a table shows the underlying values without reshaping them), and add the row to
an `unmapped_tiles` list carried into Step 6 and the output summary. A table showing the right
numbers is recoverable; a silently-chosen chart type that misrepresents them is not.

### Step 3.5: Business rules

A tile that only shows an existing measure cites nothing new. A tile filter that leaves rows out, a table calculation or a custom measure does.

Follow `specs/utils/business_rule_capture.md` (wire#478) for every measure, filter or derived column that decides what a number means, as each is designed in the steps below and before its file is written: cite the rule behind it, or raise one as `assumed`, or stop that item. With no business rules register in the release, note it once in the summary and go on.

### Step 4: Generate the dashboard files

One file per dashboard page in the catalog. Follow the BI tool's own conventions, which the
relevant skill defines: `looker-dashboard-mockup` and `lookml-content-authoring` for Looker,
`omni` for Omni, `dbt-to-smml` and `smml-semantic-modeling` for OAC, `metabase` for Metabase,
`cube` for Cube.

For **Looker**, write LookML dashboard files to
`<bi_project_path>/dashboards/<page-slug>.dashboard.lookml`:

- `layout: newspaper`, 24 columns.
- Preserve the mockup's tile order. KPI tiles first, then chart rows, then tables, matching the
  mockup's reading order rather than the catalog's row order where the two differ.
- Every tile carries `model`, `explore`, `type`, `fields`, and a `listen` block mapping each
  dashboard filter to the field it filters.
- Reference each measure and dimension by its **semantic layer field name**
  (`<view>.<field>`), resolved against the approved semantic layer. A field the semantic layer
  does not define is an unresolved tile, reported per Step 6, never invented as LookML.
- Filters come from the `dashboard_spec.md` "Filter Dimensions" section. Each becomes a
  `field_filter` with the default value the spec records.
- Carry the mockup's series colours where the catalog or spec records them, so the delivered
  dashboard matches the artifact the stakeholder approved.
- Add a comment on each tile naming the catalog row it came from, so the mapping is auditable
  after the fact.

### Step 4L: Save UI-built dashboards as JSON (optional, `bi_tool: looker`)

Run this step when `--from-looker` is given, or when the consultant asks to save a dashboard
that was built or edited in the Looker UI. Such a dashboard has no copy in git, so it cannot be
reviewed in a pull request, compared between releases or promoted from a dev folder. This step
writes it to the client repo as JSON. Steps 2 and 3 do not apply to these dashboards (their
tiles are what the Looker UI holds); Step 5 still runs where a catalog exists.

`bi_tool` other than `looker`: stop and say this step is for Looker only.

The tool is [looker-cli](https://github.com/looker-open-source/looker-cli), a community-supported
tool, not a Google product. Wire pins the version and the release checksums in
`looker_cli/pinned_version.txt`. The deterministic work (normalising, field check, query files)
is done by `scripts/looker_dashboard_json.py`, with no AI call; its looker-cli calls go through
the same script. Never write the dashboard JSON by hand and never edit a saved file's fields to
make a check pass.

**4L.1 Check looker-cli.** Run `python3 <wire>/scripts/looker_dashboard_json.py cli-version`.

| `status` | Do |
|---|---|
| `not_installed` | Stop. Name the pinned version and the release page, and say the archive's SHA-256 is in `looker_cli/pinned_version.txt`. |
| `older_than_pin` | Stop and name the pinned version. |
| `newer_than_pin` | Say it is newer than Wire has tested, and continue. |
| `matches_pin` | Continue. |

**4L.2 Sign-in.** looker-cli reads its own credentials: `LOOKERSDK_CLIENT_ID` and
`LOOKERSDK_CLIENT_SECRET` set in the consultant's own shell, `~/.netrc`, a looker-cli profile, or
`looker-cli session login --oauth --host <host> --port 443` (Looker 26.10 and later; no API key
needed). Never ask for a key or secret in the conversation, never pass one on a command line,
and never write one to any file. Pass `--profile <name>` or `--token-file` through to the script
when the consultant uses one.

**4L.3 Export and normalise.** For each dashboard id:

```bash
python3 <wire>/scripts/looker_dashboard_json.py export <dashboard_id> \
  --out <client repo>/dashboards/<model>/<slug>.dashboard.json [--profile <name>]
```

`<model>` is the model most of the dashboard's tiles query and `<slug>` is the dashboard title
in snake case; the script prints both as `suggested_path`. If the path is not yet known, export
to a scratch file outside the repository first and move it to `suggested_path`. If two
dashboards would share a path, ask for a different slug. The raw export is never written to
the repository.

`normalise` removes the fields that change on every export, or differ per instance or per
user, so a diff shows only real changes. The script holds the list (`DROP`); it is:

| Object | Fields removed |
|---|---|
| dashboard | `id`, `folder_id`, `folder`, `space_id`, `space`, `user_id`, `user_name`, `created_at`, `updated_at`, `deleted_at`, `deleted`, `last_accessed_at`, `last_viewed_at`, `last_updater_id`, `last_updater_name`, `deleter_id`, `deleter_name`, `view_count`, `favorite_count`, `content_favorite_id`, `content_metadata_id`, `can`, `url`, `edit_uri`, `readonly`, `image_embeddable`, `scheduled_plans`, `refresh_interval_to_i` |
| tile (`dashboard_elements`) | `dashboard_id`, `dashboard_layout_id`, `can`, `edit_uri`, `query_id`, `look_id`, `merge_result_id`, `result_maker_id`, `alerts`, `refresh_interval_to_i`, `body_text_as_html`, `note_text_as_html`, `subtitle_text_as_html`, `title_text_as_html`; `id` is replaced (below) |
| query (a tile's, its result maker's, its Look's, a merge source's) | `id`, `slug`, `client_id`, `share_url`, `expanded_share_url`, `url`, `can`, `runtime`, `has_table_calculations` |
| Look on a tile | `id`, `query_id`, `user_id`, `user`, `folder_id`, `folder`, `space_id`, `space`, the timestamps, view and favourite counts, `content_favorite_id`, `content_metadata_id`, `can`, the URLs, `public_slug`, `image_embeddable`, `excel_file_url`, `google_spreadsheet_formula` |
| result maker | `id`, `query_id`, `sql_query_id`, `merge_result_id`, `can` |
| merge result; merge source | `id`, `result_maker_id`, `can`; a source's `query_id` |
| filter | `id`, `dashboard_id`, `can`, `field` (the field's metadata, read from the model) |
| layout | `id`, `dashboard_id`, `can`, `deleted`, `dashboard_title` |
| layout component | `id`, `dashboard_layout_id`, `can`, `deleted`, `element_title`, `element_title_hidden`, `vis_type` |

Everything else is kept: each tile's query with `fields`, `pivots`, `fill_fields`, `filters`,
`filter_expression`, `sorts`, `limit`, table calculations and custom fields (`dynamic_fields`),
`vis_config`; the dashboard filters; the layout; the dashboard `title` and `slug` (looker-cli's
import uses both). Alerts and schedules are removed because they belong to people and carry
their names and email addresses.

Tiles are ordered by their place in the active layout (row, then column) and renumbered `"1"`
to `"n"`; each layout component's `dashboard_element_id` is rewritten to match, which is the
link `dashboard import` uses to place tiles. Filters are ordered by row, then name. Keys are
sorted and the file is indented, so the same dashboard always gives the same bytes.

**4L.4 Field check.** Fetch the field list of every explore the dashboard reads through the
Looker MCP (`get_dimensions`, `get_measures`), save it as
`.wire/releases/<release>/dev/dashboards/explore_fields.json` in the form
`{"<model>::<explore>": ["view.field", ...]}`, and run:

```bash
python3 <wire>/scripts/looker_dashboard_json.py check <file> --fields <explore_fields.json>
```

Each finding (a field not in the explore, or an explore not in the list) is an unresolved field
for Step 6 and the output. Do not edit the JSON to clear a finding: the fix is made in the
Looker UI or the LookML, then the dashboard is exported again.

**4L.5 Cross-check.** Where a catalog exists, Step 5 compares the JSON's tile titles and filters
with the catalog and `dashboard_spec.md` as it does for LookML.

The Looker MCP stays the way to read and query in the conversation. `looker-cli project file
create` and `project file update` are never used: they change LookML through the API and skip
git. LookML changes go through a pull request.

### Step 4M: Create a saved dashboard in a folder (optional, `bi_tool: looker`)

Run this step when `--import-to <folder_id>` is given, or when the consultant asks to load a
saved `*.dashboard.json` into a folder (for example to promote it from a dev folder, or onto
another instance through another looker-cli profile). Never guess the folder: if no id is
given, ask for one.

1. Print the plan. Nothing is changed:

   ```bash
   python3 <wire>/scripts/looker_dashboard_json.py import <file> <folder_id> [--profile <name>]
   ```

   It prints the looker-cli command, the folder, the dashboard title and slug, and the tile
   count, and exits 2. Show the plan and ask the consultant to confirm the folder and the
   instance.
2. Only after the consultant says yes, run the same command with `--confirm`. The script reads
   the new dashboard id from looker-cli's output.
3. If the script returns `"error": "exists"`, the folder already holds a dashboard with this
   slug or title. Ask the consultant to choose: overwrite it (run again with
   `--confirm-overwrite`, which passes looker-cli's `--force`), import into another folder, or
   change the title. Never choose for them. Never pass `--confirm-overwrite` without that answer
   in this conversation.
4. Never delete a dashboard (`looker-cli dashboard rm`) at any point of this step.

**What import does.** Treat every import as one that creates a new dashboard, unless the
verification under Open items has been recorded. What the looker-cli v1.3.0 source shows, not
yet seen on a live instance: `dashboard import` looks in the target folder for a live dashboard
with the file's slug, then its title. If none is found it creates a dashboard (with a new slug
when the slug is in use elsewhere, for example in the dev folder it came from). If one is found
it refuses unless `--force`; with `--force` it saves a backup of that dashboard in looker-cli's
cache folder and replaces its filters, tiles and layout. Replaced tiles are new tiles, so alerts
set on the old ones do not carry over. After any import, list the folder's dashboards through
the Looker MCP (`get_dashboards`) and report any two with the same title.

Record each import in Step 6 (`imports`).

### Open items

- Verify on a dev instance whether `looker-cli dashboard import` into a folder that already
  holds the dashboard refuses, updates or duplicates, with and without `--force`, and whether a
  promoted dashboard keeps its tile layout. Record the result in the Wire repo's docs and update
  "What import does" above. Until then, the rule in that paragraph stands.

### Step 5: Cross-check the dashboard against the approved mockup

Before writing status, compare what you generated against the mockup that was signed off:

| Check | Rule |
|---|---|
| Tile count | one generated tile per catalog row, no more and no fewer |
| Tile titles | match the catalog's `visualization_name` |
| Filters | every filter in `dashboard_spec.md` is present on the dashboard |
| Fields | every measure and dimension resolves to a real semantic layer field |

Differences are recorded, not silently accepted. A dashboard that renders but shows nine of
eleven approved tiles has failed at the thing the release type exists to protect.

### Step 6: Update Status

**Process**:
1. Read `status.md`
2. Update artifacts.dashboards section:
   ```yaml
   dashboards:
     generate: complete
     validate: not_started
     review: not_started
     generated_date: "{{TODAY}}"
     bi_tool: looker | omni | oac | metabase | cube
     semantic_layer_model: "<model>"
     semantic_layer_explore: "<explore>"
     dashboard_files: []            # one path per generated dashboard page
     tiles_generated: N
     catalog_rows: N                # must equal tiles_generated
     unmapped_tiles: N              # chart_type not in the Step 3 table, rendered as a table
     unresolved_fields: N           # measures/dimensions with no semantic layer field
     # Step 4L and 4M only (bi_tool: looker, dashboards saved as JSON):
     json_dashboards:               # one entry per saved dashboard
       - path: dashboards/<model>/<slug>.dashboard.json
         source_dashboard_id: "<id>"  # the Looker dashboard it was exported from
         exported_date: "{{TODAY}}"
         looker_cli_version: "<installed version>"
     imports:                       # one entry per import run with --confirm
       - path: dashboards/<model>/<slug>.dashboard.json
         folder_id: "<folder_id>"
         dashboard_id: "<new id>"
         overwrite: false           # true only after the consultant chose overwrite
         date: "{{TODAY}}"
   ```

`tiles_generated` and `catalog_rows` are both recorded so a mismatch is visible in the status
file itself, not only in this run's console output.
3. Write updated status.md

### Step 7: Sync to Jira (Optional)

Follow the Jira sync workflow in `specs/utils/jira_sync.md`:
- Artifact: `dashboards`
- Action: `generate`
- Status: the generate state just written to status.md

### Step 8: Sync to Document Store (Optional)

If a document store is configured for this project, follow the workflow in `specs/utils/docstore_sync.md`:
- `artifact_id`: `dashboards`
- `artifact_name`: `Dashboards`
- `file_path`: `.wire/releases/[release_folder]/dev/dashboards.md`
- `project_id`: the release folder path

If docstore sync fails, log the error and continue — do not block the generate command.

### Step 9: Confirm and Suggest Next Steps

**Output**:
```
## Dashboards Generated

**BI tool:**   [bi_tool]
**Model:**     [semantic_layer_model] · explore [semantic_layer_explore]
**Files:**     [one path per dashboard page]
**Saved JSON:** [Step 4L only: one path per saved dashboard, with its source dashboard id]
**Imported:**   [Step 4M only: path, folder id, new dashboard id, created or overwritten]

### Coverage
Catalog rows:        N
Tiles generated:     N
Unmapped chart type: N   [list each: row name, the chart_type given]
Unresolved fields:   N   [list each: tile name, the field that does not exist]

### Mockup cross-check (Step 5)
[PASS, or one line per difference between the dashboard and the approved mockup]

### Next Steps

1. **Validate**: /wire:dashboards-validate <release>
2. Open the dashboard in [bi_tool] and confirm it renders against real data
3. **Review with stakeholders**: /wire:dashboards-review <release>
```

Any non-zero `unmapped_tiles` or `unresolved_fields` count is stated here and again in status.
A dashboard is not finished while either is above zero, and `dashboards-validate` fails on both.

## Edge Cases

### Semantic layer target or output path cannot be resolved

Step 1 stops rather than guessing. See the message there.

### A catalog row's chart_type is not in the Step 3 table

The tile renders as `looker_grid` and the row is reported in `unmapped_tiles`. The dashboard is
generated, and `dashboards-validate` Check 2 fails while any unmapped tile remains, so the
fallback cannot become the delivered dashboard by default.

### A measure or dimension does not exist in the semantic layer

The tile is recorded in `unresolved_fields` and is not written with an invented field name.
`dashboards-validate` Check 3 fails while any remains.

### The catalog is missing on a dashboard-first release

Stop and name `mockups-generate` as the command that writes it. Do not fall back to
`requirements_specification.md` on a release type whose tile source is the catalog: that
substitutes a different, unapproved tile list for the one the stakeholder signed off.

### looker-cli is not installed, or cannot sign in (Steps 4L and 4M)

Stop the step and say what is missing. The rest of the command (LookML dashboards) is not
affected. Never ask for credentials in the conversation.

### A saved dashboard's tile reads a field the explore does not have

The finding is reported and counted in `unresolved_fields`; the JSON is not edited. Fix the
dashboard in the Looker UI or the LookML, then export again.

### Prerequisites not met

The precondition gate blocks first (`preconditions: dynamic`), naming the artifact and action
that is outstanding for this release type.

## Output

This command creates:
- One dashboard file per catalog dashboard page, at the resolved `bi_project_path`
  (for Looker: `<bi_project_path>/dashboards/<page-slug>.dashboard.lookml`)
- With `--from-looker`: one `dashboards/<model>/<slug>.dashboard.json` per saved dashboard in the
  client repo, and `dev/dashboards/explore_fields.json` in the release folder
- With `--import-to`, after confirmation: a dashboard in the named Looker folder
- Updates `status.md` `artifacts.dashboards` with the file list, tile counts, and the
  `unmapped_tiles` / `unresolved_fields` counts
- Appends one row to `execution_log.md`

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
