#!/usr/bin/env python3
"""execution_log.py: write and check execution log rows the way
`specs/utils/execution_log.md` says, so an agent never builds a row by hand
(wire#481 Phase 1).

A plain script, no AI call. It is the row-writer for runtimes with no Wire mod
(Grok Bot, Codex, Gemini CLI). On Claude Code the commands write their own rows
and the mod fills the metric cells; this script gives the same row.

    start  <release-folder> --command /wire:<command>
           Note the start time of a run, for Duration. Stored under
           `.wire/local/runs/` (git-ignored), never in the record.

    append <release-folder> --command /wire:<command> --result <result>
           --detail "<one line>" [--director <name or email>] [--persona <id>]
           [--session <value>] [--now "YYYY-MM-DD HH:MMZ"]
           Append one nine-cell row. Refuses (exit 2) a Result outside the
           spec's closed list, a Command not written `/wire:<command>` (or
           `skill` for a skill row), and a log whose table is not nine columns
           wide (run /wire:upgrade). Refuses (exit 6) when run as a lane:
           only the orchestrating session writes the log (operating-model
           rule 6). Refuses (exit 4) an explicit --now earlier than the last
           row. It only ever appends: earlier rows are never changed.

    who    [--director <name or email>] [--persona <id>]
           Print {by, persona, source}: who a row would record, so a caller
           can set WIRE_PERSONA for telemetry from the director, not the
           machine's git user.

    check  <log-or-folder> [...] [--base <git-ref>]
           Row shape, Result and Command (status_file.py), timestamp order
           (log_time.py) and, with --base, that the log at <git-ref> is an
           unchanged prefix of the log now: rows were only appended, never
           edited, removed or re-ordered. Exit 1 on any finding.

Who goes in `By` (decision D1, rule 3): the person who directed the work,
from --director or WIRE_DIRECTOR, matched to the team roster
`.wire/engagement/team.yml` on email or name, so a bot never records its own
git identity. With neither, `git config user.name`. The persona follows the
same person: --persona, WIRE_PERSONA, `.wire/local/persona.yml`, then the
roster entry of the director.

Session: --session, or built from WIRE_INVOKED_BY (default `typed`):
`orchestrator [<WIRE_SESSION_ID>]` when a session id is set, the lane label
for a lane, plus ` as <persona>`. With `orchestration.mode: manual` in
`.wire/engagement/context.md`, `orchestrator` is written `typed`.

Stdlib only; imports status_file, log_time and persona from
the same folder.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import log_time  # noqa: E402
import persona as persona_mod  # noqa: E402
import status_file  # noqa: E402

HEADER = ("# Execution Log\n\n"
          "| Timestamp | Command | Result | Detail | By | Session | Duration | Tokens | Cost (USD) |\n"
          "|-----------|---------|--------|--------|----|---------|----------|--------|------------|\n")
RESULTS = status_file.LOG_RESULTS
DETAIL_LIMIT = 120

EXIT_REFUSED = 2
EXIT_BACKWARDS = 4
EXIT_LANE = 6


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
def release_dir(arg: str) -> Path:
    p = Path(arg)
    if (p / "status.md").is_file() or p.is_dir():
        return p
    q = Path(".wire/releases") / arg
    return q if q.is_dir() else p


def repo_of(rel: Path) -> Path:
    rel = rel.resolve()
    for parent in [rel, *rel.parents]:
        if (parent / ".wire").is_dir():
            return parent
    return Path.cwd()


def run_file(rel: Path, command: str) -> Path:
    slug = re.sub(r"[^a-z0-9_-]+", "-", normal_command(command).lower()).strip("-")
    return repo_of(rel) / ".wire" / "local" / "runs" / f"{rel.resolve().name}__{slug}.json"


# ---------------------------------------------------------------------------
# Cells
# ---------------------------------------------------------------------------
def normal_command(command: str) -> str:
    """`/wire:<command>`, with `/wire <command>` and `wire:<command>` (the
    Grok and Codex forms) written the documented way. Arguments are kept."""
    c = (command or "").strip()
    m = re.match(r"^/?wire[: ]\s*([a-z0-9][a-z0-9_/-]*)(\s.*)?$", c)
    if m:
        return f"/wire:{m.group(1).replace('/', '-')}{m.group(2) or ''}"
    return c


def duration(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "n/a"
    s = int(round(seconds))
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m {s % 60:02d}s" if s % 60 else f"{s // 60}m"
    return f"{s // 3600}h {(s % 3600) // 60:02d}m"


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("|", "/")).strip()


def director(repo: Path, given: str | None) -> dict:
    """{name, persona, source}: the roster entry the given name or email
    matches, else the value as given, else the git user."""
    team = persona_mod.read_roster(repo)
    value = (given or "").strip()
    if value:
        low = value.lower()
        for e in team:
            if low in e["emails"] or low == e["name"].lower():
                return {"name": e["name"], "persona": e["persona"], "source": "roster"}
        return {"name": value, "persona": "", "source": "given (not in the roster)"}
    name, email = persona_mod.git_user(repo)
    return {"name": name or "unknown", "persona": persona_mod.roster_persona(team, email), "source": "git"}


def persona_for(repo: Path, explicit: str | None, roster_value: str) -> str:
    known = [p["id"] for p in persona_mod.load_personas()] if persona_mod.PERSONAS_SPEC.exists() else []
    r = persona_mod.resolve(known, explicit, os.environ.get("WIRE_PERSONA"),
                            persona_mod.read_local(repo), roster_value)
    return r["persona"] or ""


def manual_mode(repo: Path) -> bool:
    """`orchestration.mode: manual` in `.wire/engagement/context.md`."""
    ctx = repo / ".wire" / "engagement" / "context.md"
    if not ctx.is_file():
        return False
    text = ctx.read_text(encoding="utf-8", errors="replace")
    return re.search(r"orchestration\.mode:\s*manual\b|^orchestration:\s*\n\s+mode:\s*manual\b", text, re.M) is not None


def session_value(explicit: str | None, persona: str, manual: bool = False) -> str:
    if explicit:
        base = explicit.strip()
    else:
        invoked = (os.environ.get("WIRE_INVOKED_BY") or "typed").strip() or "typed"
        if manual and invoked == "orchestrator":
            invoked = "typed"  # manual mode: no orchestrating session (operating model)
        sid = (os.environ.get("WIRE_SESSION_ID") or "").strip()
        if invoked == "orchestrator" and sid:
            base = f"orchestrator [{sid}]"
        elif invoked == "lane":
            base = (os.environ.get("WIRE_LANE_LABEL") or "lane").strip()
        else:
            base = invoked
    if persona and " as " not in base:
        base = f"{base} as {persona}"
    return base


# ---------------------------------------------------------------------------
# Log file
# ---------------------------------------------------------------------------
def last_table(text: str) -> tuple[int | None, str | None]:
    """(width of the last log table's header, timestamp of its last row)."""
    width, last = None, None
    for line in text.splitlines():
        t = line.strip()
        if not (t.startswith("|") and t.endswith("|")) or status_file.SEPARATOR.match(t):
            continue
        cells = status_file._log_cells(t)
        if cells and cells[0].lower() == "timestamp":
            width = len(cells)
            continue
        if width is not None and cells and log_time.parse(cells[0]) is not None:
            last = cells[0]
    return width, last


def build_row(rel: Path, command: str, result: str, detail: str, director_arg: str | None,
              persona_arg: str | None, session_arg: str | None, now: str | None) -> tuple[str, list[str], Path]:
    if (os.environ.get("WIRE_INVOKED_BY") or "").strip() == "lane":
        raise Refused(EXIT_LANE, "A lane never writes execution_log.md: write your state file; "
                                 "the orchestrating session appends the row (operating-model rule 6).")
    if not (rel / "status.md").is_file():
        raise Refused(EXIT_REFUSED, f"{rel} has no status.md: not a release folder.")
    cmd = normal_command(command)
    result = (result or "").strip()
    notes = []
    if cmd == "skill":
        if not status_file.SKILL_ID.match(result):
            raise Refused(EXIT_REFUSED, f"skill row: Result must be the skill id, got {result!r}.")
    else:
        if not status_file.LOG_COMMAND.match(cmd):
            raise Refused(EXIT_REFUSED, f"Command must be written /wire:<command>, got {command!r}.")
        if result not in RESULTS:
            raise Refused(EXIT_REFUSED, f"Result {result!r} is not one of {', '.join(RESULTS)} "
                                        "(specs/utils/execution_log.md). Put what happened in Detail.")
    detail = one_line(detail)
    if not detail:
        raise Refused(EXIT_REFUSED, "Detail is required: one line on what happened.")
    if len(detail) > DETAIL_LIMIT:
        notes.append(f"Detail is {len(detail)} characters; the spec asks for under {DETAIL_LIMIT}.")

    log = rel / "execution_log.md"
    text = log.read_text(encoding="utf-8") if log.is_file() else ""
    width, last = last_table(text)
    if text and width is not None and width != 9:
        raise Refused(EXIT_REFUSED, f"{log} has a {width}-column table; run /wire:upgrade to extend "
                                    "its header to nine columns before appending.")
    if now:
        if log_time.parse(now) is None or not log_time.parse(now).utc:
            raise Refused(EXIT_REFUSED, f"--now must be written YYYY-MM-DD HH:MMZ, got {now!r}.")
        if last and log_time.order(log_time.parse(last), log_time.parse(now)) == "out_of_order":
            raise Refused(EXIT_BACKWARDS, f"--now {now} is earlier than the last row ({last}); "
                                          "the log is appended in the order things happened (rule 6).")
        stamp = now
    else:
        stamp = log_time.now()
        if last:
            kept = log_time.not_before(last, stamp)
            if kept != stamp:
                notes.append(f"The clock ({stamp}) is behind the last row ({last}); wrote {kept} so the "
                             "log does not go backwards. /wire:status-sync can review it.")
                stamp = kept

    repo = repo_of(rel)
    who = director(repo, director_arg or os.environ.get("WIRE_DIRECTOR"))
    if who["source"].startswith("given"):
        notes.append(f"{who['name']!r} is not in .wire/engagement/team.yml; recorded as given.")
    persona = persona_for(repo, persona_arg, who["persona"])
    session = session_value(session_arg, persona, manual_mode(repo))

    started = None
    rf = run_file(rel, cmd)
    if cmd != "skill" and rf.is_file():
        try:
            started = float(json.loads(rf.read_text(encoding="utf-8"))["started"])
        except (ValueError, KeyError, OSError):
            started = None
    dur = "n/a" if cmd == "skill" or started is None else duration(time.time() - started)
    cells = [stamp, cmd, result, detail, one_line(who["name"]), one_line(session), dur, "n/a", "n/a"]
    return "| " + " | ".join(cells) + " |", notes, rf


def append(rel: Path, row: str) -> None:
    log = rel / "execution_log.md"
    text = log.read_text(encoding="utf-8") if log.is_file() else ""
    if not text.strip():
        text = HEADER
    elif last_table(text)[0] is None:
        text = text.rstrip("\n") + "\n\n" + HEADER.split("\n\n", 1)[1]
    if not text.endswith("\n"):
        text += "\n"
    # Append only: the existing text is written back byte for byte, then the row.
    with log.open("w", encoding="utf-8") as fh:
        fh.write(text + row + "\n")


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------
def git_show(path: Path, ref: str) -> str | None:
    path = path.resolve()
    top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    if top.returncode != 0:
        return None
    rel = path.relative_to(Path(top.stdout.strip()).resolve())
    r = subprocess.run(["git", "-C", top.stdout.strip(), "show", f"{ref}:{rel.as_posix()}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def edits_since(before: str, now: str) -> list[dict]:
    """Rows of `before` that are not, line for line, the start of `now`."""
    old = [l.rstrip() for l in before.splitlines()]
    new = [l.rstrip() for l in now.splitlines()]
    out = []
    for i, line in enumerate(old):
        if i >= len(new):
            out.append({"line": i + 1, "message": "row removed since the base", "was": line})
        elif new[i] != line:
            out.append({"line": i + 1, "message": "row changed since the base (the log is append only)",
                        "was": line, "now": new[i]})
    return out


def check_files(paths: list[str], base: str | None) -> list[dict]:
    problems = []
    for p in paths:
        path = Path(p)
        files = [path] if path.is_file() else status_file.log_files_under(path)
        for f in files:
            text = f.read_text(encoding="utf-8", errors="replace")
            for q in status_file.check_log_text(text, str(f)):
                problems.append({"file": str(f), "line": q["line"], "kind": q["kind"], "message": q["message"]})
            order = log_time.check(text)
            for pair in order["out_of_order"]:
                problems.append({"file": str(f), "line": pair["row"], "kind": "log_out_of_order",
                                 "message": f"timestamp {pair['timestamp']} is earlier than line "
                                            f"{pair['previous_row']} ({pair['previous_timestamp']})"})
            if base:
                before = git_show(f, base)
                if before is not None:
                    for e in edits_since(before, text):
                        problems.append({"file": str(f), "line": e["line"], "kind": "log_edited",
                                         "message": e["message"]})
    return problems


# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("release")
    s.add_argument("--command", required=True)
    a = sub.add_parser("append")
    a.add_argument("release")
    a.add_argument("--command", required=True)
    a.add_argument("--result", required=True)
    a.add_argument("--detail", required=True)
    a.add_argument("--director")
    a.add_argument("--persona")
    a.add_argument("--session")
    a.add_argument("--now")
    a.add_argument("--dry-run", action="store_true", help="print the row, write nothing")
    w = sub.add_parser("who", help="the director and persona a row would record")
    w.add_argument("--director")
    w.add_argument("--persona")
    w.add_argument("--repo", default=".")
    c = sub.add_parser("check")
    c.add_argument("paths", nargs="+")
    c.add_argument("--base", help="git ref the log must have only been appended to since")
    c.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "start":
        rel = release_dir(args.release)
        rf = run_file(rel, args.command)
        rf.parent.mkdir(parents=True, exist_ok=True)
        rf.write_text(json.dumps({"command": normal_command(args.command), "started": time.time()}),
                      encoding="utf-8")
        print(f"Started {normal_command(args.command)} at {log_time.now()}.")
        return 0

    if args.cmd == "who":
        repo = Path(args.repo)
        who = director(repo, args.director or os.environ.get("WIRE_DIRECTOR"))
        print(json.dumps({"by": who["name"], "persona": persona_for(repo, args.persona, who["persona"]),
                          "source": who["source"]}))
        return 0

    if args.cmd == "append":
        rel = release_dir(args.release)
        try:
            row, notes, rf = build_row(rel, args.command, args.result, args.detail, args.director,
                                       args.persona, args.session, args.now)
        except Refused as e:
            print(f"Refused: {e}", file=sys.stderr)
            return e.code
        for n in notes:
            print(f"note: {n}", file=sys.stderr)
        if not args.dry_run:
            append(rel, row)
            if rf.is_file():
                rf.unlink()
        print(row)
        return 0

    problems = check_files(args.paths, args.base)
    if args.json:
        print(json.dumps({"problems": problems}, indent=2))
    else:
        for p in problems:
            print(f"{p['file']}:{p['line']}: {p['message']}")
        if not problems:
            print("No execution log problems found.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
