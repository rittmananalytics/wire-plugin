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
  optional:
    - name: base
      description: "--base <branch>. The branch the pull request merges into. Omitted: the release branch in a release built from tickets, else the repository's default branch"
    - name: ruling
      description: "--ruling <id>. A recorded ruling that lets a pull request into the default branch go ahead before the UAT and data quality reviews are approved"
description: Create a Wire-aware GitHub pull request pre-populated from session artifacts; a pull request into the default branch waits for the UAT and data quality reviews unless a ruling is named
argument-hint: <release-folder> [--base <branch>] [--ruling <id>]

---

# PR Create Utility

## Purpose

Create a pull request for the current branch, pre-populated from Wire session artifacts. Reads `execution_log.md` and `status.md` to fill in commands run, artifact statuses, and handover notes — so the PR body reflects what actually happened in the session rather than being left blank.

## Usage

```bash
/wire:utils-pr-create [release-folder] [--base <branch>] [--ruling <id>]
```

If `release-folder` is omitted, infer it from the most recently modified `.wire/releases/*/status.md` file.

## Prerequisites

- `gh` CLI must be installed and authenticated
- Current branch must have commits not yet on `main`
- `.wire/releases/[release-folder]/status.md` must exist

## Workflow

### Step 1: Establish Release Context

1. Resolve the release folder (from argument or inference above)
2. Read `.wire/releases/[release-folder]/status.md` — extract:
   - `engagement_name`, `client_name`
   - Artifact statuses (all entries under `artifacts:`)
   - `delivery` (whether the release is built from tickets)
3. Resolve the ticket this branch belongs to (wire#479 K1):

   ```bash
   python3 <wire>/scripts/ticket_delivery.py ticket-ref <release-folder>
   ```

   It gives the ticket key and URL, and where each came from: the ticket
   record whose branch is this branch (`iterations/<ticket>.md`), else the
   key in the branch name (`ABC-117-...`, `ticket/ABC-117-...`); the URL from
   the record's Ticket row, else the ticket's `url` in `tickets.yaml`, else
   `jira.ticket_url` or `linear.issue_url` in `status.md`. `other_prs` lists
   the pull requests the record already names. Exit 5 (`refuse: true`): the
   release is built from tickets, this is a ticket branch, and no link was
   found. Stop, show the script's `missing` line, and ask for the URL; write
   it to the record's Ticket row, then run the script again. Never open a
   ticket's pull request without its link. When the pull request is in a
   different repository from the release record (the code in the client's
   repository, the record in a delivery repository), pass that repository's
   branch: `--branch "$(git -C <code repo> branch --show-current)"`.
4. Read `.wire/releases/[release-folder]/execution_log.md` — extract the most recent session's rows (entries since the last commit on `main` or the branch creation, whichever is later)

### Step 2: Inspect Git State

```bash
git log main..HEAD --oneline
git diff main..HEAD --name-only
```

From the diff output, identify which artifact files changed. Map changed file paths back to artifact names using the release folder layout:
- `requirements/` → `requirements`
- `design/` → `data_model` / `conceptual_model` / `pipeline_design`
- `dev/` → `dbt` / `semantic_layer` / `dashboards`
- `deploy/` → `deployment`
- `enablement/` → `training` / `documentation`
- `planning/` → `release_brief` / `sprint_plan` / `problem_definition`

### Step 2b: Default-branch gate (wire#451)

Find the base: `--base`, else the release branch when `status.md` has
`delivery: tickets` and this is a ticket branch, else the repository's default
branch (`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`).

When the base is the repository's default branch, run:

```bash
python3 <wire>/scripts/wire_gate.py default-branch-ready <release-folder>
```

The script checks `uat.review` and `data_quality.review`, each only where the
release carries it (not `not_applicable`).

| Exit | `--ruling` | What happens |
|---|---|---|
| 0 | any | Go on |
| 5 | none | Show the lines the script prints (which review is not `approved`) and stop. Ask for a ruling: approve the reviews first (`/wire:uat-review <release>`, `/wire:data_quality-review <release>`), or a person records a ruling that lets the pull request go ahead. Write a `blocked` row: `gate: <artifact>.review required approved, was <state>` |
| 5 | `<id>` | Check the ruling exists in `decisions.md` (`specs/utils/director_operating_model.md`, "Rulings") and was made by a person. If it was, go on and add `Proceeds under ruling <id>` as the first line of the pull request body, with the reviews still open. If it does not exist, stop as above |

An agent never writes the ruling itself. In a release built from tickets the
ticket and release pull requests into the release branch are not gated by
this step; only the pull request into the default branch is.

### Step 2c: The change's DAG (wire#479 E)

When the branch adds, changes or deletes a dbt model, snapshot, seed or the
YAML that documents one, the pull request carries a diagram of the change,
built from the dbt manifest. Never draw it by hand.

1. Find the dbt project: the folder holding `dbt_project.yml` above the
   changed files.
2. Refresh its manifest with `dbt parse` in that folder (no warehouse query;
   it writes `target/manifest.json`). If `dbt` is not installed or the parse
   fails, leave the DAG out, and say why in the Step 6 report. A manifest
   from before the branch's changes would draw the wrong graph, so do not
   fall back to it.
3. Run:

   ```bash
   python3 <wire>/scripts/pr_dag.py --manifest <project>/target/manifest.json --base <base from Step 2b>
   ```

   It prints a Mermaid `flowchart LR` of every model the branch adds or
   changes, with their direct parents (sources included) and direct
   children, coloured by layer, changed models with a thick border and new
   ones dashed and marked `(new)`, then one line on how to read it and any
   model the branch deletes. Above 50 nodes it draws only the changed ones
   and says how many it left out. Nothing printed means no dbt model
   changed: leave the section out.

### Step 3: Check for Existing PR

```bash
gh pr view --json url,state 2>/dev/null
```

If a PR already exists for this branch, offer to update its body instead of creating a new one. Ask:
```
A PR already exists for this branch: [url]
Update its body with current session data? (yes/no)
```

### Step 4: Build PR Body

Read `TEMPLATES/pr_template.md` and populate each section:

**Summary**: If the execution log has a session summary entry, use it. Otherwise, construct one sentence from the artifact names that changed and their new statuses.

**Release**: Fill in the release folder path.

**Artifacts Changed**: One row per changed artifact file. Derive the Change column from the execution log (e.g. "generated", "validated", "reviewed and approved").

**Status After Merge**: One row per artifact that has a status in `status.md`. Use the current status value.

**Issue Tracker** (wire#479 K1): the ticket key and link from Step 1, as `[ABC-117](<url>)`, and on the next line each of the ticket's other pull requests (`other_prs`, for example the record pull request in the delivery repository and the code pull request in the client's), as `Related pull request: <url>`. When there is no ticket and no link, write `None`. Never leave the template's placeholder comment in the body. When the client's template has no tracker heading, put `Ticket: [ABC-117](<url>)` as the first line of the body instead.

**Changes to DAG** (wire#479 E): the output of Step 2c, under the client template's DAG heading where it has one (for example "Changes to DAG"), otherwise under its own `## Changes to DAG` heading after Summary. Left out when Step 2c printed nothing.

**Handover — Commands run**: List Wire commands from the execution log for this session, formatted as `/wire:command-name`.

**Handover — Next commands**: Suggest the logical next Wire commands based on the current artifact statuses. For each artifact in `in_progress` or `draft` status, suggest the next lifecycle step (`validate` after `generate`, `review` after `validate`). If all artifacts are `approved`, suggest `deployment-generate` or `session-plan` for the next release.

**Handover — Notes**: Leave blank — this requires human input. Add a comment: `<!-- Fill in decisions made, open questions, or non-obvious context -->`

**Checklist**: Leave all items unchecked — the reviewer should tick them on inspection.

**What to check** (wire#454): for each artifact the pull request changes, add a short review checklist under a `## What to check` heading, three to five unchecked items, each one a thing the reviewer can confirm from the diff or the evidence. Use the artifact's row below; for an artifact not listed, name its validate report and the requirement ids it serves. The reviewer's comment is kept as review evidence when the roll-up records the approval (`specs/utils/status_sync.md` Step 4g), so ask for one line per item checked.

| Artifact | Items |
|---|---|
| `requirements` | Every SoW deliverable has a requirement; each requirement is testable; out-of-scope items are listed |
| `data_model` | Grain stated for each table; keys and joins match the conceptual model; every requirement is placed |
| `dbt` | Models follow the naming rules (lint result in the body); tests cover keys; `dbt build` evidence for the changed models |
| `data_quality` | Each acceptance criterion has a test or query; reconciliation figures and tolerance are shown |
| `semantic_layer` | Every new field reads a real column; explores join on the modelled keys; the validator result is shown |
| `dashboards` | Each tile maps to a catalogue row; numbers match the reconciliation; filters behave as specified |
| `uat` | Each test case has an outcome and a tester; failures have a decision |
| `documentation` | Status claims (Done, Pending, dates) match the latest ticket records |
| `deployment` | Every step has a rollback; credentials named; post-deploy checks listed |

**Client template and review rules (wire#380)**: If `.wire/engagement/review_profile.yml` names a `pr_template` (schema in `wire/schemas/review-profile-schema.md`), or the repo has its own PR template, use the client's headings and put the sections above under them; never drop a client heading. Draft the body in the profile's `drafts_folder` (default `.wire/local/pr_drafts/`, which must be git-ignored). When rule findings or ticket requirements are known, add the two tables `wire/scripts/review_rules.py` writes: rule findings with dispositions (never blocking) and the requirements table, with any `not met` requirement raised as a question. When `/wire:utils-dev-test-evidence` has run on this branch, add its verdict table.

### Step 5: Confirm and Create

Show the populated PR body to the user in full, then ask:
```
Ready to create PR with the above body?
Title: [derived title]
Base: [base from Step 2b]
(yes / edit title / cancel)
```

Derive the title from: `[client_name] [release_folder] — [comma-separated list of changed artifacts]`, truncated to 72 characters. When Step 1 found a ticket, the title starts with its key (`ABC-117: add sponsored credit to the deal fact`); `ticket-ref <release-folder> --title "<title>"` gives it, and keeps a title that already starts with the key as it is. On a ticket branch, prefer the ticket's title to the artifact list.

On confirmation:

```bash
gh pr create --title "[title]" --base [base] --body "$(cat <<'EOF'
[populated body]
EOF
)"
```

On "edit title": prompt for a new title, then create.

On "cancel": exit without creating.

**Link the ticket's two pull requests both ways** (wire#479 K1). A ticket
often has two pull requests: the code in the client's repository and the
record in the delivery repository. When `other_prs` named one, this body
already links it. After creating, offer to add this pull request's link to
the other one's body, showing the line first: `Related pull request: <this
url>` (`gh pr view <other> --json body`, then `gh pr edit <other> --body-file
<file>` with the line added under its tracker section). Change nothing else in
its body. Then record this pull request on the ticket record's PR row, next
to the one already there.

### Step 6: Output

After successful creation, output:
```
PR created: [url]

Handover checklist:
- [ ] status.md reflects current artifact state
- [ ] execution_log.md has entries for all commands run this session
- [ ] Work done outside Wire commands reconciled via /wire:status-sync
- [ ] No sensitive data committed

Share the PR link with your reviewer when ready.
```

## Edge Cases

### No commits ahead of main

```
No commits on this branch that aren't already on main.
Commit your changes first, then run /wire:utils-pr-create again.
```

### execution_log.md missing or empty

Populate the commands-run section with `<!-- Could not read execution_log.md — fill in manually -->` and continue.

### gh CLI not installed

```
gh CLI is not installed or not authenticated.
Install it from https://cli.github.com, run `gh auth login`, then retry.
```

### Multiple releases modified in one branch

If the diff touches files across more than one release folder, ask the user to specify which release the PR primarily relates to, then use that release's `status.md` for the Artifacts Changed and Status sections. Note the other release in the Summary.
