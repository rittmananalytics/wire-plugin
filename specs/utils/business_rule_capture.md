---
description: Internal utility — before a build command writes a new measure, filter or derived column, cite the business rule behind it or raise one as assumed
---

# Business Rule Capture Utility

Called by the build commands (`dbt-generate`, `dbt-staging-generate`, `dbt-integration-generate`, `dbt-warehouse-generate`, `semantic_layer-generate`, `dashboards-generate`, `dbtcharts-generate`) after they have designed what to write and before they write it (wire#478).

A decision about what a number means must not reach the client's code without a rule in the register. Without this step, a measure ships with a code comment such as "working definition" or "no business rule yet", and no Wire record knows about it.

## Inputs (provided by the calling spec)

- The release folder.
- The new or changed items the command is about to write: each measure, filter, derived column or tile calculation, with its definition in plain words.

## When it applies

Find the register:

```bash
python3 <wire>/scripts/business_rules.py register <release-folder>
```

- **No register** (exit 1): the release does not use one. Say so once in the command's summary ("No business rules register; new measures are not checked against rules.") and go on. Do not create a register here.
- **A register**: check each item below.

An item needs a rule when it decides what a number means: a measure or ratio, a filter that leaves rows out (test orders, cancelled orders, a channel), a derived column that classifies (a region, a tier, a flag used in a measure), or a tile calculation. Renaming, casting, joins on keys and columns passed through unchanged do not.

## Steps

### 1. Match each item to a rule

For each item that needs one, look for a rule in the register whose `statement` or `decision` defines it.

- **A rule defines it**: cite it in the code (`meta.wire_business_rule: BR-n` on a dbt model or column, `tags: ["wire_business_rule:BR-n"]` on a LookML field, or the client's own convention) and add the code path to the rule's `implemented_by` (`path:field`). If the client's code does not use tags, `implemented_by` alone is the record.
- **The item does something the rule does not say** (an extra threshold, a different filter): stop and ask. Either change the item to match the rule, or record the difference: a new `assumed` rule for the extra part, or an `open_assumptions` entry on the rule (part, confirmer, confirm_by). Never build past an agreed rule silently.
- **No rule defines it**: go to step 2.

### 2. Raise an assumed rule, or stop

Ask, in one question per item:

> "The new measure `conversion_ratio` (orders over sessions) has no rule in the register. Raise it as an assumed rule? I need the decision, who will confirm it and by when. Or stop, and agree the rule first."

On yes, add the rule:

```bash
python3 <wire>/scripts/business_rules.py raise <release-folder> \
  --name "Session conversion" --statement "Orders over web sessions." \
  --decision "Orders over web sessions; bot sessions left out." \
  --confirmer "<name>" --confirm-by <YYYY-MM-DD> \
  [--kind metric_rule|design_decision|field_source] [--decision-ref D-n] \
  --implemented-by "<path>:<field>" --source "/wire:<command> <ticket or release>" --write
```

It takes the next `BR-n`, writes `status: assumed` to the register's `.yaml` and a section to its `.md`, and refuses a missing confirmer, a `confirm_by` that is not in the future, or a name already in the register (cite that rule instead). Run without `--write` first to show the entry.

Use `--kind design_decision` with `--decision-ref D-n` when the choice is already a design decision in `decisions.md`, and `--kind field_source` for a choice of where a field comes from. Both then carry a rule id and are counted with the other assumptions.

On no, do not write the item. Say which items are waiting on a rule, and offer `/wire:business-rules-generate <release-folder>` to agree them.

Write the code's own description in step with the rule: "assumed" in the code only where the rule is `assumed` or the part is an open assumption. `/wire:business-rules-validate` Checks 6 and 11 compare the two.

### 3. Report

In the calling command's summary, list:

| Item | Rule | How |
|---|---|---|
| `conversion_ratio` | BR-12 | raised as assumed (confirm by 2027-03-31, C. Finance) |
| `gross_sales` | BR-1 | cited |

Under `/wire:work`, add each new rule id to the ticket record (`iterations/<id>.md`, `rules:` in the front matter) and to the plan's output column. The register is an artifact, not a record file, so a ticket branch may write it.

## Rules

- Never guess a decision, a confirmer or a date. They come from the person.
- One rule per decision. Several measures built on one decision cite the same rule.
- This step never changes a rule's `status`, `decision` or `approver`. Only `/wire:business-rules-review` agrees a rule.
