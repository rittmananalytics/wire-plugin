# Wire Convention Schema — v1.0

Convention definitions live at `wire/conventions/<domain>.yml` — one file per
generation domain (`dbt`, `lookml`, `cube`, `dbtcharts`, `airflow`, `data_apps`, and any domain added later).
Each file is the machine-readable half of that domain's coding standard: the
rules that can be checked by a script without an AI call. Narrative rationale,
worked examples, and judgment calls that can't be reduced to a regex or a
structural check stay in the domain's skill file (`wire/skills/<domain>*/SKILL.md`)
or agent file — the convention YAML does not replace those, it gives them a
deterministic backstop.

**Source of truth**: this content is authored in the private
`rittmananalytics/wire-process-registry` repo, not edited directly here —
same arrangement as `wire/release-types/*.yaml` and `wire/specs/`.
`wire/conventions/*.yml` is a synced, pinned local copy — see
`wire/scripts/sync-process-registry.sh` and
`wire/process_registry/pinned_sha.txt` (one pin covers release-types, specs,
and conventions, since all three mirror the same registry commit). There is
no live fetch. The registry's `main` branch is protected — all edits go
through a PR there, then a Wire maintainer runs the sync script and commits
the result here before a build or a skill picks up the change.

**Why this exists**: RFC issue #38 observed that Wire's dbt/LookML/Cube
conventions lived only as prose inside skill files — an agent had to read and
semantically judge whether a model, view, or cube conformed. That's fine for
judgment calls (is this grain choice sensible?) but wrong for mechanical
checks (does this filename match the naming pattern?) — those should be
answered the same way every time, by a script, for free. `wire/scripts/lint_conventions.py`
reads these files and runs the mechanical half; the skill/agent still does
the semantic half.

---

## Structure

```yaml
schema_version: 1               # Schema version (integer)
domain: dbt                     # Snake-case identifier, matches filename (dbt.yml -> domain: dbt)
description: >                  # One paragraph: what this file governs and who owns it
  Rittman Analytics dbt modeling conventions...

# Every top-level rule section below is optional — a domain only defines the
# sections that apply to it. Each rule carries an `id` (stable, used in lint
# output) and a `severity` (error | warning). Anything without a `pattern`
# or other machine-checkable field is advisory only — lint_conventions.py
# skips it and it stays purely documentary, for the agent to apply by hand.

file_naming:
  - id: staging_model_filename
    description: "Staging model filenames follow stg_<group>__<table>.sql"
    layer: staging               # matched against the file's inferred layer, not a literal glob — see below
    path_glob: "**/staging/**/*.sql"   # documentation only, for a human skimming this file
    pattern: '^stg_[a-z0-9]+__[a-z0-9_]+\.sql$'
    severity: error

naming:
  - id: primary_key_suffix
    description: "Primary key columns end in _pk"
    scope: column_alias          # column_alias | identifier | file
    pattern: '_pk$'
    severity: error

style:
  - id: max_line_length
    description: "SQL lines should not exceed 80 characters"
    value: 80
    severity: warning

testing:
  - id: primary_key_tests_required
    description: "Every primary key must have unique + not_null schema tests"
    required_tests: [unique, not_null]
    severity: error

documentation:
  - id: warehouse_columns_documented
    description: "Every warehouse-layer column must have a description"
    applies_to_layer: warehouse
    severity: warning
```

---

## Field reference

### Top level

| Field | Required | Notes |
|---|---|---|
| `schema_version` | yes | Integer, currently `1` |
| `domain` | yes | Must match the filename stem |
| `description` | yes | One paragraph, who owns it and what it covers |

### Rule sections (`file_naming`, `naming`, `style`, `testing`, `documentation`, `layer_rules`, `refinement_rules`, ...)

Each domain defines whichever sections make sense for it — `wire/conventions/dbt.yml`
uses `file_naming`/`naming`/`style`/`layer_rules`/`testing`/`documentation`;
`wire/conventions/lookml.yml` uses `file_naming`/`naming`/`refinement_rules`/`required_fields`;
`wire/conventions/cube.yml` uses `naming`/`required_fields`/`style`;
`wire/conventions/dbtcharts.yml` adds **settings sections** (`presentation`, `windows`,
`board_shape`, `chart_defaults`, `formats`, `render`, `profiling`: plain key/value
preferences a generate command reads and passes on, not rule lists) beside its rule
sections (`naming`, `layout`, `sql`, `project_files`). A settings section is the
convention's answer to "what does the house style look like" where a domain produces
a designed artifact rather than code; the same two-tier resolution applies. There is
no fixed section list — `lint_conventions.py` has one check function per
domain that reads whichever sections that domain's YAML defines. Adding a
new domain means adding a YAML file plus a matching check function, not
changing this schema.

Every rule entry shares two conventions regardless of section:

- `id` — stable slug, referenced in lint output and in `decisions.md` notes about a rule being tightened or relaxed
- `layer` (optional, on `file_naming` and `file_content`-scoped rules) — restricts the rule to files inferred to be in that layer (a string, or a list for rules spanning several layers). Matched against a plain path-segment check (`infer_dbt_layer` / `infer_lookml_layer` in `lint_conventions.py`), **not** the `path_glob` field — `path_glob` is documentation for a human reader only. `fnmatch` has no brace-expansion and treats `**` the same as a single `*`, so a literal glob match silently misses plausible layouts (a model with no entity-group subfolder, or any LookML file at all, since every LookML glob needs `{base,staging,aggregate,int}` brace syntax). Keep `path_glob` and `layer` in sync when editing a rule.
- `severity` — `error` (fails the lint) or `warning` (reported, doesn't fail)

### Fields added in Wire 4.1.2 (wire#277)

Added when `dbt.yml` adopted the ra_fw_core dbt development reference. A
file that uses none of them behaves exactly as before.

| Field | Where | Meaning |
|---|---|---|
| `reference` | top level | Provenance: the repo, path and version of the human-facing reference this file is the machine-checkable form of, the Wire version that adopted it, and `held_back` (reference rules Wire does not adopt yet, with the reason). Release notes state this version. |
| `form_choices` | top level | Where the reference changed a convention without improving it: the form generate writes (for dbt, `model_name_number`, `column_prefix`, `test_key`, `source_file_name`). A project that keeps an older form records a ruling in `decisions.md` and sets the choice in its own `.wire/conventions/<domain>.yml`. Validate accepts either form regardless. |
| `scope` | top level | Documentation of what "changed" means and what happens without git. Read by people; the behaviour lives in `lint_conventions.py`. |
| `kind` | any rule | Restricts the rule to a kind of file within a layer. For dbt: `base`, `staging`, `intermediate`, `integration`, `warehouse`, `other_model`, `snapshot`, `macro`, `seed`, `sources_yml` (see `infer_dbt_kind`). A string or a list. Combines with `layer`. |
| `accepted_patterns` | any pattern rule | A list of `{form, pattern}` in place of one `pattern`. A value passes if any pattern matches. `form: new` is what Wire generates; `form: old` is still accepted. |
| `applies_to` | any rule | `new_and_changed`: checked only on files added or changed on the current branch. `new_files`: checked only on added files, so an edit never asks for a rename. Absent: every file. With `--changed-from <ref>` the changed set comes from git; with `--new-project` every file is new; with neither, or where git fails, these rules still run but report as warnings. |
| `exempt_filenames` | `file_naming` | Basenames the rule never judges (dbt override macros such as `generate_schema_name.sql`). |
| `file_types` | `style` | Which text files a style rule reads, for domains that lint more than one (dbt: `sql`, `yml`). Defaults to `sql`. With `indent_spaces`, every indented line must be a multiple of that width. |
| `layer_checks` | dbt | The ids and severities of the checks driven by `layer_rules` (`no_source_outside_staging`, `no_base_ref_outside_staging`, `materialization_allowed`). |

### Fields added in Wire 4.4.5 (wire#380)

| Field | Where | Meaning |
|---|---|---|
| `check` | any rule (data_apps) | The name of the check `lint_conventions.py` runs for the rule: `widget_ids_unique` (a widget `id` attribute used twice in the file). Every other `data_apps` rule is a `file_content` regex. |
| `check` | any rule (airflow) | The name of the ast check `lint_conventions.py` runs for the rule (`safe_mode_words`, `default_args_dag_keys`, `mapped_fanout_cap`, `literal_value`, `top_level_variable_get`, `dynamic_start_date`, `sensor_poke_timeout`, `top_level_io`, `deprecated_keyword`, `deprecated_import`, `literal_secret` (also run on `.yml` and `.yaml` files), `ids_unchanged` (run once per branch with `--changed-from`, comparing ids with the base version)). The rule carries the check's settings (`keys`, `keyword_names`, `literal_patterns`, `cap_keywords`, `max_poke_seconds`, ...), so a client can add a second rule that runs the same check with its own settings. An unknown check name is reported, not ignored. |
| `name` | any rule (airflow) | A readable slug beside the stable id (`AF-005` / `mapped_fanout_capped`). |
| `extends`, `disable` | top level, client files only | See "Extending Wire's file" below. |

### What's deterministic vs. advisory

A rule is deterministic (lint-checked) only if it carries a field the check
function actually reads — a `pattern` regex, a `value` threshold, a
`required_tests` list, and so on. A rule with only `id`/`description`/`severity`
is documentation for the agent, not something the linter enforces — this is
intentional for judgment calls (e.g. "ratios are always calculated measures
over other measures" in `cube.yml` can't be regexed reliably; it stays
advisory and the agent applies it during generation/review).

---

## Two-tier resolution (per domain, at generation/validation time)

1. **Client project override** — `.wire/conventions/<domain>.yml` in the
   client's own repo, if present. A client's own house style always wins.
2. **Wire default** — `wire/conventions/<domain>.yml` (this synced copy).

### Extending Wire's file (`extends: wire`, Wire 4.4.5, wire#380)

A client file without `extends` replaces Wire's file, as above. A client file
with `extends: wire` keeps Wire's rules and adds the client's:

```yaml
schema_version: 1
domain: airflow
description: Client additions to Wire's Airflow rules.
extends: wire

configuration:                 # any rule section
  - id: EX-001                 # a new id: added after Wire's rules
    description: "No client project name in Python."
    check: literal_value
    literal_patterns: ['^example-data-']
    severity: error

disable:
  - id: AF-103                 # a Wire rule to switch off
    reason: "Sensors run on a dedicated pool sized for long waits."
```

| Field | Meaning |
|---|---|
| `extends` | `wire` is the only value. Any other value stops the lint. |
| `disable` | A list of `{id, reason}`. Each removes the Wire rule with that id from every section. The reason is required; a missing reason stops the lint. An id no Wire rule has is reported as a warning. |

Resolution, in order:

1. Load Wire's file for the domain: `conventions/<domain>.yml` beside the
   folder that holds `lint_conventions.py` (the same layout in this repo and
   in the installed plugin), or `--base-convention <path>`.
2. Rule sections (lists of rules with an `id`): a client rule whose id Wire
   already has replaces Wire's rule in place; any other client rule is added
   after Wire's.
3. Settings sections (mappings): merged key by key, the client's value winning.
4. Any other top-level value: the client's wins. `schema_version` and
   `domain` stay Wire's, and the client's `domain` must match.
5. Remove every rule named in `disable`.

The lint output names the client file, the rules it added or replaced, and
each disabled rule with its reason (`convention` in `--format json`), so a
reviewer sees what the client switched off. This works for every domain.
Disabling a rule is a decision: record it in the engagement's `decisions.md`
with the same reason.

A skill or agent loads whichever file resolves first, passes its path to
`lint_conventions.py --domain <domain> --convention <path> --path <target>`
(for dbt, plus `--new-project` or `--changed-from <release branch base>`),
and folds the structured pass/fail result into its own review output
alongside the semantic checks it still makes itself. See
`wire/skills/dbt-development/SKILL.md` Step 0 for the reference
implementation of this resolution order.

---

## Relationship to build-time validation

`build-packages.sh` validates every `wire/conventions/*.yml` file at build
time: well-formed YAML, `schema_version`/`domain`/`description` present, and
`domain` matching the filename. It does not validate individual rule
patterns compile as regex beyond a syntax check — a bad regex fails loudly
the first time `lint_conventions.py` runs it, not silently.
