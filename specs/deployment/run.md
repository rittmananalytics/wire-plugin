---
wire_schema: "1.0"
command: utility
artifact: deployment
domain: deployment
release_types:
  - full_platform
  - dbt_development
  - dashboard_first
  - pipeline_only
  - dashboard_extension
  - enablement
action_type: utility
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
  optional:
    - name: flags
      description: "--from-step <n> resumes at a step after a stop; --qa-finding \"<text>\" records a production QA finding against the run"
produces:
  - type: status_update
    description: "deployment.run and deployment.run_results in status.md (the ticket record on a ticket branch)"
  - type: report
    path: "deploy/run/<YYYY-MM-DD>_run.md"
    description: "One row per plan step: what ran, the result, who ran it and the evidence"
preconditions:
  - artifact: deployment
    action: review
    outcome: approved
delegates_to:
  - utils/precondition_gate
  - utils/execution_log
description: Run the approved deployment plan against production, step by step, after checking the deployment review is approved; record a result per step, stop for a named person where a step needs rights the agent does not hold, and log production QA findings against the run
argument-hint: <release-folder> [--from-step <n>] [--qa-finding "<text>"]
---

## Auto-Delegation

Follow `specs/utils/precondition_gate.md` before proceeding. Its gate is
`deployment.review` `approved`; Step 1 below checks the same thing with a
script, so the answer does not depend on reading the file by hand.

---

# deployment Run Command

## Purpose

`/wire:deployment-generate`, `-validate` and `-review` produce and approve a
deployment plan (`deploy/deployment_plan.md`). This command carries it out:
the production build, the checks, the semantic layer and dashboard deploys and
the post-cutover verification, in the plan's order, with a recorded result for
each step (wire#450).

Before it existed, production work ran as plain tickets under `/wire:work`,
where no gate ran. In one release the first production build ran 13 minutes
before the deployment plan was generated, failed, and had to be run again
after the review. A QA finding on the production deploy was then logged as a
`/wire:deployment-review` result after the plan had been approved, so the log
and `status.md` disagreed.

A production change is always a person's decision. This command never starts
before the plan is approved, never runs a step it was not approved to run, and
stops for a named person at any step the agent cannot do with its own rights.

## Usage

```bash
/wire:deployment-run 12-linkedin-ads-marketing-roi
/wire:deployment-run 12-linkedin-ads-marketing-roi --from-step 4
/wire:deployment-run 12-linkedin-ads-marketing-roi --qa-finding "marketing_funnel_fact explore missing in production"
```

## The run step in `status.md`

The `deployment` artifact gets a fourth step, `run`, after `review`:

```yaml
artifacts:
  deployment:
    generate: complete
    validate: pass
    review: approved
    reviewed_by: "Mark Rittman"
    reviewed_date: 2026-12-01
    run: in_progress          # not_started | in_progress | complete | blocked
    run_results:
      - step: "1 Check pipeline connection health"
        result: complete      # complete | failed | blocked | skipped | changes_requested
        at: "2026-12-01 22:10Z"
        by: "bob Smith"
        evidence: "deploy/run/2026-12-01_run.md#step-1"
      - step: "4 Publish LookML to production"
        result: blocked
        at: "2026-12-01 22:31Z"
        by: "bob Smith"
        evidence: "needs Mark Rittman: Looker production deploy rights"
```

| `run` | Meaning |
|---|---|
| `not_started` | No step has run. The default, and the value for a release written before this command |
| `in_progress` | At least one step has run and not every step is `complete` |
| `complete` | Every plan step, the post-cutover checks included, is `complete` or a person ruled it `skipped` |
| `blocked` | A step failed, or waits for a named person |

`run_results` is append only, like the execution log: a step run again gets a
new entry. Update `run` in place (`specs/utils/execution_log.md` rule 8).

The release-type graphs do not list `run`: the release-type schema has no
per-step lists. The step is defined here and gated by this command, and it
depends on one thing only: `deployment.review` `approved`
(`specs/utils/runnable_set.md`, "The deployment run step").

## Workflow

### Step 0: Who is asking

Read `WIRE_INVOKED_BY`.

| Value | What happens |
|---|---|
| `typed` | Go on |
| `orchestrator` | Go on only under `/wire:work` with an approved plan that names this command, or a director's directive to run it. Never dispatched as a lane |
| `lane` or `autopilot` | Stop: `Running the deployment plan changes production. Run /wire:deployment-run in the foreground, typed or under /wire:work with an approved plan.` |

### Step 1: Check the deployment review

```bash
python3 <wire>/scripts/wire_gate.py production-ready <release-folder>
```

| Exit | What happens |
|---|---|
| 0 | `deployment.review` is `approved`. Go on |
| 5 | The script prints `deployment review is <state>; production work waits for it`. Show that line and stop. Write a `blocked` row (Step 7). Name the command that holds it: `/wire:deployment-review <release>` |

The agent never overrides this gate. Only a person may, through
`specs/utils/precondition_gate.md` Step 3, with their name and reason recorded.
An override reason is never pre-filled.

### Step 2: Read the approved plan

1. Read `.wire/releases/<release>/deploy/deployment_plan.md`.
2. Compare the plan's last commit date (`git log -1 --format=%cI -- <plan>`)
   with `deployment.reviewed_date`. If the plan changed after it was
   approved, stop: `The deployment plan changed after it was approved on
   <date>. Run /wire:deployment-review <release> again.`
3. Build the step list, in order: the pre-flight checks, each row of the
   Cutover Sequence, then each Post-Cutover Verification item. Number them as
   the plan does. Keep each step's paired rollback action.
4. With `--from-step <n>`, start at step `n`. Every step before it must
   already have a `complete` or `skipped` entry in `run_results`; if one does
   not, say which and stop.

### Step 3: Check rights before running

For each step, name the tool or access it needs (warehouse service account,
`dbt run --target prod`, Looker production deploy, a grant, an orchestration
schedule change). Check the agent has it: a credential the environment
already holds, a tool that answers a read-only call. Never ask for, create or
grant a credential.

A step the agent cannot do is a **person step**. Name the person: the one the
plan's Environments and Credentials table names for that access, else the
person who approved the review, else ask the release director.

### Step 4: Show the run plan

Show the step list as a run plan (`specs/utils/director_operating_model.md`
rule 8): each step, what it changes, its rollback, and who runs it (the agent
or the named person). Ask **go / adjust / cancel**. A director's go covers the
steps shown and nothing else.

### Step 5: Run each step

Set `deployment.run: in_progress`. Then, in order:

1. Say in one sentence what the step changes, before it runs.
2. Agent steps: run it. Save the output that shows the result (the command,
   its summary lines, row counts, the URL) under the step's heading in
   `deploy/run/<YYYY-MM-DD>_run.md`.
3. Person steps: stop. Record the step `blocked` with `evidence: needs
   <person>: <what>`, set `run: blocked`, and say exactly what the person must
   do and how to resume (`/wire:deployment-run <release> --from-step <n>`).
   When the person reports it done, record the step `complete` with
   `by: <person>` and their evidence.
4. Append an entry to `run_results` after each step: `step`, `result`, `at`
   (UTC, `YYYY-MM-DD HH:MMZ`), `by` (who ran it: the git user, or the person
   for a person step) and `evidence` (a path in the run file, or a URL).
5. A failed step stops the run. Record it `failed`, set `run: blocked`, show
   the failure and the step's rollback, and ask. Run a rollback only when a
   person says to: a rollback is also a production change.

A step is never run out of order or added. A step the plan does not hold is a
change to the plan: stop and point to `/wire:deployment-generate`.

### Step 6: Finish

When every step is `complete` (or `skipped` by a person's ruling, cited by
id), set `deployment.run: complete`. Report each step, its result and who ran
it.

**Ticket delivery** (`delivery: tickets`, `specs/utils/ticket_delivery.md`).
On a ticket branch, write the run results to the ticket record's Run table and
the log rows to the ticket run log, not to `status.md` or `execution_log.md`.
`/wire:status-sync` Step 4g copies `deployment.run` and `run_results` to
`status.md` when the ticket merges.

### Step 7: Log

One row per run of this command (`specs/utils/execution_log.md`):

| Outcome | Result | Detail |
|---|---|---|
| Every step complete | `complete` | `<n> steps run, plan approved <date> by <name>` |
| Gate refused (Step 1) | `blocked` | `gate: deployment.review required approved, was <state>` |
| A step waits for a person | `blocked` | `step <n> needs <person>: <what>` |
| A step failed | `fail` | `step <n> failed: <one line>` |

### Production QA findings

A QA finding on production after a run (a missing explore, a measure that
returns nothing, a dashboard that does not load) is a finding against the run,
not against the plan. Record it with
`/wire:deployment-run <release> --qa-finding "<text>"`:

- Append a `run_results` entry with `result: changes_requested`, the finding
  in `evidence`, and `by` the person who found it.
- Set `deployment.run: in_progress`. Leave `deployment.review` as it is: the
  plan is still approved.
- Log the row as `/wire:deployment-run` with Result `changes_requested` and
  Detail `QA finding: <text> (found by <name>)`. Never log it as
  `/wire:deployment-review`.

When the fix is deployed and checked, run the affected steps again with
`--from-step`. If the fix needs a change to the plan, the plan goes back
through `/wire:deployment-generate`, `-validate` and `-review`.

## Output

End with: the steps run and their results, any step waiting and on whom, the
value of `deployment.run`, and the next action. Name every command in full,
as it would be typed.
