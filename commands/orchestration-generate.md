---
description: "Generate orchestration layer (Dagster or dbt Cloud)"
argument-hint: "<project-folder>"
---

# Generate orchestration layer (Dagster or dbt Cloud)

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
    'command': 'orchestration-generate',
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
artifact: orchestration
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
preconditions:
  - artifact: pipeline
    action: validate
    outcome: PASS
delegates_to:
  - utils/precondition_gate
description: Generate orchestration layer — choose Dagster, dbt Cloud, or Apache Airflow to schedule and run the data pipeline
argument-hint: <project-folder>

---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding.

---

# Orchestration Generate Command

Follow `specs/utils/orchestration_engineer_delegate.md` before executing the workflow below.

## Purpose

Generate the orchestration layer for the data platform. This step determines how dbt models and data pipeline code are scheduled and executed in production. Supports three approaches:

- **Dagster** — open-source, Python-native, assets-first orchestrator; wraps dbt models as Dagster assets and ingestion scripts as software-defined assets
- **dbt Cloud** — managed service for scheduling dbt jobs; simpler setup, best when the project is dbt-only or already committed to dbt Cloud
- **Apache Airflow** — industry-standard DAG-based orchestrator; generates a Python DAG with a `DbtTaskGroup` and upstream sensor tasks per source; best when the client already runs Airflow infrastructure

## Prerequisites

**Required artifacts (must be approved)**:
- `pipeline_design` — defines run cadences, source systems, and data flow
- `dbt_warehouse` (or `dbt`) — dbt models must exist before orchestration can reference them

**Optional**:
- `pipeline` — if Dagster is chosen, pipeline ingestion code is wrapped as Dagster assets

## Workflow

### Step 1: Read Inputs

1. Read `.wire/<project_id>/design/pipeline_architecture.md` and extract:
   - Source systems and ingestion approach (batch, streaming, API)
   - Run cadences (daily, hourly, event-driven, etc.)
   - Data dependencies between pipeline stages
   - Any stated orchestration preferences or constraints
2. Read `.wire/<project_id>/status.md`:
   - Check `artifacts.orchestration.orchestration_tool` — if already set (from a previous run or project creation), use it and skip Step 2
   - Read `artifacts.pipeline.pipeline_tool` and `artifacts.pipeline.generate` — note whether a pipeline has been configured and which tool is in use
   - Note `project_type` to understand scope
3. Locate the dbt project root (search for `dbt_project.yml` in the repository)
4. **Check pipeline connection health** (if `pipeline.generate == complete`):
   Follow `wire/specs/utils/pipeline_tool_status.md` to verify all pipeline connections are healthy.
   - If result is `unhealthy`: warn the user and ask whether to proceed. Do not halt automatically — orchestration code can still be generated even if connections are temporarily unhealthy, but the warning should be visible.
   - If result is `degraded` or `healthy`: proceed normally.
   - If `pipeline.generate != complete`: skip this check and note that pipeline connections have not been set up yet.

### Step 2: Choose Orchestration Tool

If `orchestration_tool` is not already set in status.md, ask the user:

```
Which orchestration tool should be used for this project?

1. Dagster — Python-native orchestrator, wraps dbt + pipeline code as software-defined assets.
   Best for: projects with custom ingestion code, complex dependencies, or teams already using Python.

2. dbt Cloud — Managed dbt scheduling service. No additional infrastructure required.
   Best for: dbt-only or dbt-heavy projects where the team already uses dbt Cloud, or wants minimal ops overhead.

3. Apache Airflow — DAG-based orchestrator with a DbtTaskGroup and sensor tasks per source.
   Best for: clients who already run Airflow infrastructure and want to add the dbt pipeline to an existing environment.
```

Wait for the user's selection. Store the choice:
1. Write `orchestration_tool: "dagster"`, `orchestration_tool: "dbt_cloud"`, or `orchestration_tool: "airflow"` into the `artifacts.orchestration` section of status.md immediately, before generating any files.

### Step 3a: Generate Dagster Orchestration (if Dagster chosen)

Load the Dagster skill from `skills/dagster/SKILL.md` for Dagster-specific patterns and conventions.

#### 3a.1 — Scaffold Dagster project

If no `dagster_orchestration/` directory exists at the repo root, scaffold it:

```bash
uvx create-dagster project dagster_orchestration
```

This creates:
```
dagster_orchestration/
├── dagster_orchestration/
│   ├── __init__.py
│   ├── assets/
│   ├── resources/
│   └── schedules/
├── dagster_orchestration_tests/
├── pyproject.toml
└── dagster.yaml
```

If a `dagster_orchestration/` directory already exists, skip scaffolding and work within it.

#### 3a.2 — Add dagster-dbt integration

Add `dagster-dbt` to the project dependencies:

```bash
cd dagster_orchestration
uv add dagster-dbt
```

Create a `DbtProjectComponent` YAML configuration. Locate the dbt project root (directory containing `dbt_project.yml`) and create:

**`dagster_orchestration/dagster_orchestration/components/dbt_project.yaml`**:
```yaml
type: dagster_dbt.DbtProjectComponent

params:
  dbt_project_dir: ../../  # relative path to dbt project root
  select: "*"
  exclude: ""
  node_info_to_asset_check_specs:
    - data_tests: true
      model_schema_checks: true
```

This automatically generates one Dagster asset per dbt model, preserving the dbt dependency graph.

#### 3a.3 — Generate source ingestion assets

For each source system identified in `pipeline_architecture.md`, generate a Dagster asset definition in `dagster_orchestration/dagster_orchestration/assets/`:

**Pattern for each source** (`assets/<source_name>_ingestion.py`):

```python
import dagster as dg
from dagster import asset, AssetExecutionContext


@dg.asset(
    group_name="<source_group>",
    description="Ingest <source_name> data from <source_description>",
    compute_kind="python",
    tags={"layer": "ingestion", "source": "<source_name>"},
)
def <source_name>_raw(context: AssetExecutionContext) -> dg.MaterializeResult:
    """Ingest raw <source_name> data.

    Source: <source_system>
    Cadence: <run_cadence>
    Target: <target_table>
    """
    # TODO: Implement ingestion logic
    # Reference: development/pipeline/ for existing pipeline code
    context.log.info("Ingesting <source_name> data")

    return dg.MaterializeResult(
        metadata={
            "cadence": dg.MetadataValue.text("<run_cadence>"),
            "source": dg.MetadataValue.text("<source_system>"),
        }
    )
```

Use the pipeline design's source system list to generate one asset per source. If `pipeline/` code already exists, reference it from the asset rather than duplicating logic.

#### 3a.4 — Generate schedules and sensors

For each distinct run cadence in the pipeline design, generate a schedule in `dagster_orchestration/dagster_orchestration/schedules/`:

**`schedules/pipeline_schedules.py`**:
```python
import dagster as dg
from dagster import ScheduleDefinition, define_asset_job, AssetSelection

# Job: all ingestion + dbt assets
full_pipeline_job = define_asset_job(
    name="full_pipeline",
    selection=AssetSelection.all(),
    description="Full pipeline: ingestion → dbt staging → integration → warehouse",
)

# Schedule: <primary cadence from pipeline_design>
<cadence_name>_schedule = ScheduleDefinition(
    name="<cadence_name>_schedule",
    cron_schedule="<cron_expression>",
    job=full_pipeline_job,
    execution_timezone="<timezone>",  # from pipeline_design or default UTC
    default_status=dg.DefaultScheduleStatus.RUNNING,
)
```

For any event-driven triggers identified in pipeline_design (e.g. "run when new files arrive"), generate an asset sensor instead:

```python
@dg.asset_sensor(asset_key=dg.AssetKey("<upstream_asset>"), job=full_pipeline_job)
def <trigger_name>_sensor(context: dg.SensorEvaluationContext, asset_event):
    yield dg.RunRequest(run_key=context.cursor)
```

#### 3a.5 — Update `__init__.py`

Ensure all assets, schedules, and sensors are imported and registered in `dagster_orchestration/__init__.py`:

```python
import dagster as dg
from dagster_orchestration.assets import *
from dagster_orchestration.schedules.pipeline_schedules import *

defs = dg.Definitions(
    assets=dg.load_assets_from_modules([assets]),
    schedules=[<schedule_list>],
    sensors=[<sensor_list>],
)
```

#### 3a.6 — Generate setup documentation

Write `.wire/<project_id>/development/orchestration/dagster_setup.md`:

```markdown
# Dagster Orchestration Setup

**Project**: <project_name>
**Generated**: <date>
**Approach**: Dagster software-defined assets

## Overview

[Summary of the orchestration approach based on pipeline_design]

## Project Structure

[dagster_orchestration/ directory tree]

## Assets

| Asset | Group | Cadence | Description |
|-------|-------|---------|-------------|
[one row per generated asset]

## Schedules

| Schedule | Cron | Timezone | Assets |
|----------|------|----------|--------|
[one row per schedule]

## Local Development

```bash
cd dagster_orchestration
uv sync
dg dev                    # Start Dagster UI at http://localhost:3000
dg launch --assets "*"    # Materialize all assets
```

## Production Deployment

[Deployment notes based on project infrastructure from pipeline_design]
```

### Step 3b: Generate dbt Cloud Orchestration (if dbt Cloud chosen)

#### 3b.1 — Read pipeline design for run cadences

Extract from `pipeline_architecture.md`:
- Number of distinct run cadences (e.g. hourly refresh, daily full load)
- Source systems (to determine if custom steps needed beyond dbt)
- Environment names (dev, staging, prod)

#### 3b.2 — Generate environment configurations

Write `.wire/<project_id>/development/orchestration/dbt_cloud_config.md`:

```markdown
# dbt Cloud Configuration

**Project**: <project_name>
**Generated**: <date>

## Environments

### Development
- Connection: <warehouse_type> (dev credentials)
- Target schema: <project_name>_dev
- dbt version: 1.8+
- Threads: 4

### Production
- Connection: <warehouse_type> (prod service account)
- Target schema: <project_name>_prod
- dbt version: 1.8+
- Threads: 8

## Jobs

<for each cadence from pipeline_design>

### Job: <cadence_name> Refresh
- Environment: Production
- Commands:
  - `dbt source freshness`
  - `dbt run --select <scope>`
  - `dbt test --select <scope>`
- Schedule: <cron_expression>  (<human cadence>)
- Notifications: on failure → [team email / Slack channel]

### Job: CI — Pull Request
- Environment: Development
- Trigger: Pull request opened/updated
- Commands:
  - `dbt run --select state:modified+`
  - `dbt test --select state:modified+`
- Run on: slim CI (uses defer to production state)

## API Configuration (Terraform / IaC)

If managing dbt Cloud via Terraform (`dbt Cloud provider`):

```hcl
resource "dbtcloud_environment" "production" {
  name           = "Production"
  project_id     = var.dbt_cloud_project_id
  dbt_version    = "1.8.0-latest"
  type           = "deployment"
  credential_id  = dbtcloud_bigquery_credential.prod.credential_id
}

resource "dbtcloud_job" "<job_name>" {
  name           = "<cadence_name> Refresh"
  project_id     = var.dbt_cloud_project_id
  environment_id = dbtcloud_environment.production.id
  execute_steps  = ["dbt run", "dbt test"]
  schedule_type  = "cron"
  cron_schedule  = "<cron_expression>"
  num_threads    = 8
}
```
```

#### 3b.3 — Generate .env template

Write `.wire/<project_id>/development/orchestration/dbt_cloud.env.template`:

```
DBT_CLOUD_ACCOUNT_ID=
DBT_CLOUD_PROJECT_ID=
DBT_CLOUD_TOKEN=
DBT_CLOUD_ENVIRONMENT_ID_PROD=
DBT_CLOUD_ENVIRONMENT_ID_DEV=
```

### Step 3c: Generate Airflow Orchestration (if Airflow chosen)

#### 3c.0: Existing Airflow estate mode

Use this mode instead of 3c.1 to 3c.4 when the client already runs Airflow: the repo has a DAG folder with DAG files, or `.wire/engagement/airflow_environments.yml` exists (schema in `wire/schemas/airflow-environments-schema.md`). Record `orchestration_mode: existing_airflow_estate` under `artifacts.orchestration` in status.md.

1. Activate the Airflow skill (`skills/airflow/SKILL.md`; on Gemini CLI, read the file and follow it). Read every environment value from the environment file; stop if it is missing.
2. Change only what the scope names: a schedule, a trigger, a dependency between DAGs (dataset, sensor or `TriggerDagRunOperator`), or a DAG that runs dbt. Do not scaffold a new pipeline DAG, and do not rewrite DAGs the scope does not name.
3. Schedules and caps come from the repo's per-environment config, not literals (rules AF-003 and AF-005). A new dependency between DAGs uses a dataset or a sensor in `reschedule` mode (AF-103).
4. Run the lint on the changed files before trusting the change:
   ```bash
   python3 <wire>/scripts/lint_conventions.py --domain airflow \
     --convention <resolved airflow.yml> --path <dag folder> --changed-from <base branch>
   ```
5. Write `.wire/<project_id>/development/orchestration/airflow_setup.md` as a change note: the DAGs changed, the schedule before and after, the dependencies added or removed, the lint result, and the next steps (`/wire:utils-dev-deploy`, then `/wire:utils-dev-test-evidence`). Skip 3c.1 to 3c.4 and go to Step 4.

#### 3c.1 — Scaffold DAG file

Create `dags/<project_name>_pipeline.py` at the repo root (or inside an existing `dags/` directory if one is present). The DAG uses the Astronomer Cosmos `DbtTaskGroup` pattern to wrap all dbt models as Airflow tasks, preserving the dbt dependency graph.

```python
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.providers.google.cloud.sensors.bigquery import BigQueryTableExistenceSensor
# If Cosmos is available:
# from cosmos import DbtTaskGroup, ProjectConfig, ProfileConfig, ExecutionConfig

default_args = {
    "owner": "<project_name>",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
    "email_on_failure": True,
    "email": ["<data-team-email>"],
}

with DAG(
    dag_id="<project_name>_pipeline",
    default_args=default_args,
    description="<project_name> data pipeline: ingestion → dbt staging → integration → warehouse",
    schedule_interval="<cron_expression>",  # from pipeline_design cadence
    start_date=datetime(<year>, <month>, <day>),
    catchup=False,
    tags=["<project_name>", "dbt", "pipeline"],
) as dag:

    # --- Source readiness sensors (one per source system) ---
    # Replace with appropriate sensor for each source
    <source_name>_sensor = BigQueryTableExistenceSensor(
        task_id="check_<source_name>_loaded",
        project_id="<gcp_project>",
        dataset_id="<fivetran_dataset>",
        table_id="<source_table>",
        timeout=3600,
        poke_interval=60,
    )

    # --- dbt run: all models in dependency order ---
    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            "cd <dbt_project_path> && "
            "dbt run --profiles-dir . --target prod --select '*'"
        ),
        env={"DBT_PROFILES_DIR": "<dbt_project_path>"},
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=(
            "cd <dbt_project_path> && "
            "dbt test --profiles-dir . --target prod --select '*'"
        ),
    )

    # --- Task dependencies ---
    <source_name>_sensor >> dbt_run >> dbt_test
```

Generate one sensor task per source system from `pipeline_architecture.md`. If the client has Astronomer Cosmos installed, add a `DbtTaskGroup` block as an inline comment alternative that preserves per-model Airflow tasks.

#### 3c.2 — Generate Airflow connection IDs reference

Write `.wire/<project_id>/development/orchestration/airflow_connections.md`:

```markdown
# Airflow Connection Configuration

These connections must be configured in the Airflow UI (Admin → Connections) or via environment variables before the DAG runs.

| Connection ID | Type | Used by | Notes |
|---|---|---|---|
| `google_cloud_default` | Google Cloud | BigQuery sensors, dbt run | Service account with BigQuery Data Editor + Job User |
| `<source_name>_conn` | HTTP / custom | <source_name>_sensor | Connection details from pipeline_design |

## Environment variables (alternative to UI connections)

```bash
AIRFLOW__CORE__SQL_ALCHEMY_CONN=<airflow-db-url>
AIRFLOW_CONN_GOOGLE_CLOUD_DEFAULT=google-cloud-platform://?key_path=%2Fpath%2Fto%2Fkey.json
```
```

#### 3c.3 — Generate Airflow variables reference

Write `.wire/<project_id>/development/orchestration/airflow_variables.md`:

```markdown
# Airflow Variable Configuration

Set these via the Airflow UI (Admin → Variables) or with `airflow variables set`.

| Variable | Example value | Description |
|---|---|---|
| `<project_name>_dbt_project_path` | `/opt/airflow/dags/<project_name>` | Absolute path to dbt project root on the Airflow worker |
| `<project_name>_gcp_project` | `my-gcp-project` | GCP project for BigQuery |
| `<project_name>_dbt_target` | `prod` | dbt target profile to use in production |
```

#### 3c.4 — Generate setup documentation

Write `.wire/<project_id>/development/orchestration/airflow_setup.md`:

```markdown
# Airflow Orchestration Setup

**Project**: <project_name>
**Generated**: <date>
**Approach**: Apache Airflow DAG with BashOperator dbt tasks and source sensors

## Overview

[Summary of the orchestration approach based on pipeline_design]

## DAG

| Property | Value |
|---|---|
| DAG ID | `<project_name>_pipeline` |
| Schedule | `<cron_expression>` (<human cadence>) |
| Timezone | <timezone> |
| Catchup | False |

## Tasks

| Task ID | Type | Upstream | Description |
|---|---|---|---|
[one row per task]

## Connections required

[From airflow_connections.md summary]

## Deployment

1. Copy `dags/<project_name>_pipeline.py` to the Airflow DAGs folder (or ensure the repo is synced via Git Sync)
2. Configure connections in the Airflow UI
3. Set variables in the Airflow UI
4. Enable the DAG in the Airflow UI
5. Trigger a manual run to verify

## Local testing

```bash
# Parse check
python -c "from dags.<project_name>_pipeline import dag; print(dag.task_ids)"

# List tasks
airflow tasks list <project_name>_pipeline
```
```

### Step 4: Update Status

Read `.wire/<project_id>/status.md` and update the `orchestration` artifact section:

```yaml
orchestration:
  orchestration_tool: "dagster"  # or "dbt_cloud", "airflow"
  orchestration_mode: new        # or existing_airflow_estate (Step 3c.0)
  generate: complete
  validate: not_started
  review: not_started
  generated_date: <today>
  generated_files:
    - development/orchestration/dagster_setup.md      # Dagster
    - development/orchestration/dbt_cloud_config.md   # dbt Cloud
    - development/orchestration/airflow_setup.md       # Airflow
    - development/orchestration/airflow_connections.md # Airflow
    - development/orchestration/airflow_variables.md   # Airflow
    - dagster_orchestration/  # (Dagster only)
    - dags/  # (Airflow only)
  revision_history:
    - date: <today>
      action: generate
      notes: "Initial orchestration scaffold using <tool>"
```

### Step 5: Sync to Jira (Optional)

Follow the Jira sync workflow in `specs/utils/jira_sync.md`:
- Artifact: `orchestration`
- Action: `generate`
- Status: `complete`

### Step 6: Sync to Document Store (Optional)

If a document store is configured for this project, follow the workflow in `specs/utils/docstore_sync.md`:
- `artifact_id`: `orchestration`
- `artifact_name`: `Orchestration Layer`
- `file_path`: `.wire/releases/[release_folder]/dev/orchestration.md`
- `project_id`: the release folder path

If docstore sync fails, log the error and continue — do not block the generate command.

### Step 7: Confirm and Suggest Next Steps

```
## Orchestration Generated Successfully

**Tool**: <Dagster | dbt Cloud>
**Generated files**:
  [list files]

### Next Steps

1. **Validate orchestration**: `/wire:orchestration-validate <project>`
   - Dagster: runs `dg check defs` and verifies all dbt models have corresponding assets
   - dbt Cloud: validates job configs reference correct environments and model selectors
   - Airflow: parse-checks the DAG, verifies all dbt models are covered as tasks, checks cron expression

2. Review and customise generated asset/job definitions to match your infrastructure

3. After validation, review with the team: `/wire:orchestration-review <project>`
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
