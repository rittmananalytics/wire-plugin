#!/usr/bin/env python3
"""wire_gate.py: the precondition state of one command, and a release's next
action, for the Wire mod (wire#270, releases 3 and 4).

A plain script, no AI call. It answers two questions the Claude Code mod
(hooks/register.ts) asks before it acts, from the same resolver Wire Studio
and `/wire:start` read (`studio/wire_studio/runnable.py`, the executable form
of `specs/utils/runnable_set.md`), so the mod can never disagree with them:

    gate  --repo <repo> --release <release> --command <slug>
          The state of the artifact the command belongs to. `decision` is
          `refuse` only when a blocking precondition is unmet
          (`specs/utils/precondition_gate.md` Step 2); an advisory gate, a
          command the graph does not know, a release the resolver cannot read,
          or any error is `allow`, with the reason. The mod refuses nothing it
          cannot prove.

    next  --repo <repo> --release <release>
          The first command the release can run, in graph order, as it would be
          typed (`/wire:<command>-<action> <release>`), or the review that
          waits, or null with the blocker named.

Both print one JSON object. Exit 0 whatever the answer; exit 2 only on a usage
error. When the framework itself cannot be read (no `studio/wire_studio`, a
broken release type), both print `"decision": "refuse"` with the reason and
exit 3: a package that cannot read its own framework refuses rather than
allowing everything (wire#481). The Claude Code mod reads only exit 0, so
there the gate falls back to asking nothing.

Two release-level gates read `status.md` directly (no resolver) and answer
with an exit code, for `/wire:work`, `/wire:deployment-run` and
`/wire:utils-pr-create`:

    production-ready <release-folder>      (wire#450)
          Exit 0 when `deployment.review` is `approved`; else exit 5 and print
          `deployment review is <state>; production work waits for it`.

    changed-since-validate <release-folder> --command <slug> [--owns <path>]...
          (wire#481 step 1.1) The files changed after the artifact's last
          passing validate was recorded: from the first commit whose
          execution_log.md holds that row to HEAD, plus uncommitted changes,
          leaving out this release's status.md, execution_log.md and
          decisions.md, other releases and .wire/local/, and keeping only
          the files the artifact owns: `--owns`, else the release type's
          `owns:`, else the Wire CLI's default (wire_studio/owns.py). Prints JSON;
          exit 5 when something changed (a warning for review and the gate
          to show, never a refusal), 0 when nothing did or no passing
          validate is recorded.

    default-branch-ready <release-folder>  (wire#451)
          Exit 0 when every one of `uat.review` and `data_quality.review`
          that the release carries (in status.md, review not
          `not_applicable`) is `approved`; else exit 5 and print one line per
          review that is not. A ruling that lets a pull request proceed is
          the command's to record, not this script's.

A release folder is a path, or a release name under `.wire/releases/` in the
current directory. Exit 2 when it has no status.md. The framework root (release-types/, specs/, studio/) is the folder
above this script in both layouts: `wire/` in a checkout, the plugin root in a
built plugin. `--framework` overrides it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_FRAMEWORK = HERE.parent

ACTIONS = ("generate", "validate", "review")


def _load(framework_root):
    root = Path(framework_root).resolve()
    sys.path.insert(0, str(root / "studio"))
    from wire_studio.framework import Framework  # noqa: E402
    from wire_studio.record import read_rulings, split_front_matter  # noqa: E402
    from wire_studio.runnable import resolve  # noqa: E402
    return Framework(root), split_front_matter, read_rulings, resolve


def _status_and_decisions(repo, release, split_front_matter, read_rulings):
    rel_dir = Path(repo) / ".wire" / "releases" / release
    status_path = rel_dir / "status.md"
    if not status_path.is_file():
        raise FileNotFoundError(f"no status.md for release {release!r}")
    text = status_path.read_text(encoding="utf-8", errors="replace")
    status, body = split_front_matter(text)
    if status.get("_error"):
        raise ValueError(status["_error"])
    if not status.get("artifacts"):
        # A 3.x status keeps the artifacts in a fenced block in the body (Studio's
        # load_release reads them the same way); without this every artifact
        # would read as not started.
        from wire_studio.record import artifacts_from_body  # noqa: E402
        from_body = artifacts_from_body(body)
        if from_body:
            status = dict(status)
            status["artifacts"] = from_body
    _rulings, decisions_md = read_rulings(rel_dir)
    return status, decisions_md


def _resolved(framework, repo, release, split_front_matter, read_rulings, resolve):
    status, decisions_md = _status_and_decisions(repo, release, split_front_matter, read_rulings)
    return resolve(framework, status, decisions_md)


def _slug(command):
    return command.replace("/", "-")


def artifact_for(resolved, slug):
    """The graph artifact a command slug belongs to, and the action: an exact
    `<command>-<action>` match first, then the artifact whose command the slug
    starts with (`dbt-migration-defer-build` is `dbt_migration`'s). None when
    the slug names no artifact in this release's graph."""
    graph = {g["id"]: g for g in resolved["graph"]}
    for art, g in graph.items():
        base = _slug(g["command"])
        for action in ACTIONS:
            if slug == f"{base}-{action}":
                return art, action
    # A utility command named after its artifact (`dbt-migration-defer-build`
    # is `dbt_migration`'s). The artifact's command must cover at least the
    # slug's first two segments, so `dbt` never claims `dbt-migration-*`.
    parts = slug.split("-")
    floor = "-".join(parts[:2]) if len(parts) > 2 else slug
    longest = None
    for art, g in graph.items():
        base = _slug(g["command"])
        if slug.startswith(base + "-") and len(base) >= len(floor) and (
                longest is None or len(base) > len(_slug(graph[longest]["command"]))):
            longest = art
    if longest is not None:
        return longest, slug[len(_slug(graph[longest]["command"])) + 1:]
    return None, None


def gate(framework, repo, release, command, split_front_matter, read_rulings, resolve):
    slug = _slug(command.replace("/wire:", "").replace("wire:", ""))
    out = {"command": slug, "release": release, "artifact": None, "action": None,
           "state": None, "decision": "allow", "reason": ""}
    try:
        resolved = _resolved(framework, repo, release, split_front_matter, read_rulings, resolve)
    except Exception as e:  # noqa: BLE001 - the mod must never refuse on a reading error
        out["reason"] = f"could not resolve the release: {e}"
        return out
    art, action = artifact_for(resolved, slug)
    if art is None:
        out["reason"] = "the command belongs to no artifact in this release's graph"
        return out
    state = resolved["states"].get(art, "")
    out.update({"artifact": art, "action": action, "state": state})
    if state.startswith("blocked: "):
        out["decision"] = "refuse"
        out["reason"] = state[len("blocked: "):]
    elif state.startswith("parked: needs ruling (proceed without"):
        out["reason"] = "advisory gate: the command asks for a reason, the mod does not refuse"
    elif state == "not applicable":
        out["reason"] = "the artifact is not applicable under the active profile"
    else:
        out["reason"] = "no blocking precondition is unmet"
    return out


def actions(framework, repo, release, split_front_matter, read_rulings, resolve):
    """Every command the release can take now, in next_action's order: each
    runnable artifact in the runnable set's order, then each review that
    waits. next_action is the first of these."""
    resolved = _resolved(framework, repo, release, split_front_matter, read_rulings, resolve)
    graph = {g["id"]: g for g in resolved["graph"]}
    states = resolved["states"]
    out = []
    for art in resolved["order"]:
        action = states[art].split(": ", 1)[1]
        out.append({"command": f"/wire:{_slug(graph[art]['command'])}-{action} {release}", "kind": "runnable",
                    "reason": f"{art} is runnable"})
    for g in resolved["graph"]:
        if states.get(g["id"]) == "parked: needs ruling (review)":
            out.append({"command": f"/wire:{_slug(g['command'])}-review {release}", "kind": "review",
                        "reason": f"{g['id']} waits for its review"})
    return out


def next_action(framework, repo, release, split_front_matter, read_rulings, resolve):
    out = {"release": release, "next": None, "kind": None, "reason": ""}
    try:
        resolved = _resolved(framework, repo, release, split_front_matter, read_rulings, resolve)
    except Exception as e:  # noqa: BLE001
        out["reason"] = f"could not resolve the release: {e}"
        return out
    graph = {g["id"]: g for g in resolved["graph"]}
    states = resolved["states"]
    # The runnable set's own order first (specs/utils/runnable_set.md Step 5):
    # the first thing that can run is the next action.
    for art in resolved["order"]:
        action = states[art].split(": ", 1)[1]
        out.update({"next": f"/wire:{_slug(graph[art]['command'])}-{action} {release}",
                    "kind": "runnable", "reason": f"{art} is runnable"})
        return out
    # Nothing runnable: the first review that waits, then the first gate.
    for g in resolved["graph"]:
        if states.get(g["id"]) == "parked: needs ruling (review)":
            out.update({"next": f"/wire:{_slug(g['command'])}-review {release}", "kind": "review",
                        "reason": f"{g['id']} waits for its review"})
            return out
    for g in resolved["graph"]:
        state = states.get(g["id"], "")
        if state.startswith("blocked: ") or state.startswith("parked: "):
            out.update({"kind": "blocked", "reason": f"{g['id']}: {state}"})
            return out
    out.update({"kind": "complete", "reason": "every applicable artifact is complete"})
    return out


# ---------------------------------------------------------------------------
# Release-level gates (wire#450, wire#451): status.md read directly
# ---------------------------------------------------------------------------
REFUSE = 5
DEFAULT_BRANCH_REVIEWS = ("uat", "data_quality")


def release_artifacts(release_folder):
    """The `artifacts` block of a release's status.md (front matter, or the
    3.x body block), or None when the folder has no status.md."""
    folder = Path(release_folder)
    if not (folder / "status.md").is_file() and (Path(".wire/releases") / release_folder / "status.md").is_file():
        folder = Path(".wire/releases") / release_folder
    path = folder / "status.md"
    if not path.is_file():
        return None
    import status_file  # same folder; duplicate keys reported, wire-plugin#2
    text = path.read_text(encoding="utf-8", errors="replace")
    data, _body, _problems = status_file.read_status(text)
    arts = data.get("artifacts")
    if not arts:
        body = status_file.body_artifacts(text)[0]
        arts = body.get("artifacts", body) if isinstance(body, dict) else {}
    return arts if isinstance(arts, dict) else {}


def _step(entry, step):
    """One step's recorded state. A scalar entry (`uat: not_applicable`) is
    every step's state."""
    if entry is None:
        return None
    if not isinstance(entry, dict):
        return str(entry)
    value = entry.get(step)
    return None if value is None else str(value)


def _git(repo, *args):
    import subprocess
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def _last_validate_row(log_text, validate_command):
    """The last log row recording `/wire:<validate_command>` with `pass`."""
    found = None
    for line in log_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        # `/wire <command>` and `wire:<command>` (rows written before wire#481) count too
        name = re.sub(r"^/?wire[: ]\s*", "", cells[1]).split()[:1] if len(cells) >= 3 else []
        if name == [validate_command] and cells[2] == "pass":
            found = line.rstrip()
    return found


def _ignored(path, release_rel):
    """Changes that are not the artifact's content: this release's record,
    other releases and engagement files, and the git-ignored local folder."""
    if path.startswith(".wire/local/") or path.startswith(".wire/engagement/"):
        return True
    if path.startswith(".wire/releases/") and not path.startswith(release_rel + "/"):
        return True
    return path in {f"{release_rel}/{n}" for n in ("status.md", "execution_log.md", "decisions.md")}


def _default_owns(repo, release, review_slug, framework_root=DEFAULT_FRAMEWORK):
    """The artifact's owned trees from the release type (wire_studio/owns.py,
    the rule the Wire CLI's lanes use). [] when the framework or the
    release cannot be read: then every change counts."""
    try:
        framework, split_front_matter, read_rulings, resolve = _load(framework_root)
        from wire_studio.owns import default_owns  # noqa: E402
        resolved = _resolved(framework, repo, release, split_front_matter, read_rulings, resolve)
        art, _action = artifact_for(resolved, review_slug)
        if art is None:
            return []
        entry = next((g for g in resolved["graph"] if g["id"] == art), {})
        return default_owns(release, art, entry, Path(repo))
    except Exception:  # noqa: BLE001 - a warning helper never fails the caller
        return []


def changed_since_validate(release_folder, command, owns=None, at="HEAD"):
    """wire#481 step 1.1: the files that changed after the artifact's last
    passing validate was recorded. The recording commit is the first commit
    whose execution_log.md holds that row; changes are those between it and
    `at`, plus uncommitted ones when `at` is HEAD. With `owns` (the release
    type's `owns:` for the artifact), only paths under those prefixes count;
    without it, every change except the release record and other releases.
    Returns {validate_command, validated_row, validated_commit, changed}."""
    folder = Path(release_folder)
    if not (folder / "status.md").is_file() and (Path(".wire/releases") / release_folder / "status.md").is_file():
        folder = Path(".wire/releases") / release_folder
    slug = command.replace("/wire:", "").replace("wire:", "").split()[0]
    for action in ("-review", "-validate", "-generate"):
        if slug.endswith(action):
            slug = slug[: -len(action)]
            break
    validate = f"{slug}-validate"
    out = {"validate_command": f"/wire:{validate}", "validated_row": None, "validated_commit": None,
           "owns": [], "owns_source": None, "changed": []}
    top = _git(folder, "rev-parse", "--show-toplevel")
    log = folder / "execution_log.md"
    if top is None or not log.is_file():
        return out
    repo = Path(top.strip())
    release_rel = folder.resolve().relative_to(repo.resolve()).as_posix()
    log_rel = f"{release_rel}/execution_log.md"
    current = _git(repo, "show", f"{at}:{log_rel}") if at != "HEAD" else log.read_text(encoding="utf-8")
    row = _last_validate_row(current or "", validate)
    if row is None:
        return out
    out["validated_row"] = row
    commits = (_git(repo, "log", "--format=%H", "--reverse", at, "--", log_rel) or "").split()
    recorded = next((c for c in commits if row in (_git(repo, "show", f"{c}:{log_rel}") or "")), None)
    if recorded is None:
        return out  # recorded but not committed yet: nothing can have changed after it in git
    out["validated_commit"] = recorded[:12]
    names = set((_git(repo, "diff", "--name-only", recorded, at) or "").split("\n"))
    if at == "HEAD":
        for line in (_git(repo, "status", "--porcelain") or "").splitlines():
            names.add(line[3:].split(" -> ")[-1].strip().strip('"'))
    if not owns:
        owns, out["owns_source"] = _default_owns(repo, folder.resolve().name, f"{slug}-review"), "default"
    else:
        out["owns_source"] = "given"
    out["owns"] = list(owns or [])
    prefixes = [o.rstrip("/") for o in (owns or []) if o]
    changed = []
    for name in sorted(n for n in names if n):
        if _ignored(name, release_rel):
            continue
        if prefixes and not any(name == pfx or name.startswith(pfx + "/") for pfx in prefixes):
            continue
        changed.append(name)
    out["changed"] = changed
    return out


def production_ready(artifacts):
    """(exit code, message) for production work (wire#450)."""
    state = _step((artifacts or {}).get("deployment"), "review") or "not_started"
    if state == "approved":
        return 0, "deployment review is approved; production work can start"
    return REFUSE, f"deployment review is {state}; production work waits for it"


def default_branch_ready(artifacts):
    """(exit code, lines) for a pull request into the default branch
    (wire#451)."""
    waiting, carried = [], []
    for art in DEFAULT_BRANCH_REVIEWS:
        entry = (artifacts or {}).get(art)
        state = _step(entry, "review")
        if entry is None or state == "not_applicable":
            continue
        carried.append(art)
        if state != "approved":
            waiting.append(f"{art} review is {state or 'not_started'}; a pull request into the default branch waits for it")
    if waiting:
        return REFUSE, waiting
    if not carried:
        return 0, ["the release carries no uat or data_quality review; nothing to wait for"]
    return 0, [f"{art} review is approved" for art in carried]


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "changed-since-validate":
        ap = argparse.ArgumentParser(prog="wire_gate.py changed-since-validate")
        ap.add_argument("release_folder")
        ap.add_argument("--command", required=True, help="the command about to run, e.g. dbt-review")
        ap.add_argument("--owns", action="append", help="a path the artifact owns (repeatable)")
        ap.add_argument("--at", default="HEAD", help="evaluate at this commit (tests, reviews of history)")
        args = ap.parse_args(raw[1:])
        sys.path.insert(0, str(HERE))
        if not (Path(args.release_folder) / "status.md").is_file() and \
                not (Path(".wire/releases") / args.release_folder / "status.md").is_file():
            print(f"no status.md for release {args.release_folder!r}", file=sys.stderr)
            return 2
        res = changed_since_validate(args.release_folder, args.command, args.owns, args.at)
        print(json.dumps(res, indent=2))
        return 5 if res["changed"] else 0
    if raw and raw[0] in ("production-ready", "default-branch-ready"):
        ap = argparse.ArgumentParser(prog=f"wire_gate.py {raw[0]}")
        ap.add_argument("release_folder")
        args = ap.parse_args(raw[1:])
        sys.path.insert(0, str(HERE))
        artifacts = release_artifacts(args.release_folder)
        if artifacts is None:
            print(f"no status.md for release {args.release_folder!r}", file=sys.stderr)
            return 2
        if raw[0] == "production-ready":
            code, message = production_ready(artifacts)
            print(message)
        else:
            code, lines = default_branch_ready(artifacts)
            print("\n".join(lines))
        return code
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("gate", "next"):
        p = sub.add_parser(name)
        p.add_argument("--repo", required=True)
        p.add_argument("--release", required=True)
        p.add_argument("--framework", default=str(DEFAULT_FRAMEWORK))
        if name == "gate":
            p.add_argument("--command", required=True, help="command slug, e.g. deployment-generate")
    args = ap.parse_args(argv)
    try:
        framework, split_front_matter, read_rulings, resolve = _load(args.framework)
    except Exception as e:  # noqa: BLE001
        # A package that cannot read its own framework cannot prove anything is
        # safe, so it refuses and exits 3 (wire#481 step 0.2). The Claude mod
        # reads only exit 0, so there it asks nothing and refuses nothing.
        print(json.dumps({"decision": "refuse", "next": None, "reason": f"framework not readable: {e}"}))
        return 3
    if args.cmd == "gate":
        out = gate(framework, args.repo, args.release, args.command, split_front_matter, read_rulings, resolve)
    else:
        out = next_action(framework, args.repo, args.release, split_front_matter, read_rulings, resolve)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
