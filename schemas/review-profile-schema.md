# Review Profile Schema, v1

`.wire/engagement/review_profile.yml` holds a client's review settings: their
pull request template, their tracker, how reviews run by default, and where
PR drafts are kept. It lives in the client's repo and is edited by the
client's team. Wire ships no client values.

This file defines the `client_review_profile.yaml` that
`specs/migration/dbt_migration/fix.md` named before Wire 4.4.5. Readers look
for `.wire/engagement/review_profile.yml` first and fall back to
`.wire/engagement/client_review_profile.yaml`, so an engagement that already
has the old file keeps working.

Read by:

| Reader | Uses |
|---|---|
| `/wire:work` (Step 6, publish) | `pr_template`, `tracker`, `review_mode`, `drafts_folder`, `requirements_table` |
| `/wire:utils-pr-create` | `pr_template`, `drafts_folder`, `tested_in_dev` |
| `/wire:utils-dev-test-evidence` | `tested_in_dev` |
| `/wire:dbt-migration-fix`, `/wire:dbt-migration-pre-pr-review` | `review_lens` (the client-review lens) |
| Review commands | `review_mode`, `rule_findings` |

`/wire:adopt` proposes a first version from the repo (the PR template, the
tracker named in branch names and commit messages); the client's team checks
it and commits it. Every field is optional. A missing file means Wire's
defaults.

---

## Structure

```yaml
schema_version: 1
pr_template: .github/pull_request_template.md   # repo path; default: the first template GitHub would use
tracker:
  kind: jira                                    # jira | linear | github | none
  site: example.atlassian.net                   # jira site or linear workspace
  project_key: DATA                             # ticket prefix in branch names and PR titles
review_mode: new_functionality                  # new_functionality | bug_hunt
drafts_folder: .wire/local/pr_drafts/           # git-ignored folder for PR body drafts
requirements_table: true                        # a requirements table per ticket in the PR body
tested_in_dev: required                         # required | when_available | off
rule_findings: non_blocking                     # fixed value; see below
review_lens: .wire/engagement/review_lens.md    # optional client checklist read by the dbt migration review lens
```

---

## Field reference

| Field | Default | Notes |
|---|---|---|
| `schema_version` | `1` | |
| `pr_template` | GitHub's own lookup (`.github/pull_request_template.md`, then `docs/`, then the root) | The PR body follows this template's headings. Wire adds its sections under them, never replaces them. |
| `tracker.kind` | from `.wire/engagement/context.md` | Which tracker the ticket lives in. |
| `tracker.site` | none | The site the ticket link points to. |
| `tracker.project_key` | none | Read from branch names (`feature/DATA-123-...`) to find the ticket. |
| `review_mode` | `new_functionality` | `new_functionality`: check the change does what the ticket asks (requirements table first). `bug_hunt`: look for faults in the changed code first (rule findings, edge cases, failure paths). The reviewer can switch per PR. |
| `drafts_folder` | `.wire/local/pr_drafts/` | Where a PR body is drafted before it is posted. Must be git-ignored; Wire checks and says so if it is not. |
| `requirements_table` | `true` | A table of the ticket's requirements, each `met`, `not met` or `can't tell` with evidence (`wire/scripts/review_rules.py`). |
| `tested_in_dev` | `when_available` | `required`: the PR body carries the tested-in-dev verdict, and `/wire:work` runs `/wire:utils-dev-test-evidence` before publishing. `when_available`: carried when an environment file exists. `off`: not run. The verdict never blocks the PR; a `no` or `partially` is shown at the top of the body. |
| `rule_findings` | `non_blocking` | Rule findings are `fixed`, `justified` (with a reason) or `acknowledged`. They never block a PR. Any other value is read as `non_blocking`. |
| `review_lens` | none | Path to a client checklist the dbt migration client-review lens runs over a diff. |

---

## Review rules (C6, wire#380)

Applied wherever a Wire command writes or reviews a PR body:

1. **Rule findings are never blocking.** Each finding from
   `lint_conventions.py` on the changed files is listed with a disposition:
   `fixed`, `justified` (a reason is required) or `acknowledged`. A finding
   with no disposition is `open` and is listed, not hidden.
2. **A requirements table per ticket.** Each requirement is `met`, `not met`
   or `can't tell`, with evidence. `met` without evidence is `can't tell`.
3. **A deviation is a question.** A `not met` requirement is raised as a
   question to the ticket owner. Wire does not decide that a deviation is
   acceptable.

`wire/scripts/review_rules.py` applies 1 to 3 and writes both tables;
`wire/tests/development/validate_review_rules.py` tests it.
