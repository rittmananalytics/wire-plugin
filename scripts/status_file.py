#!/usr/bin/env python3
"""status_file.py: read a release's status.md and ticket records, and say
when one has a key twice or does not parse (wire-plugin#2).

`yaml.safe_load` keeps the last value when a key appears twice in one block,
with no error. In a status file that can replace a new `reviewed_date` with an
old one, or hide a release claim. Every Wire reader of status.md loads it
through this module, so a duplicate is reported instead of read silently.

A problem is a dict:

  kind    duplicate | parse
  file    the path, when known
  line    the line in the file (1-based)
  key     duplicate: the key path, dotted (`artifacts.dashboards.reviewed_date`)
  first   duplicate: the line of the first copy
  drift   the `/wire:status-sync` drift category: status_duplicate_key or
          status_unparseable (specs/utils/status_sync.md Step 1b)
  message one plain sentence

It checks three places, the same ones Wire reads:

  - the YAML front matter of `status.md` (between the first two `---` lines)
  - the fenced YAML block under `## Artifacts` / `## Artifact Status` that
    3.x status files keep in the body
  - the front matter of each ticket record, `iterations/<ticket>.md`

It also checks the shape of execution log rows (wire#446): each row has as
many cells as its table's header (nine from 4.4.3; six or four under an older
header), a nine-column row has a Session, and a skill row never has
`activated` as a cell of its own. The skill row form is
`| ts | skill | <skill-id> | <trigger> | <by> | <session> | n/a | n/a | n/a |`.

Usage:
    python3 status_file.py check [<path> ...] [--json]
    python3 status_file.py check-log <execution_log.md> [...]

Each `check` path is a client repository (has `.wire/`), a release folder
(has `status.md`) or a file. With no path, the current directory. Prints one
line per problem and exits 1 when there is a duplicate key or a parse error,
0 when there is none. `check` also runs the log-shape check on each
`execution_log.md` and `iterations/*.execution_log.md` it finds and prints
its findings as `warning:` lines that do not change the exit code, so a log
row never blocks a run (`/wire:status-sync` repairs them, drift `log_shape`);
`--strict-log` makes them fail too (for CI). `check-log` on its own exits 1
on any finding. Reads only. Stdlib plus PyYAML.

From wire#481 the row check also reports a command row whose Result is not
in the spec's closed list (`log_result`) or whose Command is not written
`/wire:<command>` (`log_command`), on every log shape.

`propose_log_repair` gives the nine-cell form of a row the check flags, for
status-sync's `log_shape` repair: Command `skill`, Result the skill id,
Detail the trigger, `activated` dropped, a missing Session as `unknown`, and
`n/a` in the metric cells of a skill row, `/wire <command>` written
`/wire:<command>`. A row it cannot read with one right answer, including any
row with a Result outside the closed list, gets no proposal and is left for a
person.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

DRIFT = {"duplicate": "status_duplicate_key", "parse": "status_unparseable"}
BODY_BLOCK = re.compile(r"^##\s+Artifacts?(?:\s+Status)?\s*$.*?^```ya?ml\s*$(.*?)^```", re.M | re.S)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def _key_text(node):
    if isinstance(node, yaml.ScalarNode):
        return str(node.value)
    return yaml.safe_dump(yaml.safe_load(yaml.serialize(node)), default_flow_style=True).strip()


def _duplicates(node, path, offset, out):
    if isinstance(node, yaml.MappingNode):
        seen = {}
        for key_node, value_node in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = _key_text(key_node)
            line = offset + key_node.start_mark.line + 1
            full = f"{path}.{key}" if path else key
            if key in seen:
                out.append({"kind": "duplicate", "line": line, "key": full, "first": seen[key],
                            "message": f"key `{full}` appears twice (first at line {seen[key]}); "
                                       "YAML keeps the last value, so the first is ignored"})
            else:
                seen[key] = line
            _duplicates(value_node, full, offset, out)
    elif isinstance(node, yaml.SequenceNode):
        for i, item in enumerate(node.value):
            _duplicates(item, f"{path}[{i}]", offset, out)


def load_yaml(text, offset=0):
    """(data, problems). `offset` is the number of file lines before `text`,
    so problem lines are file lines. Data is what `yaml.safe_load` gives;
    None when the text does not parse."""
    problems = []
    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        line = offset + mark.line + 1 if mark else offset + 1
        reason = getattr(e, "problem", None) or str(e).splitlines()[0]
        return None, [{"kind": "parse", "line": line,
                       "message": f"does not parse as YAML: {reason}"}]
    if node is not None:
        _duplicates(node, "", offset, problems)
    return data, problems


def front_matter(text):
    """(data, body, problems) for a file with YAML front matter. A file that
    does not start with `---` has none: ({}, text, [])."""
    if not text.startswith("---"):
        return {}, text, []
    end = text.find("\n---", 3)
    head = text[3:end] if end >= 0 else text[3:]
    rest = text[end + 4:] if end >= 0 else ""
    body = rest.split("\n", 1)[1] if "\n" in rest else ""
    data, problems = load_yaml(head)
    return (data if isinstance(data, dict) else {}), body, problems


def body_artifacts(text):
    """(data, problems) for the fenced YAML block a 3.x status file keeps in
    its body under `## Artifacts` or `## Artifact Status`. Takes the whole
    file text so the lines are file lines."""
    start = 0
    if text.startswith("---"):
        end = text.find("\n---", 3)
        start = end + 4 if end >= 0 else len(text)
    m = BODY_BLOCK.search(text, start)
    if not m:
        return {}, []
    data, problems = load_yaml(m.group(1), offset=text[:m.start(1)].count("\n"))
    return (data if isinstance(data, dict) else {}), problems


def read_status(text):
    """(front matter, body, problems) for a status.md, with the 3.x body
    block's problems included."""
    data, body, problems = front_matter(text)
    _, more = body_artifacts(text)
    return data, body, problems + more


# ---------------------------------------------------------------------------
# Checking files
# ---------------------------------------------------------------------------
def check_text(text, name=""):
    """Problems in one status.md or ticket record."""
    if Path(name).name == "status.md":
        problems = read_status(text)[2]
    else:
        problems = front_matter(text)[2]
    for p in problems:
        p["file"] = name
        p["drift"] = DRIFT[p["kind"]]
    return problems


def release_files(release_dir):
    release_dir = Path(release_dir)
    out = [release_dir / "status.md"] if (release_dir / "status.md").is_file() else []
    folder = release_dir / "iterations"
    if folder.is_dir():
        out += [p for p in sorted(folder.glob("*.md")) if not p.name.endswith(".execution_log.md")]
    return out


def files_under(path):
    """The status files and ticket records a path names."""
    path = Path(path)
    if path.is_file():
        return [path]
    wire = path / ".wire"
    if wire.is_dir():
        out = []
        for status in sorted((wire / "releases").glob("*/status.md")):
            out += release_files(status.parent)
        for status in sorted(wire.glob("*/status.md")):  # pre-3.4 flat layout
            if status.parent.name not in {"releases", "engagement"}:
                out += release_files(status.parent)
        return out
    return release_files(path)


def check_paths(paths):
    problems = []
    for path in paths:
        for f in files_under(path):
            problems += check_text(f.read_text(encoding="utf-8", errors="replace"), str(f))
    return problems


# ---------------------------------------------------------------------------
# Execution log shape (wire#446)
# ---------------------------------------------------------------------------
CELL_SPLIT = re.compile(r"(?<!\\)\|")
# The closed Result list of specs/utils/execution_log.md. A skill row carries
# the skill id instead.
LOG_RESULTS = ("complete", "pass", "fail", "approved", "changes_requested", "created",
               "archived", "removed", "override", "mode", "blocked")
# A command row's Command cell: /wire:<command>, arguments allowed (a
# `blocked` row carries the command in full).
LOG_COMMAND = re.compile(r"^/wire:[a-z0-9][a-z0-9_-]*(\s.*)?$")
# `/wire <command>` and `wire:<command>`: the Grok and Codex forms, repairable.
LOG_COMMAND_ALT = re.compile(r"^/?wire[: ]\s*([a-z0-9][a-z0-9_/-]*)(\s.*)?$")
SEPARATOR = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")


def _log_cells(line):
    """The cells of one table row; `\\|` is a pipe inside a cell."""
    t = line.strip()
    return [c.strip() for c in CELL_SPLIT.split(t[1:-1])]


def check_log_text(text, name=""):
    """Problems in one execution log. A log table starts at a header row
    whose first cell is `Timestamp` and ends at the first line that is not a
    table row. Each row must have as many cells as that header; in a
    nine-column table the Session cell (sixth) must not be empty or `n/a`;
    a skill row has Command `skill` (not `skill <id>`) and never `activated`
    as a cell."""
    problems = []
    width = None
    for i, line in enumerate(text.splitlines(), 1):
        t = line.strip()
        if not (t.startswith("|") and t.endswith("|") and len(t) > 1):
            width = None
            continue
        if SEPARATOR.match(t):
            continue
        cells_ = _log_cells(t)
        if cells_ and cells_[0].lower() == "timestamp":
            width = len(cells_)
            continue
        if width is None:
            continue

        def add(kind, message):
            problems.append({"kind": kind, "file": name, "line": i, "drift": "log_shape",
                             "width": width, "message": message})
        if len(cells_) != width:
            add("log_cells", f"{len(cells_)} cells, expected {width}")
            continue
        if width == 9 and cells_[5].lower() in ("", "n/a"):
            add("log_session", "missing session")
        if width >= 4 and len(cells_) > 2 and cells_[1] != "skill" and not cells_[1].startswith("skill "):
            # wire#481: a Result outside the closed list, and a Command not
            # written /wire:<command>, are record defects too.
            if not LOG_COMMAND.match(cells_[1]):
                add("log_command", f"Command {cells_[1]!r} is not written /wire:<command>")
            if cells_[2] not in LOG_RESULTS:
                add("log_result", f"Result {cells_[2]!r} is not one of {', '.join(LOG_RESULTS)}")
        if len(cells_) > 1 and cells_[1].startswith("skill "):
            add("log_skill_command", "skill row has the skill id in Command; the form is "
                "| ts | skill | <skill-id> | <trigger> | <by> | <session> | n/a | n/a | n/a |")
        elif len(cells_) > 1 and cells_[1] == "skill" and "activated" in (c.lower() for c in cells_[2:]):
            add("log_skill_activated", "skill row has `activated` as a cell; the form is "
                "| ts | skill | <skill-id> | <trigger> | <by> | <session> | n/a | n/a | n/a |")
    return problems


SKILL_ID = re.compile(r"^[a-z0-9][a-z0-9_:-]*$")
NOT_GIVEN = ("", "n/a")


def propose_log_repair(cells_, width=9):
    """The nine-cell repair of one log row (a list of cells), or None when
    the row cannot be repaired with one right answer. Only rows under a
    nine-column header are repaired."""
    if width != 9 or len(cells_) < 2:
        return None
    ts, command = cells_[0], cells_[1]
    if command == "skill" or command.startswith("skill "):
        rest = list(cells_[2:])
        if command.startswith("skill "):
            skill_id = command.split(None, 1)[1].strip()
        else:
            rest = [c for c in rest if c.lower() != "activated"]
            skill_id = rest.pop(0) if rest else ""
        rest = [c for c in rest if c.lower() != "activated"]
        if skill_id.startswith("wire:"):
            skill_id = skill_id[len("wire:"):]
        if not SKILL_ID.match(skill_id):
            return None  # the skill id is not where a reader can find it
        while rest and rest[-1].lower() in NOT_GIVEN:
            rest.pop()  # trailing metric cells
        if not rest:
            return None  # no trigger to record
        if len(rest) == 1:
            trigger, by, session = rest[0], "unknown", "unknown"
        elif len(rest) == 2:
            trigger, by, session = rest[0], rest[1], "unknown"
        else:
            trigger, by, session = "; ".join(rest[:-2]), rest[-2], rest[-1]
        return [ts, "skill", skill_id, trigger, by or "unknown", session or "unknown", "n/a", "n/a", "n/a"]
    fixed = list(cells_)
    if len(fixed) == 9 and fixed[5].lower() in NOT_GIVEN:
        fixed[5] = "unknown"
    m = LOG_COMMAND_ALT.match(fixed[1])
    if not LOG_COMMAND.match(fixed[1]) and m:
        fixed[1] = f"/wire:{m.group(1).replace('/', '-')}{m.group(2) or ''}"
    if len(fixed) > 2 and fixed[2] not in LOG_RESULTS:
        return None  # which Result was meant is a person's call
    return fixed if fixed != list(cells_) and len(fixed) == 9 else None


def log_repairs(text, name=""):
    """status-sync drift `log_shape`: each flagged row with its proposed
    nine-cell repair (`row`, or None when a person must fix it)."""
    lines = text.splitlines()
    out = []
    for p in check_log_text(text, name):
        cells_ = _log_cells(lines[p["line"] - 1])
        width = p.get("width", 9)
        fixed = propose_log_repair(cells_, width)
        out.append({"file": name, "line": p["line"], "drift": "log_shape", "problem": p["message"],
                    "row": ("| " + " | ".join(fixed) + " |") if fixed else None})
    return out


def log_files_under(path):
    """The execution logs a path names: a log file itself, a release
    folder's `execution_log.md` and `iterations/*.execution_log.md`, or every
    release's in a repository."""
    path = Path(path)
    if path.is_file():
        return [path] if path.name.endswith("execution_log.md") else []
    wire = path / ".wire"
    folders = []
    if wire.is_dir():
        folders = [p.parent for p in sorted((wire / "releases").glob("*/status.md"))]
        folders += [p.parent for p in sorted(wire.glob("*/status.md"))
                    if p.parent.name not in {"releases", "engagement"}]
    else:
        folders = [path]
    out = []
    for folder in folders:
        if (folder / "execution_log.md").is_file():
            out.append(folder / "execution_log.md")
        if (folder / "iterations").is_dir():
            out += sorted((folder / "iterations").glob("*.execution_log.md"))
    return out


def check_logs(paths):
    problems = []
    for path in paths:
        for f in log_files_under(path):
            problems += check_log_text(f.read_text(encoding="utf-8", errors="replace"), str(f))
    return problems


def describe(p):
    return f"{p.get('file', '')}:{p['line']}: {p['message']}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("paths", nargs="*", default=["."])
    c.add_argument("--json", action="store_true")
    c.add_argument("--strict-log", action="store_true",
                   help="fail on execution log row problems too (CI); by default they are warnings")
    c = sub.add_parser("check-log", help="row shape of execution logs (wire#446)")
    c.add_argument("paths", nargs="+")
    c.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    missing = [p for p in args.paths if not Path(p).exists()]
    if missing:
        print(f"No such path: {', '.join(missing)}", file=sys.stderr)
        return 2
    if args.cmd == "check-log":
        problems = []
        for path in args.paths:
            files = [Path(path)] if Path(path).is_file() else log_files_under(path)
            for f in files:
                problems += check_log_text(f.read_text(encoding="utf-8", errors="replace"), str(f))
        warnings = []
        ok = "No execution log row problems found."
    else:
        problems = check_paths(args.paths)
        warnings = check_logs(args.paths)
        if args.strict_log:
            problems, warnings = problems + warnings, []
        ok = "No duplicate keys or parse errors found."
    if args.json:
        print(json.dumps({"problems": problems, "warnings": warnings}, indent=2))
    else:
        for p in problems:
            print(describe(p))
        for p in warnings:
            print("warning: " + describe(p))
        if not problems:
            print(ok)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
