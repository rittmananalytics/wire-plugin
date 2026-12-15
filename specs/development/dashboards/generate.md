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
