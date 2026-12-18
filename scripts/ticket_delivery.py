#!/usr/bin/env python3
"""ticket_delivery.py: the fixed rules of a release built from tickets (wire#279).

A release built from tickets keeps a ticket map (`tickets.yaml`) that says,
for each tracker ticket, which part of the release it covers (its slices) and
which Wire steps it covers. Each ticket has a ticket record
(`iterations/<ticket>.md`) whose front matter holds its progress, and a run
log (`iterations/<ticket>.execution_log.md`) in the execution-log format.

This script holds the parts of `specs/utils/ticket_delivery.md` that have one
right answer, so the Wire session does not work them out by hand:

  steps         the Wire steps a ticket covers, from its kind and slice kind
  propose       the proposed ticket map entry for each ticket read from the tracker
  refresh       new, changed and removed tickets since the last import
  status        the per-slice status table, and each step's state for the release
  runnable      which tickets can start, which wait and on what, and where
                Wire's order and the tracker's "blocked by" links disagree
  merge-log     the release execution-log rows a merged ticket adds
  design-source where a slice's table design comes from
  scope         whether /wire:work accepts a ticket in a ticket-built release
  progress      one ticket's progress per Wire step and action: what its
                record holds, what its logs and changed files show, the
                files its branch changed and its activity (4.2.6)
  pr-review     the log row and status.md fields for a review result
                recorded from a merged pull request's approval: By the
                approver, Detail `recorded from PR #<n> approved by <name>`
                (4.4.3)
  phase         the release's current phase: the first phase holding a
                required, in-scope artifact not yet done; `complete` when
                none (wire#453)
  artifact-summary  the Artifact Status Summary table from front matter,
                `not_applicable` as N/A (wire#453)
  summary       writes `summary.md` in the release folder, under 150 lines:
                what a ticket run reads first (hosted#230)
  filter, holder, overlap
                one tracker release per Wire release: the saved filter, which
                release holds a ticket, tickets another release holds (wire#423)
  marker        the release's tracker release, its filter and the tickets
                another release also holds, for /wire:status and Studio
  backfill      for a release imported before it had a tracker release: the
                mapped tickets to add to it, asked once as one list
  misplaced     tickets whose rows are in this release's log while another
                release holds them
  copy-rows     copies those rows to the release the ticket belongs to, and
                adds one row to this release's log saying where they went
  ticket-ref    the ticket a branch belongs to and its link, for pull request
                titles, bodies and commit messages (wire#479); exit 5 when a
                ticket branch of a release built from tickets has no link

Judgement stays with the Wire session and the consultant: the kind of a
ticket and its slice when the design model has no link for it. Those arrive
here as inputs, marked as proposals, and the output says which need checking.

Reads and prints JSON. Writes nothing except `copy-rows --write` (run after
the consultant confirms) and `merge-log --write`, which
appends to the release's execution_log.md and is run by the Wire session after
the consultant confirms, and `summary`, which writes the release's
`summary.md` (a derived file, rewritten whole at each roll-up). `progress` runs read-only git commands. Stdlib plus
PyYAML.

Usage:
    python3 ticket_delivery.py status <release-dir> [--markdown]
    python3 ticket_delivery.py runnable <release-dir> [--graph <release-type.yaml>]
    python3 ticket_delivery.py merge-log <release-dir> <ticket> [--now "YYYY-MM-DD HH:MMZ"] [--write]
    python3 ticket_delivery.py refresh <release-dir> <tracker.json>
    python3 ticket_delivery.py propose <classified.json>
    python3 ticket_delivery.py design-source <release-dir> [--slice <slice>]
    python3 ticket_delivery.py scope <release-dir> <request.json>
    python3 ticket_delivery.py progress <release-dir> <ticket> [--base <branch>]
    python3 ticket_delivery.py phase <release-dir>
    python3 ticket_delivery.py artifact-summary <release-dir> [--markdown]
    python3 ticket_delivery.py summary <release-dir> [--now "YYYY-MM-DD HH:MMZ"]
    python3 ticket_delivery.py marker <release-dir>
    python3 ticket_delivery.py backfill <release-dir> <tracker.json> [--marker "<tracker release>"]
    python3 ticket_delivery.py misplaced <release-dir>
    python3 ticket_delivery.py copy-rows <release-dir> <ticket> --to <release> --by "<name>" --session "<session>"
                                         [--now "YYYY-MM-DD HH:MMZ"] [--write]
    python3 ticket_delivery.py ticket-ref <release-dir> [--branch <branch>] [--title "<title>"]
    python3 ticket_delivery.py pr-review <ticket> <artifact> <pr.json> --session "<what ran the roll-up>"
                                         [--names <names.json>] [--assistant-prefix "[Grokbot for Mark]"]
                                         [--now "YYYY-MM-DD HH:MMZ"]
"""

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import log_time  # noqa: E402  (same folder; the log's timestamp rule)
import status_file  # noqa: E402  (same folder; duplicate keys reported, wire-plugin#2)

HERE = Path(__file__).resolve().parent
RELEASE_TYPES = HERE.parent / "release-types"
ALIASES = {"discovery": "discovery_shape_up"}

WHOLE_RELEASE = "whole_release"

# ---------------------------------------------------------------------------
# Kinds and recipes (specs/utils/ticket_delivery.md, "Ticket kinds" and
# "Slice kinds and their recipes")
# ---------------------------------------------------------------------------
# `milestone_exit` (wire#452): a SoW milestone's exit, run by
# /wire:utils-milestone-exit; its Wire step is `milestone_exit`. The step is
# outside the release-type graph: it has no column in the status table and
# no dependencies; a milestone exit ticket waits on the tickets its tracker
# links name (specs/utils/ticket_delivery.md, "Ticket kinds").
MILESTONE_STEP = "milestone_exit"
TICKET_KINDS = ["requirements", "business_rules", "design", "build", "test", "review", "milestone_exit", "plain"]
SLICE_KINDS = ["release", "source", "ingestion", "entity", "derived", "metric", "report",
               "dashboard", "layer", "deliverable", "batch", "app", "other"]

# The steps a build ticket covers, by the kind of slice it builds. A slice
# kind that maps to no steps is plain work: no Wire command builds it.
BUILD_RECIPE = {
    "source": ["dbt", "data_quality"],
    # An ingestion slice is a load into the warehouse built in the client's
    # own pipeline code (an Airflow DAG, for one), not a dbt staging layer
    # (wire#380). A ticket that also changes a schedule adds orchestration.
    "ingestion": ["pipeline"],
    "entity": ["data_model", "dbt", "data_quality"],
    "derived": ["data_model", "dbt", "data_quality"],
    "metric": ["semantic_layer"],
    "report": ["semantic_layer"],
    "dashboard": ["dashboards"],
    "layer": [],
    "deliverable": [],
    "batch": [],
    "app": [],
    "other": [],
    "release": [],
}

# The steps other ticket kinds cover, whatever the slice.
KIND_RECIPE = {
    "requirements": ["requirements"],
    "business_rules": ["business_rules"],
    "design": ["data_model"],
    "test": ["data_quality"],
    "milestone_exit": ["milestone_exit"],
    "plain": [],
}

# Modality object types (specs/utils/mml_import.md, "Entity type mapping")
# to slice kinds.
MML_TYPE_TO_SLICE_KIND = {
    "entity": "entity",
    "derived": "derived",
    "derivation": "derived",
    "aggregate": "derived",
    "metric": "metric",
    "data_product": "report",
    "source": "source",
}

# Steps that read the tables of upstream slices, so wait for the same step
# there. Design and test steps do not.
BUILD_STEPS = {"pipeline", "seed_data", "dbt", "semantic_layer", "dashboards"}

DONE_RESULTS = {"complete", "pass", "approved"}
# A step a person left out of the release (runnable_set.md Step 3 rule 7).
NOT_APPLICABLE = "not_applicable"
ACTIVE_STATES = {"open", "awaiting_review", "awaiting_owner"}
ENDED_STATES = {"cancelled", "escalated"}

# Cell states, in the order the status table shows them.
CELL_SYMBOL = {
    "complete": "✅",
    "in_progress": "🔄",
    "blocked": "⚠️",
    "not_started": "⏸️",
}


def recipe(kind, slice_kind, design_covered=False, changes_schedule=False):
    """The Wire steps a ticket covers.

    `design_covered`: another ticket in the map already covers this slice's
    data_model step (a design ticket for several tables), so a build ticket
    leaves it out.
    `changes_schedule`: the ticket changes when a load runs (a new or changed
    schedule, trigger or dependency), so a build ticket for an ingestion slice
    adds the orchestration step (wire#380).
    """
    if kind == "build":
        steps = list(BUILD_RECIPE.get(slice_kind, []))
        if design_covered and "data_model" in steps:
            steps.remove("data_model")
        if changes_schedule and slice_kind == "ingestion" and "orchestration" not in steps:
            steps.append("orchestration")
        return steps
    if kind == "review":
        return []  # named by the ticket itself: "<artifact>.review"; never guessed
    return list(KIND_RECIPE.get(kind, []))


def step_artifact(step):
    """`requirements.review` -> `requirements`; `dbt` -> `dbt`."""
    return step.split(".", 1)[0]


# ---------------------------------------------------------------------------
# Reading a release folder
# ---------------------------------------------------------------------------
def _front_matter(text):
    if not text.startswith("---") or text.find("\n---", 3) < 0:
        return {}
    return status_file.front_matter(text)[0]


def load_map(release_dir):
    path = Path(release_dir) / "tickets.yaml"
    if not path.exists():
        raise SystemExit(f"No ticket map at {path}. Run /wire:tickets-import first.")
    data = yaml.safe_load(path.read_text()) or {}
    data.setdefault("slices", [])
    data.setdefault("tickets", [])
    return data


def load_records(release_dir):
    """Ticket progress from each ticket record's front matter."""
    out = {}
    folder = Path(release_dir) / "iterations"
    if not folder.is_dir():
        return out
    for path in sorted(folder.glob("*.md")):
        if path.name.endswith(".execution_log.md"):
            continue
        fm = _front_matter(path.read_text())
        key = fm.get("ticket")
        if key:
            out[str(key)] = fm
    return out


def load_status(release_dir):
    path = Path(release_dir) / "status.md"
    return _front_matter(path.read_text()) if path.exists() else {}


def left_out(entry, action):
    """Whether a `status.md` artifacts entry (or a ticket's progress for a
    step) records `action` as not applicable, or the whole artifact as not
    applicable: the entry is the scalar `not_applicable`, or its `generate` is
    `not_applicable`, so no later action can be reached
    (specs/utils/runnable_set.md Step 3 rule 7)."""
    if isinstance(entry, str):
        return entry.strip().lower() == NOT_APPLICABLE
    if not isinstance(entry, dict):
        return False
    return any(str(entry.get(a) or "").strip().lower() == NOT_APPLICABLE
               for a in (action, "generate"))


def left_out_hint(ruling):
    """The text added to an unmet dependency's reason when a ruling left the
    step out and status.md does not record it (runnable_set.md Step 3 rule 7)."""
    return f" (left out by {ruling} but not recorded as not_applicable: run /wire:status-sync)"


def load_graph(status, graph_path=None):
    """The release type's artifacts, with profile applied
    (specs/utils/runnable_set.md Step 1)."""
    if graph_path:
        data = yaml.safe_load(Path(graph_path).read_text())
    else:
        rtype = status.get("project_type") or status.get("release_type")
        if not rtype:
            return None
        rtype = ALIASES.get(rtype, rtype)
        path = RELEASE_TYPES / f"{rtype}.yaml"
        if not path.exists():
            return None
        data = yaml.safe_load(path.read_text())
    profile_field = data.get("profile_field")
    profile_id = (status.get(profile_field) if profile_field else None) or data.get("default_profile")
    profile = next((p for p in data.get("profiles") or [] if p.get("id") == profile_id), {})
    disabled = set(profile.get("disable_phases") or [])
    overrides = {}
    for o in profile.get("phase_overrides") or []:
        for a in o.get("artifacts") or []:
            overrides[a.get("id")] = a.get("depends_on") or []
    graph = {}
    for phase in data.get("phases") or []:
        for art in phase.get("artifacts") or []:
            graph[art["id"]] = {
                "depends_on": overrides.get(art["id"], art.get("depends_on") or []),
                "disabled": phase.get("id") in disabled,
                "required": art.get("required", True),
                "phase": phase.get("id"),
            }
    return graph


# ---------------------------------------------------------------------------
# propose: the ticket map entry for each ticket read from the tracker
# ---------------------------------------------------------------------------
def stated_kind_and_steps(description):
    """The kind and Wire steps a ticket states on its `Kind:` and `Wire step:`
    lines (tickets written from a hosted-agent ticket template, wire#337), or
    None when it does not state both or the kind is not a ticket kind.
    `Wire step: none` states no steps (plain work)."""
    text = description or ""
    kind = re.search(r"^Kind:[ \t]*(\S+)[ \t]*$", text, re.M)
    steps = re.search(r"^Wire steps?:[ \t]*(.+?)[ \t]*$", text, re.M)
    if not kind or not steps or kind.group(1) not in TICKET_KINDS:
        return None
    named = [s.strip() for s in re.split(r"[,;]| and ", steps.group(1)) if s.strip()]
    return kind.group(1), [] if named in ([], ["none"]) else named


def propose(payload):
    """`payload`:
        design_source: wire | modality
        modality_links: {ticket: object}      the model's own ticket links
        modality_objects: {object: mml_type}  every object in the model
        release_projects: [tracker project names that map to this release]
        tickets: [{key, title, project, kind, slice_hint, slice_kind,
                   matched_object, state, description, changes_schedule}]
    `kind`, `slice_hint`, `slice_kind` and `matched_object` are the Wire
    session's proposals from the ticket's title and text. When `description`
    has both a `Kind:` and a `Wire step:` line (wire#337), those are read in
    place of the proposed kind and the recipe's steps, and the entry carries
    `kind_source: ticket`. Otherwise the output is exactly as before.
    """
    modality = payload.get("design_source") == "modality"
    links = payload.get("modality_links") or {}
    objects = payload.get("modality_objects") or {}
    in_release = set(payload.get("release_projects") or [])

    entries, questions, unmatched = [], [], {}
    for t in payload.get("tickets") or []:
        project = t.get("project")
        if in_release and project not in in_release:
            unmatched.setdefault(project, []).append(t["key"])
            continue
        # A ticket that states its kind and Wire steps (Kind: and Wire step:
        # lines) is read, not proposed. Without both lines nothing changes.
        stated = stated_kind_and_steps(t.get("description"))
        kind = stated[0] if stated else (t.get("kind") or "plain")
        slices, slice_kinds, source, check = [], [], None, False
        linked = links.get(t["key"])
        if modality and linked:
            linked = linked if isinstance(linked, list) else [linked]
            slices = list(linked)
            slice_kinds = [MML_TYPE_TO_SLICE_KIND.get(objects.get(o, "entity"), "other") for o in linked]
            source = "modality_link"
        elif modality and t.get("matched_object") in objects:
            slices = [t["matched_object"]]
            slice_kinds = [MML_TYPE_TO_SLICE_KIND.get(objects[t["matched_object"]], "other")]
            source = "modality_match"
            check = True
        else:
            hint = t.get("slice_hint") or WHOLE_RELEASE
            slices = hint if isinstance(hint, list) else [hint]
            sk = t.get("slice_kind") or ("release" if slices == [WHOLE_RELEASE] else "other")
            slice_kinds = [sk] * len(slices)
            source = "proposed"
            # Requirements, business rules and a milestone exit cover the
            # whole release by nature; nothing to check.
            check = not (slices == [WHOLE_RELEASE] and kind in ("requirements", "business_rules", "milestone_exit"))
        entries.append({
            "key": t["key"],
            "title": t.get("title", ""),
            "kind": kind,
            "slices": slices,
            "slice_kinds": slice_kinds,
            "slice_source": source,
            "needs_check": check,
            "blocked_by": list(t.get("blocked_by") or []),
            "steps_named": list(t.get("steps") or []),
        })
        if t.get("changes_schedule"):
            entries[-1]["changes_schedule"] = True
        if stated:
            entries[-1]["_stated_steps"] = stated[1]

    # Steps: a build ticket leaves out data_model where a design ticket covers
    # the same slice.
    design_slices = {s for e in entries if e["kind"] == "design" for s in e["slices"]}
    for e in entries:
        stated_steps = e.pop("_stated_steps", None)
        if stated_steps is not None:
            steps = list(stated_steps)
            e["kind_source"] = "ticket"
        elif e["steps_named"]:
            steps = e["steps_named"]
        else:
            steps = []
            for sk, sl in zip(e["slice_kinds"], e["slices"]):
                for st in recipe(e["kind"], sk, design_covered=sl in design_slices,
                                 changes_schedule=e.get("changes_schedule", False)):
                    if st not in steps:
                        steps.append(st)
        e["steps"] = steps
        del e["steps_named"]
        e["plain"] = not steps
        open_kinds = {"layer", "deliverable", "batch"}
        if e.get("kind_source") == "ticket" and e["plain"]:
            pass  # the ticket says no Wire step builds it ("Wire step: none")
        elif e["plain"] and (e["kind"] == "review" or set(e["slice_kinds"]) & open_kinds):
            e["plain"] = False
            questions.append({"ticket": e["key"], "question": "name_steps",
                              "text": "Which Wire steps does this ticket cover? They cannot be read from its slice."})
        elif e["plain"]:
            questions.append({"ticket": e["key"], "question": "plain_work",
                              "text": "No Wire command builds this. Track it as plain work, outside Wire's steps?"})
        elif e["needs_check"]:
            questions.append({"ticket": e["key"], "question": "check_slice",
                              "text": f"Proposed slice {', '.join(e['slices'])}. Correct?"})

    return {
        "tickets": entries,
        "questions": questions,
        "unmatched_projects": [{"project": p, "tickets": k} for p, k in sorted(unmatched.items())],
    }


# ---------------------------------------------------------------------------
# refresh: what changed in the tracker since the last import
# ---------------------------------------------------------------------------
COMPARED = ("title", "kind", "slices", "steps")


def refresh(ticket_map, tracker_tickets):
    """`tracker_tickets`: the new proposal (`propose()` output tickets), plus
    `state: cancelled` for tickets the tracker cancelled."""
    old = {t["key"]: t for t in ticket_map.get("tickets") or []}
    new = {t["key"]: t for t in tracker_tickets}
    changes = []
    for key, t in new.items():
        if key not in old:
            if t.get("state") != "cancelled":
                changes.append({"change": "new", "ticket": key, "proposal": {f: t.get(f) for f in COMPARED}})
            continue
        if t.get("state") == "cancelled":
            changes.append({"change": "removed", "ticket": key, "proposal": "close its ticket record as cancelled"})
            continue
        diff = {f: {"was": old[key].get(f), "now": t.get(f)} for f in COMPARED
                if t.get(f) is not None and t.get(f) != old[key].get(f)}
        if diff:
            changes.append({"change": "changed", "ticket": key, "fields": diff})
    for key in old:
        if key not in new:
            changes.append({"change": "removed", "ticket": key, "proposal": "close its ticket record as cancelled"})
    order = {"new": 0, "changed": 1, "removed": 2}
    changes.sort(key=lambda c: (order[c["change"]], c["ticket"]))
    return {"changes": changes}


# ---------------------------------------------------------------------------
# status: one row per slice, one cell per step
# ---------------------------------------------------------------------------
def _live_tickets(ticket_map, records):
    for t in ticket_map.get("tickets") or []:
        rec = records.get(t["key"], {})
        if rec.get("state") in ENDED_STATES:
            continue
        yield t, rec


def cells(ticket_map, records):
    """{slice: {artifact: {state, tickets}}}.

    A cell is complete when every live ticket covering it has merged and
    recorded a done result for the step. Blocked when any covering ticket is
    blocked. In progress when any covering ticket is open, awaiting review or
    awaiting its owner. Not started otherwise.
    """
    cover = {}
    for t, rec in _live_tickets(ticket_map, records):
        for sl in t.get("slices") or []:
            for st in t.get("steps") or []:
                if st == MILESTONE_STEP:
                    continue  # no column in the status table
                cover.setdefault(sl, {}).setdefault(step_artifact(st), []).append((t["key"], st, rec))
    out = {}
    for sl, arts in cover.items():
        out[sl] = {}
        for art, covering in arts.items():
            def done(st, rec):
                return bool(rec.get("merged")) and result_done(rec.get("results"), st)
            if all(done(st, rec) for _, st, rec in covering):
                state = "complete"
            elif any(rec.get("blocked") for _, _, rec in covering):
                state = "blocked"
            elif any(rec.get("state") in ACTIVE_STATES for _, _, rec in covering):
                state = "in_progress"
            else:
                state = "not_started"
            out[sl][art] = {"state": state, "tickets": sorted({k for k, _, _ in covering}, key=_key_order)}
    return out


def _key_order(key):
    m = re.match(r"^(.*?)(\d+)$", key)
    return (m.group(1), int(m.group(2))) if m else (key, 0)


def rollup(ticket_map, cell_map):
    """Each step's state for the release: complete when complete in every
    slice that has it."""
    out = {}
    for sl in cell_map:
        for art, cell in cell_map[sl].items():
            r = out.setdefault(art, {"slices": 0, "complete": 0})
            r["slices"] += 1
            r["complete"] += cell["state"] == "complete"
    for r in out.values():
        r["state"] = ("complete" if r["complete"] == r["slices"]
                      else "none" if r["complete"] == 0 else "partial")
    return out


def slice_order(ticket_map, cell_map):
    declared = [s["id"] for s in ticket_map.get("slices") or []]
    rest = sorted(s for s in cell_map if s not in declared)
    return [s for s in declared if s in cell_map] + rest


def status_markdown(ticket_map, cell_map, graph_order=None):
    arts = []
    for sl in cell_map:
        for a in cell_map[sl]:
            if a not in arts:
                arts.append(a)
    if graph_order:
        arts.sort(key=lambda a: graph_order.index(a) if a in graph_order else len(graph_order))
    lines = ["| Slice | " + " | ".join(arts) + " |", "|" + "---|" * (len(arts) + 1)]
    for sl in slice_order(ticket_map, cell_map):
        row = []
        for a in arts:
            c = cell_map[sl].get(a)
            row.append(f"{CELL_SYMBOL[c['state']]} {', '.join(c['tickets'])}" if c else "")
        lines.append(f"| {sl} | " + " | ".join(row) + " |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# runnable: what can start, per slice
# ---------------------------------------------------------------------------
def runnable(ticket_map, records, graph, release_artifacts=None, rulings=None, left_out_by=None):
    """For each ticket: done | in_progress | blocked | can_start | waiting | parked.

    `graph`: {artifact: {depends_on, disabled}} from load_graph().
    `release_artifacts`: status.md `artifacts:` block, for steps the ticket map
    does not cover (a design document produced for the whole release).
    `rulings`: [(artifact, dependency)] advisory gates a director has ruled on.
    `left_out_by`: {artifact: ruling id} from `leave_out.left_out_by()`. A
    dependency held on such an artifact, which status.md does not record as
    not_applicable, names the ruling and the fix in its reason (wire#437).
    """
    left_out_by = left_out_by or {}
    release_artifacts = release_artifacts or {}
    rulings = {tuple(r) for r in (rulings or [])}
    cm = cells(ticket_map, records)
    roll = rollup(ticket_map, cm)
    slices = {s["id"]: s for s in ticket_map.get("slices") or []}
    owners = {}
    steps_of = {t["key"]: list(t.get("steps") or []) for t, _ in _live_tickets(ticket_map, records)}
    for t, _ in _live_tickets(ticket_map, records):
        for sl in t.get("slices") or []:
            for st in t.get("steps") or []:
                if st != MILESTONE_STEP:
                    owners.setdefault((sl, step_artifact(st)), set()).add(t["key"])

    def upstream(sl):
        return list((slices.get(sl) or {}).get("depends_on") or [])

    def ticket_done(key):
        """Every cell the ticket covers is complete."""
        return all(cm[sl][a]["state"] == "complete" for (sl, a), keys in owners.items() if key in keys)

    def cell_meets(c, dep, action, outcome):
        """Whether a cell meets a dependency on `dep`'s `action` reaching
        `outcome`. The cell must be complete. Unless the dependency is the
        default (generate complete, which a complete cell always holds), a
        covering ticket's record must also hold the action at the outcome,
        or the release status must (a review held on the release branch).
        Returns (met, the action's value as recorded)."""
        if (action, outcome) == ("generate", "complete"):
            return c["state"] == "complete", None
        values = set()
        for key in c["tickets"]:
            for st in steps_of.get(key, ()):
                if step_artifact(st) == dep:
                    prog = step_progress(records.get(key, {}).get("results"), st)
                    v = NOT_APPLICABLE if left_out(prog, action) else prog.get(action)
                    if v:
                        values.add(v)
        release_entry = release_artifacts.get(dep)
        release_value = str((release_entry if isinstance(release_entry, dict) else {}).get(action) or "").lower()
        if c["state"] != "complete":
            # Not merged or not done. Name the action only when a record
            # holds it at another value (changes requested, a failed validate).
            other = sorted(values - {outcome, NOT_APPLICABLE})
            return False, other[0] if other else None
        if outcome in values or release_value == outcome:
            return True, outcome
        # A step every covering ticket, or the release status, records as not
        # applicable was left out: the dependency on it is met (Step 3 rule 7).
        if values == {NOT_APPLICABLE} or left_out(release_entry, action):
            return True, NOT_APPLICABLE
        if len(values) == 1:
            return False, next(iter(values))
        return False, release_value or "not_started"

    def requirement(sl, dep, entry):
        """The cells (or release state) a dependency on `dep` for slice `sl`
        resolves to. Every branch checks the action and outcome the
        dependency names. Returns (met, related_tickets, reason)."""
        node = (graph or {}).get(dep)
        if node and node.get("disabled"):
            return True, set(), None
        action = entry.get("action", "generate")
        outcome = str(entry.get("outcome", "complete")).lower()
        if dep in cm.get(sl, {}):
            found = [sl]
        else:
            found = [u for u in upstream(sl) if dep in cm.get(u, {})]
            if not found and dep in cm.get(WHOLE_RELEASE, {}):
                found = [WHOLE_RELEASE]
        if found:
            met_all, related, reasons = True, set(), []
            for s_id in found:
                c = cm[s_id][dep]
                related |= set(c["tickets"])
                met, actual = cell_meets(c, dep, action, outcome)
                if met:
                    continue
                met_all = False
                if actual is None:
                    reasons.append(f"{s_id}.{dep}")
                else:
                    # Name the action and outcome the dependency requires,
                    # and the value recorded for it.
                    reasons.append(f"{s_id}.{dep}: {dep}.{action} required {outcome}, was {actual}")
            return met_all, related, ", ".join(reasons) or None
        if dep in roll:
            # Other slices have this step and this one does not: the ticket
            # map, as confirmed, says the step does not apply to this slice.
            return True, set(), None
        action = entry.get("action", "generate")
        outcome = str(entry.get("outcome", "complete")).lower()
        release_entry = release_artifacts.get(dep)
        if left_out(release_entry, action):
            # The release left the step out (Step 3 rule 7).
            return True, set(), None
        recorded = release_entry if isinstance(release_entry, dict) else {}
        actual = str(recorded.get(action) or "not_started").lower()
        why = f"release {dep}.{action} required {outcome}, was {actual}"
        if dep in left_out_by:
            why += left_out_hint(left_out_by[dep])
        return actual == outcome, set(), why

    def linked_done(k):
        """A ticket a tracker link names is done when merged or closed, or
        when every cell it covers is complete."""
        r = records.get(k, {})
        if r.get("merged") or r.get("state") == "closed":
            return True
        return any(k in keys for keys in owners.values()) and ticket_done(k)

    results, links = [], []
    for t, rec in _live_tickets(ticket_map, records):
        key = t["key"]
        if MILESTONE_STEP in (t.get("steps") or []):
            # Outside the graph: waits only on the tickets its tracker links name.
            if rec.get("merged") and result_done(rec.get("results"), MILESTONE_STEP):
                results.append({"ticket": key, "state": "done"})
                continue
            waits = sorted((k for k in t.get("blocked_by") or [] if not linked_done(k)), key=_key_order)
            if rec.get("blocked"):
                item = {"ticket": key, "state": "blocked", "reason": rec["blocked"]}
            elif rec.get("state") in ACTIVE_STATES:
                item = {"ticket": key, "state": "in_progress"}
            elif waits:
                item = {"ticket": key, "state": "waiting"}
            else:
                item = {"ticket": key, "state": "can_start"}
            if waits:
                item["waits_on"] = waits
            results.append(item)
            continue
        own = {(sl, step_artifact(st)) for sl in t.get("slices") or [] for st in t.get("steps") or []}
        if not own:
            results.append({"ticket": key, "state": "plain"})
            continue
        if all(cm[sl][a]["state"] == "complete" for sl, a in own):
            results.append({"ticket": key, "state": "done"})
            continue
        structural, waits, reasons, parked = set(), set(), [], []
        for sl, art in sorted(own):
            entries = list(((graph or {}).get(art) or {}).get("depends_on") or [])
            # The same step in each upstream slice comes first.
            for u in upstream(sl) if art in BUILD_STEPS else []:
                if art in cm.get(u, {}):
                    entries.append({"artifact": art, "action": "generate", "outcome": "complete", "_upstream": u})
            for entry in entries:
                dep = entry["artifact"]
                if entry.get("_upstream"):
                    c = cm[entry["_upstream"]][art]
                    met, tickets, why = c["state"] == "complete", set(c["tickets"]), f"{entry['_upstream']}.{art}"
                else:
                    if (sl, dep) in own:
                        continue  # the ticket runs its own steps in order
                    met, tickets, why = requirement(sl, dep, entry)
                tickets.discard(key)
                structural |= tickets
                if met:
                    continue
                if entry.get("enforcement") == "advisory":
                    if (art, dep) not in rulings:
                        parked.append(f"proceed without {dep}?")
                    continue
                waits |= {k for k in tickets if not ticket_done(k)}
                reasons.append(why)
        if rec.get("blocked"):
            state = "blocked"
        elif rec.get("state") in ACTIVE_STATES:
            state = "in_progress"
        elif reasons:
            state = "waiting"
        elif parked:
            state = "parked"
        else:
            state = "can_start"
        item = {"ticket": key, "state": state}
        if rec.get("blocked"):
            item["reason"] = rec["blocked"]
        if waits or reasons:
            item["waits_on"] = sorted(waits, key=_key_order)
            item["unmet"] = sorted(set(reasons))
        if parked:
            item["needs_ruling"] = sorted(set(parked))
        results.append(item)

        tracker = set(t.get("blocked_by") or [])
        open_structural = {k for k in structural if not ticket_done(k)}
        missing = sorted(open_structural - tracker, key=_key_order)
        extra = sorted(tracker - structural, key=_key_order)
        if missing or extra:
            links.append({"ticket": key, "missing_in_tracker": missing, "not_in_wire_order": extra})
    return {"tickets": results, "link_check": links}


# ---------------------------------------------------------------------------
# merge-log: a merged ticket's run log rows, added to the release log
# ---------------------------------------------------------------------------
# A log Timestamp: `YYYY-MM-DD HH:MMZ` (UTC, from 4.4.3) or the older
# `YYYY-MM-DD HH:MM` (zone unknown). See log_time.py.
TS = log_time.PATTERN


def _rows(text):
    out = []
    for line in (text or "").splitlines():
        t = line.strip()
        if not (t.startswith("|") and t.endswith("|")):
            continue
        cells_ = [c.strip() for c in t[1:-1].split("|")]
        if not cells_ or not TS.match(cells_[0]):
            continue
        out.append(cells_)
    return out


# How much of the original Detail identifies a row already rolled up
# (wire#447). Rows rolled up before wire#448 were cut short and end in `…`;
# for those only the part that survived is compared.
DETAIL_KEY = 80


def _detail_key(text):
    """The part of an original Detail that identifies a row: `|` and the em
    dash older roll-ups wrote for it read as `/`, at most DETAIL_KEY
    characters."""
    return text.replace("|", "/").replace("\u2014", "/").strip()[:DETAIL_KEY]


def _already_rolled(key, truncated, seen):
    """Whether a ticket row (time, command, result, detail key) is already in
    the release log. A truncated release row matches on the part it kept."""
    if key in seen:
        return True
    time_, cmd, res, detail = key
    for stem in truncated.get((time_, cmd, res), []):
        if detail.startswith(stem):
            return True
    return False


def merge_log_counts(release_log, ticket_log, ticket, now):
    """`merge_log`, plus the counts for the stderr line: (rows, ticket rows
    read, ticket rows already present)."""
    existing = _rows(release_log)
    last = existing[-1][0] if existing else None
    stamp = log_time.not_before(last, now) if last else now
    seen = set()
    truncated = {}
    for r in existing:
        detail = r[3] if len(r) > 3 else ""
        m = re.match(rf"^ticket {re.escape(ticket)}, ran (\S+ \S+): ?(.*)$", detail)
        if not m:
            continue
        original = m.group(2)
        if original.endswith("\u2026"):
            truncated.setdefault((m.group(1), r[1], r[2]), []).append(_detail_key(original[:-1]))
        else:
            seen.add((m.group(1), r[1], r[2], _detail_key(original)))
    ticket_rows = sorted(enumerate(_rows(ticket_log)), key=lambda p: (p[1][0], p[0]))
    out = []
    present = 0
    for _, r in ticket_rows:
        original = r[3] if len(r) > 3 else ""
        # Only rows already in the release log are skipped: two rows of the
        # ticket log with the same time, command and result are both added.
        if _already_rolled((r[0], r[1], r[2], _detail_key(original)), truncated, seen):
            present += 1
            continue
        detail = f"ticket {ticket}, ran {r[0]}: {original}".replace("|", "/")
        cells_ = [stamp, r[1], r[2], detail] + r[4:]
        while len(cells_) < 9:
            cells_.append("n/a" if len(cells_) >= 6 else "unknown")
        out.append("| " + " | ".join(cells_) + " |")
    return out, len(ticket_rows), present


def merge_log(release_log, ticket_log, ticket, now):
    """Rows to append to the release execution_log.md.

    Each row keeps its command, result, by, session and metric cells. Its
    Timestamp is the time of the roll-up in UTC (`YYYY-MM-DD HH:MMZ`, never
    earlier than the release log's last UTC row), and its Detail starts
    `ticket <key>, ran <original time>:`, because execution_log.md is
    append-only and its timestamps must not go backwards
    (specs/utils/execution_log.md rules 1 and 6). The original time is copied
    as the ticket log wrote it: UTC with `Z`, or, for a row written before
    4.4.3, without a zone (never converted by guessing one). Rows are added
    in the order the ticket ran them.

    Detail is copied in full, with `|` written as `/` (wire#448). A row is
    skipped only when the release log already holds a row for the same
    ticket with the same original time, command, result and original Detail
    (its first 80 characters), so two rows that ran in the same minute with
    the same command and result are both rolled up (wire#447).
    """
    return merge_log_counts(release_log, ticket_log, ticket, now)[0]


# ---------------------------------------------------------------------------
# pr-review: a review result recorded from a merged pull request (4.4.3)
# ---------------------------------------------------------------------------
def _iso_to_log(text):
    """GitHub's `2026-10-17T14:30:12Z` as the log form `2026-10-17 14:30Z`."""
    value = _dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=_dt.timezone.utc)
    return log_time.format_utc(value)


# Assistant prefixes (wire#454, hosted#233): a review written by an assistant
# from a person's account starts with one. Governance lists them as
# `settings.assistant_prefixes`; the hosted agents pass them in.
DEFAULT_ASSISTANT_PREFIXES = ("[Grokbot for Mark]",)
REVIEW_OUTCOMES = {"APPROVED": "approved", "CHANGES_REQUESTED": "changes_requested", "COMMENTED": "commented"}
COMMENT_LIMIT = 500


def _matched_prefix(body, prefixes):
    text = (body or "").lstrip()
    for prefix in prefixes or ():
        if prefix and text.startswith(prefix):
            return prefix
    return None


def review_attribution(body, prefixes=DEFAULT_ASSISTANT_PREFIXES):
    """The assistant a review body names by its prefix (`[Grokbot for Mark]`
    gives `Grokbot for Mark`), or None."""
    prefix = _matched_prefix(body, prefixes)
    return prefix.strip().strip("[]").strip() if prefix else None


def by_cell(actor, via=None):
    """The log's By cell: the person, or the assistant on the person's
    account."""
    return f"{via} ({actor}'s account)" if via else actor


def _review_evidence(review, pr_url):
    if review.get("url"):
        return review["url"]
    rid = review.get("databaseId") or review.get("id")
    if pr_url and rid and str(rid).isdigit():
        return f"{pr_url}#pullrequestreview-{rid}"
    return pr_url


def review_events(pr, names=None, prefixes=DEFAULT_ASSISTANT_PREFIXES, kind="internal"):
    """One `review_events` entry per review read (approved, changes requested
    or commented), in the order they were submitted
    (specs/utils/status_sync.md Step 4g item 5): actor (the account's
    person), `via` (only when the body starts with an assistant prefix),
    date, kind, evidence (the review URL), comment (the body with the prefix
    removed, cut at 500 characters; "" when there is none) and outcome.
    Leaving out an entry already in the list (same evidence) is the
    writer's step."""
    names = names or {}
    out = []
    reviews = sorted((r for r in pr.get("reviews") or [] if str(r.get("state", "")).upper() in REVIEW_OUTCOMES),
                     key=lambda r: str(r.get("submittedAt", "")))
    for r in reviews:
        login = (r.get("author") or {}).get("login") or "unknown"
        event = {"actor": names.get(login, login)}
        via = review_attribution(r.get("body"), prefixes)
        if via:
            event["via"] = via
        event["date"] = _iso_to_log(r["submittedAt"])[:10] if r.get("submittedAt") else None
        event["kind"] = kind
        evidence = _review_evidence(r, pr.get("url"))
        if evidence:
            event["evidence"] = evidence
        body = (r.get("body") or "").strip()
        prefix = _matched_prefix(body, prefixes)
        if prefix:
            body = body[len(prefix):].strip()
        event["comment"] = body[:COMMENT_LIMIT]
        event["outcome"] = REVIEW_OUTCOMES[str(r["state"]).upper()]
        out.append(event)
    return out


def pr_review(artifact, ticket, pr, session, now, names=None, prefixes=DEFAULT_ASSISTANT_PREFIXES):
    """The execution-log row and status.md fields for a review result taken
    from a merged pull request's approval, not from a review command run
    (specs/utils/status_sync.md Step 4g).

    `pr`: `gh pr view <n> --json number,url,reviews` output:
        {number, url, reviews: [{author: {login}, state, submittedAt, body}]}
    `session`: what ran the roll-up (`orchestrator [<id>]`, a lane label,
        `typed` only when a person typed the roll-up). Never defaulted.
    `names`: {login: "Full Name"}; a login without a name is written as is.
    `prefixes`: assistant prefixes (wire#454); a review body starting with
        one was written by that assistant from the account's owner.

    By is the approver; Detail starts `recorded from PR #<n> approved by
    <name>`. When the approval carries an assistant prefix, By reads
    `<assistant> (<name>'s account)`. `review_events` holds every approving
    and changes-requested review with its comment and evidence. With no
    approving review, no result is recorded: the review is still owed, and
    the result says which command holds it.
    """
    names = names or {}
    events = review_events(pr, names, prefixes)
    approvals = sorted(
        (r for r in pr.get("reviews") or [] if str(r.get("state", "")).upper() == "APPROVED"),
        key=lambda r: str(r.get("submittedAt", "")))
    number, url = pr.get("number"), pr.get("url")
    if not approvals:
        out = {"recorded": False, "ticket": ticket, "artifact": artifact,
               "reason": f"PR #{number} merged with no approving review",
               "next": f"/wire:{artifact}-review"}
        if events:
            out["review_events"] = events  # a changes-requested review is still evidence
        return out

    def who_of(r):
        login = (r.get("author") or {}).get("login") or "unknown"
        return by_cell(names.get(login, login), review_attribution(r.get("body"), prefixes))
    approvers, people = [], []
    for r in approvals:
        login = (r.get("author") or {}).get("login") or "unknown"
        if who_of(r) not in approvers:
            approvers.append(who_of(r))
        if names.get(login, login) not in people:
            people.append(names.get(login, login))
    last = approvals[-1]
    by = who_of(last)
    approved_at = _iso_to_log(last["submittedAt"]) if last.get("submittedAt") else None
    who = " and ".join(approvers)
    detail = f"recorded from PR #{number} approved by {who} (ticket {ticket}"
    detail += f", approved {approved_at})" if approved_at else ")"
    detail = detail.replace("|", "/")
    row = "| " + " | ".join([now, f"/wire:{artifact}-review", "approved", detail, by.replace("|", "/"),
                             session or "unknown", "n/a", "n/a", "n/a"]) + " |"
    return {
        "recorded": True,
        "row": row,
        "status": {"review": "approved", "reviewed_by": ", ".join(people),
                   "reviewed_date": (approved_at or now)[:10], "review_pr": url},
        "review_events": events,
    }


# ---------------------------------------------------------------------------
# design-source: where a slice's table design comes from
# ---------------------------------------------------------------------------
def design_source(model_source, physical_tables, slice_table=None):
    """Returns one of:
        wire_data_model             Wire's data_model document, as now
        modality_physical           the Modality physical model; data_model-generate
                                    records it and lists gaps against Wire's rules
        wire_data_model_from_modality
                                    Wire's data_model document, designed from the
                                    Modality conceptual and logical layers
    """
    if model_source != "modality":
        return "wire_data_model"
    tables = {t.lower() for t in physical_tables or []}
    if not tables:
        return "wire_data_model_from_modality"
    if slice_table is not None and slice_table.split(".")[-1].lower() not in tables:
        return "wire_data_model_from_modality"
    return "modality_physical"


PHYSICAL_TABLE = re.compile(r'^\s*(?:table|physical_table)\s+"([^"]+)"', re.M)


def physical_tables(release_dir, status):
    root = status.get("modality_path")
    if not root:
        return []
    base = Path(root)
    if not base.is_absolute():
        base = (Path(release_dir) / root).resolve()
        if not base.exists():
            base = Path(root).resolve()
    folder = base / "models" / "physical"
    if not folder.is_dir():
        folder = base / "modality" / "models" / "physical"
    tables = []
    for path in sorted(folder.glob("*.mml")) if folder.is_dir() else []:
        tables += PHYSICAL_TABLE.findall(path.read_text())
    return tables


# ---------------------------------------------------------------------------
# scope: /wire:work in a ticket-built release
# ---------------------------------------------------------------------------
# specs/work.md "When to use it, and when not", in table order.
TRIGGERS = ["new_source", "new_concept", "grain_change_with_dependants",
            "security_or_residency", "production_cutover", "spans_deliverables", "unbounded"]
# Triggers the ticket map can answer: the new object is planned when it is a
# slice of this ticket.
PLANNABLE = {"new_source", "new_concept"}


def scope(ticket_map, request):
    """`request`: {ticket, adds: [{object, trigger}], triggers: [other triggers]}.

    Ticket in the map: each added source or table is accepted when it is one
    of this ticket's slices, refused otherwise. Other triggers apply as in
    /wire:work. Ticket not in the map: the ordinary /wire:work boundary check.
    """
    tickets = {t["key"]: t for t in ticket_map.get("tickets") or []}
    t = tickets.get(request.get("ticket"))
    adds = request.get("adds") or []
    other = [x for x in TRIGGERS if x in (request.get("triggers") or [])]
    if t is None:
        triggers = [x for x in TRIGGERS if x in other or any(a["trigger"] == x for a in adds)]
        return {"in_map": False, "outcome": "escalate" if triggers else "iteration", "triggers": triggers}
    mine = set(t.get("slices") or [])
    accepted, refused = [], []
    for a in adds:
        if a["trigger"] in PLANNABLE and a["object"] in mine:
            accepted.append(a["object"])
        else:
            refused.append({"object": a["object"], "trigger": a["trigger"]})
    # partial: the ticket starts without the refused objects, if the
    # consultant agrees; each refused object is offered a ticket of its own.
    outcome = "escalate" if other else "partial" if refused else "planned"
    return {"in_map": True, "outcome": outcome, "accepted": accepted, "refused": refused, "triggers": other}


# ---------------------------------------------------------------------------
# progress: one ticket's progress per step and action (4.2.6)
# ---------------------------------------------------------------------------
ACTIONS = ("generate", "validate", "review")
# A short result (`dbt: pass`) names the furthest action reached; the actions
# before it are implied done.
SHORT_RESULT_ACTION = {"complete": "generate", "pass": "validate", "fail": "validate",
                       "approved": "review", "changes_requested": "review"}
IMPLIED = {"generate": "complete", "validate": "pass", "review": "approved"}

# Commands whose run log rows count for a step besides `/wire:<step>-<action>`.
STEP_COMMANDS = {
    "dbt": ["dbt-staging", "dbt-integration", "dbt-warehouse"],
}

# Changed files that show a step's generate action was done, by path.
# Validate and review results are never inferred from files.
FILE_EVIDENCE = [
    ("business_rules", re.compile(r"(^|/)artifacts/business_rules\.(md|ya?ml)$")),
    ("requirements", re.compile(r"(^|/)requirements/requirements_specification\.md$")),
    ("data_model", re.compile(r"(^|/)design/data_model_specification\.md$|(^|/)modality/models/physical/[^/]+\.mml$")),
    ("seed_data", re.compile(r"(^|/)seeds/.+\.csv$")),
    ("dbt", re.compile(r"(^|/)models/.+\.sql$")),
    ("data_quality", re.compile(r"(^|/)models/.+\.ya?ml$|(^|/)tests/.+\.(sql|ya?ml)$")),
    ("semantic_layer", re.compile(r"\.(lkml|lookml)$|(^|/)(cubes|semantic_models)/.+\.ya?ml$")),
    ("dashboards", re.compile(r"\.dashboard\.lookml$|(^|/)dashboards/")),
]

# Groups for listing a ticket's changed files, first match wins.
FILE_GROUPS = [
    ("Wire record", re.compile(r"(^|/)\.wire/")),
    ("Design model", re.compile(r"(^|/)modality/")),
    ("dbt models", re.compile(r"(^|/)models/.+\.sql$")),
    ("Tests and docs", re.compile(r"(^|/)models/.+\.(ya?ml|md)$|(^|/)tests/")),
    ("Seeds", re.compile(r"(^|/)seeds/")),
    ("Semantic layer", re.compile(r"\.(lkml|lookml)$|(^|/)(cubes|semantic_models)/")),
    ("Other", re.compile(r".")),
]


def step_progress(results, step):
    """{action: value} recorded for one step. Reads both forms:
    the short form `dbt: pass` (the furthest action reached, earlier actions
    implied done) and the full form `dbt: {generate: complete, validate: pass}`."""
    value = (results or {}).get(step)
    if value is None or value == "":
        return {}
    if isinstance(value, dict):
        return {a: str(value[a]).lower() for a in ACTIONS if value.get(a) not in (None, "")}
    v = str(value).lower()
    if v == NOT_APPLICABLE:
        # `conceptual_model: not_applicable`: the ticket left the step out.
        return {a: NOT_APPLICABLE for a in ACTIONS}
    action = SHORT_RESULT_ACTION.get(v)
    if not action:
        return {}
    out = {}
    for a in ACTIONS:
        if a == action:
            out[a] = v
            break
        out[a] = IMPLIED[a]
    return out


def result_done(results, step):
    """A step is done when its record holds at least one action and every
    action it holds is done. `dbt: pass` and `dbt: {generate: complete,
    validate: pass}` are done; `{generate: complete, validate: fail}` is not."""
    prog = step_progress(results, step)
    return bool(prog) and all(v in DONE_RESULTS or v == NOT_APPLICABLE for v in prog.values())


def _command_step_action(command, steps):
    m = re.match(r"^/wire:(.+)-(generate|validate|review)$", (command or "").strip())
    if not m:
        return None
    cmd, action = m.group(1), m.group(2)
    for st in steps:
        art = step_artifact(st)
        if cmd == art or cmd in STEP_COMMANDS.get(art, []):
            return st, action
    return None


def ticket_rows(ticket, ticket_log_rows, release_log_rows):
    """The ticket's activity: its own run log, or, when it has none (work done
    before the import, or before the run log existed), the release log rows
    that name the ticket. Returns (source, rows in time order)."""
    if ticket_log_rows:
        rows, source = list(ticket_log_rows), "ticket log"
    else:
        pat = re.compile(rf"(?<![\w-]){re.escape(ticket)}(?!\w)(?!-\d)")
        rows = [r for r in release_log_rows or [] if any(pat.search(str(v)) for v in r.values())]
        source = "release log" if rows else None
    order = sorted(enumerate(rows), key=lambda p: (str(p[1].get("Timestamp", "")), p[0]))
    return source, [r for _, r in order]


def found_results(steps, rows, files):
    """{step: {action: {value, evidence}}} that the ticket's log rows and
    changed files show. A log row gives the action's result (the latest row
    wins); a changed file only shows that a generate was done."""
    out = {}
    for r in rows or []:
        hit = _command_step_action(r.get("Command"), steps)
        result = str(r.get("Result", "")).strip().lower()
        if not hit or result not in SHORT_RESULT_ACTION:
            continue
        st, action = hit
        out.setdefault(st, {})[action] = {"value": result,
                                          "evidence": f"{r.get('Command')} {result}, {r.get('Timestamp', '')}".strip(", ")}
    for st in steps:
        if "generate" in out.get(st, {}):
            continue
        pat = dict(FILE_EVIDENCE).get(step_artifact(st))
        hits = [f["path"] for f in files or [] if pat and pat.search(f["path"]) and f.get("status") != "D"]
        if hits:
            out.setdefault(st, {})["generate"] = {
                "value": "complete",
                "evidence": f"{len(hits)} file{'s' if len(hits) != 1 else ''} changed on the branch"}
    return out


def progress(steps, results, rows, files, has_step=None):
    """One entry per Wire step the ticket covers, each action marked
    `recorded` (the ticket record holds it), `found` (its logs or changed
    files show it, the record does not) or `not_done`. `has_step(step,
    action)` limits the actions to those the step has; default all three."""
    found = found_results(steps, rows, files)
    out, counts = [], {"recorded": 0, "found": 0, "not_done": 0}
    for st in steps:
        art = step_artifact(st)
        rec = step_progress(results, st)
        acts = {}
        for a in ACTIONS:
            if has_step and not has_step(art, a):
                continue
            if a in rec:
                acts[a] = {"state": "recorded", "value": rec[a]}
            elif a in found.get(st, {}):
                acts[a] = {"state": "found", **found[st][a]}
            else:
                acts[a] = {"state": "not_done"}
            counts[acts[a]["state"]] += 1
        out.append({"step": st, "actions": acts})
    return {"steps": out, "counts": counts}


def missing_results(ticket, steps, results, rows, files, has_step=None):
    """status-sync Step 4h: the results a ticket's evidence shows and its
    record does not hold, as proposals. Each proposal keeps its evidence."""
    p = progress(steps, results, rows, files, has_step)
    out = []
    for s in p["steps"]:
        for a, x in s["actions"].items():
            if x["state"] == "found":
                out.append({"ticket": ticket, "step": s["step"], "action": a,
                            "proposed": x["value"], "evidence": x["evidence"]})
    return out


def group_files(files):
    groups = {}
    for f in files or []:
        name = next(n for n, pat in FILE_GROUPS if pat.search(f["path"]))
        groups.setdefault(name, []).append(f)
    order = [n for n, _ in FILE_GROUPS]
    return [{"name": n, "files": sorted(groups[n], key=lambda f: f["path"])} for n in order if n in groups]


# --- the branch's changed files (read-only git) ---------------------------
_GIT_ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")


def _git(repo, *args):
    try:
        out = subprocess.run(["git", "-C", str(repo), "--no-pager", *args], capture_output=True,
                             text=True, timeout=15, env=_GIT_ENV)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout if out.returncode == 0 else None


def _ref(repo, name):
    for cand in (f"refs/heads/{name}", f"refs/remotes/origin/{name}", name):
        sha = _git(repo, "rev-parse", "--verify", "--quiet", f"{cand}^{{commit}}")
        if sha:
            return sha.strip()
    return None


def _merge_commit(repo, branch, merges_text=None):
    """The newest merge commit whose subject names the branch: a GitHub pull
    request merge (`from <owner>/<branch>`) or a git merge (`Merge branch
    '<branch>'`, `Merge remote-tracking branch 'origin/<branch>'`)."""
    if merges_text is None:
        merges_text = _git(repo, "log", "--all", "--merges", "--format=%H%x09%P%x09%s") or ""
    b = re.escape(branch)
    pat = re.compile(rf"(?:from [^/\s]+/{b}$|Merge (?:remote-tracking )?branch '(?:origin/)?{b}'(?: |$))")
    for line in merges_text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and pat.search(parts[2]):
            parents = parts[1].split()
            if len(parents) >= 2:
                return {"sha": parts[0], "base": parents[0], "tip": parents[1]}
    return None


def branch_files(repo, branch, bases=(), merges_text=None):
    """The files a ticket branch changed, from the point it left its base.

    Merged branch: the newest merge commit naming it gives both sides, so this
    works after the branch is deleted. Open branch: the first of `bases` that
    exists. Returns {branch, base, merged, files: [{path, status, added,
    deleted}], added, deleted} or {error}."""
    if not branch:
        return {"error": "No branch is recorded for this ticket."}
    if _git(repo, "rev-parse", "--git-dir") is None:
        return {"error": "Not a git repository."}
    merge = _merge_commit(repo, branch, merges_text)
    if merge:
        tip, base_sha, base_name, merged = merge["tip"], merge["base"], None, True
    else:
        tip = _ref(repo, branch)
        if not tip:
            return {"error": f"Branch {branch} is not in this clone. Fetch it to list its files."}
        base_sha = base_name = None
        for b in bases:
            sha = _ref(repo, b)
            if sha and sha != tip:
                base_sha, base_name = sha, b
                break
        if not base_sha:
            return {"error": "No base branch found to compare the ticket branch with."}
        merged = False
    fork = (_git(repo, "merge-base", base_sha, tip) or "").strip()
    if not fork:
        return {"error": "The ticket branch and its base share no history."}
    status = _git(repo, "diff", "--name-status", "--no-renames", fork, tip)
    numstat = _git(repo, "diff", "--numstat", "--no-renames", fork, tip)
    if status is None or numstat is None:
        return {"error": "git diff failed."}
    counts = {}
    for line in numstat.splitlines():
        a, d, path = line.split("\t", 2)
        counts[path] = (int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0)
    files = []
    for line in status.splitlines():
        st, path = line.split("\t", 1)
        add, dele = counts.get(path, (0, 0))
        files.append({"path": path, "status": st[0], "added": add, "deleted": dele})
    files.sort(key=lambda f: f["path"])
    return {"branch": branch, "base": base_name, "merged": merged, "files": files,
            "added": sum(f["added"] for f in files), "deleted": sum(f["deleted"] for f in files)}


BRANCH_ROW = re.compile(r"^\|\s*Branch\s*\|\s*`?([^\s|`]+)", re.M)


def ticket_branch(record, record_text="", iteration_rows=None, ticket=None):
    """The ticket's branch: `branch:` in the record's front matter, else the
    Branch row of the record's table, else the release's Iterations table."""
    if record.get("branch"):
        return str(record["branch"])
    m = BRANCH_ROW.search(record_text or "")
    if m:
        return m.group(1)
    for row in iteration_rows or []:
        if row.get("Ticket") == ticket and row.get("Branch"):
            return row["Branch"].strip("`").split()[0]
    return None


def release_bases(release_name, status=None):
    """Branches an open ticket branch is compared with, in order."""
    out = []
    if status and status.get("release_branch"):
        out.append(str(status["release_branch"]))
    out += [f"release/{release_name}", "main", "master"]
    return out


def ticket_progress(release_dir, ticket, repo=None, bases=None, has_step=None,
                    parse_rows=None, iteration_rows=None, merges_text=None):
    """Everything `progress` reports for one ticket of a release folder."""
    rel = Path(release_dir)
    tmap = load_map(rel)
    t = next((x for x in tmap.get("tickets") or [] if x["key"] == ticket), None)
    if t is None:
        raise SystemExit(f"{ticket} is not in the ticket map.")
    rec_path = rel / "iterations" / f"{ticket}.md"
    rec_text = rec_path.read_text(encoding="utf-8", errors="replace") if rec_path.exists() else ""
    rec = _front_matter(rec_text)
    parse_rows = parse_rows or _dict_rows
    tlog = rel / "iterations" / f"{ticket}.execution_log.md"
    rlog = rel / "execution_log.md"
    source, rows = ticket_rows(ticket,
                               parse_rows(tlog.read_text(encoding="utf-8", errors="replace")) if tlog.exists() else [],
                               parse_rows(rlog.read_text(encoding="utf-8", errors="replace")) if rlog.exists() else [])
    if iteration_rows is None:
        iteration_rows = iteration_table(rel)
    branch = ticket_branch(rec, rec_text, iteration_rows, ticket)
    files = {"error": "No branch is recorded for this ticket."}
    if branch:
        root = repo or (_git(rel, "rev-parse", "--show-toplevel") or "").strip() or rel
        files = branch_files(root, branch, bases if bases is not None else release_bases(rel.name, load_status(rel)), merges_text)
    steps = t.get("steps") or []
    flist = files.get("files") or []
    p = progress(steps, rec.get("results"), rows, flist, has_step)
    return {
        "ticket": ticket, "merged": bool(rec.get("merged")), "branch": branch,
        "progress": p["steps"], "counts": p["counts"],
        "missing": missing_results(ticket, steps, rec.get("results"), rows, flist, has_step),
        "files": dict(files, groups=group_files(flist)) if "files" in files else files,
        "activity": {"source": source, "rows": rows},
    }


def iteration_table(release_dir):
    """Rows of the `## Iterations` table in status.md."""
    path = Path(release_dir) / "status.md"
    if not path.exists():
        return []
    m = re.search(r"^##\s+Iterations\s*$(.*?)(?=^##\s|\Z)", path.read_text(encoding="utf-8", errors="replace"), re.M | re.S)
    return _dict_rows(m.group(1), "ticket") if m else []


def _dict_rows(text, first="timestamp"):
    """Rows of the first Markdown table whose header starts with `first`, as
    dicts keyed by the header row."""
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        cells_ = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
        if cells_ and cells_[0].lower() == first:
            out = []
            for row in lines[i + 2:]:
                if not row.strip().startswith("|"):
                    break
                vals = [c.strip() for c in row.strip().strip("|").split("|")]
                out.append({h: (vals[j] if j < len(vals) else "") for j, h in enumerate(cells_)})
            return out
    return []


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# One tracker release per Wire release (wire#423): the saved filter, which
# release holds a ticket, and tickets held by two releases or by none.
# ---------------------------------------------------------------------------
FILTER_KINDS = ("release", "label", "jql")


def tracker_filter(ticket_map):
    """The filter the last import used, as {kind, value}, or None. A plain
    string is a tracker release name."""
    f = (ticket_map or {}).get("tracker_filter")
    if not f:
        return None
    if isinstance(f, str):
        return {"kind": "release", "value": f}
    kind, value = f.get("kind"), f.get("value")
    return {"kind": kind, "value": str(value)} if kind in FILTER_KINDS and value else None


def release_marker(status):
    """`jira.release` in status.md: the tracker release that is this Wire release's own."""
    value = ((status or {}).get("jira") or {}).get("release")
    return str(value) if value else None


def filter_state(status, ticket_map):
    """Whether status.md's marker and the ticket map's saved filter agree.
    `unset`: neither is recorded, so the import asks. `marker_only`: the
    marker is set and no import has used it yet, so the import uses it.
    `ok`: use the saved filter with no prompt. `differs`: stop and ask."""
    marker, saved = release_marker(status), tracker_filter(ticket_map)
    if not marker and not saved:
        return {"state": "unset", "filter": None}
    if marker and not saved:
        return {"state": "marker_only", "filter": {"kind": "release", "value": marker}}
    if not marker:
        return {"state": "ok", "filter": saved}
    if saved == {"kind": "release", "value": marker}:
        return {"state": "ok", "filter": saved}
    return {"state": "differs", "filter": None, "marker": marker, "saved": saved}


def _jql_text(value):
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def jira_jql(project, flt):
    """The JQL an import runs: the project, narrowed by the saved filter."""
    base = f"project = {_jql_text(project)}"
    if not flt:
        return base
    if flt["kind"] == "release":
        return f"{base} AND fixVersion = {_jql_text(flt['value'])}"
    if flt["kind"] == "label":
        return f"{base} AND labels = {_jql_text(flt['value'])}"
    return f"{base} AND ({flt['value']})"


def load_maps(releases_dir):
    """{release folder name: ticket map} for every release under `releases_dir` that has one."""
    out = {}
    root = Path(releases_dir)
    if not root.is_dir():
        return out
    for path in sorted(root.glob("*/tickets.yaml")):
        data = yaml.safe_load(path.read_text()) or {}
        out[path.parent.name] = data
    return out


def holders(maps):
    """{ticket key: [release, ...]} across every ticket map, releases in name order."""
    out = {}
    for name in sorted(maps):
        for t in (maps[name] or {}).get("tickets") or []:
            out.setdefault(str(t["key"]), []).append(name)
    return out


def place(ticket, maps, named=None):
    """Where a ticket belongs, for /wire:work before it writes anything.
    `here`: only the named release holds it. `found`: no release was named
    and one holds it. `other`: the named release does not hold it and
    another does. `several`: more than one release holds it. `none`: no
    ticket map holds it (look in the tracker next)."""
    held = holders(maps).get(str(ticket), [])
    out = {"ticket": str(ticket), "releases": held}
    if not held:
        return {**out, "placement": "none"}
    if len(held) > 1:
        return {**out, "placement": "several"}
    if named is None:
        return {**out, "placement": "found", "release": held[0]}
    if held[0] == named:
        return {**out, "placement": "here", "release": named}
    return {**out, "placement": "other", "release": held[0]}


def overlap(release, maps, keys=None):
    """Tickets another release already holds: of `keys` (tickets an import
    is about to map), else of the release's own map."""
    held = holders(maps)
    if keys is None:
        keys = [str(t["key"]) for t in (maps.get(release) or {}).get("tickets") or []]
    out = []
    for key in sorted({str(k) for k in keys}, key=_key_order):
        others = [r for r in held.get(key, []) if r != release]
        if others:
            out.append({"ticket": key, "also_in": others})
    return out


def unplaced(tracker_tickets, markers):
    """Tickets the tracker puts in no Wire release's tracker release, or in
    more than one. `tracker_tickets`: [{key, fix_versions: [...]}].
    `markers`: {release folder name: its tracker release}. Asked once at
    import: "which release?"."""
    by_marker = {}
    for name in sorted(markers):
        if markers[name]:
            by_marker.setdefault(markers[name], []).append(name)
    out = []
    for t in sorted(tracker_tickets, key=lambda x: _key_order(str(x["key"]))):
        found = sorted({r for v in t.get("fix_versions") or [] for r in by_marker.get(v, [])})
        if not found:
            out.append({"ticket": str(t["key"]), "problem": "no_release", "releases": []})
        elif len(found) > 1:
            out.append({"ticket": str(t["key"]), "problem": "several_releases", "releases": found})
    return out


def backfill(ticket_map, tracker_tickets, marker, markers=None):
    """A release imported before it had a tracker release (wire#423 step
    2.9): which tickets already in its map to add to `marker`, asked once for
    the whole list. `tracker_tickets`: [{key, fix_versions}] as the tracker
    holds them now. `markers`: {release folder name: its tracker release} for
    the other releases. `add`: the ticket is in no other Wire release's
    tracker release. `held_elsewhere`: it is in another Wire release's, so it
    would end up in two; asked about separately. `already`: it has the
    marker. `not_in_tracker`: the map holds a key the tracker did not return."""
    by_key = {str(t["key"]): list(t.get("fix_versions") or []) for t in tracker_tickets or []}
    others = {}
    for name, value in sorted((markers or {}).items()):
        if value and value != marker:
            others.setdefault(value, []).append(name)
    out = {"marker": marker, "add": [], "held_elsewhere": [], "already": [], "not_in_tracker": []}
    keys = sorted({str(t["key"]) for t in (ticket_map or {}).get("tickets") or []}, key=_key_order)
    for key in keys:
        if key not in by_key:
            out["not_in_tracker"].append(key)
            continue
        versions = by_key[key]
        if marker in versions:
            out["already"].append(key)
            continue
        elsewhere = sorted({r for v in versions for r in others.get(v, [])})
        if elsewhere:
            out["held_elsewhere"].append({"ticket": key, "releases": elsewhere})
        else:
            # Fix versions is replaced whole on an edit, so the new list keeps
            # the ticket's existing versions and adds the marker.
            out["add"].append({"ticket": key, "fix_versions": versions + [marker]})
    return out


def marker_summary(release_dir, maps=None):
    """What /wire:status and Studio show about a release's tracker release
    (wire#423 step 2.10): the marker, the saved filter and whether they agree,
    and the tickets another release's map also holds."""
    rel = Path(release_dir)
    status = load_status(rel)
    maps = load_maps(rel.parent) if maps is None else maps
    own = maps.get(rel.name) or {}
    state = filter_state(status, own)
    return {
        "release": rel.name,
        "marker": release_marker(status),
        "filter": tracker_filter(own),
        "filter_state": state["state"],
        "shared": overlap(rel.name, maps),
    }


# Rows written under the wrong release (wire#423 step 2.7). The log is
# append-only, so the rows are copied to the release the ticket belongs to,
# and the release they were written in gets one row that says where they went.
COPIED = re.compile(r"^copied from (\S+), ran (\S+ \S+): ?(.*)$")
COPY_NOTE = re.compile(r"^ticket (\S+): \d+ rows? copied to (\S+)")


def _names(ticket):
    return re.compile(rf"(?<![\w-]){re.escape(str(ticket))}(?!\w)(?!-\d)")


def _ticket_log_rows(log_text, ticket):
    """Rows of a release log that name the ticket, leaving out the rows a
    copy wrote (the note, and rows copied in from another release)."""
    pat = _names(ticket)
    out = []
    for r in _rows(log_text):
        detail = r[3] if len(r) > 3 else ""
        if COPY_NOTE.match(detail) or COPIED.match(detail):
            continue
        if any(pat.search(c) for c in r[1:4]):
            out.append(r)
    return out


def copy_rows(from_log, to_log, ticket, from_release, now):
    """Rows to append to the release the ticket belongs to, and the one note
    row to append to the release they were written in.

    Each copied row keeps its command, result, by, session and metric cells.
    Its Timestamp is the time of the copy (never earlier than the target
    log's last row) and its Detail starts `copied from <release>, ran
    <original time>:`, as merge-log does. A row already copied (same release,
    original time, command, result and Detail) is skipped, so a second run
    adds nothing. The note row says how many rows were copied and to where;
    no note is written when nothing is copied."""
    existing = _rows(to_log)
    last = existing[-1][0] if existing else None
    stamp = log_time.not_before(last, now) if last else now
    seen = set()
    for r in existing:
        m = COPIED.match(r[3] if len(r) > 3 else "")
        if m and m.group(1) == from_release:
            seen.add((m.group(2), r[1], r[2], _detail_key(m.group(3))))
    copied, present = [], 0
    for _, r in sorted(enumerate(_ticket_log_rows(from_log, ticket)), key=lambda p: (p[1][0], p[0])):
        original = r[3] if len(r) > 3 else ""
        if (r[0], r[1], r[2], _detail_key(original)) in seen:
            present += 1
            continue
        detail = f"copied from {from_release}, ran {r[0]}: {original}".replace("|", "/")
        cells_ = [stamp, r[1], r[2], detail] + r[4:]
        while len(cells_) < 9:
            cells_.append("n/a" if len(cells_) >= 6 else "unknown")
        copied.append("| " + " | ".join(cells_) + " |")
    return {"rows": copied, "already_copied": present}


def copy_note(from_log, ticket, to_release, count, now, by, session):
    """The row the release the rows were written in gets: they stay, and this
    says where they went."""
    rows = _rows(from_log)
    stamp = log_time.not_before(rows[-1][0], now) if rows else now
    plural = "row" if count == 1 else "rows"
    detail = f"ticket {ticket}: {count} {plural} copied to {to_release}, where the ticket belongs (wire#423)"
    return f"| {stamp} | /wire:status-sync | complete | {detail} | {by} | {session} | n/a | n/a | n/a |"


def misplaced(release_dir, maps=None):
    """Tickets whose rows sit in this release's log while another release's
    ticket map holds them and this one does not, with the rows not yet copied
    there. For /wire:status-sync and /wire:work before a switch."""
    rel = Path(release_dir)
    maps = load_maps(rel.parent) if maps is None else maps
    held = holders(maps)
    log = rel / "execution_log.md"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    out = []
    for key in sorted(held, key=_key_order):
        owners = held[key]
        if rel.name in owners or len(owners) != 1:
            continue
        rows = _ticket_log_rows(text, key)
        if not rows:
            continue
        target = rel.parent / owners[0] / "execution_log.md"
        to_text = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
        pending = copy_rows(text, to_text, key, rel.name, "1970-01-01 00:00Z")["rows"]
        if pending:
            out.append({"ticket": key, "belongs_to": owners[0], "rows": len(rows), "not_yet_copied": len(pending)})
    return out


# ---------------------------------------------------------------------------
# ticket-ref: the ticket a branch belongs to, for PR titles, PR bodies and
# commit messages (wire#479 K1 and K2)
# ---------------------------------------------------------------------------
KEY_IN_BRANCH = re.compile(r"(?:^|/)([A-Z][A-Z0-9]+-\d+)(?=$|[-_/.])")
TICKET_ROW = re.compile(r"^\|\s*Ticket\s*\|(.*)\|\s*$", re.M)
PR_ROW = re.compile(r"^\|\s*PR\s*\|(.*)\|\s*$", re.M)
URL = re.compile(r"https?://[^\s,|)>]+")


def _record_branch(rec, text):
    if rec.get("branch"):
        return str(rec["branch"])
    m = BRANCH_ROW.search(text or "")
    return m.group(1) if m else None


def ticket_ref(release_dir, branch):
    """The ticket the branch belongs to, and its link. The key comes from the
    ticket record whose branch is this branch, else from the branch name
    (`ABC-117-...`, `ticket/ABC-117-...`). The link comes from the record's
    Ticket row, else the ticket map's `url`, else `jira.ticket_url` or
    `linear.issue_url` in status.md. `missing` says what to fill in when a
    ticket branch has no link; a pull request in a release built from
    tickets is refused while it is set. `other_prs`: the pull requests the
    record already lists (the ticket's other PR, to link both ways)."""
    rel = Path(release_dir)
    status = load_status(rel)
    tickets_release = status.get("delivery") == "tickets"
    key, source, rec_text = None, None, ""
    itdir = rel / "iterations"
    if branch and itdir.is_dir():
        for path in sorted(itdir.glob("*.md")):
            if path.name.endswith(".execution_log.md"):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if _record_branch(_front_matter(text), text) == branch:
                key, source, rec_text = path.stem, "ticket record", text
                break
    if key is None and branch:
        m = KEY_IN_BRANCH.search(branch)
        if m:
            key, source = m.group(1), "branch name"
            path = itdir / f"{key}.md"
            if path.is_file():
                rec_text = path.read_text(encoding="utf-8", errors="replace")
    url, url_source = None, None
    if rec_text:
        m = TICKET_ROW.search(rec_text)
        if m and URL.search(m.group(1)):
            url, url_source = URL.search(m.group(1)).group(0), f"iterations/{key}.md"
    if url is None and key:
        entry = next((t for t in load_map(rel).get("tickets") or [] if str(t.get("key")) == key), None)
        if entry and entry.get("url"):
            url, url_source = str(entry["url"]), "tickets.yaml"
    if url is None:
        for block, field in (("jira", "ticket_url"), ("linear", "issue_url")):
            value = (status.get(block) or {}).get(field)
            if value:
                url, url_source = str(value), f"status.md {block}.{field}"
                break
    other_prs = []
    if rec_text:
        for m in PR_ROW.finditer(rec_text):
            other_prs += URL.findall(m.group(1))
    missing = None
    if key and url is None:
        missing = (f"No link for {key}: add its URL to the Ticket row of iterations/{key}.md "
                   f"or to its entry in tickets.yaml (url:).")
    return {
        "branch": branch, "ticket": key, "source": source, "url": url, "url_source": url_source,
        "other_prs": other_prs, "tickets_release": tickets_release,
        "refuse": bool(tickets_release and key and url is None), "missing": missing,
    }


def with_key(text, key):
    """A PR title or commit subject that starts with the ticket key. Text
    that already starts with the key (`ABC-117: `, `ABC-117 `, `[ABC-117]`)
    is left as it is."""
    text = (text or "").strip()
    if not key or re.match(rf"^\[?{re.escape(key)}\]?(?![\w-])", text):
        return text
    return f"{key}: {text}"


# ---------------------------------------------------------------------------
# phase and artifact-summary: current_phase and the Artifact Status Summary
# table, from front matter (wire#453)
# ---------------------------------------------------------------------------
STEP_SYMBOL = {
    "complete": "✅", "pass": "✅", "approved": "✅",
    "in_progress": "🔄",
    "fail": "❌", "changes_requested": "❌",
    "not_started": "⏸️", "pending": "⏸️", "": "⏸️",
    "blocked": "⚠️",
    "not_applicable": "N/A",
}


def _normal_artifacts(status):
    """status.md `artifacts:`, with the 3.x body block read when the front
    matter has none, and a scalar entry (`uat: not_applicable`) read as that
    value for every step."""
    arts = status.get("artifacts") or {}
    out = {}
    for art, entry in (arts if isinstance(arts, dict) else {}).items():
        out[art] = entry if isinstance(entry, dict) else {s: entry for s in ("generate", "validate", "review")}
    return out


def _release_status(release_dir):
    path = Path(release_dir) / "status.md"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    status = dict(_front_matter(text))
    if not status.get("artifacts"):
        body = status_file.body_artifacts(text)[0]
        if body:
            status["artifacts"] = body.get("artifacts", body)
    return status


def resolve_release(release_dir, status=None):
    """Studio's runnable-set resolver (studio/wire_studio/runnable.py, the
    executable form of specs/utils/runnable_set.md) over the release, with
    the steps the ticket map covers putting optional artifacts in scope.
    Returns (resolved, artifacts as recorded)."""
    root = HERE.parent
    if str(root / "studio") not in sys.path:
        sys.path.insert(0, str(root / "studio"))
    from wire_studio.framework import Framework  # noqa: E402
    from wire_studio.record import read_rulings  # noqa: E402
    from wire_studio.runnable import resolve  # noqa: E402
    status = dict(status if status is not None else _release_status(release_dir))
    arts = _normal_artifacts(status)
    status["artifacts"] = arts
    steps = []
    if (Path(release_dir) / "tickets.yaml").exists():
        steps = sorted({step_artifact(st) for t in load_map(release_dir)["tickets"] for st in t.get("steps") or []})
    _rulings, decisions_md = read_rulings(release_dir)
    return resolve(Framework(root), status, decisions_md, ticket_steps=steps), arts


def _all_not_applicable(entry, steps):
    present = [s for s in steps if s in entry]
    return bool(present) and all(entry.get(s) == "not_applicable" for s in steps)


def current_phase(resolved, artifacts):
    """The first phase, in release-type order, holding a required, in-scope
    artifact whose last step is not done; `complete` when there is none. An
    artifact is out of scope when its phase is disabled by the profile, it is
    optional and not requested, or status.md records it `not_applicable`."""
    for a in resolved["graph"]:
        if not a["required"] or a["state"] in ("complete", "not applicable"):
            continue
        if _all_not_applicable(artifacts.get(a["id"], {}), list(a["steps"])):
            continue
        return a["phase"]
    return "complete"


def artifact_summary(resolved, artifacts):
    """One row per artifact of the release type, in graph order: phase, the
    recorded value per step (None when the artifact has no such step) and
    whether it is ready."""
    rows = []
    for a in resolved["graph"]:
        entry = artifacts.get(a["id"], {})
        out_of_scope = a["state"] == "not applicable"
        cells_ = {}
        for s in ("generate", "validate", "review"):
            if s not in a["steps"]:
                cells_[s] = None
            elif s in entry and entry[s] not in (None, ""):
                cells_[s] = str(entry[s])
            else:
                cells_[s] = "not_applicable" if out_of_scope else "not_started"
        present = [v for v in cells_.values() if v is not None]
        if out_of_scope or (present and all(v == "not_applicable" for v in present)):
            ready = "not_applicable"
        else:
            ready = "yes" if a["state"] == "complete" else "no"
        rows.append({"phase": a["phase"], "phase_name": a["phase_name"], "artifact": a["id"],
                     **cells_, "ready": ready})
    return rows


def artifact_summary_markdown(rows):
    def sym(v):
        if v is None:
            return "-"
        return STEP_SYMBOL.get(v, f"`{v}`")
    lines = ["| Phase | Artifact | Generate | Validate | Review | Ready |",
             "|-------|----------|----------|----------|---------|-------|"]
    last = None
    for r in rows:
        phase = f"**{r['phase_name']}**" if r["phase"] != last else ""
        last = r["phase"]
        ready = {"yes": "✅", "no": "❌", "not_applicable": "N/A"}[r["ready"]]
        lines.append(f"| {phase} | {r['artifact']} | {sym(r['generate'])} | {sym(r['validate'])} | "
                     f"{sym(r['review'])} | {ready} |")
    lines.append("")
    lines.append("**Legend**: ✅ Complete | 🔄 In Progress | ❌ Failed | ⏸️ Not Started | ⚠️ Blocked | N/A (not applicable)")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# summary: the release summary a ticket run reads first (hosted#230)
# ---------------------------------------------------------------------------
SUMMARY_MAX_LINES = 149
SUMMARY_CAPS = {"context_rules": 30, "artifacts": 30, "slices": 25, "parked": 12, "rulings": 10, "tickets": 25, "rules": 12}


def _capped(items, cap, more):
    """At most `cap` items; the rest counted on one line that names where
    they are."""
    items = list(items)
    if len(items) <= cap:
        return items
    return items[:cap] + [f"- ({len(items) - cap} more; {more})"]


def _rules_summary(release_dir):
    """Business rules register (`artifacts/business_rules.yaml`): counts by
    domain and status, as the Wire mod's release context shows them."""
    path = Path(release_dir) / "artifacts" / "business_rules.yaml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text()) or {}
    rules = data.get("rules", data) if isinstance(data, dict) else data
    out = {}
    for r in rules if isinstance(rules, list) else []:
        if not isinstance(r, dict):
            continue
        d = out.setdefault(str(r.get("domain") or "unassigned"), {})
        st = str(r.get("status") or "unknown")
        d[st] = d.get(st, 0) + 1
    return out


def context_rules(release_dir):
    """The lines of the `## Rules` section of the release's own context.md
    (`.wire/releases/<release>/context.md`), without leading and trailing
    blank lines; [] when the file or the section is absent."""
    path = Path(release_dir) / "context.md"
    if not path.exists():
        return []
    out, inside, fence = [], False, False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("```"):
            fence = not fence
        if not fence and re.match(r"^##\s", line):
            if inside:
                break
            inside = bool(re.match(r"^##\s+Rules\s*$", line))
            continue
        if inside:
            out.append(line.rstrip())
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def release_summary(release_dir, now):
    """The text of `summary.md` (under 150 lines): release type, delivery,
    current phase, artifact states, slices, open parked decisions, the last
    10 rulings, open tickets and their waits, the `## Rules` section of the
    release's context.md, and the business rules register by domain (left
    out when the rest leaves no room under 150 lines). A ticket run reads it first and opens full files only for
    what the ticket needs."""
    rel = Path(release_dir)
    status = _release_status(rel)
    resolved, arts = resolve_release(rel, status)
    name = status.get("project_name") or status.get("release_name") or rel.name
    rtype = status.get("project_type") or status.get("release_type") or "unknown"
    lines = [f"# Release summary: {name}", "",
             f"Written by `ticket_delivery.py summary` at {now}, at each roll-up. Read this first; "
             "open status.md, decisions.md or a ticket record only for what the ticket needs.", "",
             "## Release", "",
             f"- Folder: `{rel.name}`",
             f"- Type: {rtype}" + (f" (profile {resolved['profile']})" if resolved.get("profile") else ""),
             f"- Delivery: {status.get('delivery') or 'commands'}",
             f"- Current phase: {current_phase(resolved, arts)}", ""]

    rules_text = context_rules(rel)
    if rules_text:
        lines += ["## Release context rules", "", "From `context.md`, section Rules.", ""]
        if len(rules_text) > SUMMARY_CAPS["context_rules"]:
            rules_text = rules_text[:SUMMARY_CAPS["context_rules"]] + [
                f"({len(rules_text) - SUMMARY_CAPS['context_rules']} more lines; see context.md)"]
        lines += rules_text + [""]

    lines += ["## Artifacts", ""]
    rows = artifact_summary(resolved, arts)
    in_scope = [r for r in rows if r["ready"] != "not_applicable"]
    words = {None: "-", "not_applicable": "n/a"}
    art_lines = [f"- {r['artifact']} ({r['phase']}): " + ", ".join(
        f"{s} {words.get(r[s], r[s])}" for s in ("generate", "validate", "review") if r[s] is not None)
        + ("; ready" if r["ready"] == "yes" else "") for r in in_scope]
    lines += _capped(art_lines, SUMMARY_CAPS["artifacts"], "see status.md")
    na = [r["artifact"] for r in rows if r["ready"] == "not_applicable"]
    if na:
        lines.append(f"- Not applicable: {', '.join(na)}")
    lines.append("")

    tmap = load_map(rel) if (rel / "tickets.yaml").exists() else None
    records = load_records(rel)
    if tmap:
        cm = cells(tmap, records)
        if cm:
            lines += ["## Slices", ""]
            table = status_markdown(tmap, cm, [g["id"] for g in resolved["graph"]]).splitlines()
            if len(table) - 2 > SUMMARY_CAPS["slices"]:
                table = table[:2 + SUMMARY_CAPS["slices"]] + [
                    f"({len(table) - 2 - SUMMARY_CAPS['slices']} more slices; see status.md)"]
            lines += table + [""]

    parked = [d for d in status.get("parked_decisions") or []
              if isinstance(d, dict) and str(d.get("status") or d.get("state") or "open") not in ("resolved", "closed")
              and not d.get("resolved")]
    lines += ["## Open parked decisions", ""]
    lines += _capped([f"- {d.get('id', '?')} ({d.get('artifact', '?')}, {d.get('kind', '?')}): "
                      f"{str(d.get('question') or '').strip()}" for d in parked],
                     SUMMARY_CAPS["parked"], "see status.md") or ["- None."]
    lines.append("")

    sys.path.insert(0, str(HERE.parent / "studio"))
    from wire_studio.record import read_rulings  # noqa: E402
    rulings = read_rulings(rel)[0][-SUMMARY_CAPS["rulings"]:]
    lines += ["## Last rulings", ""]
    lines += [f"- {r['id']}: {r['title']}" for r in rulings] or ["- None."]
    lines.append("")

    if tmap:
        out = runnable(tmap, records, load_graph(status), arts)
        open_ = []
        titles = {t["key"]: t.get("title", "") for t in tmap.get("tickets") or []}
        for item in out["tickets"]:
            rec = records.get(item["ticket"], {})
            if item["state"] == "done" or rec.get("merged") or rec.get("state") == "closed":
                continue
            text = f"- {item['ticket']} {titles.get(item['ticket'], '')}".rstrip() + f": {item['state']}"
            if item.get("waits_on"):
                text += f"; waits on {', '.join(item['waits_on'])}"
            if item.get("unmet"):
                text += f"; unmet {', '.join(item['unmet'])}"
            if item.get("needs_ruling"):
                text += f"; needs ruling: {', '.join(item['needs_ruling'])}"
            if item.get("reason"):
                text += f"; blocked: {item['reason']}"
            open_.append(text)
        lines += ["## Open tickets", ""]
        lines += _capped(open_, SUMMARY_CAPS["tickets"], "see tickets.yaml and iterations/") or ["- None."]
        lines.append("")

    rules = _rules_summary(rel)
    if rules:
        register = ["## Business rules register", ""]
        register += _capped([f"- {d}: " + ", ".join(f"{k} {rules[d].get(k, 0)}" for k in
                                                      ("agreed", "disputed", "assumed", "unknown"))
                             for d in sorted(rules)], SUMMARY_CAPS["rules"], "see artifacts/business_rules.yaml")
        register.append("")
        if len(lines) + len(register) <= SUMMARY_MAX_LINES:
            lines += register

    if len(lines) > SUMMARY_MAX_LINES:
        lines = lines[:SUMMARY_MAX_LINES - 1] + ["(cut at 150 lines; see status.md)"]
    return "\n".join(lines).rstrip("\n") + "\n"


def _now():
    """The roll-up time: UTC with the `Z` suffix (execution_log.md, 4.4.3)."""
    return log_time.now()


def main(argv=None):
    p = argparse.ArgumentParser(description="Fixed rules of a release built from tickets (wire#279).")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status"); s.add_argument("release"); s.add_argument("--markdown", action="store_true")
    s = sub.add_parser("runnable"); s.add_argument("release"); s.add_argument("--graph")
    s = sub.add_parser("merge-log"); s.add_argument("release"); s.add_argument("ticket")
    s.add_argument("--now"); s.add_argument("--write", action="store_true")
    s = sub.add_parser("refresh"); s.add_argument("release"); s.add_argument("tracker")
    s = sub.add_parser("propose"); s.add_argument("classified")
    s = sub.add_parser("design-source"); s.add_argument("release"); s.add_argument("--slice")
    s = sub.add_parser("scope"); s.add_argument("release"); s.add_argument("request")
    s = sub.add_parser("progress"); s.add_argument("release"); s.add_argument("ticket")
    s.add_argument("--base", action="append", help="base branch for an open ticket branch (repeatable)")
    s = sub.add_parser("filter", help="the release's saved tracker filter and the JQL it gives (wire#423)")
    s.add_argument("release")
    s = sub.add_parser("holder", help="which release's ticket map holds a ticket (wire#423)")
    s.add_argument("release"); s.add_argument("ticket")
    s = sub.add_parser("overlap", help="tickets another release already holds (wire#423)")
    s.add_argument("release"); s.add_argument("--keys", help="JSON file: ticket keys an import is about to map")
    s = sub.add_parser("marker", help="the release's tracker release, filter and shared tickets (wire#423)")
    s.add_argument("release")
    s = sub.add_parser("backfill", help="tickets in the map to add to the release's new tracker release (wire#423)")
    s.add_argument("release"); s.add_argument("tracker", help="JSON file: [{key, fix_versions}] read from the tracker")
    s.add_argument("--marker", help="the tracker release to add (default: jira.release in status.md)")
    s = sub.add_parser("misplaced", help="tickets whose log rows are in this release but belong to another (wire#423)")
    s.add_argument("release")
    s = sub.add_parser("copy-rows", help="copy a ticket's log rows to the release it belongs to (wire#423)")
    s.add_argument("release", help="the release the rows were written in"); s.add_argument("ticket")
    s.add_argument("--to", required=True, help="the release the ticket belongs to")
    s.add_argument("--by", required=True); s.add_argument("--session", required=True)
    s.add_argument("--now"); s.add_argument("--write", action="store_true")
    s = sub.add_parser("ticket-ref", help="the ticket a branch belongs to and its link (wire#479)")
    s.add_argument("release"); s.add_argument("--branch", help="default: the current git branch")
    s.add_argument("--title", help="a PR title or commit subject to start with the ticket key")
    s = sub.add_parser("phase", help="the release's current phase id, or complete (wire#453)")
    s.add_argument("release")
    s = sub.add_parser("artifact-summary", help="the Artifact Status Summary table from front matter (wire#453)")
    s.add_argument("release"); s.add_argument("--markdown", action="store_true")
    s = sub.add_parser("summary", help="write the release summary, summary.md (hosted#230)")
    s.add_argument("release"); s.add_argument("--now")
    s = sub.add_parser("pr-review"); s.add_argument("ticket"); s.add_argument("artifact")
    s.add_argument("pr_json", help="output of gh pr view <n> --json number,url,reviews")
    s.add_argument("--session", required=True, help="what ran the roll-up, e.g. 'orchestrator [a1b2c3]'")
    s.add_argument("--names", help='JSON file {"login": "Full Name"}')
    s.add_argument("--assistant-prefix", action="append", dest="assistant_prefixes",
                   help="a review body starting with this was written by an assistant from the account "
                        "(repeatable; default [Grokbot for Mark]; governance settings.assistant_prefixes)")
    s.add_argument("--now")
    a = p.parse_args(argv)

    if a.cmd == "pr-review":
        names = json.loads(Path(a.names).read_text()) if a.names else {}
        print(json.dumps(pr_review(a.artifact, a.ticket, json.loads(Path(a.pr_json).read_text()),
                                   a.session, a.now or _now(), names,
                                   tuple(a.assistant_prefixes or DEFAULT_ASSISTANT_PREFIXES)),
                         indent=2, ensure_ascii=False))
        return 0

    if a.cmd == "propose":
        print(json.dumps(propose(json.loads(Path(a.classified).read_text())), indent=2))
        return 0
    rel = Path(a.release)
    if not (rel / "status.md").exists() and (Path(".wire/releases") / a.release / "status.md").exists():
        rel = Path(".wire/releases") / a.release
    status = load_status(rel)
    # A key written twice in status.md or a ticket record is read as its last
    # copy; say so on stderr so the JSON on stdout keeps its shape.
    for p in status_file.check_paths([rel]):
        print(f"Warning: {status_file.describe(p)}", file=sys.stderr)

    if a.cmd == "summary":
        text = release_summary(rel, a.now or _now())
        (rel / "summary.md").write_text(text)
        print(json.dumps({"written": str(rel / "summary.md"), "lines": len(text.splitlines())}, indent=2))
        return 0
    if a.cmd in ("phase", "artifact-summary"):
        resolved, arts = resolve_release(rel)
        if a.cmd == "phase":
            print(current_phase(resolved, arts))
        elif a.markdown:
            print(artifact_summary_markdown(artifact_summary(resolved, arts)))
        else:
            print(json.dumps({"rows": artifact_summary(resolved, arts)}, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "design-source":
        print(json.dumps({"design_source": design_source(
            status.get("model_source"), physical_tables(rel, status), a.slice)}, indent=2))
        return 0
    if a.cmd == "progress":
        print(json.dumps(ticket_progress(rel, a.ticket, bases=a.base), indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "marker":
        print(json.dumps(marker_summary(rel), indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "backfill":
        marker = a.marker or release_marker(status)
        if not marker:
            raise SystemExit("No tracker release: pass --marker or set jira.release in status.md.")
        maps = load_maps(rel.parent)
        markers = {name: release_marker(load_status(rel.parent / name)) for name in maps if name != rel.name}
        print(json.dumps(backfill(load_map(rel), json.loads(Path(a.tracker).read_text()), marker, markers),
                         indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "misplaced":
        print(json.dumps({"misplaced": misplaced(rel)}, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "copy-rows":
        to = rel.parent / a.to
        if not (to / "status.md").is_file():
            raise SystemExit(f"No release at {to}.")
        src, dst = rel / "execution_log.md", to / "execution_log.md"
        src_text = src.read_text(encoding="utf-8") if src.is_file() else ""
        dst_text = dst.read_text(encoding="utf-8") if dst.is_file() else ""
        now = a.now or _now()
        got = copy_rows(src_text, dst_text, a.ticket, rel.name, now)
        note = copy_note(src_text, a.ticket, a.to, len(got["rows"]), now, a.by, a.session) if got["rows"] else None
        if a.write and got["rows"]:
            header = ("# Execution Log\n\n| Timestamp | Command | Result | Detail | By | Session | Duration | Tokens | Cost (USD) |\n"
                      "|-----------|---------|--------|--------|----|---------|----------|--------|------------|\n")
            dst.write_text((dst_text or header).rstrip("\n") + "\n" + "\n".join(got["rows"]) + "\n", encoding="utf-8")
            src.write_text(src_text.rstrip("\n") + "\n" + note + "\n", encoding="utf-8")
        print(json.dumps({"rows": got["rows"], "already_copied": got["already_copied"], "note": note,
                          "written": bool(a.write and got["rows"])}, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "ticket-ref":
        branch = a.branch or (_git(rel, "rev-parse", "--abbrev-ref", "HEAD") or "").strip() or None
        ref = ticket_ref(rel, branch)
        if a.title is not None:
            ref["title"] = with_key(a.title, ref["ticket"])
        print(json.dumps(ref, indent=2, ensure_ascii=False))
        return 5 if ref["refuse"] else 0
    if a.cmd in ("filter", "holder", "overlap"):
        maps = load_maps(rel.parent)
        own = maps.get(rel.name) or {}
        if a.cmd == "filter":
            state = filter_state(status, own)
            project = own.get("tracker_project") or (status.get("jira") or {}).get("project_key")
            if state["filter"] and project and (own.get("tracker") or "jira") == "jira":
                state["jql"] = jira_jql(project, state["filter"])
            print(json.dumps(state, indent=2, ensure_ascii=False))
        elif a.cmd == "holder":
            print(json.dumps(place(a.ticket, maps, rel.name), indent=2))
        else:
            keys = json.loads(Path(a.keys).read_text()) if a.keys else None
            print(json.dumps({"overlap": overlap(rel.name, maps, keys)}, indent=2))
        return 0
    tmap = load_map(rel)
    records = load_records(rel)
    if a.cmd == "status":
        cm = cells(tmap, records)
        if a.markdown:
            graph = load_graph(status)
            print(status_markdown(tmap, cm, list(graph) if graph else None))
        else:
            print(json.dumps({"cells": cm, "release": rollup(tmap, cm)}, indent=2, ensure_ascii=False))
    elif a.cmd == "runnable":
        graph = load_graph(status, a.graph)
        import leave_out  # noqa: E402  (same folder; imports this module)
        decisions = Path(a.release) / "decisions.md"
        left = leave_out.left_out_by(decisions.read_text(encoding="utf-8") if decisions.is_file() else "")
        print(json.dumps(runnable(tmap, records, graph, status.get("artifacts") or {},
                                  left_out_by=left), indent=2))
    elif a.cmd == "merge-log":
        log = rel / "execution_log.md"
        tlog = rel / "iterations" / f"{a.ticket}.execution_log.md"
        rows, total, present = merge_log_counts(log.read_text() if log.exists() else "",
                                                tlog.read_text() if tlog.exists() else "", a.ticket, a.now or _now())
        print(f"rolled up {len(rows)} of {total} ticket rows ({present} already present)", file=sys.stderr)
        if a.write and rows:
            text = log.read_text() if log.exists() else (
                "# Execution Log\n\n| Timestamp | Command | Result | Detail | By | Session | Duration | Tokens | Cost (USD) |\n"
                "|-----------|---------|--------|--------|----|---------|----------|--------|------------|\n")
            log.write_text(text.rstrip("\n") + "\n" + "\n".join(rows) + "\n")
        print(json.dumps({"rows": rows, "written": bool(a.write and rows)}, indent=2, ensure_ascii=False))
    elif a.cmd == "refresh":
        print(json.dumps(refresh(tmap, json.loads(Path(a.tracker).read_text())), indent=2))
    elif a.cmd == "scope":
        print(json.dumps(scope(tmap, json.loads(Path(a.request).read_text())), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
