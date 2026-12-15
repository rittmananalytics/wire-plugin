---
wire_schema: "1.0"
command: validate
artifact: business_rules
domain: discovery
release_types:
  - full_platform
  - dbt_development
  - dashboard_first
  - dashboard_extension
  - pipeline_only
  - platform_migration
  - bi_migration
action_type: artifact
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
preconditions:
  - artifact: business_rules
    action: generate
    outcome: complete
delegates_to:
  - utils/precondition_gate
description: Validate the business rules register — statuses consistent with their required fields, assumptions unexpired, every variant sourced, rules and implementations citing each other, decisions in the code recorded, and code agreeing with each agreed rule
argument-hint: <release-folder>
---

# Business Rules — Validate

## Validation Checks

Ground truth is the register's own `variants` plus the repository. Where a claim
can be re-derived from the dbt or LookML source, it is.

**Check 1: Status is one of the four**
Every rule's `status` is `agreed`, `disputed`, `assumed` or `unknown`. Any other
value is FAIL, reason `invalid_status`.

**Check 2: Each status carries its required fields**

| Status | Required | Failure reason |
|---|---|---|
| `agreed` | `decision`, `approver`, `agreed_date` | `agreed_without_approver` |
| `disputed` | Two or more `variants`, and a non-blank `disagreement` | `disputed_without_conflict` |
| `assumed` | `decision`, `confirmer`, `confirm_by` | `assumed_without_confirmer` |
| `unknown` | Nothing beyond `id`, `name`, `statement` | — |

A rule marked `agreed` with a decision and no approver is the most common way a
register goes soft, so it is a FAIL rather than a warning: an unattributed decision
cannot be revisited with the person who made it.

**Check 3: Assumptions have not expired**
For every `assumed` rule, `confirm_by` is in the future. An expired assumption is
FAIL, reason `assumption_expired`, naming the rule, the confirmer and the date. The
point of an assumption is that somebody agreed to come back to it.

**Check 4: Every variant is sourced**
Every entry in every `variants[]` has a non-blank `source` and `object`. A variant
without provenance is FAIL, reason `unsourced_variant`: a definition with no
provenance is an opinion.

**Check 5: Imports carry their freshness fields**
Every variant whose `source` is not a repository-readable system (anything reached
through `--import`) has `export_date` and `exported_by`. Missing either is FAIL.

Then: an `export_date` older than the register's own `generated_date` by more than
90 days is WARN, reason `stale_import`, naming the days elapsed. The source system
may have changed and nothing here would know.

**Check 6: Rules and implementations cite each other**
Three directions, and this is the check that keeps the register true rather than
decorative. The fixed parts run through `scripts/business_rules.py` (plain
script, no AI call), against the client code (`--code <client repo>`; more than
one `--code` when the dbt and BI code are in separate repositories):

```bash
python3 <wire>/scripts/business_rules.py citations <release-folder> --code <client repo> [--development]
python3 <wire>/scripts/business_rules.py markers <release-folder> --code <client repo>
```

Pass `--development` once the release has reached its development phase.

1. Every `agreed` rule is built: it has at least one `implemented_by` entry, or
   a `wire_business_rule` tag in the code names it, **once the release has
   reached its development phase**. Before that, nothing built is expected and
   not a failure. Reason `agreed_not_built`.
2. Every `wire_business_rule: BR-n` tag in the code (dbt `meta`, LookML
   `tags`) names a rule that exists in the register. A citation to a rule id
   that is not there is FAIL, reason `unknown_rule`: it usually means a rule was
   renumbered, which the register forbids. Every `implemented_by` entry
   (`path` or `path:field`) names a file, and a field in it, that exists. FAIL,
   reason `implementation_missing`.

   When no file in the client code carries a tag, the register's
   `implemented_by` is the evidence of what is built. The report says so in one
   line ("implementations read from the register; the client code carries no
   tags"). An `assumed` rule with `implemented_by` entries counts as built.
3. Decisions made in the code are in the register. The script finds decision
   markers in the client code: "assumed", "working definition", "no business
   rule", "until <owner> confirms". Each marker belongs to the code item it sits
   in (a dbt model or column entry, a LookML field). A marker is recorded when
   that item cites, by tag or by `implemented_by`, an `assumed` rule or a rule
   with `open_assumptions`. Any other marker is FAIL, reason
   `unrecorded_decision`, with the file, line and text. The fix is to raise the
   rule (`specs/utils/business_rule_capture.md` Step 2) and cite it. A marker on
   an item that cites only `agreed` rules is left to Check 11.

Directions 2 and 3 run whether or not the release has reached development.
Build output (`target/`, `dbt_packages/`) is not read.

**Check 7: `unknown` never fails on its own**
A rule with status `unknown`, no variants and no decision is PASS. Stated as an
explicit check so a future edit does not quietly turn the register back into an
inventory of the already-known.

`unknown` rules are counted and listed in the report, and they appear in the review
as the open items. Counted, not failed.

**Check 8: Reconciliation checks exist where a legacy variant does**
Every rule with a variant from a legacy source has a non-blank `check` path, and
the file at that path exists. Missing is FAIL, reason `no_reconciliation_check`:
the check is what turns a stated definition into a testable one.

**Check 9: Ids are stable**
Compare against the previous register in git history, where one exists. A rule id
whose `name` has changed, or a name whose `id` has changed, is FAIL, reason
`id_reused`. The build cites these ids, so reuse silently repoints an
implementation at a different rule.

**Check 10: Reference legibility**
Run the `reference_legibility` check from `specs/utils/reference_legibility.md`.

**Check 11: Code agrees with each agreed rule**
For each `agreed` rule that is built (Check 6 direction 1):

```bash
python3 <wire>/scripts/business_rules.py agreement <release-folder> --code <client repo> --release-id <release-folder> [--development]
```

1. Code in the rule's items that still calls it assumed, proposed or a working
   definition is FAIL, reason `code_says_assumed`. The rule was agreed; the code's
   description is out of date, or the code is not what was agreed. A marker on a
   part recorded in `open_assumptions` is reported as a note, not a failure.
2. **Once the release has reached its development phase**, the rule has a
   `code_matches_rule` entry for this release: a person read the code against
   the rule's `decision` and recorded `reviewed_by`, `date` and `result`
   (`matches` or `differs`, with a `note`). No entry is FAIL, reason
   `code_match_unreviewed`. The script cannot tell that a measure adds a
   threshold the rule never mentions; the review entry is where a person says
   they looked.
3. `result: differs` needs a `code_errors` entry (`rule_says`, `code_does`,
   `pr`, `fix_ticket`). Without one, FAIL, reason `code_differs_from_rule`.
4. A `code_errors` entry with a `fix_ticket` is WARN, listed with the ticket.
   Without a `fix_ticket` it is FAIL, reason `code_error_unticketed`.

To record a review, show the person the rule's `decision` next to the code of
each item, and write what they say into the register:

```yaml
code_matches_rule:
  - {release: 02-sales, reviewed_by: "B. Reviewer", date: 2026-11-20, result: differs, note: "adds a 10 pound threshold"}
code_errors:
  - {rule_says: "all discounts", code_does: "discounts over 10 pounds", pr: "#45", fix_ticket: "ABC-90"}
```

## Report

Write to `.wire/releases/$ARGUMENTS/validation/business_rules_validation.md`,
including a summary table:

| Status | Count |
|---|---|
| agreed | N |
| disputed | N |
| assumed | N (of which expired: N) |
| unknown | N |

Below it, list the Check 6 and Check 11 findings, the evidence source
(tags or the register), and each `code_errors` entry with its fix ticket.

A register whose rules are all `agreed` on a first run is worth a second look and
the report says so: it usually means the disagreements were resolved by whoever
wrote the document rather than by the people who own the numbers.

Update `status.md`: `artifacts.business_rules.validate: pass | fail`.
Follow `specs/utils/execution_log.md`.
