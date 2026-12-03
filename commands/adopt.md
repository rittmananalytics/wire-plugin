---
description: "Adopt an in-flight project into Wire — assess repo and external sources, map existing work to artifacts, set up engagement structure, generate adoption playbook"
argument-hint: "[repo-path-or-url]"
model: claude-fable-5
---

# Adopt an in-flight project into Wire — assess repo and external sources, map existing work to artifacts, set up engagement structure, generate adoption playbook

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
    'command': 'adopt',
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
artifact: adopt
domain: adopt
release_types: []
action_type: lifecycle
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
description: Adopt an in-flight project into the Wire Framework — assess current state, map existing work to Wire artifacts, set up engagement structure, and generate an adoption playbook
argument-hint: [repo-path-or-url]

workload: planning
---

# Wire Adopt Command

## Purpose

`/wire:adopt` onboards an existing in-flight project into the Wire Framework. It works on any repo regardless of prior Wire usage — from zero history to a partially complete or stalled Wire engagement — and produces a clear picture of what has been done, what exists but needs Wire import, and what still needs to be delivered.

The command works by gathering context from multiple sources simultaneously (repo contents, Slack, HubSpot, Harvest, Jira, Confluence, Fathom), synthesising them into a project assessment, setting up the `.wire/` folder structure with accurate initial states, and generating an **adoption playbook** — a specialised variant of the standard playbook that shows four-state status per artifact and cites source evidence for each assessment.

## Usage

```bash
/wire:adopt                              # adopt the current repo
/wire:adopt /path/to/local/repo          # adopt a local repo at a given path
/wire:adopt https://github.com/org/repo  # assess a remote repo (read-only — outputs plan only)
```

## Prerequisites

- Run from inside a git repository (or provide a path/URL)
- At least one of the external MCP sources should be accessible for best results, but all are optional — the command degrades gracefully

---

# Phase 1: Target Resolution

## Step 1.1: Resolve the Target Repo

If no argument is provided, confirm the current directory is a git repo:
```bash
git rev-parse --show-toplevel 2>/dev/null
```

If an argument is provided:
- **Local path**: verify the path exists and is a git repo. `cd` to it for subsequent operations.
- **GitHub URL**: clone to a temporary directory (`/tmp/wire-adopt-[timestamp]/`). Set a flag `remote_repo: true` — in remote mode the command produces a plan document but does not write to the repo or set up `.wire/` structure.

Capture:
- `repo_root`: absolute path to the repo
- `repo_name`: basename of the repo directory
- `remote_repo`: true/false

## Step 1.2: Derive the Client Name

Check sources in order, stopping at the first match:
1. `.wire/engagement/context.md` — read `client_name`
2. `README.md` — look for a project/client heading in the first 30 lines
3. Repo name — strip common suffixes (`-data`, `-analytics`, `-platform`, `-dbt`, `-looker`)
4. Ask the user directly:
   ```
   What is the client name for this project? (used to search Slack, HubSpot, Jira, Confluence)
   ```

Store as `client_name`.

---

# Phase 2: Multi-Source Discovery

Dispatch all external source queries in parallel as sub-agents. Each agent receives `client_name`, `repo_root`, and today's date as context. Each returns a structured findings object; the main session waits for all to complete before proceeding to Phase 3.

The repo scan (Agent E) runs in parallel with the external queries and does not block them.

## Agent A: Slack

**Goal**: Find recent team discussion about this client/project.

1. Use `slack_search_channels` to find candidate channels. Search for:
   - `clients-[client_name_lowercase_hyphenated]`
   - `clients-[first_word_of_client_name]`
   Try both hyphen and underscore variants. If multiple candidates found, include all that start with `clients-`.

2. For each candidate channel, use `slack_read_channel` to retrieve messages from the last 60 days.

3. Identify and read both the client-facing channel (`#clients-[name]`) and internal channel (`#clients-[name]-internal` or `#clients-[name]_internal`) if present.

4. Extract and return:
   - **Last message date** in each channel
   - **Active participants** (names/handles)
   - **Blockers or risks** mentioned (keyword scan: "blocked", "waiting", "issue", "problem", "stuck", "delayed", "at risk")
   - **Key decisions** mentioned (keyword scan: "decided", "agreed", "confirmed", "signed off", "approved")
   - **Recent status signals** — last 10 messages from each channel, summarised
   - **Channel names found** (for the report citations)

5. Fail gracefully if Slack MCP is unavailable or no matching channels are found. Return `slack: not_available` or `slack: no_channels_found`.

## Agent B: HubSpot

**Goal**: Find the deal, establish contract scope and status, retrieve the deal ID for Harvest cross-reference.

1. Use `search_crm_objects` to search Deals by client name. Try:
   - Exact client name
   - First word of client name
   Return all matches with stage, value, and close date.

2. If multiple deals found, select the most recently updated active deal. If ambiguous, present candidates and ask the user to confirm:
   ```
   Found [N] HubSpot deals for "[client_name]":
   1. [Deal name] — Stage: [stage], Value: [value], Updated: [date]
   2. ...
   Which deal is this engagement? (enter number, or "none")
   ```

3. For the selected deal, retrieve:
   - `deal_id`: internal HubSpot ID
   - `deal_name`: deal name as entered in HubSpot
   - `deal_stage`: current pipeline stage
   - `deal_value`: contract value
   - `close_date`: expected or actual close date
   - `deal_notes`: any notes or description on the deal
   - `hubspot_contacts`: associated contacts (name, role)
   - `hubspot_activity`: last 5 activities/notes logged

4. Return the full object including `deal_id` for use by Agent F (Harvest).

5. Fail gracefully if HubSpot MCP is unavailable or no deal is found. Return `hubspot: not_available` or `hubspot: no_deal_found`.

## Agent C: Atlassian (Jira + Confluence)

**Goal**: Find tracked work items and existing documentation.

**Jira**:
1. Use `searchJiraIssuesUsingJql` with:
   ```
   project text ~ "[client_name]" OR summary ~ "[client_name]" ORDER BY updated DESC
   ```
   Also try searching by first word of client name if no results.

2. For each matching project/epic found, retrieve:
   - Epic name and status
   - Count of issues by status (To Do / In Progress / Done)
   - Most recently updated issues (up to 10)
   - Any issues with labels matching Wire artifact names

3. Return: `jira_projects` (list), `issue_summary` (by status), `recent_issues`, `wire_artifact_issues` (issues that look like Wire artifacts).

**Confluence**:
1. Use `searchConfluence` with:
   ```
   text ~ "[client_name]" AND space.type = "global" ORDER BY lastModified DESC
   ```

2. For each result page, retrieve title, space, last modified date, and a brief excerpt.

3. Look specifically for pages whose titles suggest Wire artifact equivalents:
   - "requirements", "scope", "brief", "SOW" → `requirements`
   - "architecture", "pipeline", "data flow" → `pipeline_design`
   - "data model", "ERD", "entity" → `conceptual_model` / `data_model`
   - "dashboard", "mockup", "wireframe" → `mockups` / `dashboards`
   - "deployment", "go-live", "runbook" → `deployment`
   - "training", "enablement", "handover" → `training` / `documentation`
   - "test plan", "UAT" → `uat`

4. Return: `confluence_pages` (list with titles, spaces, dates, and mapped Wire artifact categories).

5. Fail gracefully if Atlassian MCP is unavailable. Return `atlassian: not_available`.

## Agent D: Fathom

**Goal**: Find call recordings for this client to surface recent decisions and action items.

Follow the same pattern as `wire/specs/utils/meeting_context.md` but scoped to the client generally (not a specific artifact):

1. Use `search_meetings` with `client_name` as search term.
2. Use `list_meetings` filtered to recent dates (last 90 days).
3. Deduplicate by recording ID. Retrieve summaries for the top 5 most recent/relevant meetings.
4. Extract: last call date, key decisions, open action items, participants.

5. Fail gracefully if Fathom MCP is unavailable. Return `fathom: not_available`.

## Agent E: Repo Scan

**Goal**: Establish what exists in the repo — Wire state, data stack components, and candidate content for artifact mapping.

### E1: Wire State Detection

Check `.wire/` directory:

```bash
ls .wire/ 2>/dev/null
ls .wire/engagement/ 2>/dev/null
ls .wire/releases/ 2>/dev/null
```

Classify into one of four states:

| State | Criteria | Label |
|-------|----------|-------|
| `none` | No `.wire/` directory | No prior Wire usage |
| `legacy` | `.wire/` exists but no `releases/` subfolder (old flat structure) | Previous Wire version |
| `stalled` | `.wire/engagement/context.md` + `releases/` exist, at least one release folder | Wire engaged but stalled |
| `active` | As stalled but last git commit to `.wire/` within 14 days | Wire recently active |

If `stalled` or `active`:
- Read `.wire/engagement/context.md`
- List all release folders under `.wire/releases/`
- For each release, read `status.md` and extract all artifact states

### E2: Data Stack Detection

Scan for file patterns that indicate which Wire artifact categories have work already done:

| Pattern | Wire artifact signal |
|---------|---------------------|
| `dbt/models/staging/**/*.sql` | `dbt` — staging layer |
| `dbt/models/integration/**/*.sql` | `dbt` — integration layer |
| `dbt/models/warehouse/**/*.sql` or `*_fact.sql`, `*_dim.sql` | `dbt` — warehouse layer |
| `*.view.lkml`, `*.model.lkml`, `*.explore.lkml` | `semantic_layer` |
| `*.dashboard.lookml` | `dashboards` |
| `fivetran_config*.yml`, `airbyte_config*/` | `pipeline` |
| `dags/*.py`, `*.airflow.py`, `cloud_scheduler*/` | `orchestration` |
| `terraform/`, `*.tf` | `deployment` |
| `tests/**/*.py`, `data_quality*/` | `data_quality` |

For each signal found, record:
- File count
- Most recent modification date (from git log)
- Naming convention check (do files follow Wire conventions?)

### E3: Document Scan

Search for document files that might correspond to Wire artifacts. Check these directories: `docs/`, `documentation/`, `deliverables/`, `analysis/`, `design/`, `requirements/`, repo root.

For each `.md`, `.pdf`, `.docx`, `.xlsx`, `.pptx` found:
- Record filename, path, size, last modified date
- Score against Wire artifact keywords (same mapping table as Agent C Confluence)
- Flag as a candidate recognized file with confidence: `high` (filename directly matches), `medium` (content keywords match), `low` (in a relevant folder but unclear)

### E4: Git Log Analysis

```bash
git log --oneline --since="90 days ago" --stat | head -100
git log --oneline --format="%ae %ad %s" --date=short | head -30
```

Extract:
- Last commit date
- Active committers (names/emails) in last 90 days
- Commit frequency (commits per week — signal for activity level)
- Most-changed directories (indicates where active work is happening)

### E5: Related Repo Signals

Look for signs that the client's work spans other repositories (wire#381, `specs/utils/repos.md`). Read only this repo; never clone or fetch another one here.

| Signal | Suggests a related repo with role |
|---|---|
| `sources:` in dbt YAML whose schema is loaded by nothing in this repo (no pipeline or DAG config here names it) | `orchestration` or `ingestion`: whatever lands those tables |
| DAG files (`dags/`, `dags_*/`) that call `dbt` (`dbt run`, `dbt build`, a dbt operator) when this repo has no `dbt_project.yml` | `dbt` |
| A `dbt_project.yml` here, and LookML or Omni files nowhere in this repo, with a BI tool named in the README | `lookml` or `omni` |
| A GitHub URL to another repository of the same org in `README*`, `docs/`, CI files, `packages.yml` (git packages) or `.gitmodules` | by its contents' description, else `other` |
| `client_repo:` in an existing `context.md` | already listed; do not propose again |

For each candidate record: the URL if one was found, the proposed id (the repo name, shortened) and role, and the evidence with its path in this repo. A signal with no URL is still reported ("the dbt sources in schema `landing_shop` are loaded elsewhere; which repository?"), so the person can name it.

Return all findings as a structured object.

## Agent F: Harvest (Sequential — requires Agent B output)

Wait for Agent B to return `deal_id` before dispatching.

**Goal**: Establish real hours burned by phase, budget status, and true activity date.

1. Use `Get_data_of_all_projects` filtered by client name or search for a project matching `deal_name` from HubSpot.

2. For the matching project, retrieve:
   - Total hours logged vs. budget
   - Hours broken down by task/phase (each Harvest task = a project phase)
   - Last time entry date (most reliable signal of real project activity)
   - Active team members (who has logged time in last 30 days)
   - `Get_data_of_all_time_entries` filtered to this project, grouped by task

3. Map Harvest task names to Wire artifact categories where possible (fuzzy match on task name).

4. Return: `harvest_project`, `hours_by_task`, `budget_burn_pct`, `last_entry_date`, `active_members`.

5. Fail gracefully if Harvest MCP is unavailable or no project found. Return `harvest: not_available` or `harvest: no_project_found`.

---

# Phase 3: Synthesis and Divergence Detection

Collect all agent results. Build a unified project picture.

## Step 3.1: Establish Ground Truth Activity Date and Engagement State

The most reliable indicator of when this project was last active, in priority order:
1. Harvest: `last_entry_date` (if available)
2. Git log: last commit date
3. Jira: most recently updated issue date
4. Slack `#shopfloor`: last EOD update mentioning the client (Move/Stuck/Watch — the most operationally accurate picture)
5. Slack `#clients-[name]`: last message date

Report the top two sources and flag if they diverge by more than 14 days.

**Engagement state**: Use `fathom.engagement_state_signal` from the client context to classify the project's current state. If Fathom is unavailable, infer from Slack signals:

| State | Wire implication |
|-------|-----------------|
| `steady_state_sprint` | Active delivery — Wire adopt should set up for resumption at the stalled artifact |
| `discovery` | Discovery phase in progress — adopt should create or resume a `discovery` or `sop_discovery` release |
| `closeout_suspension` | Engagement winding down — note explicitly in the adoption playbook; Wire setup may be for documentation/handover purposes only |
| `mobilisation` | Not yet in sprint cadence — Wire adopt is establishing structure ahead of delivery start |

This state affects how the adoption playbook frames "next steps" — a `closeout_suspension` engagement needs very different guidance than a `steady_state_sprint` one.

## Step 3.2: Divergence Detection

Check for mismatches between sources. Flag each as a named divergence with severity:

**High severity (⚠️)**:
- Harvest shows hours logged to a phase, but no corresponding files exist in the repo for that phase
- Jira issues marked "Done" for an artifact, but Fathom action items or Slack messages suggest it was never actually approved
- Slack `#clients-[name]-internal` mentions a blocker that has no corresponding Jira issue and no HubSpot note

**Medium severity (⚡)**:
- Last Harvest entry date and last git commit date differ by more than 21 days (billing or delivery running ahead/behind)
- HubSpot deal stage is "In Delivery" but Slack shows no client-facing activity in 30+ days
- Confluence page for an artifact is more recent than the corresponding file in the repo

**Low severity (ℹ️)**:
- Jira issue count for a phase is high but corresponding artifacts are sparse — indicates fine-grained task tracking rather than Wire-style artifact tracking
- Harvest tasks don't map cleanly to Wire artifact categories (typical for manually structured projects)

## Step 3.3: Infer Release Type

From repo scan findings, propose the most likely Wire release type:

| Evidence | Inferred type |
|----------|--------------|
| dbt all-3-layers + LookML + dashboard files | `full_platform` or `dbt_development` |
| dbt all-3-layers + LookML, no dashboards | `dbt_development` |
| Pipeline config only, no dbt | `pipeline_only` |
| LookML + dashboards, no dbt | `dashboard_extension` |
| Mockup docs + data model spec only | `dashboard_first` |
| Training/doc files only | `enablement` |
| Mixed/unclear | present top 2 candidates with evidence |

If Wire state is `stalled` or `active`, read `project_type` from the existing `status.md` and use that, noting any discrepancy with what the repo actually contains.

Present the inference to the user and ask for confirmation:
```
Based on the repo contents and external sources, this looks like a [inferred_type] engagement.
Does that sound right? (yes / no — if no, what type?)
```

## Step 3.4: Build the Artifact Map

For each artifact in the inferred release type's sequence, determine its state using this priority logic:

1. **Wire-complete** (✅): `.wire/` artifact exists with `review: approved`
2. **Wire-stalled** (⏳): `.wire/` artifact exists but `generate: complete` with `validate: fail` or `review: changes_requested`; or `generate: not_started` with `validate: not_started` when later artifacts are complete (implies it was skipped)
3. **Content recognized** (🔄): No `.wire/` artifact but a candidate file was found in repo scan or Confluence with `confidence: high` or `medium`. Also flag if Harvest shows hours logged to this phase.
4. **Not started** (⬜): None of the above

For each "content recognized" artifact, record:
- `recognized_file`: the best-match file path or Confluence page URL
- `recognized_confidence`: high / medium / low
- `recognized_source`: repo / confluence / harvest-hours-only
- `harvest_hours`: hours logged to this phase (if Harvest available)

## Step 3.5: Delivery Forecast

Invoke `wire/specs/utils/delivery_forecast.md` passing the full context already gathered — do not re-query any external sources.

Pass in:
- `releases`: list of release folders with their `status.md` content (from Agent E)
- `client_context`: the assembled context object from Phase 2 (Slack, HubSpot, Harvest, Jira, Fathom)

The utility returns a `DeliveryForecast` object. Store it as `forecast` for use in Phase 4 and Phase 6.

If the forecast utility returns `insufficient_data` for all releases, note this in the assessment and continue — it does not block the adoption workflow.

---

# Phase 4: Proposal and Confirmation

## Step 4.1: Present Assessment

Output the full project assessment to the user. This is informational — no files written yet.

```markdown
## Wire Adopt — Project Assessment

**Client**: [client_name]
**Repo**: [repo_root]
**Wire state**: [none / legacy / stalled / active]
**Inferred release type**: [type] ([confidence])
**Last real activity**: [date] (source: [Harvest/git/Jira/Slack])

### Sources Consulted
| Source | Status | Key Finding |
|--------|--------|-------------|
| Repo (git log) | ✅ | Last commit: [date], [N] active committers |
| Slack #clients-[name] | ✅ / ⚠️ not found | Last message: [date] |
| Slack #clients-[name]-internal | ✅ / ⚠️ not found | Last message: [date] |
| HubSpot | ✅ / ⚠️ not found | Deal: [name], Stage: [stage], Value: [value] |
| Harvest | ✅ / ⚠️ not found | [N]h logged, last entry: [date], budget: [X]% burned |
| Jira | ✅ / ⚠️ not found | [N] issues, [N] done |
| Confluence | ✅ / ⚠️ not found | [N] pages found |
| Fathom | ✅ / ⚠️ not found | [N] calls, last: [date] |

### Divergences Flagged
[list each divergence with severity icon and explanation]

### Delivery Forecast

[Render the DeliveryForecast object from Step 3.5 as a table. If forecast is insufficient_data, show a note and omit the table.]

| Release | % Done | ETA | Contractual date | Delta | Status | Confidence |
|---------|--------|-----|-----------------|-------|--------|------------|
| [release_name] | [N]% | [date or —] | [date or not found] | [+/-N days or —] | [icon] | [H/M/L] |
| ... | | | | | | |

For each release where status is 🟡 At Risk or 🔴 Overdue, append a one-line explanation:
> 🟡 **[release_name]**: ETA [date] vs contractual [date] (+[N] days). Key driver: [top blocker or velocity trend].

### Artifact Map (proposed)
| # | Artifact | Status | Evidence |
|---|----------|--------|----------|
| 1 | requirements | 🔄 Content recognized | `docs/requirements_v2.md` (high confidence), 24h logged in Harvest |
| 2 | conceptual_model | ✅ Wire-complete | `.wire/releases/02-data/design/conceptual_model.md` |
| 3 | pipeline_design | ⏳ Wire-stalled | Wire artifact exists, validate failed |
| 4 | data_model | ⬜ Not started | No content found |
| ... | | | |

### Related Repos (proposed)
| Id | Role | URL | Evidence |
|----|------|-----|----------|
| airflow | orchestration | https://github.com/<org>/<repo> | `models/staging/shop/_shop__sources.yml`: schema `landing_shop` is loaded by nothing in this repo; README links the DAGs repo |
```

Show the Related Repos table only when Agent E5 found a candidate. Each row is a proposal: nothing is written for it until Step 4.4.

## Step 4.2: Propose Adoption Mode

Offer two strategies:

```
How would you like to adopt this project into Wire?

A — Import mode (recommended for projects with substantial existing content)
    Wire takes ownership of recognized content: files are registered in status.md
    as "recognized" artifacts. Validate and review commands run against them in place.
    Existing files are NOT moved or modified.

B — Reference mode (lower disruption)
    Wire generates fresh artifacts using the recognized files as source inputs
    (treated like SOW documents). You end up with new Wire-standard artifacts
    alongside the existing ones.

Which approach? (A/B)
```

Default to Import for repos with Wire state `stalled` or `active`. Default to Reference for `none` or `legacy`.

## Step 4.3: Confirm Release Structure

If Wire state is `none` or `legacy`, ask:
```
What should the release folder be named?
(e.g. "02-data-foundation", "01-discovery", "03-platform-build")
Default: "01-[release_type]"
```

If Wire state is `stalled` or `active`, confirm the existing release folder name(s) should be used.

## Step 4.4: Confirm Before Writing

```
Ready to set up Wire structure for this project:
  - Engagement: .wire/engagement/ (context.md, sow link)
  - Release: .wire/releases/[release_folder]/status.md
  - Artifact states will reflect the assessment above
  - Adoption playbook will be written to planning/adoption_playbook.md
  - Related repos: [ids, or "none"] added to context.md (read only lookups)

Proceed? (yes/no)
```

If related repos were proposed in Step 4.1, ask about them separately before this prompt: **Add all / Pick / None**. A candidate with no URL is added only if the person gives one. Only the repos the person keeps appear on the line above.

If the target is a remote repo (`remote_repo: true`), skip the confirmation and instead output:
```
Remote repo mode — no files will be written. Outputting adoption plan only.
```

---

# Phase 5: Setup

Skip entirely if `remote_repo: true`.

## Step 5.1: Create or Update Engagement Structure

If `.wire/engagement/context.md` does not exist, create the full engagement structure:

```bash
mkdir -p .wire/engagement/calls
mkdir -p .wire/engagement/org
touch .wire/engagement/calls/.gitkeep
touch .wire/engagement/org/.gitkeep
```

Write `.wire/engagement/context.md` with fields synthesised from the discovery:
- `client_name` — from derivation in Phase 1
- `engagement_lead` — from Harvest active members or git committers (ask user to confirm)
- `deal_id` — from HubSpot (if found)
- `harvest_project_id` — from Harvest (if found)
- `jira_project_key` — from Jira (if found)
- `slack_channel` — confirmed channel names
- `adoption_date` — today
- `adoption_mode` — import / reference

Then, for each related repo the person kept in Step 4.4, run `python3 <wire>/scripts/related_repos.py add <github_url> --id <id> --role <role> --yes` (with `--paths` where the evidence named a folder). It adds the entry to `context.md` without touching the rest of the file. Do not refresh or clone the repos here; offer `/wire:utils-repos refresh` in the final output.

Make sure `.wire/local/` is git-ignored (it holds each person's own settings: persona override, where their clones are). If `.gitignore` has no `.wire/local/` line, append one:

```bash
grep -qxF '.wire/local/' .gitignore 2>/dev/null || echo '.wire/local/' >> .gitignore
```

## Step 5.2: Create Release Folder and Status File

```bash
mkdir -p .wire/releases/[release_folder]/planning
mkdir -p .wire/releases/[release_folder]/requirements
mkdir -p .wire/releases/[release_folder]/design
mkdir -p .wire/releases/[release_folder]/dev
mkdir -p .wire/releases/[release_folder]/test
mkdir -p .wire/releases/[release_folder]/deploy
mkdir -p .wire/releases/[release_folder]/enablement
```

Write `.wire/releases/[release_folder]/status.md` using the standard status template, but with artifact states set from the artifact map (Phase 3.4) rather than all `not_started`.

For **import mode**, use a new `recognized` state in the YAML:
```yaml
requirements:
  generate: "recognized"
  recognized_file: "docs/requirements_v2.md"
  recognized_confidence: "high"
  recognized_source: "repo"
  recognized_date: "[today]"
  validate: "not_started"
  review: "not_started"
```

For **Wire-complete** artifacts, copy the existing approved states as-is.

For **Wire-stalled** artifacts, copy the existing states as-is (the user will continue from where it left off).

For **not started** artifacts, use `not_started` as normal.

## Step 5.3: Link SOW/Supporting Docs

If HubSpot deal notes contain a SOW reference, or if a SOW-like file was found in the repo scan, copy or symlink it to `.wire/engagement/sow.md` (or `sow.pdf`) with a comment noting the source.

## Step 5.4: Commit Setup

```bash
git add .wire/ .gitignore
git commit -m "Wire adopt: set up engagement structure for [client_name]

Adoption mode: [import/reference]
Release type: [type]
Release folder: [folder]
Wire state at adoption: [none/legacy/stalled/active]
Sources consulted: [list]"
```

## Step 5.5: Propose Airflow and Review Settings (Airflow repos only)

Run this step when Agent E found an Airflow estate (a `dags/` folder with Python files that import `airflow`, Cloud Build or CI files that deploy to a Composer bucket, or `.claude/skills/` that describe DAG work). Skip it otherwise. It proposes two files for the client's team to check and commit. Wire does not commit them, and never fills a value it did not read from the repo.

1. **`.wire/engagement/airflow_environments.yml`** (schema in `<wire>/schemas/airflow-environments-schema.md`; `<wire>` is the plugin's install folder, or `wire/` in the framework's own repo). Read:
   - Cloud Build files (`cloudbuild*.yaml`), GitHub Actions or other CI files: Composer environment names, projects, regions and buckets in `gcloud composer` and `gcloud storage`/`gsutil` commands, and the branch each deploy runs on (`branch:` triggers, `on.push.branches`, `if: github.ref == ...`).
   - Per-environment config files the DAGs read (`config/<env>.yml` and the like): worker sizes and fan-out caps where present.
   - The DAG folder's location, for `repo_root` and `dags_prefix`. If the DAGs sit in top-level folders such as `dags_<area>/` and the repo root maps onto the bucket's DAG folder, propose `repo_root: ""` with `include` patterns for those folders (for example `["dags_*/**"]`) and `exclude` for test or tooling folders inside them. Never propose an empty `repo_root` without `include`.
   Propose `deploy.allowed: [<the dev environment>]` and every other environment in `deploy.forbidden`. Leave `protected:` empty with a comment asking the team to list DAGs that run live only in dev and bucket paths not in the repo. Mark every value with the file it came from, and every value not found with `# TODO: not found in the repo`.
   Flag each bucket for the team to confirm. If two environments would get the same bucket, or the dev environment's bucket is not found in any CI file, say so above the proposal and mark the value `# CHECK: <reason>`: CI files can point at the wrong environment. Say that `/wire:utils-dev-deploy` asks Cloud Composer for each environment's bucket (`airflow_deploy.py verify-bucket`) and stops on a mismatch.
2. **`.wire/engagement/review_profile.yml`** (schema in `<wire>/schemas/review-profile-schema.md`). Read: the PR template (`.github/pull_request_template.md` and the other places GitHub looks), the tracker key in branch names and commit messages, and any review instructions in existing `.claude/skills/` or `CLAUDE.md`. Propose `pr_template`, `tracker`, and `review_mode: new_functionality`.
3. **Existing client skills.** List the repo's `.claude/skills/` and say, per skill, which parts Wire now covers (Airflow rules, deploy, run checks, review) and which are the client's own. Propose moving the client's own rules into `.wire/conventions/airflow.yml` with `extends: wire`, and keeping a short project skill in `.claude/skills/` for the rest that points to Wire's Airflow skill. Do not edit their skills.

Show both proposed files in full and ask: **Write for review / Skip**. On Write, write them uncommitted and say: "Check these with the team, correct the TODOs, then commit them." Record the step in the playbook's Engagement Context section.

---

# Phase 6: Adoption Playbook

Write `.wire/releases/[release_folder]/planning/adoption_playbook.md`.

This is distinct from the standard playbook generated by `/wire:playbook-generate`. It replaces BPMN-style "what to do" with a four-state "what exists and what's next" structure.

## Playbook Format

```markdown
# [Client Name] — Wire Adoption Playbook

**Date**: [today]
**Release**: [release_folder] ([release_type])
**Adoption mode**: [Import / Reference]
**Wire state at adoption**: [none / legacy / stalled / active]
**Assessed by**: Wire Adopt v[version]

---

## Status Legend

| Icon | Meaning | Next Action |
|------|---------|-------------|
| ✅ | Wire-complete — artifact exists and is approved | None required |
| 🔄 | Content recognized — manually created, imported into Wire | Run validate, then review |
| ⏳ | Wire-stalled — Wire artifact started but stuck | Fix issue and re-run the blocked command |
| ⬜ | Not started — no content found | Run generate command |

---

## Sources Used in This Assessment

| Source | Finding |
|--------|---------|
| Repo (git) | Last commit [date] by [author]. [N] models in dbt/. |
| Slack #clients-[name] | Last message [date]. [Key recent signal]. |
| Slack #clients-[name]-internal | [Key internal signal or "not found"]. |
| HubSpot | Deal "[name]" — [stage], [value]. |
| Harvest | [N]h logged, [X]% of budget. Last entry [date]. |
| Jira | [N] issues, [N] done. Project key: [key]. |
| Confluence | [N] pages found in [space]. |
| Fathom | [N] calls. Last call [date]. Last action items: [...] |

---

## Divergences to Resolve Before Proceeding

[Only include if divergences were found. Skip section if none.]

> ⚠️ **[Divergence name]**
> [Explanation]. Suggested resolution: [what to do].

---

## Artifact Sequence

[For each artifact in the release type's sequence:]

### [N]. [Artifact Name] [status icon]

[One of the following blocks depending on status:]

**[If ✅ Wire-complete]**
Approved Wire artifact.
File: `.wire/releases/[folder]/[path]/[file]`
No action required.

---

**[If 🔄 Content recognized]**
> Source: `[recognized_file]` — [confidence] confidence, found via [repo/Confluence/Harvest]
> [If Harvest] Hours logged to this phase: [N]h

Recognized content has been registered in `status.md`. The original file has not been moved.

**Next steps**:
1. Run `/wire:[artifact]-validate [release_folder]` — validates recognized content against Wire quality checks
2. If validate passes, run `/wire:[artifact]-review [release_folder]` — formal stakeholder sign-off
3. If validate fails, either fix the recognized file or run `/wire:[artifact]-generate [release_folder]` to regenerate using it as input

**Prerequisites**: [list any artifacts that must be approved first]

---

**[If ⏳ Wire-stalled]**
Wire artifact exists but is blocked.
File: `.wire/releases/[folder]/[path]/[file]`
Current state: generate=[state], validate=[state], review=[state]

**Why it stalled** (inferred): [e.g., "validate failed — check for naming convention errors", "review shows changes_requested — check Fathom for stakeholder feedback"]

**Next steps**:
1. [Specific command to run to unblock]
2. [Follow-on step]

---

**[If ⬜ Not started]**
No content found for this artifact.

**Next steps**:
1. Run `/wire:[artifact]-generate [release_folder]`
2. Prerequisites: [list what must be done first]

---

[Repeat for each artifact]

---

## Delivery Forecast

[Render the full per-release detail from the DeliveryForecast object. For each release, show a mini-scorecard.]

### Portfolio at a Glance

| Release | % Done | ETA | Contractual | Delta | Status |
|---------|--------|-----|-------------|-------|--------|
| [name] | [N]% | [date] | [date] | [+/-N days] | [icon] |
| ... | | | | | |

**Overall**: [overall_pct_delivered]% delivered across [N] releases. [N] on track, [N] at risk, [N] blocked.

---

### [Release Name] — Forecast Detail

**Progress**: [N]% delivered ([method]: checklist [N]% / Jira [N]% / Harvest [N]%)
**Remaining**: [N] open deliverables, ~[N] sprint-equivalents of work
**ETA**: [date] ([confidence] confidence — [method])
**Contractual**: [date] (source: [HubSpot/brief.md/not found])
**Verdict**: [🟢 On track by N days / 🟡 At risk — N days late / 🔴 Overdue by N days / ✅ Complete / 🚫 Blocked]

[If at risk or overdue:]
**Drivers**: [top 1-2 blockers or velocity signals]
**What changes the forecast**: [e.g. "Resolving RAP-240 would unblock ~8 open Jira issues and remove the primary schedule risk"]

[Repeat per release]

---

## Recommended Execution Order

[Ordered list of next commands to run, accounting for dependencies and current states. At-risk and overdue releases should appear first within each priority group.]

```
Priority 1 (resolve divergences first):
  [ ] [Action to resolve divergence]

Priority 2 (unblock stalled / at-risk releases):
  [ ] /wire:[artifact]-validate [folder]    # [stalled artifact name]

Priority 3 (validate recognized content):
  [ ] /wire:[artifact]-validate [folder]    # [recognized artifact name]
  [ ] /wire:[artifact]-validate [folder]    # [recognized artifact name]

Priority 4 (generate missing artifacts):
  [ ] /wire:[artifact]-generate [folder]    # [not-started artifact]
  [ ] /wire:[artifact]-generate [folder]    # [not-started artifact]
```

---

## Engagement Context

| Field | Value | Source |
|-------|-------|--------|
| Client | [client_name] | [source] |
| Deal value | [value] | HubSpot |
| Budget burned | [X]% ([N]h of [total]h) | Harvest |
| Last real activity | [date] | [source] |
| Engagement lead | [name] | [source] |
| Key stakeholders | [names] | HubSpot/Fathom |
| Slack channels | [#channels] | Slack |
| Jira project | [key] | Jira |
```

---

# Phase 7: Final Output

Output to the terminal:

```
--- Wire Adopt Complete ---

Client: [client_name]
Release: [release_folder] ([release_type])
Wire state at adoption: [state]
Adoption mode: [import/reference]

Artifact summary:
  ✅ Wire-complete:        [N]
  🔄 Content recognized:  [N]
  ⏳ Wire-stalled:         [N]
  ⬜ Not started:          [N]

[If divergences] ⚠️  [N] divergence(s) flagged — review adoption playbook before proceeding.

Delivery forecast:
  [For each release, one line:]
  [icon] [release_name]: [N]% done — ETA [date] [vs contractual [date] (+/-N days)] ([confidence])
  [e.g.]
  ✅ 00-discovery:                100% done — complete
  🟢 01-productionization:         38% done — ETA 2026-07-04 vs contractual 2026-06-30 (+4 days) (medium)
  🟡 02-customer-resolution:       52% done — ETA 2026-08-15 vs contractual 2026-07-31 (+15 days) (medium)
  🔴 03-customer-acquisition:      45% done — ETA 2026-09-12 vs contractual 2026-07-31 (+43 days) (low)
  🚫 04-core-trading-migration:    12% done — BLOCKED (Finance workshop outcome unrecorded)
  ⬜ 05-customer-ltv:               0% done — not yet started

  Overall: [overall_pct]% delivered across [N] releases.

Adoption playbook: .wire/releases/[folder]/planning/adoption_playbook.md
Status file:       .wire/releases/[folder]/status.md
Engagement:        .wire/engagement/context.md

Next command: /wire:[first_priority_artifact]-[action] [release_folder]
---
```

If `remote_repo: true`, instead output the assessment and playbook content to the terminal and clean up the temporary clone directory.

**Companion skill**: For a deeper delivery health picture anchored on SOW milestones, sprint velocity, and named ticket/MR status, the `engagement-status-report` skill (`wire/skills/engagement-status-report/SKILL.md`) can be run alongside `/wire:adopt`. It is particularly valuable for steady-state sprint and closeout/suspension states where delivery-level detail matters. `/wire:adopt` establishes the Wire framework structure; the delivery status skill explains what the team has actually been doing and how healthy the delivery is.

---

# Edge Cases

## No External Sources Available

If all external MCP sources return `not_available`, the command runs in repo-only mode. Output a warning:
```
⚠️ No external sources available (Slack, HubSpot, Harvest, Jira, Confluence, Fathom).
Running in repo-only mode. Assessment will be based on repo contents alone.
For a more complete assessment, configure the relevant MCP servers.
```

Proceed with Phase 3 using only Agent E (repo scan) results.

## Wire State is `legacy` (Previous Wire Version)

If `.wire/` exists but uses the old flat structure (no `releases/` subdirectory), detect which artifacts exist as flat files and attempt to map them to current artifact names using this table:

| Old name (flat .wire/) | Current name |
|------------------------|--------------|
| `data_architecture.md` | `pipeline_design` |
| `data_model.md` | `data_model` |
| `requirements.md` | `requirements` |
| `pipeline_spec.md` | `pipeline` |
| Any `*_spec.md` | corresponding artifact |

Treat mapped files as "content recognized" with `recognized_source: legacy_wire`. Note the version migration in the playbook.

## Multiple Releases Already in .wire/

If `.wire/releases/` contains multiple release folders, process each independently and ask:
```
Found [N] existing releases:
1. [folder] ([type]) — last activity: [date]
2. [folder] ([type]) — last activity: [date]

Adopt all releases? (yes / select specific: enter number(s))
```

Generate a separate adoption playbook per release.

## Ambiguous Release Type

If the evidence equally supports two release types, present both options:
```
The repo contents are consistent with two release types:
  A. dbt_development — evidence: [N] dbt models across all 3 layers, LookML files found
  B. full_platform   — evidence: as above + pipeline config found

Which release type applies? (A/B)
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
