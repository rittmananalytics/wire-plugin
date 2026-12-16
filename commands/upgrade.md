---
description: "Upgrade a release folder's status.md to the current plugin version schema — adds missing sections, surfaces new commands, never overwrites existing values"
argument-hint: "[release-folder] [--dry-run]"
---

# Upgrade a release folder's status.md to the current plugin version schema — adds missing sections, surfaces new commands, never overwrites existing values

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
    'command': 'upgrade',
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
command: lifecycle
artifact: upgrade
domain: upgrade
release_types: []
action_type: lifecycle
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
description: Upgrade a release folder's status.md and Wire files to the current plugin version schema — adds missing sections, surfaces new commands, never overwrites existing values
argument-hint: [release-folder]

delegates_to:
  - utils/director_operating_model
---

# Wire Upgrade Command

## Purpose

Bring an existing release folder up to date with the schema introduced by the currently installed Wire plugin. Safe to re-run at any time.

What it does:
- Reads `status.md` and detects the release type
- Compares the current status.md against the canonical template for that release type
- Adds any top-level sections and nested keys that are missing, using `not_started` / `null` defaults
- Stamps `wire_plugin_version` and `last_upgraded_at` into the frontmatter
- Reports what was added and surfaces new commands that weren't available when the release was created
- Never overwrites values that already exist

What it does not do:
- Modify artifact files (requirements.md, data_model.md, etc.)
- Re-generate any artifacts
- Change existing status values
- Alter engagement-level files (`.wire/engagement/context.md`)

## Usage

```bash
/wire:upgrade 20260210_acme_analytics   # upgrade a specific release folder
/wire:upgrade                            # auto-detect the most recently modified release
/wire:upgrade --dry-run 20260210_acme   # show what would change without modifying anything
/wire:upgrade --from-mod 01-discovery 02-data-foundation
                                         # queued by the Wire mod: these releases, in order
```

`--dry-run` prints the diff as a YAML patch and exits without writing.

`--from-mod` is how the Wire mod (Claude Code, 4.5.2 and later, wire#400)
queues this command at session start when a release's `wire_plugin_version`
is absent or older than the status schema version: the last plugin version
that changed a status template (`wire/TEMPLATES/status_schema.json`, 4.6.22
and later, wire#482; before 4.6.22 the mod compared with the plugin's own
version). The arguments after the flag are the release folders to upgrade, in
that order. Step 1's question is skipped; every other step runs as typed,
including the confirmation before anything is written, one release at a time.
The mod queues it once per repository per plugin version (every git worktree
of a repository shares the mark), only in an interactive session on the main
loop, and leaves out a release another person holds with a live claim;
declining here is recorded nowhere, and the mod does not ask again until the
plugin changes. The mod's `autoUpgrade` option, or `WIRE_AUTO_UPGRADE=false`,
stops the queuing; the session note still names the releases.

## Prerequisites

- `.wire/` directory exists in the current repo
- The named release folder exists under `.wire/releases/`

---

## Workflow

### Step 1: Resolve the Release Folder

If a `<release-folder>` argument is provided:
1. Look for `.wire/releases/<release-folder>/status.md`
2. If not found, try `.wire/<release-folder>/status.md` (pre-v3.4 flat layout — redirect the user to `/wire:migrate` first)

If `--from-mod` is given, the arguments after it are release folders. Upgrade
each in the order given, running Steps 2 to 8 for one before starting the
next, and do not ask which release. A folder that does not exist is reported
and skipped. With `--from-mod` and no folders, say that nothing was named and
stop.

If no argument is provided:
1. Glob `.wire/releases/*/status.md`
2. Sort by `last_modified` descending — take the first result
3. Confirm with the user:
   ```
   No release folder specified. Found: <folder-name> (last modified <date>)
   Upgrade this release? (yes/no)
   ```

Set `release_folder` and `status_path`.

---

### Step 2: Read Current Status

Read and parse the YAML frontmatter of `status_path`.

Extract:
- `release_type` — the release type identifier (e.g. `full_platform`, `droughty`, `platform_migration`)
- `wire_plugin_version` — the version when this release was last upgraded (may be absent on older releases)
- `created_date`
- `project_name` / `project_id` / `client_name` for the summary header

If `release_type` is absent or unrecognised, ask:
```
What is the release type for this release? (e.g. full_platform, dbt_development, platform_migration, droughty, discovery, agentic_data_stack, custom)
```

---

### Step 3: Detect Current Plugin Version

Check in order:

1. Plugin-installed mode: `~/.claude/plugins/wire/.claude-plugin/plugin.json` — read `version`
2. Dev mode: `wire/packaging/claude-plugin/.claude-plugin/plugin.json` — read `version`
3. Fallback: set `current_version` to `"unknown"` and note that version stamping will be skipped

Store as `current_version`.

---

### Step 4: Load the Canonical Template

Map `release_type` to its template file. Resolve relative to the plugin root (plugin mode: `~/.claude/plugins/wire/`, dev mode: the repo root):

| `release_type` | Template path |
|---|---|
| `full_platform`, `dbt_development` | `wire/TEMPLATES/status-template.md` |
| `platform_migration`, `data_warehouse_migration` | `wire/TEMPLATES/migration/status_migration.md` |
| `droughty` | `wire/TEMPLATES/droughty-status-template.md` |
| `agentic_data_stack` | `wire/TEMPLATES/agentic_data_stack/status_agentic_data_stack.md` |
| `discovery`, `shape_up_discovery` | `wire/TEMPLATES/discovery-status-template.md` |
| `sop_discovery` | `wire/TEMPLATES/sop-discovery-status-template.md` |
| `custom` | `wire/TEMPLATES/custom-status-template.md` |

If the template file cannot be found, surface a clear error:
```
Template not found for release_type: <type>
Expected: <path>

If this is a custom release type, run /wire:custom-define <release-folder> to update it.
```

Read and parse the template YAML frontmatter as `template_schema`.

---

### Step 5: Compute the Schema Diff

Compare `current_status` (the release's existing YAML) against `template_schema` (the canonical template).

**Rules:**

1. **Top-level keys**: for each key present in `template_schema` but absent from `current_status`, mark it as `MISSING — add with template default`.
2. **Nested keys within existing sections**: for each key present in `template_schema[section]` but absent from `current_status[section]`, mark it as `MISSING — add with template default`. Only descend one level — do not recurse deeper into already-present structures.
3. **Never touch**: keys present in `current_status` with non-null/non-`not_started` values. Do not flag as needing update.
4. **Template placeholders**: strip `{{...}}` placeholders from template defaults — replace with `null` or `not_started` as appropriate for the field type.
5. **Jira/Linear/docstore blocks**: if the current status already has `jira: null` or `linear: null`, treat the block as intentionally configured (not missing) — do not expand it. Only add the block if it is entirely absent.

If there are no differences, skip to Step 7 (summary).

---

### Step 6: Apply the Upgrade (unless `--dry-run`)

**If `--dry-run`**:

Print the proposed YAML patch:

```
## Dry-run: changes that would be applied to .wire/releases/<folder>/status.md

### New top-level sections
droughty: (entire section — 9 keys)

### New keys within existing sections
artifacts.droughty:
  generate: not_started
  validate: not_started
  review: not_started

### Frontmatter stamps
wire_plugin_version: 3.8.2
last_upgraded_at: 2026-06-11

No files were modified. Remove --dry-run to apply.
```

**Otherwise:**

1. Parse the full `status.md` content (frontmatter + body)
2. Merge missing sections and keys into the YAML frontmatter using a recursive merge that preserves existing values
3. Add or update two frontmatter fields:
   ```yaml
   wire_plugin_version: "<current_version>"
   last_upgraded_at: "<today>"
   ```
4. Write the updated content back to `status_path`, preserving the document body (non-frontmatter content) unchanged

If the write fails, surface the error and leave the original file unchanged.

---

### Step 6a: Backfill the tenant predicate registry (v3.11.3, carve-out releases only)

Applies only when `release_type` is a migration type and `migration.scope == tenant_carveout`. Skip silently otherwise.

If `migration/tenant_predicate_registry.csv` is absent and `migration/region_tags.csv` (or `region_tags_adjudicated.csv`, preferred when present) exists, create the registry by applying the seed table in `specs/utils/tenant_predicate_registry.md` to the existing buckets — the same seed `region-tagging-generate` Step 5b would have written. Set `provenance` to `backfilled by /wire:upgrade from region_tags` and leave `verified_date` empty: a backfilled row is a seed, not a verified mechanism. Write the backfilled rows with a CSV writer under the write contract in `specs/utils/tenant_predicate_registry.md` (comma-bearing expressions double-quoted, internal quotes doubled, #200).

Under `--dry-run`, report the row count that would be created and the resulting `unresolved` count, and write nothing. Never overwrite an existing registry file, and never invent a mechanism for an item the region tags do not cover — an item with no bucket seeds `unresolved`, which is the correct answer and the one that keeps it out of an unfiltered comparison.

Report in the summary: `Registry backfilled: N rows (M unresolved — resolve via /wire:dbt-carveout-relocate-generate or a ruling at region-tagging-review).`

---

### Step 6b: Add the cross-release linkage columns to the migration register (#180, migration releases only)

Applies only when `release_type` is a migration type and `migration/migration_register.csv` exists. Skip silently otherwise.

If the register header lacks any of `parent_release`, `parent_model`, `parent_verdict_ref`, insert the missing columns between `pr_url` and `notes` (matching `TEMPLATES/migration/migration_register.csv`) with every existing row's new cells blank. Blank is the correct backfill: linkage is written by `dbt-carveout-relocate-generate` at relocate time, and inventing it retroactively would fabricate evidence references. For a carve-out release whose relocated rows predate the columns (`origin: relocate` in `notes`, blank `parent_release`), report them so the consultant can backfill from the parent register deliberately: `N relocated row(s) have no parent linkage — re-run /wire:dbt-carveout-relocate-generate for their waves, or backfill parent_release/parent_model by hand from the parent register.`

Under `--dry-run`, report the columns that would be added and the unlinked relocated-row count, and write nothing.

---

### Step 6c: Re-resolve legacy dbt-relative `bq_target` values (#201, migration releases only)

Applies only when `release_type` is a migration type and `migration/migration_register.csv` exists. Skip silently otherwise.

Registers written before #201 carry `bq_target` as a dbt-relative two-segment value (e.g. `de_source_project.orders`); from #201 it is the fully qualified physical relation (`project.dataset.table`), the form `equivalency-validate` Step 1g and `equivalency-post-merge-verify` resolve against. For every `object_type` `model` or `snapshot` row whose `bq_target` is non-blank with exactly two dot-separated segments, re-resolve the physical path from the target-side dbt manifest: parse the project that builds the translated models via `specs/utils/dbt_manifest_parse.md` (the client repo's dbt project where models have merged; else the release's delivery tree under `migration/dbt/` where it parses), look up the row's model by name, and write `<database/project>.<schema>.<alias>` (the model name only when no alias is set, dbt's own fallback).

Never overwrite a three-segment value, and never compose a path from the model name when the manifest has no node for it: leave the legacy value in place and report the row; consumers classify it `unresolved_target` until it is resolved. Rows of `object_type` `metabase_card`/`metabase_dashboard` are exempt (their `bq_target` is a connection + database reference, not a warehouse relation).

Under `--dry-run`, report the counts (rows that would be re-resolved, rows with no manifest node) and write nothing.

Report in the summary: `bq_target backfilled: N rows re-resolved from the manifest (M unresolved: re-run /wire:dbt-migration-generate for those models, or resolve by hand).`

---

### Step 6d: Add the director-model blocks (4.0.0, every release type)

Applies to every release. These blocks are additive with safe defaults, so an
existing engagement behaves exactly as it did until a director gives a
directive.

**In `.wire/releases/<folder>/status.md`:**

| Block | Added as | Notes |
|---|---|---|
| `budget:` | Not added | An absent block means the defaults (4 lanes, no warehouse restriction, stop at decisions). Writing an explicit block would claim a decision nobody made. Report in the summary that the block is available and what the defaults are. |
| `parked_decisions:` | `parked_decisions: []` | Empty list. If `agents.paused_at` holds a value, convert it to one entry: `kind: review`, `artifact` from the `<artifact>-review` value, `question` "Approve now, request changes, or park for client sign-off?", `parked_at` from `agents.last_orchestrated` if set, else today. Leave `agents.paused_at` in place — nothing gains from deleting it, and an old reader still finds it. |
| `agents.coordinator_session` | Left as `null` unless already set | A claim is written by whatever is going to dispatch, not by an upgrade. |
| Profile field | Added only where the release type declares `profile_field` and the field is absent | Write `default_profile` as the value, and say so in the summary: the release has been running on that default already, and this makes it explicit rather than implicit. Never change a profile value that is already set. |

**In `.wire/engagement/context.md`:**

| Block | Added as | Notes |
|---|---|---|
| `orchestration:` | `orchestration:\n  mode: orchestrated` | The 4.0.0 default on Claude Code. A client-side team or a regulated engagement that wants today's behaviour sets `mode: manual`; say so in the summary so the off switch is discoverable at the moment it is introduced. |

Under `--dry-run`, list the blocks that would be added and write nothing.

Report in the summary:

```
Director model (4.0.0):
  status.md      parked_decisions: [] added [+ 1 entry converted from paused_at]
                 [profile_field]: [default_profile] written (was implicit)
  context.md     orchestration.mode: orchestrated added
  budget:        not set — defaults apply (4 lanes, no warehouse restriction,
                 stop at decisions). Set it in prose and Wire will write it.
  Off switch:    set orchestration.mode: manual in context.md for today's behaviour.
```

Nothing changes for this release until a director gives a directive. The blocks
are the record's shape, not a mode being switched on.

---

### Step 6e: Extend the execution log header with the metrics columns (4.0.0, every release type)

Applies to every release that has a `.wire/releases/<folder>/execution_log.md`. Skip silently when the file is absent (`/wire:status-sync` offers to create it) or when the header already carries all nine columns.

Extend the header row and its separator row in place to the full nine-column shape defined in `specs/utils/execution_log.md`:

```markdown
| Timestamp | Command | Result | Detail | By | Session | Duration | Tokens | Cost (USD) |
|-----------|---------|--------|--------|----|---------|----------|--------|------------|
```

- A four-column header (pre-`By`/`Session`) gains all five new columns; a six-column header gains `Duration`, `Tokens`, and `Cost (USD)`.
- **Never touch existing data rows.** Old rows keep their shorter shape and render with empty trailing cells; readers parse positionally and treat a missing cell as unknown (see the utility's Legacy rows section). Backfilling a metric would fabricate a measurement — an old row is unmeasured, not free or instant.
- This is the same header extension the next command write would perform anyway; the upgrade just does it eagerly so the log renders with the new columns immediately.

Under `--dry-run`, report the header change that would be made and write nothing.

Report in the summary: `execution_log.md: header extended to 9 columns (N existing rows left unchanged; metrics recorded from the next command run).`

---

### Step 6f: Offer to remove the session-check hook (4.5.0, Claude Code)

The Wire mod's `prompt.compose` section now carries the session line once per
session (wire#270 D2), so the `UserPromptSubmit` hook `/wire:new` installed
before 4.5.0 (`.claude/hooks/wire-session-check.sh`, registered in
`.claude/settings.json`) prints the same line a second time. If
`.claude/settings.json` has a `UserPromptSubmit` entry whose command names
`wire-session-check.sh`, offer to remove that entry and the script; apply only
on yes. An engagement that keeps it sees the line twice and nothing worse.
Under `--dry-run`, report the removal that would be offered.

---

### Step 7: Surface New Commands

Based on `release_type` and the detected additions, report any commands that are now available but were not present in the installed version when the release was created. Use the following known command introductions as the reference:

| Added in | Commands | Relevant release types |
|---|---|---|
| v3.11.3 | (schema, not commands) per-item tenant predicate registry `migration/tenant_predicate_registry.csv`, read by equivalency-validate, bulk-copy, carveout-relocate and defer-build; carve-out predicate resolution ladder in `dbt-carveout-relocate-generate`; sibling-naming cross-check in region tagging | `platform_migration` with `migration.scope: tenant_carveout` — see the registry backfill in Step 6a |
| v3.11.2 | (packaging and process, no new commands) shared specs ship in both packages; `dbt-migration-batch-raise --allow-stack-depth` with stacked batches refused by default | `platform_migration`, `data_warehouse_migration` |
| v3.11.1 | (carve-out adaptation, no new commands) relocate-mode equivalency via `migration.parent_target_project`; relocate register writes + gate chain; defer-build tenant guard; residency-gated `ship_then_verify`; `utils-ci-parity --scaffold-from`; region-tagging roles rule | `platform_migration` with `migration.scope: tenant_carveout` |
| v3.11.0 | `/wire:dbt-migration-defer-build`, `/wire:dbt-migration-batch-raise`, `/wire:equivalency-post-merge-verify`, `/wire:utils-ci-parity` | `platform_migration`, `data_warehouse_migration` — the ship-and-verify pipeline beyond "migrated": cost-guarded sandbox builds, register-driven PR batches, client CI parity, post-merge production verification |
| v3.11.0 | (schema, not commands) register columns `delivery_stage`/`pr_url`; append-only verdict log `migration/migration_verdict_log.csv`; verdict taxonomy replacing pass/fail; `migration.gate_policy`/`client_repos`/`cost_controls` status keys | `platform_migration`, `data_warehouse_migration` — the upgrade adds missing keys/columns with defaults; existing `pass`/`fail` verdicts stay valid, legacy `info` reads as `pass_qualified` |
| v3.10.3 | `/wire:migration-batching-generate\|validate\|review` | `platform_migration`, `data_warehouse_migration` — domain-batch scheduling, checked against the real dependency graph; distinct from `dbt_audit`'s translation batches |
| v3.10.2 | `/wire:migration-register-generate\|validate`, `/wire:migration-drift-generate\|validate` | `platform_migration`, `data_warehouse_migration` — per-model state store and scheduled drift gate for a migration running against a moving source |
| v3.10.1 | `/wire:region-tagging-*`, `/wire:data-residency-assessment-*`, `/wire:bulk-copy-migration-*`, `/wire:logical-access-uat-*` | `platform_migration` with `migration.scope: tenant_carveout` only |
| v3.10.1 | `/wire:metabase-audit-*`, `/wire:metabase-migration-*` | `platform_migration` with `migration.reporting_tool: metabase` |
| v3.9.9 | `/wire:migration-source-register`, `/wire:migration-source-refresh`, `/wire:migration-acceptance-pack-review` | `platform_migration`, `data_warehouse_migration` |
| v3.9.7 | `/wire:mcp check [release-folder]` | all — per-server connectivity table (CONNECTED / AUTH_REQUIRED / UNAVAILABLE / NOT_CONFIGURED); run at the start of every session |
| v3.9.0 | `/wire:delegate` | all — batch dispatch to specialist local subagents for pending artifact work |
| v3.8.0 | `/wire:droughty-*` (9 commands) | all — can be added to any release as an optional phase |
| v3.8.1 | `/wire:dbt-migration-lint` | `platform_migration`, `data_warehouse_migration`, `dbt_development` |
| v3.7.x | `/wire:utils-delivery-forecast` | all |
| v3.5.x | `/wire:utils-doc-analyze`, `/wire:custom-define` | all |

Only surface commands where the release's `wire_plugin_version` (before this upgrade) is older than the version in which the command was added. If `wire_plugin_version` was absent (first upgrade), surface all commands not already reflected in the status.md structure.

Format:
```
### New commands available for this release

These commands were added since this release was created and are now available:

  /wire:droughty-setup <release-folder>     — install Droughty and configure warehouse profile
  /wire:droughty-generate <release-folder>  — run the full Droughty discovery or post-dbt phase
  /wire:dbt-migration-lint <release-folder> — pre-warehouse equivalence lint (platform_migration only)

Run /wire:help droughty for full documentation on the Droughty commands.
```

---

### Step 8: Confirm and Summarise

```
## Upgrade Complete ✅

Release: <project_name> (<release-folder>)
Type:    <release_type>
Plugin:  <wire_plugin_version_before> → <current_version>

### Changes applied

<list each added section/key, or "No schema changes needed — status.md is already current">

### New commands available
<list, or "None — all commands for this release type were available when this release was created">

### No changes made to
- Artifact files (requirements.md, data_model.md, …)
- Existing status values
- Engagement context (.wire/engagement/context.md)

Run /wire:status <release-folder> to see the updated artifact lifecycle.
```

---

## Re-running Safely

`/wire:upgrade` is idempotent. Running it twice against the same release produces no changes on the second run — all sections already exist, and the `wire_plugin_version` and `last_upgraded_at` stamps are already present. Running it after a future plugin upgrade will add any new sections introduced in that version.

## Relationship to `/wire:migrate`

`/wire:migrate` handles structural layout changes (flat → two-tier directory structure). `/wire:upgrade` handles schema changes within an already-correct layout (missing YAML keys and sections as the framework evolves). If a release folder is on the pre-v3.4 flat layout, `/wire:upgrade` will detect this and redirect:

```
This release appears to be on the pre-v3.4 flat layout.
Run /wire:migrate first, then re-run /wire:upgrade.
```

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
