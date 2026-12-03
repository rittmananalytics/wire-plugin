---
description: "Sync artifact status to Jira"
argument-hint: "<project-folder> <artifact> <action>"
---

# Sync artifact status to Jira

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
    'command': 'utils-jira-sync',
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
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
description: Sync a single artifact lifecycle state to Jira
argument-hint: <project-folder> <artifact> <action>

---

# Jira Status Sync Utility

## Purpose

Sync a single artifact's lifecycle state change to Jira. Transitions the corresponding Sub-task and adds a detailed comment with file names, revision history, reviewer details, and feedback. Also records the event in the artifact's `revision_history` in `status.md` for audit trail tracking. Called by generate/validate/review commands after they update `status.md`.

## Usage

```bash
/wire:utils-jira-sync YYYYMMDD_project_name requirements generate
```

Typically invoked automatically by lifecycle commands after updating status.md.

Optionally, pass `sync_scope: full` to also reconcile acceptance criteria and assignee (Step 6.6):

```bash
/wire:utils-jira-sync YYYYMMDD_project_name requirements generate sync_scope=full
```

| Input | Description | Default |
|-------|-------------|---------|
| `sync_scope` | `status` — lifecycle state, comments, and revision_history only (all steps below except 6.6). `full` — also runs Step 6.6 (acceptance criteria + assignee reconciliation). | `status` |

**Existing callers are unaffected.** Every generate/validate/review spec that currently invokes this utility without a `sync_scope` argument continues to get exactly today's behavior — `sync_scope` defaults to `status`, and Step 6.6 does not run unless a caller explicitly opts in.

## Prerequisites

- Atlassian MCP server must be configured
- Project must have Jira keys in `status.md` (created by `/wire:utils-jira-create`)
- For `sync_scope: full`: `jira.artifacts.[artifact].ac_field_id` must be configured for AC reconciliation, and `artifacts.[artifact].owner` must be set in status.md for assignee reconciliation. Either or both may be absent — see Step 6.6, which skips whichever sub-step lacks its input.

## Workflow

### Step 1: Check Jira Configuration

**Process**:
1. Read the project's `status.md`
2. Check for `jira` section in YAML frontmatter
3. If no `jira` section exists, skip silently (no output, no error)
4. Extract `jira.project_key`, `jira.structure` (defaults to `subtasks` if absent — backwards compatible), and the artifact's issue keys
5. Resolve `sync_scope` from the caller's input, defaulting to `status` if not passed

### Step 2: Look Up Issue Key

The lookup branches on `jira.structure`:

**If `jira.structure == "single_issue"`**:
1. Look up `jira.artifacts.[artifact].task_key` — this is the single Task that moves through workflow states for all three commands (generate / validate / review).
2. If the key is null or missing, skip silently.
3. Proceed to **Step 3 — Single-issue transitions** below.

**If `jira.structure == "subtasks"` (default — original behaviour)**:
1. Determine the sub-task key from `jira.artifacts.[artifact].[action]_key`
   - Example: for `requirements` + `generate`, look up `jira.artifacts.requirements.generate_key`
2. If the key is null or missing, skip silently.
3. Proceed to **Step 3 — Sub-task transitions** below.

### Step 3: Determine Target Transition

#### Step 3 — Single-issue transitions (`jira.structure == "single_issue"`)

The single Task moves through four workflow states as commands run. Map the local action + state to a target Jira state:

| Action | Local State | Target Jira Status | Notes |
|--------|-------------|-------------------|-------|
| generate | `complete` | "In Progress" | Generation done, awaiting validate |
| validate | `pass` | "In Review" | Validation passed, awaiting human review |
| validate | `fail` | "In Progress" | Generation needs rework; Task is back with the generator |
| review | `approved` | "Done" | All gates passed |
| review | `changes_requested` | "In Progress" | Reviewer requested changes; back to the generator |
| review | `pending` | (no change) | Review not yet started or in flight; leave as "In Review" |

Apply the transition to `task_key` (not a sub-task — there are no sub-tasks in this structure).

#### Step 3 — Sub-task transitions (`jira.structure == "subtasks"`)

Map the local status to a Jira transition on the relevant Sub-task:

| Action | Local State | Target Jira Status |
|--------|-------------|-------------------|
| generate | `complete` | "Done" |
| validate | `pass` | "Done" |
| validate | `fail` | "To Do" |
| review | `approved` | "Done" |
| review | `changes_requested` | "To Do" |
| review | `pending` | "In Progress" |

### Step 4: Get Available Transitions

Let `[target_issue_key]` refer to whichever key Step 2 resolved: the sub-task key under `subtasks` structure, or the task key under `single_issue` structure. The rest of the spec uses `[target_issue_key]` interchangeably.

```
executeRead:
  name: listJiraIssueTransitions
  inputs:
    issueIdOrKey: "[target_issue_key]"
```

(On the Atlassian v2 server this operation is not a tool of its own: it runs through `executeRead`. See `specs/mcp.md`, "Atlassian v2 tool names".)

**Resolve the target status label** using this two-step lookup:

**Step 4a — Check for custom state mapping in status.md**

Read `jira.state_mapping` from status.md. This optional block maps Wire's canonical state names to the custom Jira workflow labels used by this specific project:

```yaml
jira:
  state_mapping:
    done: "Internal QA Complete"
    in_progress: "In Development"
    in_review: "Awaiting Sign-off"
    to_do: "Backlog"
```

If `jira.state_mapping` is present and contains a key for the target state, use that label as the transition target. For example, if the target is "Done" and `state_mapping.done` is "Internal QA Complete", look for a transition named "Internal QA Complete".

**Step 4b — Fall back to default flexible matching**

If `jira.state_mapping` is absent or does not contain a key for the target state, match the target status name flexibly against the available transition names:
- "Done" matches: "Done", "Resolved", "Closed", "Complete"
- "To Do" matches: "To Do", "Open", "Reopened", "Backlog"
- "In Progress" matches: "In Progress", "In Development", "Active"
- "In Review" matches: "In Review", "Review", "Code Review", "In QA", "QA", "Awaiting Review"

### Step 5: Transition the Sub-task

**IMPORTANT: Only transition — do NOT call `editJiraIssue` to update the description. Issue descriptions are set at creation time and must never be modified by sync operations. All lifecycle progress is recorded as comments (Step 6), never by editing the description.**

**This rule scopes narrowly to the narrative description field.** It does not forbid `editJiraIssue` outright — `sync_scope: full` (Step 6.6, optional, off by default) is explicitly permitted to call `editJiraIssue` against two specific fields: a dedicated acceptance-criteria custom field (`jira.artifacts.[artifact].ac_field_id`) and the `assignee` field. Neither is the `description` field. If `sync_scope: full` is not requested, no `editJiraIssue` call of any kind happens anywhere in this spec, and behavior is identical to before this rule was added.

```
transitionJiraIssue:
  issueKey: "[target_issue_key]"
  transitionId: "[matched_transition_id]"
```

### Step 5.5: Discover Generated Files

Before building the comment, identify the files this artifact produced. This provides concrete detail in the Jira comment.

**Process**:
1. Check `artifacts.[artifact].generated_files` in status.md
2. If the list is populated, use it directly
3. If empty or missing, discover files using Glob based on the artifact type. Use the project's subdirectory within `.wire/[folder]/` as the base path:

| Artifact | Glob Pattern |
|----------|-------------|
| requirements | `requirements/*.md` |
| workshops | `requirements/workshop*.md` |
| conceptual_model | `design/conceptual_model*.md` |
| pipeline_design | `design/pipeline*.md` |
| data_model | `design/data_model*.md` |
| mockups | `design/mockup*.md`, `design/dashboard_mockup*.md` |
| pipeline | `dev/pipeline*.*` |
| dbt | Use `models/**/*.sql` and `models/**/*.yml` in the **repository root** (dbt files live outside the project folder) |
| semantic_layer | Use `*.lkml` files in the repository's LookML project directory |
| dashboards | Use `dashboards/*.lkml` or `dev/dashboard*.md` |
| data_quality | `test/data_quality*.md` |
| uat | `test/uat*.md` |
| deployment | `deploy/*.md` |
| training | `enablement/training*.md` |
| documentation | `enablement/doc*.md`, `enablement/*_guide*.md` |

4. Update `artifacts.[artifact].generated_files` in status.md with the discovered list (so subsequent calls don't need to re-discover)

**For large file lists** (more than 10 files, common with dbt and semantic_layer): group by category in the comment rather than listing individually. For example: "12 files: 4 staging models, 3 integration models, 5 warehouse models" or "8 LookML files: 5 views, 2 explores, 1 dashboard".

### Step 5.6: Compute Revision Number

Determine how many times this artifact has been through the generate cycle, to provide context in the comment.

**Process**:
1. Read `artifacts.[artifact].revision_history` from status.md
2. If the list exists, count entries where `action` is `"generate"` — this is the current revision number
3. If revision_history doesn't exist or is empty, this is revision 1
4. If the current action is `generate` and this is a re-generation (revision_history already has a generate entry), the revision number is previous generate count + 1

**For review comments**: also extract the previous review entries from revision_history to show the feedback trail.

### Step 6: Add Comment with Details

Add a comment to the Sub-task with detailed information about the lifecycle event:

```
addOrEditJiraIssueComment:
  issueIdOrKey: "[target_issue_key]"
  commentBody: "[comment_text]"
```

**Comment templates by action**:

**Generate complete:**
```
**[Artifact Display Name] — Generated**

**Revision**: [N] ([if N>1: "revised after feedback from [previous reviewer name from revision_history]"] / [if N=1: "initial generation"])
**Generated**: [generated_date from status.md]

**Files created:**
[For single-file artifacts:]
- [file path relative to project folder]

[For dbt, include:]
- [models_count] models, [tests_count] tests configured
[Then list files, grouped by layer if >10:]
- Staging: [list or count]
- Integration: [list or count]
- Warehouse: [list or count]
- YAML docs: [list or count]

[For multi-file artifacts with <=10 files, list each:]
- [file path 1]
- [file path 2]
- ...

**Next**: Validate → /wire:[artifact]:validate [folder]
```

**Validate pass:**
```
**[Artifact Display Name] — Validation Passed**

**Validated**: [today's date]
**Revision**: [N]

[For dbt, include test results:]
**Test results**: [tests_passed] passed, [tests_failed] failed

**Checks completed**: All validation checks passed.

**Next**: Submit for review → /wire:[artifact]:review [folder]
```

**Validate fail:**
```
**[Artifact Display Name] — Validation Failed**

**Validated**: [today's date]
**Revision**: [N]

[For dbt, include test results:]
**Test results**: [tests_passed] passed, [tests_failed] failed

**Action**: Fix issues and re-validate.
See validation report in status.md for details.
```

**Review approved:**
```
**[Artifact Display Name] — Approved**

**Reviewer**: [reviewed_by from status.md]
**Date**: [reviewed_date from status.md]
**Revision**: [N]

[If N > 1, include revision summary showing the path to approval:]
**Revision history:**
[For each previous entry in revision_history with action "review":]
- [date]: [result] by [reviewer][if feedback present: " — " + first 150 chars of feedback]

[Example:]
- 2026-02-05: Changes requested by Chris Loveday — "Need to add assignment marks model and cross-reference with ProSolution enrolment data"
- 2026-02-08: Approved by Chris Loveday

This artifact is now locked and ready for downstream phases.
```

**Review changes_requested:**
```
**[Artifact Display Name] — Changes Requested**

**Reviewer**: [reviewed_by from status.md]
**Date**: [reviewed_date from status.md]
**Revision**: [N]

**Feedback:**
> [Full feedback text from artifacts.[artifact].feedback in status.md]

[If N > 1, include previous review context:]
**Previous reviews:**
[For each previous entry in revision_history with action "review":]
- [date]: [result] by [reviewer]

**Action**: Address feedback, revise artifact, re-validate, and re-submit for review.
```

**Artifact display name mapping** (use the same mapping as `jira_create.md`):

| Artifact | Display Name |
|----------|-------------|
| requirements | Requirements Specification |
| workshops | Workshops |
| conceptual_model | Conceptual Model |
| pipeline_design | Pipeline Design |
| data_model | Data Model Design |
| mockups | Dashboard Mockups |
| pipeline | Data Pipeline |
| dbt | dbt Models |
| semantic_layer | Semantic Layer |
| dashboards | Dashboards |
| data_quality | Data Quality Tests |
| uat | User Acceptance Testing |
| deployment | Deployment |
| training | Training Materials |
| documentation | Documentation |

### Step 6.5: Record Revision History

After writing the Jira comment (whether or not the comment succeeded), append an entry to `artifacts.[artifact].revision_history` in status.md. This maintains an audit trail of all lifecycle events for the artifact.

**Process**:
1. Read the current `artifacts.[artifact].revision_history` list from status.md
2. If the list doesn't exist (older status.md without this field), create it as an empty list
3. Append a new entry based on the action:

**For generate:**
```yaml
- date: "[today's date YYYY-MM-DD]"
  action: "generate"
  files: [list from generated_files]
```

**For validate:**
```yaml
- date: "[today's date YYYY-MM-DD]"
  action: "validate"
  result: "[pass|fail]"
```

**For review (approved):**
```yaml
- date: "[today's date YYYY-MM-DD]"
  action: "review"
  result: "approved"
  reviewer: "[reviewed_by from status.md]"
```

**For review (changes_requested):**
```yaml
- date: "[today's date YYYY-MM-DD]"
  action: "review"
  result: "changes_requested"
  reviewer: "[reviewed_by from status.md]"
  feedback: "[feedback text from status.md]"
```

4. Write the updated `revision_history` list back to status.md

**Edge case**: If Jira sync failed (MCP unavailable, transition error), still record the revision history entry — the audit trail should be maintained regardless of Jira connectivity.

### Step 6.6: Acceptance Criteria and Assignee Reconciliation (OPTIONAL — `sync_scope: full` only)

**Skip this entire step if `sync_scope` is `status` (the default) or absent.** Nothing below changes the behavior of an existing caller that doesn't pass `sync_scope: full`.

This step reconciles two things the rest of this spec doesn't touch: whether the artifact's own stated acceptance criteria match what's recorded in Jira, and whether the Jira issue's assignee matches the artifact's recorded owner. Both operate on `[target_issue_key]` — the same key resolved in Step 2 (the Sub-task under `subtasks` structure, or the Task under `single_issue` structure).

#### Step 6.6a: Acceptance Criteria Reconciliation

**Applies only to artifacts that have their own AC construct.** Today that's `requirements` — each `### FR-N: [Name]` section in the generated requirements file has a `**Acceptance Criteria**:` checklist (see `wire/specs/requirements/generate.md` §4). If the artifact type has no equivalent AC section, skip Step 6.6a silently.

**Process**:
1. Look up `jira.artifacts.[artifact].ac_field_id` in status.md — the custom field ID that holds acceptance criteria in this project's Jira (e.g. `customfield_10050`).
   - **This field must be explicitly configured. Do not guess a custom field ID and do not fall back to writing into the description.** If `ac_field_id` is absent, skip and note: `Note: sync_scope: full requested AC reconciliation for [artifact] but jira.artifacts.[artifact].ac_field_id is not configured — skipped.`
2. Read the artifact's source file(s) from `artifacts.[artifact].generated_files` (or `artifacts.[artifact].file` for single-file artifacts) and extract each requirement's AC checklist, grouped by requirement ID (FR-1, FR-2, ...).
3. Fetch the field's current value:
   ```
   getJiraIssue:
     issueKey: "[target_issue_key]"
     fields: ["[ac_field_id]"]
   ```
4. Diff the artifact's AC text against the field's current text (requirement by requirement).
   - **No diff**: no action.
   - **Diff found**: update the field only:
     ```
     editJiraIssue:
       issueKey: "[target_issue_key]"
       fields:
         [ac_field_id]: "[formatted AC text, grouped by requirement ID]"
     ```
     This call touches only `[ac_field_id]`. It must never include `description` in the same `fields` payload.
5. If a diff was applied, add a short comment: `Acceptance criteria field updated to match [artifact] (source: [file path]).`
6. If `editJiraIssue` fails (field not editable in this project's screen scheme, permissions error), log: `Note: Could not update AC field on [target_issue_key]. [error summary]` and continue — do not block the rest of the sync.

#### Step 6.6b: Assignee Reconciliation

**Process**:
1. Read `artifacts.[artifact].owner` from status.md — the artifact's recorded owner. If this field doesn't exist (status.md predates this convention, or no owner has been recorded for this artifact), skip Step 6.6b silently. Treat this the same as the forward-compatible handling already used for `generated_files` and `revision_history` elsewhere in this spec.
2. Resolve the owner to a Jira account:
   ```
   executeRead:
     name: lookupJiraAccountId
     inputs:
       query: "[owner name or email from status.md]"
   ```
   If no match is found, log: `Note: sync_scope: full could not resolve Jira account for owner "[owner]" on [artifact] — assignee left unchanged.` and skip.
3. Fetch the issue's current assignee:
   ```
   getJiraIssue:
     issueKey: "[target_issue_key]"
     fields: ["assignee"]
   ```
4. Compare the current assignee's account ID to the resolved account ID.
   - **Match (or already assigned to the resolved account)**: no action.
   - **Mismatch, or currently unassigned**:
     ```
     editJiraIssue:
       issueKey: "[target_issue_key]"
       fields:
         assignee:
           accountId: "[resolved_account_id]"
     ```
5. If `editJiraIssue` fails, log: `Note: Could not set assignee on [target_issue_key]. [error summary]` and continue.

**Neither sub-step ever calls `editJiraIssue` with `description` in the payload.** Step 6.6 exists precisely to carve out two narrow, named fields (a custom AC field, and `assignee`) from the description-immutability rule in Step 5 — it does not reopen it more broadly.

### Step 7: Check Parent Task Completion

After transitioning the Sub-task, check if all Sub-tasks under the parent Task are now "Done":

1. Look up the artifact's `task_key` from `jira.artifacts.[artifact].task_key`
2. Check all sub-task keys for this artifact (`generate_key`, `validate_key`, `review_key`)
3. Read their current states from `status.md`:
   - generate == `complete`
   - validate == `pass` (or artifact has no validate step)
   - review == `approved`
4. If all applicable steps are done, transition the parent Task to "Done"

```
executeRead:
  name: listJiraIssueTransitions
  inputs:
    issueIdOrKey: "[task_key]"

transitionJiraIssue:
  issueKey: "[task_key]"
  transitionId: "[done_transition_id]"

addOrEditJiraIssueComment:
  issueIdOrKey: "[task_key]"
  commentBody: "All lifecycle steps complete. Artifact is ready."
```

### Step 8: Check Epic Completion

After transitioning a Task to "Done", check if all artifact Tasks under the Epic are done:

1. Read all artifact task states from `status.md`
2. For each in-scope artifact, check if all steps are complete
3. If ALL artifacts are fully complete, transition the Epic to "Done"

```
addOrEditJiraIssueComment:
  issueIdOrKey: "[epic_key]"
  commentBody: "All project artifacts complete. Project ready for closure."
```

### Step 9: Handle Edge Cases

**Atlassian MCP not available:**
- Skip the Jira transition and comment silently. No output, no error. The lifecycle command continues normally.
- **Still record the revision history entry** in status.md (Step 6.5) — audit trail is maintained even without Jira.

**Sub-task already in target state:**
- Skip the transition (avoid duplicate transitions)
- Still add the comment for audit trail

**Transition not available:**
- Log a brief note: `Note: Could not transition [key] to [target]. Current Jira status may differ from local status.`
- Continue without failing

**API error:**
- Log a brief note: `Note: Jira sync failed for [key]. Local status updated successfully.`
- Continue without failing

**Missing revision_history field:**
- If `artifacts.[artifact].revision_history` doesn't exist in status.md (older projects created before this field was added), create it as an empty list and append the current entry. This provides forward compatibility with older status files.

**Missing generated_files field:**
- If `artifacts.[artifact].generated_files` doesn't exist, create it using the Glob discovery from Step 5.5. This provides forward compatibility with older status files.

**`sync_scope: full` requested but `ac_field_id` or `owner` missing:**
- Skip the relevant sub-step of Step 6.6 silently (with a note, per Step 6.6a/6.6b), never fail the whole sync.

In all cases, the calling lifecycle command is never blocked by Jira sync issues.

## Output

This utility:
- Transitions Jira Sub-tasks to match local artifact state
- Adds detailed comments with file lists, revision numbers, reviewer details, and feedback for audit trail
- Records each lifecycle event in `artifacts.[artifact].revision_history` in status.md
- Updates `artifacts.[artifact].generated_files` in status.md (via Glob discovery if not already populated)
- Cascades completion up to parent Task and Epic
- Fails gracefully and silently if Jira is unavailable
- Maintains revision_history even when Jira is unavailable
- With `sync_scope: full` (optional, off by default): also reconciles a configured acceptance-criteria custom field and the issue assignee against the artifact's own AC content and recorded owner in status.md — touching only those two named fields, never the description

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
