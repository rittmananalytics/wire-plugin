#!/usr/bin/env python3
"""Steps left out of a release (wire#437).

A release type with no profiles, such as `full_platform`, leaves a step out
by recording `not_applicable` on each of the step's actions in `status.md`.
The runnable set and the precondition gate treat a dependency on such a step
as met (`specs/utils/runnable_set.md` Step 3 rule 7). This script keeps the
two records of that choice together:

- the decision, a ruling in `decisions.md` in the format of
  `specs/utils/director_operating_model.md`, with a `Leaves out:` line;
- `not_applicable` on each action of each artifact the ruling leaves out, in
  the `artifacts:` block of `status.md`'s front matter.

Commands (plain script, no AI call; standard library plus PyYAML):

  record <release> --artifacts a,b --by NAME --reason TEXT [--write]
      Append a ruling that leaves the artifacts out and record them as
      not_applicable. Without --write, print what would be written.
  record <release> --artifacts a,b --ruling R-4 [--write]
      Record artifacts an existing ruling already leaves out (the repair
      /wire:status-sync proposes); no ruling is written.
  check <release>
      Artifacts a ruling leaves out that status.md does not record as
      not_applicable. Exit 1 when there are any.
  uncovered <release> [--steps a,b]
      Required artifacts no ticket covers and status.md records neither work
      on nor as left out (the steps /wire:tickets-import asks about).

Used by /wire:new, /wire:tickets-import and /wire:status-sync.
"""

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status_file  # noqa: E402  (same folder)
import ticket_delivery as td  # noqa: E402  (same folder; left_out, load_graph)

NA = "not_applicable"
ACTIONS = ("generate", "validate", "review")
# Values that show work on a step. A step with any of them is not left out
# by this script: un-doing recorded work is a person's edit, not a ruling.
NOT_STARTED = {"", "not_started", "none", "null", NA}

RULING_SPLIT = re.compile(r"(?m)^(?=## R-\d)")
RULING_ID = re.compile(r"^##\s*(R-(\d+))\s*\|", re.M)
LEAVES_OUT = re.compile(r"^Leaves out:\s*(.+?)\s*$", re.M)


# ---------------------------------------------------------------------------
# decisions.md
# ---------------------------------------------------------------------------
def left_out_by(decisions_md):
    """{artifact: ruling id} for every artifact a ruling's `Leaves out:` line
    names. A later ruling naming the same artifact wins."""
    out = {}
    for block in RULING_SPLIT.split(decisions_md or ""):
        h, lo = RULING_ID.search(block), LEAVES_OUT.search(block)
        if not (h and lo):
            continue
        for art in re.split(r"[,\s]+", lo.group(1)):
            art = art.strip("`")
            if art:
                out[art] = h.group(1)
    return out


def next_ruling_id(decisions_md):
    nums = [int(m.group(2)) for m in RULING_ID.finditer(decisions_md or "")]
    return f"R-{max(nums, default=0) + 1}"


def ruling_block(rid, when, by, artifacts, reason):
    names = ", ".join(artifacts)
    return (f"## {rid} | {when} | {by} | leave out {names}\n"
            f"Applies to: release.scope (decision)\n"
            f"Leaves out: {names}\n"
            f"Ruling: leave out. Reason: {reason}\n")


def read_decisions(release_dir):
    p = Path(release_dir) / "decisions.md"
    return p.read_text(encoding="utf-8") if p.is_file() else ""


# ---------------------------------------------------------------------------
# status.md
# ---------------------------------------------------------------------------
def recorded_left_out(entry):
    """The artifact is recorded as left out: the scalar `not_applicable`, or
    every lifecycle action it holds is `not_applicable` (at least one)."""
    if isinstance(entry, str):
        return entry.strip().lower() == NA
    if not isinstance(entry, dict):
        return False
    vals = [str(entry.get(a) or "").strip().lower() for a in ACTIONS if a in entry]
    return bool(vals) and all(v == NA for v in vals)


def has_work(entry):
    """Actions holding a value that shows work (complete, pass, approved,
    in_progress, fail ...)."""
    if not isinstance(entry, dict):
        return {}
    return {a: entry[a] for a in ACTIONS
            if str(entry.get(a) if entry.get(a) is not None else "").strip().lower() not in NOT_STARTED}


def _front_matter_span(text):
    if not text.startswith("---"):
        raise ValueError("status.md has no front matter")
    end = text.find("\n---", 3)
    if end < 0:
        raise ValueError("status.md front matter is not closed")
    return 4, end + 1  # line after the opening ---, start of the closing --- line


def set_not_applicable(text, artifacts):
    """status.md text with each artifact's actions set to not_applicable in
    the front matter's `artifacts:` block. Keeps every other line and field.
    An artifact the block does not list is added in the flow form."""
    start, end = _front_matter_span(text)
    lines = text[start:end].split("\n")
    top = next((i for i, l in enumerate(lines) if re.match(r"^artifacts:\s*(#.*)?$", l)), None)
    if top is None:
        raise ValueError("status.md front matter has no top-level artifacts: block")
    stop = next((i for i in range(top + 1, len(lines))
                 if lines[i] and not lines[i].startswith((" ", "#"))), len(lines))
    for art in artifacts:
        head = next((i for i in range(top + 1, stop)
                     if re.match(rf"^  {re.escape(art)}:(\s|$)", lines[i])), None)
        if head is None:
            # Add after the last non-blank line of the block.
            at = stop
            while at - 1 > top and not lines[at - 1].strip():
                at -= 1
            lines.insert(at, f"  {art}: {{generate: {NA}, validate: {NA}, review: {NA}}}")
            stop += 1
            continue
        rest = lines[head].split(":", 1)[1].strip()
        if rest and not rest.startswith("#"):
            value = yaml.safe_load(rest)
            if isinstance(value, dict):
                keys = [a for a in ACTIONS if a in value] or list(ACTIONS)
                for a in keys:
                    value[a] = NA
                flow = yaml.safe_dump(value, default_flow_style=True, sort_keys=False,
                                      width=10 ** 6).strip()
                lines[head] = f"  {art}: {flow}"
            else:
                lines[head] = f"  {art}: {{generate: {NA}, validate: {NA}, review: {NA}}}"
            continue
        # Block form: the entry's lines are those indented deeper than two.
        j = head + 1
        found = False
        while j < stop and (lines[j].startswith("   ") or not lines[j].strip()):
            m = re.match(r"^(\s{4})(generate|validate|review):\s*([^#]*?)(\s*#.*)?$", lines[j])
            if m:
                lines[j] = f"{m.group(1)}{m.group(2)}: {NA}{m.group(4) or ''}"
                found = True
            j += 1
        if not found:
            for k, a in enumerate(ACTIONS):
                lines.insert(head + 1 + k, f"    {a}: {NA}")
            stop += len(ACTIONS)
    new = text[:start] + "\n".join(lines) + text[end:]
    data, _, problems = status_file.front_matter(new)
    if problems:
        raise ValueError(f"status.md would not read after the edit: {problems[0]['message']}")
    for art in artifacts:
        if not recorded_left_out((data.get("artifacts") or {}).get(art)):
            raise ValueError(f"{art} is not recorded as not_applicable after the edit")
    return new


# ---------------------------------------------------------------------------
# check and record
# ---------------------------------------------------------------------------
def check(status, decisions_md):
    """[{artifact, ruling, recorded}] for each artifact a ruling leaves out
    that status.md does not record as left out."""
    arts = status.get("artifacts") or {}
    out = []
    for art, rid in sorted(left_out_by(decisions_md).items()):
        entry = arts.get(art)
        if recorded_left_out(entry):
            continue
        rec = ({a: entry.get(a, "not_started") for a in ACTIONS if a in entry}
               if isinstance(entry, dict) else (entry or "absent"))
        out.append({"artifact": art, "ruling": rid, "recorded": rec})
    return out


def uncovered(status, graph, steps):
    """Required artifacts of the release type (profile applied) that no
    ticket step covers and status.md records neither work on nor as left
    out: the ones /wire:tickets-import asks about, "left out, or still to be
    ticketed?". `steps`: the Wire steps the ticket map covers (`dbt`, or
    `requirements.review` for a review ticket). In release-type order."""
    covered = {td.step_artifact(s) for s in steps}
    arts = status.get("artifacts") or {}
    out = []
    for art, node in (graph or {}).items():
        if node.get("disabled") or not node.get("required", True) or art in covered:
            continue
        entry = arts.get(art)
        if recorded_left_out(entry) or has_work(entry):
            continue
        out.append({"artifact": art, "phase": node.get("phase")})
    return out


def plan(release_dir, artifacts, by=None, reason=None, ruling=None, now=None, graph=None):
    """What `record` writes: {status_text, decisions_text, ruling, problems}.
    Problems (unknown artifact, recorded work, a ruling that does not leave
    the artifact out) stop the write."""
    rel = Path(release_dir)
    status_text = (rel / "status.md").read_text(encoding="utf-8")
    status = td._front_matter(status_text)
    decisions_md = read_decisions(rel)
    graph = graph if graph is not None else td.load_graph(status)
    problems = []
    arts = status.get("artifacts") or {}
    for art in artifacts:
        if graph is not None and art not in graph and art not in arts:
            problems.append(f"{art}: not an artifact of release type {status.get('project_type')}")
        work = has_work(arts.get(art))
        if work:
            problems.append(f"{art}: status.md records work on it ({', '.join(f'{k}: {v}' for k, v in work.items())}); "
                            "a person changes those values, not a ruling")
    if ruling:
        named = {a for a, r in left_out_by(decisions_md).items() if r == ruling}
        for art in artifacts:
            if art not in named:
                problems.append(f"{art}: ruling {ruling} has no `Leaves out:` line naming it")
        new_decisions, rid = decisions_md, ruling
    else:
        if not by or not reason:
            problems.append("a new ruling needs --by and --reason")
        rid = next_ruling_id(decisions_md)
        when = now or _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
        block = ruling_block(rid, when, by or "", artifacts, reason or "")
        base = decisions_md if decisions_md.strip() else "# Decisions\n"
        new_decisions = base.rstrip("\n") + "\n\n" + block
    new_status = status_text
    if not problems:
        try:
            new_status = set_not_applicable(status_text, artifacts)
        except ValueError as e:
            problems.append(str(e))
    return {"ruling": rid, "status_text": new_status, "decisions_text": new_decisions,
            "problems": problems}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="record artifacts left out of the release")
    r.add_argument("release")
    r.add_argument("--artifacts", required=True, help="comma-separated artifact ids")
    r.add_argument("--by", help="who decided (a new ruling)")
    r.add_argument("--reason", help="why, in their words (a new ruling)")
    r.add_argument("--ruling", help="an existing ruling that already leaves them out")
    r.add_argument("--now", help="ruling time, YYYY-MM-DD HH:MM (UTC; default now)")
    r.add_argument("--write", action="store_true", help="write the files (default: print the plan)")
    c = sub.add_parser("check", help="rulings that leave a step out which status.md does not record")
    c.add_argument("release")
    u = sub.add_parser("uncovered", help="required steps no ticket covers (for /wire:tickets-import)")
    u.add_argument("release")
    u.add_argument("--steps", help="comma-separated steps the tickets cover (default: from tickets.yaml)")
    a = ap.parse_args(argv)

    rel = Path(a.release)
    if a.cmd == "check":
        status = td.load_status(rel)
        found = check(status, read_decisions(rel))
        print(json.dumps({"not_recorded": found}, indent=2))
        return 1 if found else 0

    if a.cmd == "uncovered":
        status = td.load_status(rel)
        if a.steps is not None:
            steps = [x.strip() for x in a.steps.split(",") if x.strip()]
        else:
            steps = [st for t in (td.load_map(rel).get("tickets") or []) for st in t.get("steps") or []]
        print(json.dumps({"uncovered": uncovered(status, td.load_graph(status), steps)}, indent=2))
        return 0

    artifacts = [x.strip() for x in a.artifacts.split(",") if x.strip()]
    out = plan(rel, artifacts, by=a.by, reason=a.reason, ruling=a.ruling, now=a.now)
    report = {"ruling": out["ruling"], "artifacts": artifacts, "problems": out["problems"],
              "written": False}
    if out["problems"]:
        print(json.dumps(report, indent=2))
        return 2
    if a.write:
        (rel / "status.md").write_text(out["status_text"], encoding="utf-8")
        if not a.ruling:
            (rel / "decisions.md").write_text(out["decisions_text"], encoding="utf-8")
        report["written"] = True
    else:
        report["ruling_text"] = (None if a.ruling else
                                 out["decisions_text"][len(read_decisions(rel).rstrip("\n")):].lstrip("\n"))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
