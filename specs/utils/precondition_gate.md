---
description: Internal utility — checks status.md can be read safely (no duplicate keys, parses), then resolves a command's declared preconditions against it and blocks by default when unmet; overrides require a recorded name and reason
---

# Precondition Gate Utility

Called at the start of any generate, validate, or review command whose own
front-matter declares a non-empty `preconditions` list. Confirms every
declared precondition is actually satisfied in `status.md` before the
calling spec does any substantive work — the enforcement half of the
`preconditions` field defined in `wire/schemas/command-schema.md`.

By default a consultant cannot skip a step this gate blocks. They can
override it, but the override is always recorded against their name with
their stated reason — never silent.

This is distinct from `stale_artifact_check.md` (asks whether to overwrite
an already-generated artifact) and `migration_preflight.md` (checks a batch
is safe to start). This gate asks a narrower question: is it even legitimate
to run this command yet, given what upstream artifacts have and haven't
completed.

## Inputs (read directly from the calling spec — no params to pass)

- `preconditions` — this command's own front-matter value: a list of
  `{artifact, action, outcome}` entries, the literal string `dynamic` (see
  Step 0), or absent/`[]`. If absent or `[]`, run Step A only, then return to
  the calling spec.
- `artifact` and `command` — this command's own front-matter values, used to
  label the override record and to compose the remediation command hint.
- `release_folder` — the release folder path passed to the calling spec.

## Procedure

### Step A: Check the status file can be read (always runs)

This step runs for every command that follows this gate, whatever its
`preconditions` value, before anything reads `status.md`.

`yaml.safe_load` keeps the last value when a key appears twice in one block,
with no error. A status file with two `reviewed_date` lines in one artifact
block then reads as whichever comes last, which may be the older date, and a
second `agents:` block can hide a release claim. A file that does not parse
cannot be read at all. Every gate below would then decide on a value nobody
chose. (wire-plugin#2: 31 duplicate keys in 4 of 38 release status files on
one client repository, all from edits made outside a Wire command.)

Run:

```bash
python3 <wire>/scripts/status_file.py check .wire/releases/<release_folder>
```

It checks `status.md` (front matter, and the fenced YAML block a 3.x file
keeps under `## Artifacts`) and each ticket record in `iterations/`, and
prints one line per problem with the file and line. It also runs the log-shape
check on `execution_log.md` and each `iterations/*.execution_log.md`
(`specs/utils/execution_log.md` rule 9).

The exit code decides:

| Exit | Printed | What happens |
|---|---|---|
| 0, nothing printed | Nothing found | Continue to Step 0, or return to the calling spec if it declares no preconditions |
| 0, `warning:` lines | Log-shape findings only (`<n> cells, expected <k>` or `missing session`) | Show them under the heading below and continue as for a clean exit |
| 1 | A duplicate key or a parse error in `status.md` or a ticket record | Stop, as below |

Log shape never blocks a run (wire#446): an old-form skill row says nothing
about the release's state. The gate never passes `--strict-log`; that flag is
for CI.

```
Warning: execution log rows with the wrong shape (<n>); the run goes on:
  <one warning: line per finding, as the script prints it>
Repair them with /wire:status-sync <release_folder> (Step 1b, log_shape).
```

Exit 1: stop and output (`warning:` lines, if any, are
listed after it as warnings):

```
🚫 status.md cannot be read safely — <release_folder>:
  <one line per problem, as the script prints it>

YAML keeps only the last copy of a duplicated key, so this command would read
whichever value comes last. Fix the file first:
  /wire:status-sync <release_folder>     (shows both values and asks which to keep)
or edit the lines above by hand: keep one copy of each key, and move a value
worth keeping to a prior_<key> field or the execution log.
```

This block is not overridable, and a ruling does not clear it: the gates and
the command itself would read a value that may be wrong. It is not a
precondition failure, so nothing is written to `status.md` or
`execution_log.md`.

**In orchestrated mode** (`specs/utils/director_operating_model.md`), a lane
(`WIRE_INVOKED_BY=lane`) never edits `status.md` to clear this. It stops,
records `blocked: status file` with the script's lines in its state file and
reports once (`Not run: <command>, gate: status file`). The orchestrating
session makes the fix after the director decides which value to keep. **On a
ticket branch** (`delivery: tickets`) `status.md` is not written; stop and say
the fix is made on the release branch. A duplicate in the ticket's own record
(`iterations/<ticket>.md`) is fixed on the ticket branch.

### Step 0: Resolve `dynamic` preconditions, if declared

A handful of artifacts are shared across multiple release types whose
`wire/release-types/*.yaml` disagree on what gates them (e.g. `dbt-generate`
needs different upstream approval depending on whether the release is
`full_platform` or `dashboard_first`). Those commands declare
`preconditions: dynamic` in front-matter instead of a static list, since a
single static list would be right for one release type and wrong for
another.

If `preconditions` is the literal string `dynamic`:

1. Read `.wire/releases/<release_folder>/status.md` front-matter. Take
   `project_type` if present, else `release_type`. The shipped status
   templates are not consistent about which of the two they write:
   `status-template.md` and `custom-status-template.md` write `project_type`,
   while `discovery-status-template.md`, `droughty-status-template.md` and
   `sop-discovery-status-template.md` write only `release_type`. Reading one
   name resolved to nothing for every release created from the latter three,
   so the gates and the profile silently did not resolve. `autopilot.md`
   Step 4.3a already reads both; this is the same rule in the same words.
2. Load `wire/release-types/<that value>.yaml`. Find this command's own
   `artifact` value under `phases[].artifacts[].id`.

   One value needs translating. The Shape Up discovery release records
   `release_type: discovery`, which is canonical: the v3.5.0 rename to
   `shape_up_discovery` was reverted in v3.5.1 and `migrate.md` Case C
   normalises repos back to it. Its release-type file is
   `discovery_shape_up.yaml`. Treat `discovery` as `discovery_shape_up`.
   No other value needs translating; the rest match a file name directly.

   If the resolved value matches no file, stop and say so, naming the value
   and where it was read from. Do not continue with no gate: an unknown
   release type is a status-file error, and proceeding hides it. This is
   different from rule 4 below, where the release type is known and simply
   does not carry the artifact.
3. If found, use that entry's `depends_on` list as the effective
   preconditions for Step 1 below (an empty `depends_on: []` is a valid
   result — proceed with no gate, same as a static `preconditions: []`).
4. If this artifact doesn't appear in that YAML at all, treat it the same as
   an empty list — proceed with no gate. (Not every release type uses every
   shared artifact — e.g. `dbt_development` has no `mockups` phase at all.)
5. **Apply the active profile's overrides, if the release type declares any.**
   Some release types offer more than one route through the same pillars, and
   the routes disagree on order — `sop_discovery`'s `modelling_led` profile
   signs the roadmap off *at* the playback, where `diagnostic` produces it
   *after*. A release type expresses that with a `profiles:` block and a
   `default_profile`, and a release records its choice in `status.md`.

   Resolve it in this order:

   a. Read the profile field named by the release type's `profile_field`
      (`sop_discovery` uses `discovery_profile`) from `status.md`
      front-matter. If the field is absent or blank, use `default_profile`.
   b. If the resolved profile id is not in `profiles[]`, stop and report the
      mismatch naming the valid ids. Do not fall back to the default: a
      release recording a profile the release type does not define is a
      status-file error, and guessing hides it.
   c. If that profile has a `phase_overrides[]` entry whose `id` matches the
      phase this artifact sits in, and that entry names this artifact under
      `artifacts[]`, use the override's `depends_on` **in place of** the list
      from step 3. An override replaces the gate; it does not merge with it.
   d. A phase in the profile's `disable_phases[]` is not applicable to this
      release. If the artifact being gated sits in a disabled phase, stop and
      report that the artifact is not part of the active profile, naming the
      profile and the phase. This is not a precondition failure and it is not
      overridable — running it would produce an artifact nothing downstream
      reads.
   e. A phase in `enable_phases[]` is applicable even though its YAML entry
      says `required: false`. `required` describes the default; the profile
      decides applicability.

Then continue to Step 1 using the resolved list in place of the front-matter
value.

**Phases that are off, versus artifacts that are merely optional.** An
optional artifact (`required: false`) that the active profile has not enabled
is skippable and not an error — `/wire:status` reports it as not applicable
rather than not started, and nothing downstream gates on it. The same holds for
a step a person left out of the release by recording `not_applicable` in
`status.md` (Step 1). A *disabled*
phase is stronger: the profile has ruled it out, so the command refuses in
step (d) above.

### Step 1: Check each precondition against status.md

Read `.wire/releases/<release_folder>/status.md`. For each `{artifact, action,
outcome}` entry in the (possibly Step-0-resolved) `preconditions`:

1. Look up `artifacts.<artifact>.<action>` in status.md.
2. Compare against the required `outcome`:
   - `outcome: complete` → recorded value must be `complete`
   - `outcome: PASS` → recorded value must be `pass` (case-insensitive)
   - `outcome: approved` → recorded value must be `approved`
3. A precondition on a step the release left out is **met**: `status.md`
   records `not_applicable` for that action, or the artifact itself is not
   applicable (the single value `not_applicable`, or `generate:
   not_applicable`). This is the rule in `specs/utils/runnable_set.md` Step 3
   rule 7, and how a step is left out of a release type with no profiles,
   such as `full_platform` (wire#437). When the precondition is unmet and a
   ruling's `Leaves out:` line names its artifact (`python3
   <wire>/scripts/leave_out.py check <release>` lists these), say so in the
   blocker: "left out by R-<n> but not recorded as not_applicable: run
   `/wire:status-sync`". Do not treat the ruling as meeting it.
4. Record whether each precondition is **met** or **unmet**. For unmet ones,
   capture the actual recorded value (or `not_started` if the key is absent)
   for the blocker message.

If every precondition is met, return to the calling spec immediately with no
output — this gate adds no friction to the compliant path.

**Sliced runs.** When the command runs with `--slice <slice>` in a release with
`delivery: tickets`, evaluate each precondition for that slice by the rules in
`specs/utils/ticket_delivery.md` ("What can start next, per slice"), not
against `artifacts.<artifact>` alone: the slice's own cell, then its upstream
slices, then `whole_release`, then the release-level state. Run
`ticket_delivery.py runnable <release>` and read the ticket's entry. An unmet
precondition is reported with the ticket that covers it ("`data_model` for
`core.legal_entity`, covered by CUS-199, not merged"). Overrides, advisory
gates and rulings then work exactly as below.

### Step 1a: Review only — files changed after the validate (wire#481)

Runs for `<artifact>-review` commands only, after Step 1, whatever Step 1
found. A review approves what validate checked. If the artifact's files
changed after the validate passed, the review would approve unchecked work.

```bash
python3 <wire>/scripts/wire_gate.py changed-since-validate <release-folder> --command <artifact>-review
```

The script finds the commit that recorded the artifact's last `pass` row in
`execution_log.md`, and lists the files the artifact owns that changed since
then, committed or not. It leaves out the release record (`status.md`,
`execution_log.md`, `decisions.md`), other releases and `.wire/local/`. The
files the artifact owns come from the release type's `owns:`, else the rule
in `studio/wire_studio/owns.py`. Validate needs no extra step: the commit
is found from the log row it already writes.

- Exit 0: nothing changed, or no passing validate is recorded (Step 1
  reports that case). Go on.
- Exit 5: show the files and ask:

  ```
  These files changed after /wire:<artifact>-validate passed (commit <commit>):
    <path>
    ...
  Review would approve work validate has not checked.
  1. Run /wire:<artifact>-validate again first (recommended)
  2. Review anyway, and record why
  ```

  On 1, stop and name the validate command. On 2, ask for a one-line
  reason and record it as a precondition override (Steps 3 and 4) with
  `<artifact>.validate required pass on current files, was stale` as the
  condition. This is a warning, never a refusal: the reviewer decides.
- Any other exit: say the check could not run, with its message, and go on.

### Step 1b: Separate blocking preconditions from advisory ones

A `depends_on` entry may carry `enforcement: blocking` (the default, and the value
assumed when the key is absent) or `enforcement: advisory`.

An advisory precondition is one where running without it is a real choice a
consultant may legitimately make, and where blocking would produce a skipped gate
rather than a met one. `business_rules` is the case that introduced it: agreeing
what the numbers mean before design is right, and making it a hard gate on a team
that already skips gates yields a bypass, not a register.

Sort the unmet preconditions into two lists. If every unmet precondition is
advisory, go to Step 2a. If any unmet precondition is blocking, go to Step 2 and
report the advisory ones alongside as context.

### Step 2: Block by default

If any precondition is unmet, stop and output:

```
🚫 Precondition not met — <artifact>/<command> requires:
  - <dep_artifact>.<dep_action> = <required_outcome>   (currently: <actual_value>)
  [one line per unmet precondition]

This step is gated by default. Run the blocking command(s) first:
  /wire:<dep-artifact-with-dashes>-<dep_action> <release_folder>

A consultant can override this gate, but the override is recorded against
their name with a reason — it is never silent.

Override and proceed anyway? (yes / no)
```

- **no** — output `Stopping — clear the blocker(s) above, then re-run.`, append
  one row to `execution_log.md` with Result `blocked` and Detail
  `gate: <dep_artifact>.<dep_action> required <outcome>, was <actual>`, the
  Command cell carrying the command in full (`/wire:<command> <release_folder>`),
  and do not proceed with the calling spec's workflow. The row is what lets a
  reader see a step that did not run (operating-model rule 7's `Not run:` line
  is drawn from it by the Wire mod's commands band).
- **yes** — continue to Step 3.

### Step 2a: Advisory — look for a ruling first

Before asking anything, read
`.wire/releases/<release_folder>/decisions.md` for a ruling that covers this
advisory precondition. Rulings are written by the release director the moment
they are given, in the structured form specified in
`specs/utils/director_operating_model.md` ("Rulings"):

```markdown
## R-3 | 2026-09-02 14:12 | Mark Rittman | skip business_rules
Applies to: conceptual_model.depends_on.business_rules (advisory)
Ruling: skip. Reason: agree metric definitions at kickoff, 2026-09-09.
```

A ruling **matches** an unmet advisory precondition when all three hold:

1. Its `Applies to:` line names **this** artifact (the one being gated) as the
   first element, and **this** unmet precondition's dependency artifact as the
   `depends_on.<dep_artifact>` element. A ruling for a different artifact's
   gate on the same dependency does not match — a decision to skip
   `business_rules` before `conceptual_model` says nothing about skipping it
   before `data_model`.
2. It is marked `(advisory)`.
3. Its `Ruling:` line says to proceed (`skip`, `proceed`, `waive`). A ruling
   that says to wait does not satisfy the gate; it is a decision to stop.

If a matching ruling exists for **every** unmet advisory precondition:

- Do not ask for a reason. Use the ruling's own `Reason:` text as the recorded
  skip reason.
- Record the skip in `status.md` under `advisory_skips` exactly as Step 2b
  does, with `ruling: R-<n>` added to the entry.
- Write the `override` row to `execution_log.md` per
  `specs/utils/execution_log.md`, with the ruling id in the Detail string:
  `<dep_artifact>.<dep_action> required <outcome>, was <actual> — ruling R-<n>
  (<director name>): <reason>`.
- Output one line, `⚠️  Advisory precondition waived by ruling R-<n> —
  <reason>.`, and proceed to the calling spec's workflow.

If some unmet advisory preconditions have a matching ruling and some do not,
apply the rulings that matched and continue to Step 2b for the rest. Ask only
about the ones no ruling covers.

**Rulings never satisfy a blocking precondition.** This step runs only on the
advisory branch. A blocking precondition reached Step 2, and the only way past
it is the recorded override in Steps 3 to 5 — a real person's name and a real
reason, given at the time. A ruling in `decisions.md` is not a substitute for
that and is ignored there.

If no ruling matches, continue to Step 2b.

### Step 2b: Advisory — warn, ask for a reason, proceed

Where every unmet precondition is advisory and no ruling covers it, do not
block. Output:

```
⚠️  Advisory precondition not met

  business_rules review: not_started
    Recommended before conceptual_model, so a definition is agreed before the
    design bakes one in.

  Proceeding without it is allowed. Skipping is recorded, not assumed.

  Reason for proceeding (one line):
```

Take the consultant's one-line reason. Then record the skip in `status.md` under
`advisory_skips`, and write an `advisory_skip` entry to `execution_log.md` naming
the artifact, the unmet precondition, the reason and the date.

A blank reason is not accepted. Ask once more, and if it is blank again, record
`reason: none given` rather than looping — the record of the skip matters more
than the quality of the reason, and a consultant in a hurry should not be trapped
by a prompt.

Then proceed to the calling spec's workflow.

**Why a reason at all.** Recommendation R6 in a client usage review found
seven releases with no recorded review and a reverted change that had gone in
without one, and concluded that a deliberate skip should be visible rather than
absent. An advisory gate that logged nothing would be indistinguishable from a
gate nobody had thought about.

### Step 3: Capture the override

**`--override-gate "<reason>"`.** A command run with this flag skips the
prompts below: the name is the git user (`git config user.name`) and the reason
is the flag's text. A blank reason is refused as a blank prompt answer is. The
flag exists for the Wire mod's hard gate (wire#270): on Claude Code, in
orchestrated mode, the mod refuses a destructive or warehouse-touching command
(`deployment-*`, `cutover-*`, `dbt-migration-defer-build`, and every generate
whose spec declares `auto_validate: false`) when a blocking precondition is
unmet, before the command starts, and names this flag as the way through. The
override is recorded exactly as below either way. A ruling never satisfies a
blocking gate, so the mod does not read `decisions.md` for one.

Prompt:

```
Overriding requires your name and a reason. Both are required.

Your name:
Reason for overriding:
```

Both fields must be non-empty. Re-prompt on a blank answer — there is no
anonymous or unexplained override path.

### Step 4: Record the override

Update `.wire/releases/<release_folder>/status.md`:

1. Append one entry per unmet precondition to a top-level `precondition_overrides`
   array in the front-matter (create the array if it doesn't exist yet):

```yaml
precondition_overrides:
  - artifact: <artifact>
    action: <command>
    unmet_precondition: "<dep_artifact>.<dep_action> required <required_outcome>, was <actual_value>"
    overridden_by: "<consultant name>"
    reason: "<reason>"
    date: "{{TODAY}}"
```

2. Set `artifacts.<artifact>.gate_overridden: true` so the override is visible
   on the artifact's own status entry, not just in the override log.

3. Add or update a `## Precondition Overrides` section in the body of
   `status.md` (same visibility pattern as the existing `## Blockers`
   section):

```markdown
## Precondition Overrides

| Date | Artifact | Action | Unmet Precondition | Overridden By | Reason |
|------|----------|--------|---------------------|---------------|--------|
| {{TODAY}} | <artifact> | <command> | <dep_artifact>.<dep_action> required <required_outcome>, was <actual_value> | <consultant name> | <reason> |
```

### Step 5: Log and proceed

Append a row to `.wire/releases/<release_folder>/execution_log.md` following
`specs/utils/execution_log.md`, using `override` as the Result and a Detail
string of `<dep_artifact>.<dep_action> required <outcome>, was <actual> —
overridden by <name>: <reason>` (truncate to keep the row under 120
characters; replace any `|` with `—`).

Output `⚠️  Proceeding with override — recorded against <name>.` and return
control to the calling spec to continue its normal workflow.
