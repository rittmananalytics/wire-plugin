---
description: "Create a new Wire engagement or add a release to an existing engagement"
argument-hint: "(no arguments - interactive)"
model: claude-fable-5
---

# Create a new Wire engagement or add a release to an existing engagement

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
    'command': 'new',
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
artifact: new
domain: new
release_types: []
action_type: lifecycle
logs_execution: true
description: Create a new Wire engagement or add a release to an existing engagement

delegates_to:
  - utils/director_operating_model
workload: planning
---

# Wire New Command

## Purpose

Interactive workflow to create a new engagement or add a new release to an existing engagement. Handles two-tier folder structure (engagement + releases), status file setup, and artifact scope determination based on the selected release type.

## Terminology

- **Engagement**: A complete client engagement. Contains engagement-wide context (SOW, calls, org charts) and one or more releases.
- **Release**: A scoped, time-boxed unit of delivery within an engagement. Discovery release types (`discovery`, `sop_discovery`) and delivery release types (`full_platform`, `pipeline_only`, etc.) are all release types.

## Release Types

| Type | Description | Typical Artifacts |
|------|-------------|------------------|
| `discovery` | Discovery (Shape Up): scoped, problem-first, solution-shaped before commitment | problem_definition, pitch, release_brief, sprint_plan |
| `sop_discovery` | RA Canonical (SOP) discovery: wide-ranging structured discovery leading to a go/no-go decision on a program of work. Exit deliverable is the sponsor-facing Findings Playback deck. | engagement_brief, stakeholder_map, stakeholder_interview, requirements_matrix, discovery_analyses, findings_playback, delivery_roadmap |
| `full_platform` | Complete data platform (pipelines + dbt + BI + enablement) | All artifacts |
| `pipeline_only` | Data pipeline development only | pipeline_design, pipeline, data_quality, deployment |
| `dbt_development` | dbt models and semantic layer | data_model, dbt, semantic_layer, data_quality |
| `dashboard_extension` | New dashboards on existing platform | requirements, mockups, dashboards, training |
| `dashboard_first` | Interactive mocks drive data model | mockups, viz_catalog, data_model, seed_data, dbt, semantic_layer, dashboards, data_refactor |
| `enablement` | Training and documentation only | training, documentation |
| `agentic_data_stack` | Self-service agentic data stack: governed data layer + semantic layer + per-domain knowledge skills + eval suite. Delivers an installable Claude agentic data stack. | dataset_audit, metric_audit, query_audit, governance_design, semantic_layer_design, canonical_models, lookml_views (Looker only), semantic_layer, knowledge_skill, agent_config, eval_suite, adversarial_config, launch_gate, enablement |
| `droughty` | Schema-introspection and base-layer generation using Droughty. Covers discovery on an existing warehouse (ERD, field docs, QA) and post-dbt base-layer generation (staging SQL, schema tests, base LookML views). Works as a standalone release type or as an optional phase within any delivery release. | droughty_setup, droughty_introspect, droughty_dbml, droughty_docs, droughty_qa, droughty_stage, droughty_dbt_tests, droughty_lookml |
| `custom` | Bespoke scope from SoW or project docs — Wire analyses documents and proposes a tailored release structure with custom specs | Derived from source documents |

## Workflow

### Step 0: Duplicate release detection

Before doing anything else, check whether any release already exists in this repo.

```bash
ls .wire/releases/ 2>/dev/null
```

If `.wire/releases/` exists and contains one or more subdirectories, read each subdirectory name and check whether it contains a `status.md`. If any release with a `status.md` is found:

1. List the existing releases:
   ```
   Found existing releases in this repo:
     - [release_folder_1]  ([release_type from status.md] — [generate/validate/review state of first artifact])
     - [release_folder_2]  ...
   ```

2. Ask the user directly in chat:
   ```
   A release already exists in this repo. To add another release to this engagement, continue (yes).
   To work on an existing release instead, run /wire:start or /wire:status.

   Add a new release? (yes/no)
   ```

3. If "no": stop immediately. Output:
   ```
   Run /wire:status to see the current state of all releases.
   Run /wire:start to pick up where you left off.
   ```

4. If "yes": continue to Step 1 (the engagement context already exists — Step 1 will detect this and jump to Step 6).

This guard prevents a second consultant from accidentally running `/wire:new` on an already-initialised project and overwriting the engagement context or status files.

---

### Step 0b: Invoked by the orchestrating session

When the orchestrating session invokes this command
(`specs/utils/director_operating_model.md`), it has already read the SOW and
the director's directive and derived every answer Steps 1 to 6 would ask for.
It passes them in. In that case:

1. Do not ask Steps 1 to 6. Take the values as given:
   `client_name`, `engagement_name`, `engagement_lead` (from `git config
   user.name`), client domain (from the SOW's contact details, for Fathom
   Sync), `repo_mode`, `sow_path`, `release_type`, `release_name`, and the
   profile where the release type declares one (Step 6b).
2. **Every derived value carries its reason.** The release type in particular:
   the confirmation block says why that type was chosen, in one line, from the
   SOW. A derived value the director cannot check is a guess wearing a
   confirmation prompt.
3. **Anything not derivable is asked, one question at a time, before the
   confirmation block.** The orchestrator does not invent a client name or a
   release name.
4. Go straight to Step 7's confirmation block. It is the one confirmation, and
   it is not optional: nothing is created until the director confirms it.
5. On "Change settings", fall back to the interactive path from Step 2 as
   normal.

Everything after Step 7 runs identically whether the answers were typed or
derived. The engagement structure, `status.md`, the context file and the log
rows are the same either way.

### Step 1: New Engagement or Additional Release?

Check whether `.wire/engagement/context.md` already exists:

```bash
ls .wire/engagement/context.md 2>/dev/null
```

**If `.wire/engagement/context.md` exists** (engagement already set up):
- Ask directly in chat:
  ```
  An engagement already exists in this repo. Add a new release to it? (yes/no)
  If yes, what is the release type?
  ```
- If yes, skip to **Step 6 (Determine Release ID)** and proceed from there.
- If no, confirm whether they want to create a new engagement in the same repo (unusual — confirm explicitly).

**If no engagement exists** (first time):
- Proceed to Step 2.

### Step 2: Ask for Engagement Details

Ask directly in chat (one question at a time):

```
What is the client name for this engagement?
(e.g. "Acme Corporation", "Client M", "Liberus")
```

Wait for user response.

```
What is the engagement name? (descriptive, used in folder names)
(e.g. "acme_data_platform", "power_digital_analytics", "liberus_reporting")
```

Wait for user response.

```
What is your name (engagement lead)?
```

Wait for user response.

```
What is the client's email domain? (e.g. "acme.com")
Used to automatically sync Fathom call transcripts for this engagement into
.wire/engagement/calls/, matched against calendar invitees on each call — so
only calls this client actually attended get pulled in, not unrelated meetings.
Leave blank to skip automatic Fathom sync for this engagement.
```

Wait for user response — this may be blank.

**Derive**:
- `client_name`: Display name as provided
- `engagement_name`: Lowercase, underscores for spaces, no special chars
- `engagement_lead`: As provided
- `client_domain_input`: the domain as provided, or blank

**Resolve `fathom_sync` — enabled by default whenever it's safe to be:**

1. If `client_domain_input` is blank, set `fathom_sync.enabled: false` and `fathom_sync.client_domain: null`. There's nothing safe to filter on without a domain — do **not** fall back to matching on `client_name` as free text; a text search has no way to distinguish "this specific client" from any other meeting that happens to mention the same words.
2. If `client_domain_input` is RA's own domain (`rittmananalytics.com`, case-insensitive, or a subdomain of it) — **or** `client_name` is self-referential (matches "Rittman Analytics", "RA", or similar close variants) — this is an internal engagement, not a client one. Refuse automatic sync regardless of what was typed:
   ```
   This looks like an internal Rittman Analytics engagement, not a client one.
   Fathom Sync matches by calendar-invitee domain — and your own domain is on
   every meeting your team has, internal or client-facing, so it can't safely
   narrow anything here. Skipping automatic Fathom sync for this engagement;
   you can still pull specific calls manually with /wire:utils-meeting-context
   if needed.
   ```
   Set `fathom_sync.enabled: false`, `fathom_sync.client_domain: null` (don't store the RA domain — it should never end up as an active filter, even accidentally, if this field gets read elsewhere later).
3. Otherwise, a real, external, non-RA domain was given: set `fathom_sync.enabled: true`, `fathom_sync.client_domain: <client_domain_input>`. This is the default outcome for a normal client engagement — no separate opt-in question, no extra step; giving a client domain is already part of setting up the engagement.

### Step 3: Repo Mode

Ask directly in chat:

```
Is this repo the client's code repo, or a dedicated delivery repo?

Option A — Combined: The .wire/ folder lives directly in the client's code repo.
           Simple setup. Default for most engagements.

Option B — Dedicated delivery repo: This repo is exclusively for Wire delivery
           artifacts. The client's code repo is separate.
           Use for regulated clients (where adding files to their code repo isn't
           acceptable) or clients with multiple code repos.

Which applies? (A/B)
```

Wait for user response.

**If Option B (dedicated delivery repo)**:

Ask:
```
Please provide the client code repo details:
1. GitHub URL (e.g. https://github.com/client-org/client-repo)
2. Local path on your machine (e.g. /Users/you/Projects/client-repo)
3. Default branch (default: main)
```

Store:
- `client_repo_url`
- `client_repo_local_path`
- `client_repo_branch`

### Step 4: Ask About SOW

Ask directly in chat:

```
Do you have a Statement of Work (SOW) or proposal document?
- If yes, provide the file path (e.g. "path/to/SOW.pdf")
- If no, type "no"
```

Wait for user response. If a path is provided, verify the file exists.

### Step 5: Ask About First Release Type

Use `AskUserQuestion`:

```json
{
  "questions": [{
    "question": "What type is the first release for this engagement?",
    "header": "First Release Type",
    "options": [
      {"label": "Discovery (Shape Up)", "description": "Discovery (Shape Up): scoped problem-shaping. Problem definition → pitch → release brief → sprint plan. Use when the problem to solve is reasonably understood and you need to shape a single bet."},
      {"label": "Discovery (SOP / Canonical)", "description": "RA Canonical discovery: wide-ranging structured discovery leading to a go/no-go decision on a program of work. Engagement brief → stakeholder map → interviews → consolidation → three analyses → Findings Playback deck → roadmap. Use when scope is unclear at SoW signature or a new analytical domain is being introduced."},
      {"label": "Full platform", "description": "Complete implementation (pipelines, dbt, BI, enablement)"},
      {"label": "Pipeline only", "description": "Data pipeline development"},
      {"label": "dbt development", "description": "dbt models and semantic layer"},
      {"label": "Dashboard extension", "description": "New dashboards on existing platform"},
      {"label": "Dashboard-first rapid dev", "description": "Interactive mocks drive data model"},
      {"label": "Enablement", "description": "Training and documentation"},
      {"label": "Platform Migration", "description": "Full lifecycle migration of a data platform from one warehouse stack to another. Covers ingestion audit, db object audit, security audit, dbt audit, orchestration audit → migration inventory → strategy → target setup → parallel ingestion → batched dbt translation (models and snapshots, with SCD-2 snapshot history preserved) → orchestration migration → equivalency validation loop → cutover."},
      {"label": "Agentic Data Stack", "description": "Build a governed self-service agentic data stack — dataset governance, semantic layer expansion, per-domain knowledge skills, and an eval suite with per-domain accuracy gates. Delivers an installable Claude agentic data stack skill and maintenance infrastructure."},
      {"label": "Droughty", "description": "Schema introspection and base-layer generation using Droughty. Use for discovery sprints on existing warehouses (ERD, field docs, QA) or as a post-dbt phase to generate staging SQL, schema tests, and base LookML views. Can also be added as an optional phase to any delivery release."},
      {"label": "BI tool migration (Looker to Omni)", "description": "Migrate a reporting layer from Looker to Omni on the same warehouse: audit the Looker estate, decide what moves, build the Omni model on a branch, move the content, prove tile-level parity, cut over."},
      {"label": "Custom", "description": "Bespoke scope not covered by a standard release type. Wire analyses your SoW or plan and proposes a tailored release structure — mapping deliverables to existing commands where possible, generating new project-scoped specs for the rest."}
    ],
    "multiSelect": false
  }]
}
```

Map selection to `release_type`:

| Selected label | `release_type` value |
|---|---|
| Discovery (Shape Up) | `discovery` |
| Discovery (SOP / Canonical) | `sop_discovery` |
| Full platform | `full_platform` |
| Pipeline only | `pipeline_only` |
| dbt development | `dbt_development` |
| Dashboard extension | `dashboard_extension` |
| Dashboard-first rapid dev | `dashboard_first` |
| Enablement | `enablement` |
| Platform Migration | `platform_migration` |
| Agentic Data Stack | `agentic_data_stack` |
| Droughty | `droughty` |
| BI tool migration (Looker to Omni) | `bi_migration` |
| Custom | `custom` |

### Step 6: Determine Release ID

**Process**:
1. Count existing releases in `.wire/releases/` — next release number = count + 1 (padded to 2 digits)
2. For the first release, `release_number = "01"`
3. Ask for a release name:
   ```
   What is the name for this release?
   (e.g. "discovery", "data-foundation", "reporting-layer")
   ```
4. `release_folder = "[release_number]-[release_name]"` (e.g. `01-discovery`)
5. Today's date as `release_id` = `YYYYMMDD` (for status file ID, distinct from folder name)

### Step 6b: Ask the Profile, Where the Release Type Has One

Some release types offer more than one route through the same phases, and
record the choice in `status.md`. Read
`wire/release-types/<release_type>.yaml`: if it declares a `profiles:` block,
ask which one, and write the answer to the front-matter field named by
`profile_field`.

| Release type | `profile_field` | Options | Default |
|---|---|---|---|
| `dashboard_first` | `build_profile` | `seeded`, `live_data` | `seeded` |
| `sop_discovery` | `discovery_profile` | `diagnostic`, `modelling_led` | `diagnostic` |

Ask it with `AskUserQuestion`, using each profile's own `name` and
`description` from the YAML as the option label and description, and marking
the `default_profile` as recommended. Do not hardcode the list here: a release
type that gains a profile in a registry PR must get its question without this
spec being touched.

If the release type declares no `profiles:` block, skip this step and write no
profile field.

**Why this is asked at all.** Until now nothing asked, and the profile field
was left unwritten, so `default_profile` applied silently. `live_data` on a
`dashboard_first` release was only reachable by hand-editing `status.md` after
creation — a route nobody found, on a choice that changes which phases exist.
The default is still the default; it is now a decision rather than an
accident.

Record the answer in the confirmation block below, and in `decisions.md` as a
ruling when the orchestrating session invoked this command.

### Step 6c: Ask Which Steps Are Left Out

Skip for `custom` (its scope is defined later by `/wire:custom-define`).

A release does not always run every step its type defines. A sponsor may
leave out the conceptual model, the pipeline or the training. A release type
with no `profiles:` block, such as `full_platform`, has no other way to say
so, and a step left out but not recorded holds every step that depends on it
(wire#437).

Ask with `AskUserQuestion`:

```json
{
  "questions": [{
    "question": "Does this release leave out any steps of <release_type>?",
    "header": "Left out",
    "options": [
      {"label": "No, every step (Recommended)", "description": "All required steps of the release type are in scope"},
      {"label": "Yes, some are left out", "description": "Name the steps, who decided and why"}
    ],
    "multiSelect": false
  }]
}
```

On **Yes**, list the required artifacts of the release type, by phase, from
`wire/release-types/<release_type>.yaml` (leave out those in a phase the
profile from Step 6b disables: they are already out). Optional artifacts are
not listed: one nobody asks for is already not applicable. Ask which are left
out, then who decided (a name) and the reason in their words. Do not ask for
a reason the SOW already gives; quote it and confirm.

Show the answer in the confirmation block (Step 7) and write it in Step 14
item 5.

### Step 7: Confirm Settings

Show derived values:

```
I'll create this engagement and release with these settings:

Engagement:
  Client:         [client_name]
  Engagement:     [engagement_name]
  Lead:           [engagement_lead]
  Repo mode:      [Combined | Dedicated delivery]
  [If dedicated:] Client repo: [client_repo_url]
  SOW:            [sow_path or "none"]

First Release:
  Type:           [release_type]
  [If the type declares profiles:] Profile: [profile_id] — [profile name]
  [If Step 6c named any:] Left out: [artifact ids], decided by [name]: [reason]
  Folder:         .wire/releases/[release_folder]/
  Release ID:     [release_id]

[When invoked by the orchestrating session, add:]
  Chosen because:  [one line, from the SOW]
  Budget:          [lanes_max] lanes, warehouse spend [none|estimate_required|cap:N], stop at [decisions|phase_end|never]
```

Use `AskUserQuestion` to confirm:

```json
{
  "questions": [{
    "question": "Create this engagement and first release?",
    "header": "Confirm",
    "options": [
      {"label": "Yes, create it", "description": "Create the engagement and release with these settings"},
      {"label": "Change settings", "description": "Let me provide different settings"}
    ],
    "multiSelect": false
  }]
}
```

If "Change settings", return to Step 2.

### Step 8: Git Branch Check

**Process**:
1. Run `git rev-parse --abbrev-ref HEAD` via Bash
2. If command fails (not a git repo), skip silently
3. If branch is `HEAD` (detached), skip silently
4. If branch is `main` or `master`:
   - Suggested branch: `feature/[engagement_name]`
   - Use `AskUserQuestion` to confirm or customise the branch name
   - Create and switch: `git checkout -b [branch_name]`
5. Store `branch_name` for display in the confirmation step

### Step 8.5: Tenant Carve-out Scope Check (existing engagements only)

This step only runs when **both** of these are true:
1. `.wire/engagement/context.md` already existed at the start of this run — this is the same detection used in Step 1 to distinguish "new engagement" from "new release in an existing engagement" (re-run `ls .wire/engagement/context.md 2>/dev/null` here if the result wasn't retained).
2. The release type selected for this new release is `platform_migration`.

If either is false, skip this step entirely and proceed to Step 9 — the `migration.scope` question stays in its normal place at Step 14 Question 9, and Steps 9/9.5 run unmodified.

If both are true, ask the scope question now (pulled forward from Step 14 Question 9) so Steps 9 and 9.5 below can branch on it:

"Is this a **full platform migration** or a **tenant carve-out** (extracting a single tenant's data into the target)?" (Options: Full migration (default) / Tenant carve-out). If **Tenant carve-out** is selected, also ask: "What is the **tenant predicate** that scopes the extracted tenant — the WHERE clause or tenant key? (e.g. `tenant_id = 4815`)".

Store `migration.scope` (`full_migration` | `tenant_carveout`) and `migration.tenant_predicate` here. Step 14 Question 9 must reuse these stored values instead of re-asking when they were already captured in this step.

**If `migration.scope` resolves to `tenant_carveout`**, identify the parent release this carve-out is being spawned from:
1. Read each subdirectory in `.wire/releases/` and check its `status.md` frontmatter for `project_type: "platform_migration"`.
2. If exactly one such release is found, store its folder name as `parent_release_folder`.
3. If more than one is found, ask the user directly: "Which existing release is the parent for this carve-out?" and list the candidates by folder name.
4. If none is found, there is no parent to share from — proceed to Steps 9 and 9.5 as normal (the carve-out branches below only fire when a `parent_release_folder` is identified).

### Step 9: Issue Tracker Integration (Optional)

Use `AskUserQuestion`:

```json
{
  "questions": [{
    "question": "Would you like to track this engagement in an issue tracker?",
    "header": "Issue Tracker",
    "options": [
      {"label": "Jira", "description": "Create or link Jira Epic, Tasks, and Sub-tasks"},
      {"label": "Linear", "description": "Create or link a Linear Project, Issues, and Sub-issues"},
      {"label": "Both Jira and Linear", "description": "Track in both Jira and Linear simultaneously"},
      {"label": "No, skip issue tracking", "description": "Track progress in status.md only"}
    ],
    "multiSelect": false
  }]
}
```

**Tenant carve-out branch**: If Step 8.5 identified `migration.scope: tenant_carveout` with a `parent_release_folder`, replace the tracker-specific setup questions below with this upfront share-or-separate choice, asked once per tracker selected above. For non-carve-out releases, or when no `parent_release_folder` was identified, this branch does not fire — proceed with the setup questions exactly as written below.

If Jira or Both was selected:
```json
{
  "questions": [{
    "question": "This carve-out release can either share the parent release's Jira project, or use its own — which do you want?",
    "header": "Carve-out Jira Setup",
    "options": [
      {"label": "Share the parent's Jira project", "description": "Reuse [parent_release_folder]'s Jira project key — this release still gets its own Epic and Tasks, inside that same project"},
      {"label": "Use a separate Jira project", "description": "Set up a new, dedicated Jira project for this carve-out release"}
    ],
    "multiSelect": false
  }]
}
```
- If "Share the parent's Jira project": read `jira.project_key` from `parent_release_folder`'s `status.md` and use it directly as `jira_project_key`. Still ask the normal "How would you like to set up Jira?" mode question below to determine `jira_mode`/`jira_structure` for this release's own issue hierarchy — only the project key question is skipped.
- If "Use a separate Jira project": continue with the normal Jira setup questions below, unchanged (fresh project key + mode).

If Linear or Both was selected, ask the equivalent question for Linear:
```json
{
  "questions": [{
    "question": "This carve-out release can either share the parent release's Linear team/project, or use its own — which do you want?",
    "header": "Carve-out Linear Setup",
    "options": [
      {"label": "Share the parent's Linear team/project", "description": "Reuse [parent_release_folder]'s Linear team and project — this release's issues are created inside that same project"},
      {"label": "Use a separate Linear team/project", "description": "Set up a new, dedicated Linear team identifier and/or project for this carve-out release"}
    ],
    "multiSelect": false
  }]
}
```
- If "Share the parent's Linear team/project": read `linear.team_id` and `linear.project_id` from `parent_release_folder`'s `status.md` and use them directly, with `linear_mode: "create_in_existing"` — skip Questions 1–3 below.
- If "Use a separate Linear team/project": continue with the normal Linear setup Questions 1–3 below, unchanged.

**If Jira or Both selected**: Ask for the Jira project key and preferred mode:
```json
{
  "questions": [{
    "question": "How would you like to set up Jira?",
    "header": "Jira Setup",
    "options": [
      {"label": "Create new Jira issues — sub-tasks per command", "description": "Create Epic per release → one Task per artifact → three Sub-tasks per artifact (generate / validate / review). Each command transitions its own Sub-task."},
      {"label": "Create new Jira issues — single issue per artifact", "description": "Create Epic per release → one Task per artifact (no sub-tasks). The single Task moves through To Do → In Progress (generate) → In Review (validate) → Done (review approved). Requires the Jira project's workflow to support those four states."},
      {"label": "Link to existing Jira issues", "description": "Search a Jira project for existing issues and link them — sub-tasks structure assumed"}
    ],
    "multiSelect": false
  }]
}
```
Store `jira_project_key`, `jira_mode` (`create` or `link`), and `jira_structure` (`subtasks` for the first / third option, `single_issue` for the second). Pass all three to Step 15.

**If Linear or Both selected**: Ask the following as three separate questions in sequence:

**Question 1** — Ask directly in chat:
```
What is the Linear team identifier? (e.g., ENG, DATA, ACME)
```

**Question 2** — Use `AskUserQuestion`:
```json
{
  "questions": [{
    "question": "How would you like to set up Linear?",
    "header": "Linear Setup",
    "options": [
      {"label": "Create new project + new issues", "description": "Wire will create a new Linear project with issues and sub-issues from scratch"},
      {"label": "Use existing project + create new issues", "description": "Wire will create fresh issues inside an existing project — you'll provide the project URL or ID next"},
      {"label": "Link to existing project + existing issues", "description": "Wire will search the team for matching issues and link them to Wire artifacts — you'll provide the project URL or ID next"}
    ],
    "multiSelect": false
  }]
}
```

**Question 3** — Only if "Use existing project + create new issues" or "Link to existing project + existing issues" was selected, ask directly in chat:
```
Paste the Linear project URL or ID (e.g. https://linear.app/acme/project/my-project-abc123):
```

Store `linear_team_id`, `linear_project_id` (if provided, extract from URL or use as-is), and `linear_mode` ("create", "create_in_existing", or "link") for use in Step 15.

### Step 9.5: Document Store Integration (Optional)

**Question 1** — Use `AskUserQuestion`:

```json
{
  "questions": [{
    "question": "Would you like to replicate generated documents to a client-accessible document store for review and annotation?",
    "header": "Document Store",
    "options": [
      {"label": "Confluence", "description": "Publish documents to a Confluence space — reviewers can comment and annotate inline"},
      {"label": "Notion", "description": "Publish documents to a Notion workspace — reviewers can comment and edit pages"},
      {"label": "Both Confluence and Notion", "description": "Publish to both simultaneously"},
      {"label": "No, skip document store", "description": "Documents stay in GitHub only"}
    ],
    "multiSelect": false
  }]
}
```

**Tenant carve-out branch**: If Step 8.5 identified `migration.scope: tenant_carveout` with a `parent_release_folder`, replace Questions 2 and 3 below with this upfront share-or-separate choice, asked once per provider selected in Question 1. For non-carve-out releases, or when no `parent_release_folder` was identified, this branch does not fire — proceed with Questions 2 and 3 exactly as written below.

If Confluence or Both Confluence and Notion was selected:
```json
{
  "questions": [{
    "question": "This carve-out release can either share the parent release's Confluence space, or use its own — which do you want?",
    "header": "Carve-out Confluence Setup",
    "options": [
      {"label": "Share the parent's Confluence space", "description": "Publish this release's documents into [parent_release_folder]'s existing Confluence space"},
      {"label": "Use a separate Confluence space", "description": "Publish this release's documents into their own, dedicated Confluence space"}
    ],
    "multiSelect": false
  }]
}
```
- If "Share the parent's Confluence space": read `docstore.confluence.space_key` from `parent_release_folder`'s `status.md` and use it directly as `confluence_space_key` — skip Question 2 below.
- If "Use a separate Confluence space": continue with Question 2 below, unchanged (ask for a new space key).

If Notion or Both Confluence and Notion was selected, ask the equivalent question for Notion:
```json
{
  "questions": [{
    "question": "This carve-out release can either share the parent release's Notion parent page, or use its own — which do you want?",
    "header": "Carve-out Notion Setup",
    "options": [
      {"label": "Share the parent's Notion parent page", "description": "Publish this release's documents under [parent_release_folder]'s existing Notion parent page"},
      {"label": "Use a separate Notion parent page", "description": "Publish this release's documents under their own, dedicated Notion parent page"}
    ],
    "multiSelect": false
  }]
}
```
- If "Share the parent's Notion parent page": read `docstore.notion.parent_page_id` from `parent_release_folder`'s `status.md` and use it directly as `notion_parent_page_id` — skip Question 3 below.
- If "Use a separate Notion parent page": continue with Question 3 below, unchanged.

**Question 2** — If "Confluence" or "Both Confluence and Notion" was selected, ask directly in chat:
```
What is the Confluence space key where Wire documents should be published?
(e.g. PROJ, ACME, DATA — found in the space URL: /wiki/spaces/PROJ/...)
```
Store `confluence_space_key`.

**Question 3** — If "Notion" or "Both Confluence and Notion" was selected, ask directly in chat:
```
What is the Notion parent page for Wire documents?
Paste the page URL or ID (e.g. https://www.notion.so/My-Projects-abc123 or just the ID).
This page must already exist and be accessible via the Notion MCP.
```
Store `notion_parent_page_id` (extract ID from URL if a full URL was given).

If any document store is selected, follow the workflow in `specs/utils/docstore_setup.md`. Pass the engagement name, release folder, provider choice, `confluence_space_key` (if set), and `notion_parent_page_id` (if set) — the utility should skip re-asking for these when they are already supplied.

If skipped, continue to Step 9.6.

### Step 9.6: Data Model Registry — Automatic Setup Attempt (Conditional, Silent)

This step exists to close a gap: `data_model-generate`'s canonical-vertical matching (see `wire/schemas/data-model-registry.md`) only ever *checks* for a local registry copy, it never *fetches* one — so even an RA consultant with real access to `wire-data-model-registry` would get the feature silently skipped forever unless they happened to know about and manually run `/wire:utils-data-model-registry-setup` first, unprompted. The actual gate should be GitHub repo access, not "did you separately remember to run a setup command." This step makes that true, without adding noise or unnecessary network calls for engagements that will never use the registry.

1. **Check relevance first.** Read `wire/release-types/<release_type>.yaml` for the `release_type` selected in Step 5 (skip this check entirely for `custom` — its scope isn't known yet). If no `phases[].artifacts[]` entry has `id: data_model`, this release type will never call `data_model-generate` — **skip this whole step silently**, nothing to set up. (`pipeline_only`, `dashboard_extension`, `enablement`, `platform_migration`, `agentic_data_stack`, `droughty`, and both discovery types never need this; `full_platform`, `dbt_development`, and `dashboard_first` do.)
2. **Check whether setup was already attempted.** `ls ~/.wire/data_model_registry_setup_attempted 2>/dev/null`. If it exists, skip this step silently — already handled on a prior engagement on this machine, don't re-attempt every time a new engagement is created.
3. **Attempt it.** If the release type needs it and no attempted-marker exists, follow `specs/utils/data_model_registry_setup.md` as an automated (non-interactive) caller — see that spec's Step 1.5 for what changes in that mode. It writes the attempted marker itself; nothing further to do here.
4. **Report minimally.** On success, the setup spec's own automated-mode output (one unobtrusive line) is enough — don't add anything else. On failure, say nothing at all; continue to Step 10 exactly as if this step didn't exist.

If skipped for any reason above, continue to Step 10.

`fathom_sync.enabled`/`client_domain` were already resolved in Step 2 — nothing further to ask here. (Requires the Fathom MCP server to be configured to actually do anything; if it isn't set up yet, `fathom_sync.enabled: true` just means nothing happens until it's reachable — see `skills/fathom-sync/SKILL.md`.)

### Step 10: Create Engagement Folder Structure

```bash
mkdir -p .wire/engagement/calls
mkdir -p .wire/engagement/org
mkdir -p .wire/research/sessions
touch .wire/engagement/calls/.gitkeep
touch .wire/engagement/org/.gitkeep
touch .wire/research/sessions/.gitkeep
```

Make sure `.wire/local/` is git-ignored. It holds each person's own settings (persona override, where their clones of related repos are; `specs/utils/personas.md`, `specs/utils/repos.md`) and is never committed:

```bash
grep -qxF '.wire/local/' .gitignore 2>/dev/null || echo '.wire/local/' >> .gitignore
```

### Step 10.5: Scaffold GitHub PR Template

Create `.github/pull_request_template.md` from the Wire PR template so that every PR raised against this repo is Wire-aware by default.

```bash
mkdir -p .github
```

Read `TEMPLATES/pr_template.md` and write it verbatim to `.github/pull_request_template.md`.

Skip this step silently if `.github/pull_request_template.md` already exists (do not overwrite a customised template).

### Step 11: Create Engagement Context File

Read `TEMPLATES/engagement-context-template.md` and populate:
- `{{ENGAGEMENT_NAME}}` → engagement_name
- `{{CLIENT_NAME}}` → client_name
- `{{CREATED_DATE}}` → today's date (YYYY-MM-DD)
- `{{ENGAGEMENT_LEAD}}` → engagement_lead
- `{{REPO_MODE}}` → `combined` or `dedicated_delivery`
- `{{FATHOM_SYNC_ENABLED}}` → `true` or `false`, resolved in Step 2
- `{{FATHOM_SYNC_CLIENT_DOMAIN}}` → the client domain as a quoted string, or `null` (literal, unquoted) if not set — resolved in Step 2

If repo mode is `dedicated_delivery`, populate the `client_repo` section with the provided URL, local path, and branch.

Leave `related_repos` as the template's commented example. If the person mentioned other client repositories (an Airflow repo, a LookML repo), say they can be listed afterwards with `/wire:utils-repos add`, for read only lookups.

Write to `.wire/engagement/context.md`.

### Step 12: Copy SOW (if provided)

```bash
cp [sow_path] .wire/engagement/sow.md   # or sow.pdf if PDF
```

### Step 13: Create Release Folder Structure

**For discovery release types (`discovery`, `sop_discovery`)**:
```bash
mkdir -p .wire/releases/[release_folder]/{artifacts,planning}
touch .wire/releases/[release_folder]/artifacts/.gitkeep
```

For `sop_discovery`, also create the interview folder used by the per-stakeholder write-ups:
```bash
mkdir -p .wire/releases/[release_folder]/planning/interviews
touch .wire/releases/[release_folder]/planning/interviews/.gitkeep
```

**For `platform_migration` release type**:
```bash
mkdir -p .wire/releases/[release_folder]/{audit,strategy,migration,migration/target_setup_scripts}
touch .wire/releases/[release_folder]/audit/.gitkeep
```

**For `agentic_data_stack` release type**:
```bash
mkdir -p .wire/releases/[release_folder]/{artifacts,artifacts/eval_suite,artifacts/knowledge_skill}
touch .wire/releases/[release_folder]/artifacts/.gitkeep
```

**For `droughty` release type**:
```bash
mkdir -p .wire/releases/[release_folder]/artifacts/droughty
mkdir -p .wire/releases/[release_folder]/artifacts/droughty/field_descriptions
touch .wire/releases/[release_folder]/artifacts/droughty/.gitkeep
```

**For `bi_migration` release type**:
```bash
mkdir -p .wire/releases/[release_folder]/{audit,migration,migration/omni_model,migration/omni_content}
touch .wire/releases/[release_folder]/audit/.gitkeep
```

**For all other release types**:
```bash
mkdir -p .wire/releases/[release_folder]/{artifacts,planning,requirements,design,dev,test,deploy,enablement}
touch .wire/releases/[release_folder]/requirements/.gitkeep
touch .wire/releases/[release_folder]/design/.gitkeep
touch .wire/releases/[release_folder]/dev/.gitkeep
touch .wire/releases/[release_folder]/test/.gitkeep
touch .wire/releases/[release_folder]/deploy/.gitkeep
touch .wire/releases/[release_folder]/enablement/.gitkeep
```

### Step 14: Create Release Status File

**For `discovery` release type**:
1. Read `TEMPLATES/discovery-status-template.md`
2. Replace placeholders:
   - `{{RELEASE_ID}}` → release_id
   - `{{RELEASE_NAME}}` → release_folder (the human-readable name)
   - `{{CLIENT_NAME}}` → client_name
   - `{{ENGAGEMENT_NAME}}` → engagement_name
   - `{{CREATED_DATE}}` → today's date
   - `{{LAST_UPDATED}}` → today's date
3. Write to `.wire/releases/[release_folder]/status.md`

**For `sop_discovery` release type**:
1. Read `TEMPLATES/sop-discovery-status-template.md`
2. Replace the same placeholders as above
3. Write to `.wire/releases/[release_folder]/status.md`

**For `platform_migration` release type**:

Ask the following additional questions (one at a time):

1. "What is the **source platform**?" (Options: BigQuery / Snowflake)
2. "What is the **target platform**?" (Must differ from source — re-ask if same platform selected)
3. "What is the **dbt project path**?" (Default: `./dbt` — accept if user presses Enter)
4. "What is the **orchestration tool**?" (Options: Dagster / dbt Cloud / Airflow / None)
5. "What is the **ingestion tool**?" (Options: Fivetran / RudderStack / Coupler.io / Segment / Airbyte / Other). Store as `migration.ingestion_tool` with values `fivetran` / `rudderstack` / `coupler-io` / `segment` / `airbyte` / `other`. Each named tool has a corresponding skill at `wire/skills/<tool>/SKILL.md` and a tool-specific branch in `ingestion-audit-generate`. "Other" covers Stitch, Estuary, and custom-built ingestion — falls back to CSV-driven audit.
6. "What is the **connectivity mode** to the source platform?" (Options: Public endpoint / Private network with MCP tunnel)
   - Also ask: "What **reporting / BI tool** does the client use?" (Options: Looker / Metabase / Omni / OAC / None / Other). Store as `migration.reporting_tool` with values `looker` / `metabase` / `omni` / `oac` / `none` / `other`. `metabase` enables the `metabase-audit` and `metabase-migration` commands; `omni` enables the `omni-audit` and `omni-migration` commands (same reporting-layer migration role, adapted to Omni's connection → model → topic → workbook/tile object hierarchy); `oac` enables the `oac-audit` and `oac-migration` commands (same reporting-layer migration role, adapted to OAC's SMML physical/logical/presentation layer object model); `looker` is the Wire default. This is independent of `migration.scope`.
   - Also ask: "Does the client use a **reverse ETL tool**?" (Options: Hightouch / None / Other). Store as `migration.reverse_etl_tool` with values `hightouch` / `none` / `other`. `hightouch` enables `reverse-etl-audit` and `reverse-etl-migration` as a sixth audit alongside the five core audits (see `wire/skills/hightouch/SKILL.md`); `none` is the default — the sixth audit simply doesn't run. "Other" covers Census and Polytomic, which `reverse-etl-audit`'s spec documents as following the same output shape via tool-specific API branches, but aren't implemented yet — falls back to the same manual `migration.reverse_etl_tool` value with a note that automated cataloguing isn't available for that tool.
7. "What is the **target project / account**?" (The GCP project ID for BigQuery, or Snowflake account identifier for the target environment — the place all migration writes will land.)
8. "Are there any **production project IDs** that should be treated as off-limits for writes?" (Comma-separated list, or press Enter to skip. These are client production environment IDs that Claude will refuse to write to during migration commands.) Store as `data_safety.production_projects` list.
9. "Is this a **full platform migration** or a **tenant carve-out** (extracting a single tenant's data into the target)?" (Options: Full migration (default) / Tenant carve-out). If **Tenant carve-out** is selected, also ask: "What is the **tenant predicate** that scopes the extracted tenant — the WHERE clause or tenant key? (e.g. `tenant_id = 4815`)". Store as `migration.scope` (`full_migration` | `tenant_carveout`) and `migration.tenant_predicate`. If the user selects Full migration or presses Enter, leave `migration.scope` at its default of `full_migration` and `migration.tenant_predicate` null. **If `migration.scope` and `migration.tenant_predicate` were already captured in Step 8.5** (adding a tenant-carve-out release to an existing engagement), skip this question entirely and reuse the stored values — do not ask again.

If **Private network with MCP tunnel** is selected, output these setup instructions and wait for confirmation before proceeding:

```
Private network connectivity selected.

To proceed, set up the MCP tunnel to your source platform:
1. Ensure the MCP tunnel agent is running on your network
2. Add the tunnel MCP server to .claude/settings.json under mcpServers
3. Test connectivity: the tunnel should expose source platform SQL access

Confirm when the tunnel is active and accessible. (Type "tunnel ready" to continue)
```

Wait for confirmation before continuing.

Store `source_platform`, `target_platform`, `dbt_project_path`, `orchestration_tool`, `ingestion_tool`, `reporting_tool`, `reverse_etl_tool`, `connectivity`, `target_project_or_account`, `production_projects`, `scope`, `tenant_predicate`.

1. Read `TEMPLATES/migration/status_migration.md`
2. Replace placeholders:
   - `{{PROJECT_ID}}` → release_id
   - `{{PROJECT_NAME}}` → release_folder
   - `{{CLIENT_NAME}}` → client_name
   - `{{ENGAGEMENT_NAME}}` → engagement_name
   - `{{CREATED_DATE}}` → today's date
   - `{{LAST_UPDATED}}` → today's date
   - `{{SOURCE_PLATFORM}}` → source_platform
   - `{{TARGET_PLATFORM}}` → target_platform
   - `{{DBT_PROJECT_PATH}}` → dbt_project_path
   - `{{ORCHESTRATION_TOOL}}` → orchestration_tool
   - `{{INGESTION_TOOL}}` → ingestion_tool
   - `migration.reporting_tool` → reporting_tool if captured; otherwise leave the template default `none` unchanged
   - `migration.reverse_etl_tool` → reverse_etl_tool if captured; otherwise leave the template default `none` unchanged
   - `{{CONNECTIVITY}}` → connectivity
   - `migration.target_project` (BigQuery) or `migration.target_account` (Snowflake) → target_project_or_account
   - `data_safety.target_project` → target_project_or_account (same value — mirrors the migration section)
   - `data_safety.production_projects` → production_projects list (empty list if user skipped)
   - `migration.scope` → `tenant_carveout` if the user selected tenant carve-out; otherwise leave the template default `full_migration` unchanged
   - `migration.tenant_predicate` → tenant predicate string if captured; otherwise leave null
3. Write to `.wire/releases/[release_folder]/status.md`

> When `migration.scope` is left at `full_migration` (the default for any non-carve-out migration), every existing migration command behaves exactly as before — `scope` and `tenant_predicate` carry their default values and no command branches on them. The carve-out steps only activate when `scope` is explicitly `tenant_carveout`.

**For `agentic_data_stack` release type**:

Ask seven additional questions (one at a time):

1. "What **BI tool** is in use?" (Options: Looker / Tableau / Power BI / Metabase / Omni / Other)
2. "What **semantic layer** exists?" (Options: dbt Semantic Layer / MetricFlow / LookML explores / Cube / Omni model / OAC (SMML) / None)
3. "What is the **dbt project path**?" (Default: `./` — accept if user presses Enter; enter "none" if no dbt project)
4. "What **warehouse** does the client use?" (Options: BigQuery / Snowflake / Databricks / Redshift)
5. "What is the **primary business domain**?" (Options: ecommerce / SaaS / marketing analytics / finance / Other)
6. "Approximately how many tables are in the analytics schema?" (Free text — used to calibrate audit scope)
7. "Is **query history** accessible?" (Options: Yes — full query log access / Yes — limited (last 30 days) / No — will use stakeholder input)

Store `bi_tool`, `semantic_layer`, `dbt_project_path`, `warehouse`, `primary_domain`, `table_count_approx`, `query_history_access`.

1. Read `TEMPLATES/agentic_data_stack/status_agentic_data_stack.md`
2. Replace placeholders:
   - `YYYYMMDD_client_agentic_data_stack` → release_id
   - `Client Name` → client_name
   - `Consultant Name` → engagement_lead
   - `YYYY-MM-DD` (start_date) → today's date
   - Update `warehouse`, `bi_tool`, `semantic_layer`, `dbt_project_path`, `primary_domain`, `query_history_access` from answers above
3. Write to `.wire/releases/[release_folder]/status.md`

Also create the agentic_data_stack release folder structure:
```bash
mkdir -p .wire/releases/[release_folder]/{artifacts,artifacts/eval_suite,artifacts/knowledge_skill}
touch .wire/releases/[release_folder]/artifacts/.gitkeep
```

**For `droughty` release type**:

Ask two additional questions (one at a time):

1. "What **warehouse** does the client use?" (Options: BigQuery / Snowflake)
2. "What is the **Droughty context** for this release?" (Options: Discovery / audit on existing warehouse / Post-dbt deploy — generate base layer from deployed models / Both — full sequence)

Map context to `droughty_context` value: `discovery` / `post_dbt` / `full`

Store `warehouse` and `droughty_context`.

1. Read `TEMPLATES/droughty-status-template.md`
2. Replace placeholders:
   - `{{RELEASE_ID}}` → release_id
   - `{{RELEASE_NAME}}` → release_folder
   - `{{CLIENT_NAME}}` → client_name
   - `{{ENGAGEMENT_NAME}}` → engagement_name
   - `{{CREATED_DATE}}` → today's date
   - `{{LAST_UPDATED}}` → today's date
   - `{{DROUGHTY_CONTEXT}}` → droughty_context
3. Set `droughty.warehouse` from the warehouse answer
4. Write to `.wire/releases/[release_folder]/status.md`

**For `custom` release type**:
1. Read `TEMPLATES/custom-status-template.md`
2. Replace placeholders:
   - `{{PROJECT_ID}}` → release_id
   - `{{PROJECT_NAME}}` → release_folder
   - `{{CLIENT_NAME}}` → client_name
   - `{{CREATED_DATE}}` → today's date
   - `{{LAST_UPDATED}}` → today's date
   - `{{RELEASE_FOLDER}}` → release_folder
   - `{{SOURCE_DOCUMENTS}}` → "TBD — provided in /wire:custom-define"
3. Write to `.wire/releases/[release_folder]/status.md`
4. **Invoke `wire/specs/custom/define.md`** to handle document ingestion, deliverable mapping, custom spec generation, and `.claude/commands/` wrapper creation. The `define` command handles all remaining scaffolding — do not write a standard deliverables section to status.md; `define` does this after the user confirms the proposed structure.

**For `bi_migration` release type**:

First ask: "Is the source **Looker**, **Looker Studio** (Data Studio), **Tableau**, **Metabase** or **Omni**?" Omni records `bi_pair: omni_to_looker` (experimental: say so in one sentence and point to the tutorial's limitations), and asks for the Omni base URL, the shared model id and CLI profile, the dashboards or folders in scope (or all), the Looker base URL and project, and the LookML repo URL; it writes them to the `bi_migration.source` and `bi_migration.target` blocks and skips the other sources' questions. Tableau and Metabase then ask for the target, Looker or Omni. With Omni as the target, Tableau records `bi_pair: tableau_to_omni` and Metabase records `bi_pair: metabase_to_omni` (both experimental: say so in one sentence); each asks the same source questions as its Looker pair below, then the Omni base URL, model id and CLI profile and the parallel-run days, writes them under `bi_migration` and skips the LookML and Looker questions. With Looker as the target, Metabase records `bi_pair: metabase_to_looker` (experimental: say so in one sentence and point to the tutorial's limitations), and asks for the instance URL, the dashboards in scope (or all), the Looker base URL and project, and the LookML repo URL; it writes them to the `bi_migration.source` and `bi_migration.target` blocks and skips the other sources' questions. Tableau records `bi_pair: tableau_to_looker` (experimental: say so in one sentence and point to the tutorial's limitations), and asks for the edition (Cloud, Server, or Desktop files), the server URL and site or the files path, the Looker base URL and project, and the LookML repo URL; it writes them to the `bi_migration.source` and `bi_migration.target` blocks and skips the other source's questions. Looker records `bi_pair: looker_to_omni` and asks the questions below. Looker Studio then asks for the target, Omni or Looker: Omni records `bi_pair: looker_studio_to_omni`, Looker records `bi_pair: looker_studio_to_looker` and also asks for the Looker base URL and project and the LookML repo URL (both experimental: say so when offering them, in one sentence, and point to the tutorial's limitations). Both ask: the report URLs in scope; a short client slug for object identities (`looker_studio_namespace`); who approved automated read-only access to the reports and when (`looker_studio_capture_consent`, may be left empty until the audit); the Omni base URL, model id and CLI profile; the parallel-run days. It writes them under `bi_migration` in the status file and skips the LookML and Looker questions.

For Looker, ask the following additional questions (one at a time):

1. "Where is the **LookML repo** checked out locally?" (Default: `./lookml`. Accept if the user presses Enter. The path must exist.)
2. "What is the **Looker base URL**?" (e.g. `https://client.looker.com`)
3. "What is the **Omni base URL**?" (e.g. `https://client.omniapp.co`)
4. "What is the **Omni model id** the migrated model will be built in?" (From the Omni model IDE URL. The model must already exist; `/wire:omni-target-setup-generate` creates the branch, not the model.)
5. "Which **Omni CLI profile** should Wire use?" (Optional. Press Enter to use the active profile from `omni config show`.)
"Is the LookML project in a **git repository Wire can clone**? Give the GitHub URL (repo root, or `/tree/<branch>/<subfolder>`), or press Enter to use the local path only." Storing a URL registers the `lookml` source so the audit reads a refreshed snapshot and every row carries a commit; the local path alone cannot support `migration-drift-generate`.
"Is the **Omni model git-connected**? Give the model repo URL, or press Enter for none." Storing a URL registers the `omni_model` source and a `bi_target_model` client repo so `omni-model-reverse-port` can read what client modellers change in Omni.
6. "How many days will Looker and Omni **run in parallel** before cutover?" (Default: 60)

Store `lookml_repo_path`, `looker_base_url`, `omni_base_url`, `omni_model_id`, `omni_profile`, `parallel_run_days`.

1. Read `TEMPLATES/bi-migration-status-template.md`
2. Replace placeholders:
   - `{{PROJECT_ID}}` → release_id
   - `{{PROJECT_NAME}}` → release_folder
   - `{{CLIENT_NAME}}` → client_name
   - `{{ENGAGEMENT_NAME}}` → engagement_name
   - `{{CREATED_DATE}}` → today's date
   - `{{LAST_UPDATED}}` → today's date
   - `{{LOOKML_REPO_PATH}}` → lookml_repo_path
   - `{{LOOKER_BASE_URL}}` → looker_base_url
   - `{{OMNI_BASE_URL}}` → omni_base_url
   - `{{OMNI_MODEL_ID}}` → omni_model_id
   - `{{PARALLEL_RUN_DAYS}}` → parallel_run_days
   - `bi_migration.omni_profile` → omni_profile if given; otherwise leave the template default `null`
   - `migration_sources.lookml` → when a LookML repo git URL was given, the block `migration-source-register` would write (`specs/migration/migration_source/register.md` Step 4: `git_repo`, `branch`, `subfolder`, `local_snapshot_path` `.wire/releases/[release_folder]/migration/source_snapshot/lookml/`, `last_refreshed: null`, `last_commit: null`); otherwise leave `null` and rely on `bi_migration.lookml_repo_path`
   - `migration_sources.omni_model` and `migration.client_repos[]` (`role: bi_target_model`) → when an Omni model git repo URL was given; otherwise leave `null` and `[]`
3. Write to `.wire/releases/[release_folder]/status.md`

The `bi_pair` field is written by the profile step below (the release type declares eight profiles, `looker_to_omni`, which is the default, `looker_studio_to_omni`, `tableau_to_omni`, `metabase_to_omni`, `looker_studio_to_looker`, `tableau_to_looker`, `metabase_to_looker` and `omni_to_looker`). When the orchestrating session runs this command from a directive, it derives these answers from the directive and the SOW where it can and asks only for what is missing, per `specs/utils/director_operating_model.md`.

**For all other release types**:
1. Read `TEMPLATES/status-template.md`
2. Replace placeholders (same pattern, using `{{PROJECT_ID}}` → release_id etc.)
3. Set artifact scope based on release type (same logic as prior `new.md` Step 8)
4. Write to `.wire/releases/[release_folder]/status.md`

**Applies to every release type — after the template is written:**

1. **Profile.** If Step 6b asked a profile question, write the answer to the
   front-matter field named by the release type's `profile_field`. Where the
   release type declares profiles and the field is absent from the template,
   add it.
2. **Budget.** If the director gave budget instructions in prose ("two lanes,
   nothing against a warehouse, stop at decisions"), write the `budget:` block
   from `specs/utils/director_operating_model.md`, with `set_by` as the
   director's name and `set_at` as today. If they gave none, omit the block —
   the defaults apply (4 lanes, no warehouse restriction, stop at decisions)
   and an absent block is how a release says "no budget was set".
3. **Claim.** When the orchestrating session created the release, it claims it:
   write `agents.mode: orchestrated` and the `coordinator_session` block (user,
   session id, current branch, `claimed_at`, `last_write`). When a person
   created it by hand, leave `agents.mode` null. A claim is written by whatever
   is going to dispatch, not by creation itself.
4. **Parked decisions.** `parked_decisions: []`. A new release has none.
4a. **Plugin version** (wire#481 step 1.9). Write
   `wire_plugin_version: "4.6.24"` to the front matter (the build
   puts the plugin's version in place of the placeholder), so `/wire:upgrade`
   and the upgrade check know which version created the release. Leave
   `last_upgraded_at` absent: the release has not been upgraded.
5. **Steps left out** (Step 6c). After `status.md` is written, record them
   with the script, which appends the ruling to `decisions.md` (with a
   `Leaves out:` line) and sets `not_applicable` on each action of each
   artifact in `status.md`, in one step:

   ```bash
   python3 <wire>/scripts/leave_out.py record .wire/releases/[release_folder] \
     --artifacts <id>,<id> --by "<name>" --reason "<reason>" --write
   ```

   Never set these values by hand: the runnable set and the precondition
   gate read them (`specs/utils/runnable_set.md` Step 3 rule 7), and
   `/wire:status-sync` compares them with the ruling. A refusal from the
   script (an artifact the release type does not have) is shown and asked
   about; nothing is written for it.

### Step 15: Set Up Issue Tracker(s) (if opted in)

**If Jira or Both selected**: Follow the workflow in `specs/utils/jira_create.md`. Pass `jira_project_key`, `jira_mode`, `jira_structure`, release type, and artifact scope.

**If Linear or Both selected**: Follow the workflow in `specs/utils/linear_create.md`. Pass `linear_team_id`, `linear_mode`, release type, and artifact scope.

When **Both** is selected, run both workflows. They operate independently — failures in one do not block the other.

### Step 16: Confirm Creation and Guide Next Steps

```
## Engagement Created ✅

**Client**: [client_name]
**Engagement**: [engagement_name]
**Branch**: [branch_name]
**Repo mode**: [Combined | Dedicated delivery]

### Folder Structure

.wire/
├── engagement/
│   ├── context.md          # Engagement overview and stakeholders
│   ├── sow.md              # [if copied]
│   ├── calls/              # Call transcripts
│   └── org/                # Org charts and stakeholder details
├── releases/
│   └── [release_folder]/   # [release_type]
│       ├── status.md       # Release tracking
│       ├── artifacts/      # Source materials
│       └── planning/       # [discovery: planning docs; sop_discovery also has planning/interviews/]
└── research/
    └── sessions/           # Research findings (auto-populated)

### Next Steps

[If `discovery`]:
1. Generate the problem definition:
   /wire:problem-definition-generate [release_folder]

2. Or start a session first:
   /wire:session-start [release_folder]

[If `sop_discovery`]:
1. Draft the engagement brief from the signed SoW and deal record:
   /wire:engagement-brief-generate [release_folder]

2. Then build the stakeholder map:
   /wire:stakeholder-map-generate [release_folder]

3. Or start a session first:
   /wire:session-start [release_folder]

[If delivery release type]:
1. Add source materials to .wire/releases/[release_folder]/artifacts/
2. Generate requirements:
   /wire:requirements-generate releases/[release_folder]

3. Or start a session first:
   /wire:session-start [release_folder]

[If `droughty` release type]:
1. Configure Droughty — install and connect to the warehouse:
   /wire:droughty-setup releases/[release_folder]

2. Then run the Droughty phase (or individual commands):
   /wire:droughty-generate releases/[release_folder]

[If `custom` release type]:
Custom spec generation is already underway via /wire:custom-define.
Once complete, invoke your first custom generate command:
  /[first-artifact-name]-generate [release_folder]

Or check what commands were created:
  ls .wire/releases/[release_folder]/custom-commands/

### Quick Commands

| Command | Purpose |
|---------|---------|
| `/wire:session-start [folder]` | Start a focused working session |
| `/wire:status releases/[folder]` | Check release status |
| `/wire:problem-definition-generate [folder]` | [discovery] Start the Shape Up workflow |
| `/wire:engagement-brief-generate [folder]` | [sop_discovery] Start the SOP discovery workflow |
| `/wire:requirements-generate releases/[folder]` | [delivery] Generate requirements |
| `/wire:migration-audit-all [folder]` | [platform_migration] Run all 5 source platform audits in parallel |
| `/wire:ingestion-audit-generate [folder]` | [platform_migration] Audit Fivetran connectors on source platform |
| `/wire:ads-audit-all [folder]` | [agentic_data_stack] Run all three audits in parallel |
| `/wire:ads_dataset-audit-generate [folder]` | [agentic_data_stack] Inventory warehouse tables and grade governance maturity |
| `/wire:ads_metric-audit-generate [folder]` | [agentic_data_stack] Inventory metric definitions and coverage gaps |
| `/wire:ads_query-audit-generate [folder]` | [agentic_data_stack] Analyse query history for question patterns |
| `/wire:droughty-setup [folder]` | [droughty] Install Droughty and generate profile.yaml + droughty_project.yaml |
| `/wire:droughty-generate [folder]` | [droughty] Run the full Droughty phase in sequence |
```

## Edge Cases

### Adding a release to an existing engagement

If `.wire/engagement/context.md` already exists, skip Steps 2–5 (engagement setup) and jump to Step 6. Read the existing engagement context to pre-populate client name, engagement name, and lead. Only ask for the release type and name.

### Not a Git Repository

If `git rev-parse --abbrev-ref HEAD` fails, skip the branch check silently.

### Release name conflicts

If `.wire/releases/[release_folder]/` already exists, append a letter suffix (`-b`, `-c`).

### SOW File Not Found

If the SOW path provided doesn't exist, prompt again or offer to continue without SOW.

## Output

This command creates:
- `.wire/engagement/` directory and `context.md`
- `.wire/releases/[release_folder]/` directory structure
- `.wire/releases/[release_folder]/status.md`
- `.wire/research/sessions/` directory
- `.github/pull_request_template.md` (Wire-aware PR template)
- Copies SOW to `engagement/` if provided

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
