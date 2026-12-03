#!/usr/bin/env python3
"""Looker user-defined dashboards as JSON in the client repo (wire#457).

A dashboard built or edited in the Looker UI is saved with looker-cli
(looker-open-source/looker-cli, pinned in wire/looker_cli/pinned_version.txt)
as JSON at dashboards/<model>/<slug>.dashboard.json, normalised so a diff
shows only real changes. This script does the deterministic parts, with no
AI call and no network of its own; the sub-commands that talk to Looker
run looker-cli and nothing else.

    normalise <export.json> --out <path>      strip per-export fields, sort keys
    check <dashboard.json> --fields <file>    tile fields missing from the explore (exit 1)
    queries <dashboard.json> --out-dir <dir>  one runquery file per tile query, plus queries.json
    export <dashboard_id> --out <path>        looker-cli dashboard cat, then normalise
    import <file> <folder_id>                 plan only; --confirm runs looker-cli dashboard import
    run-queries <dir>                         looker-cli query runquery --file, per file in queries.json
    cli-version                               looker-cli version against the pin

looker-cli binary: --looker-cli, else $WIRE_LOOKER_CLI, else looker-cli on PATH.
Credentials: looker-cli reads them itself (LOOKERSDK_CLIENT_ID and
LOOKERSDK_CLIENT_SECRET, ~/.netrc, a profile, or `session login --oauth`).
This script never reads, prints, passes or stores them; it passes only
--profile and --token-file through.

Import: read from the looker-cli v1.3.0 source, not yet seen on a live
instance. `dashboard import` looks for a live dashboard in the target folder
with the file's slug, then its title. None found: it creates a dashboard.
One found: it refuses unless --force, which backs the dashboard up and
replaces its filters, tiles and layout. This script passes --force only
with --confirm-overwrite, which the spec allows only after the consultant
says yes.

Exit codes: 0 ok, 1 findings or a failed run, 2 usage or refused, 3 looker-cli missing.

Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# ----------------------------------------------------------------------
# normalise: the fields removed, per object. Each one changes per export,
# per instance or per user, or is derived from another field. The spec
# (dashboards-generate, "Save UI-built dashboards as JSON") repeats this list.
# ----------------------------------------------------------------------

DROP = {
    "dashboard": (
        "id", "folder_id", "folder", "space_id", "space", "user_id", "user_name",
        "created_at", "updated_at", "deleted_at", "deleted", "last_accessed_at", "last_viewed_at",
        "last_updater_id", "last_updater_name", "deleter_id", "deleter_name",
        "view_count", "favorite_count", "content_favorite_id", "content_metadata_id",
        "can", "url", "edit_uri", "readonly", "image_embeddable", "scheduled_plans", "refresh_interval_to_i",
    ),
    "element": (
        "id", "dashboard_id", "dashboard_layout_id", "can", "edit_uri",
        "query_id", "look_id", "merge_result_id", "result_maker_id", "alerts",
        "refresh_interval_to_i", "body_text_as_html", "note_text_as_html",
        "subtitle_text_as_html", "title_text_as_html",
    ),
    "query": (
        "id", "slug", "client_id", "share_url", "expanded_share_url", "url", "can",
        "runtime", "has_table_calculations",
    ),
    "look": (
        "id", "query_id", "user_id", "user", "folder_id", "folder", "space_id", "space",
        "created_at", "updated_at", "deleted_at", "deleted", "last_accessed_at", "last_viewed_at",
        "last_updater_id", "last_updater_name", "deleter_id", "deleter_name",
        "view_count", "favorite_count", "content_favorite_id", "content_metadata_id",
        "can", "url", "short_url", "public_url", "embed_url", "public_slug", "image_embeddable",
        "excel_file_url", "google_spreadsheet_formula",
    ),
    "result_maker": ("id", "query_id", "sql_query_id", "merge_result_id", "can"),
    "merge_result": ("id", "result_maker_id", "can"),
    "source_query": ("query_id",),
    "filter": ("id", "dashboard_id", "can", "field"),
    "layout": ("id", "dashboard_id", "can", "deleted", "dashboard_title"),
    "component": (
        "id", "dashboard_layout_id", "can", "deleted",
        "element_title", "element_title_hidden", "vis_type",
    ),
}

# Keys a runquery file keeps. vis_config and the rest only draw the tile.
RUN_KEYS = (
    "model", "view", "fields", "pivots", "fill_fields", "filters", "filter_expression",
    "sorts", "limit", "column_limit", "total", "row_total", "subtotals",
    "dynamic_fields", "query_timezone",
)

EXIT_OK, EXIT_FINDINGS, EXIT_USAGE, EXIT_NO_CLI = 0, 1, 2, 3


def _drop(obj, kind: str) -> None:
    if isinstance(obj, dict):
        for key in DROP[kind]:
            obj.pop(key, None)


def _num(v, default=0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _active_layout(d: dict) -> dict | None:
    layouts = [l for l in d.get("dashboard_layouts") or [] if isinstance(l, dict)]
    for l in layouts:
        if l.get("active"):
            return l
    return layouts[0] if layouts else None


def _norm_query(q) -> None:
    _drop(q, "query")


def normalise(export: dict) -> dict:
    """Return a normalised copy. Tiles are ordered by their place in the
    active layout (row, then column) and renumbered "1".."n"; each layout
    component points at the new number, so the link `dashboard import` needs
    survives. Filters are ordered by row, then name."""
    d = json.loads(json.dumps(export))
    elements = [e for e in d.get("dashboard_elements") or [] if isinstance(e, dict)]
    active = _active_layout(d)
    pos = {}
    if active:
        for c in active.get("dashboard_layout_components") or []:
            if isinstance(c, dict) and c.get("dashboard_element_id") is not None:
                pos[str(c["dashboard_element_id"])] = (_num(c.get("row")), _num(c.get("column")))
    far = (float("inf"), float("inf"))
    order = sorted(range(len(elements)),
                   key=lambda i: (pos.get(str(elements[i].get("id")), far), i))
    new_id = {}
    ordered = []
    for n, i in enumerate(order, start=1):
        e = elements[i]
        if e.get("id") is not None:
            new_id[str(e["id"])] = str(n)
        e["id"] = str(n)
        ordered.append(e)

    for e in ordered:
        local = e.pop("id")
        _drop(e, "element")
        e["id"] = local
        _norm_query(e.get("query"))
        rm = e.get("result_maker")
        if isinstance(rm, dict):
            _drop(rm, "result_maker")
            _norm_query(rm.get("query"))
        look = e.get("look")
        if isinstance(look, dict):
            _drop(look, "look")
            _norm_query(look.get("query"))
        mr = e.get("merge_result")
        if isinstance(mr, dict):
            _drop(mr, "merge_result")
            for sq in mr.get("source_queries") or []:
                if isinstance(sq, dict):
                    _drop(sq, "source_query")
                    _norm_query(sq.get("query"))
    d["dashboard_elements"] = ordered

    filters = [f for f in d.get("dashboard_filters") or [] if isinstance(f, dict)]
    for f in filters:
        _drop(f, "filter")
    d["dashboard_filters"] = sorted(filters, key=lambda f: (_num(f.get("row")), str(f.get("name") or "")))

    for l in d.get("dashboard_layouts") or []:
        if not isinstance(l, dict):
            continue
        _drop(l, "layout")
        comps = [c for c in l.get("dashboard_layout_components") or [] if isinstance(c, dict)]
        for c in comps:
            _drop(c, "component")
            old = c.get("dashboard_element_id")
            if old is not None:
                c["dashboard_element_id"] = new_id.get(str(old), str(old))
        l["dashboard_layout_components"] = sorted(
            comps, key=lambda c: (_num(c.get("row")), _num(c.get("column")), str(c.get("dashboard_element_id"))))

    _drop(d, "dashboard")
    return d


def dumps(d: dict) -> str:
    return json.dumps(d, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s or "dashboard"


def suggested_path(d: dict) -> str:
    """dashboards/<model>/<slug>.dashboard.json: the model most tiles query,
    the slug from the title (Looker's own slug is an instance id)."""
    models = {}
    for _tile, q, _src in tile_queries(d):
        m = q.get("model")
        if m:
            models[m] = models.get(m, 0) + 1
    model = sorted(models.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if models else "unknown_model"
    return f"dashboards/{model}/{slugify(d.get('title') or '')}.dashboard.json"


# ----------------------------------------------------------------------
# tiles and their queries
# ----------------------------------------------------------------------

def tile_title(e: dict, n: int) -> str:
    for key in ("title", "title_text"):
        if isinstance(e.get(key), str) and e[key]:
            return e[key]
    look = e.get("look")
    if isinstance(look, dict) and look.get("title"):
        return look["title"]
    return f"tile {n}"


def tile_queries(d: dict):
    """Yield (tile, query, source) per query a tile runs. tile is
    {"n", "title"}; source is None or the merge source number (1-based)."""
    for n, e in enumerate(d.get("dashboard_elements") or [], start=1):
        if not isinstance(e, dict):
            continue
        tile = {"n": n, "title": tile_title(e, n)}
        q = e.get("query")
        if not isinstance(q, dict):
            rm = e.get("result_maker")
            q = rm.get("query") if isinstance(rm, dict) else None
        if not isinstance(q, dict):
            look = e.get("look")
            q = look.get("query") if isinstance(look, dict) else None
        if isinstance(q, dict):
            yield tile, q, None
            continue
        mr = e.get("merge_result")
        if isinstance(mr, dict):
            for k, sq in enumerate(mr.get("source_queries") or [], start=1):
                if isinstance(sq, dict) and isinstance(sq.get("query"), dict):
                    yield tile, sq["query"], k


# ----------------------------------------------------------------------
# check
# ----------------------------------------------------------------------

REF_RE = re.compile(r"\$\{([A-Za-z0-9_]+\.[A-Za-z0-9_]+)\}")


def _walk_names(node, names: set) -> None:
    if isinstance(node, str):
        if "." in node and " " not in node:
            names.add(node)
    elif isinstance(node, list):
        for item in node:
            _walk_names(item, names)
    elif isinstance(node, dict):
        name = node.get("name")
        if isinstance(name, str) and "." in name:
            names.add(name)
        for key, value in node.items():
            if key != "name":
                _walk_names(value, names)


def load_explore_fields(path: str) -> tuple[dict, set | None]:
    """Return ({"model::explore": names}, names for every explore or None).
    A JSON object whose keys hold "::" is one field list per explore; any
    other JSON (a list of names, or objects with a dotted "name") is one
    list used for every explore. A text file is one name per line."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        names = {l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#") and "." in l}
        return {}, names
    if isinstance(data, dict) and data and all("::" in k for k in data):
        per = {}
        for k, v in data.items():
            s = set()
            _walk_names(v, s)
            per[k] = s
        return per, None
    names = set()
    _walk_names(data, names)
    return {}, names


def _dynamic(q: dict) -> tuple[set, list]:
    """Names a query defines itself (table calculations, custom fields) and
    the fields those definitions read."""
    raw = q.get("dynamic_fields")
    items = []
    if isinstance(raw, str) and raw.strip():
        try:
            items = json.loads(raw)
        except json.JSONDecodeError:
            items = []
    elif isinstance(raw, list):
        items = raw
    defined, reads = set(), []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        for key in ("table_calculation", "measure", "dimension"):
            if isinstance(it.get(key), str):
                defined.add(it[key])
        if isinstance(it.get("based_on"), str):
            reads.append(it["based_on"])
        for key in ("expression", "sql"):
            if isinstance(it.get(key), str):
                reads += REF_RE.findall(it[key])
    return defined, reads


def query_refs(q: dict) -> list[tuple[str, str]]:
    """(where, field) for every explore field a query reads."""
    defined, dyn_reads = _dynamic(q)
    refs = []
    for where in ("fields", "pivots", "fill_fields"):
        for f in q.get(where) or []:
            if isinstance(f, str):
                refs.append((where, f))
    for s in q.get("sorts") or []:
        if isinstance(s, str):
            # "view.field desc", or "view.field desc 0" for a pivot column
            if s.strip():
                refs.append(("sorts", s.split()[0]))
    for f in (q.get("filters") or {}) if isinstance(q.get("filters"), dict) else {}:
        refs.append(("filters", f))
    for f in REF_RE.findall(q.get("filter_expression") or ""):
        refs.append(("filter_expression", f))
    for f in dyn_reads:
        refs.append(("dynamic_fields", f))
    return [(w, f) for w, f in refs if f not in defined]


def check(d: dict, per_explore: dict, every: set | None) -> list[dict]:
    findings = []

    def names_for(model, explore):
        key = f"{model}::{explore}"
        if key in per_explore:
            return per_explore[key]
        return every

    def look(tile, model, explore, where, field):
        names = names_for(model, explore)
        explore_key = f"{model}::{explore}"
        if names is None:
            findings.append({"tile": tile, "explore": explore_key, "field": None,
                             "where": "explore", "reason": "explore_not_listed"})
        elif field not in names:
            findings.append({"tile": tile, "explore": explore_key, "field": field,
                             "where": where, "reason": "not_in_explore"})

    for tile, q, src in tile_queries(d):
        label = f"{tile['n']}: {tile['title']}" + (f" (merge source {src})" if src else "")
        model, explore = q.get("model"), q.get("view")
        if names_for(model, explore) is None:
            look(label, model, explore, "explore", None)
            continue
        for where, field in query_refs(q):
            look(label, model, explore, where, field)

    for n, e in enumerate(d.get("dashboard_elements") or [], start=1):
        rm = e.get("result_maker") if isinstance(e, dict) else None
        filterables = rm.get("filterables") if isinstance(rm, dict) else None
        for fl in filterables or []:
            if not isinstance(fl, dict):
                continue
            for li in fl.get("listen") or []:
                if isinstance(li, dict) and li.get("field"):
                    look(f"{n}: {tile_title(e, n)}", fl.get("model"), fl.get("view"), "listen", li["field"])

    for f in d.get("dashboard_filters") or []:
        if isinstance(f, dict) and f.get("type") == "field_filter" and f.get("dimension"):
            look(f"filter: {f.get('title') or f.get('name')}", f.get("model"), f.get("explore"),
                 "dashboard_filter", f["dimension"])

    uniq, seen = [], set()
    for x in findings:
        k = json.dumps(x, sort_keys=True)
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


# ----------------------------------------------------------------------
# queries
# ----------------------------------------------------------------------

def run_query_body(q: dict) -> dict:
    return {k: q[k] for k in RUN_KEYS if k in q and q[k] is not None}


def write_queries(d: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for tile, q, src in tile_queries(d):
        name = f"{tile['n']:02d}-{slugify(tile['title'])}" + (f"-source-{src}" if src else "") + ".json"
        (out_dir / name).write_text(dumps(run_query_body(q)), encoding="utf-8")
        entries.append({"file": name, "tile": tile["n"], "title": tile["title"],
                        "explore": f"{q.get('model')}::{q.get('view')}", "merge_source": src})
    with_query = {e["tile"] for e in entries}
    skipped = [{"tile": n, "title": tile_title(e, n), "type": e.get("type")}
               for n, e in enumerate(d.get("dashboard_elements") or [], start=1)
               if isinstance(e, dict) and n not in with_query]
    manifest = {"dashboard": d.get("title"), "queries": entries, "tiles_without_query": skipped}
    (out_dir / "queries.json").write_text(dumps(manifest), encoding="utf-8")
    return manifest


# ----------------------------------------------------------------------
# looker-cli
# ----------------------------------------------------------------------

def resolve_cli(arg: str | None) -> str | None:
    cand = arg or os.environ.get("WIRE_LOOKER_CLI") or "looker-cli"
    if os.path.sep in cand or (os.path.altsep and os.path.altsep in cand):
        return cand if Path(cand).is_file() else None
    return shutil.which(cand)


def pin_path(arg: str | None) -> Path:
    return Path(arg) if arg else Path(__file__).resolve().parent.parent / "looker_cli" / "pinned_version.txt"


def read_pin(arg: str | None) -> str | None:
    p = pin_path(arg)
    if not p.is_file():
        return None
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    return None


def _vt(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def conn_flags(args) -> list[str]:
    out = []
    if getattr(args, "profile", None):
        out += ["--profile", args.profile]
    if getattr(args, "token_file", False):
        out.append("--token-file")
    return out


def run_cli(cli: str, argv: list[str]) -> subprocess.CompletedProcess:
    # The environment is inherited as it is: looker-cli reads its own
    # credentials from it. Nothing is added, read or logged here.
    return subprocess.run([cli] + argv, capture_output=True, text=True)


def _no_cli(out) -> int:
    out(json.dumps({"ok": False, "error": "looker_cli_not_found",
                    "message": "looker-cli not found. Install the pinned release (wire/looker_cli/pinned_version.txt) "
                               "or set WIRE_LOOKER_CLI or --looker-cli."}, indent=2))
    return EXIT_NO_CLI


def _err_text(p: subprocess.CompletedProcess) -> str:
    """The last line looker-cli wrote, stderr first."""
    lines = ((p.stderr or "").strip() or (p.stdout or "").strip()).splitlines()
    return lines[-1] if lines else ""


# ----------------------------------------------------------------------
# commands
# ----------------------------------------------------------------------

def _load(path: str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "dashboard_elements" not in data:
        raise ValueError(f"{path}: not a dashboard export (no dashboard_elements)")
    return data


def _write(path: str, text: str) -> None:
    if path == "-":
        sys.stdout.write(text)
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def cmd_normalise(args, out) -> int:
    d = normalise(_load(args.export))
    _write(args.out, dumps(d))
    if args.out != "-":
        out(json.dumps({"ok": True, "out": args.out, "tiles": len(d["dashboard_elements"]),
                        "suggested_path": suggested_path(d)}, indent=2))
    return EXIT_OK


def cmd_check(args, out) -> int:
    d = _load(args.dashboard)
    per, every = load_explore_fields(args.fields)
    findings = check(d, per, every)
    tiles = len({t["n"] for t, _q, _s in tile_queries(d)})
    out(json.dumps({"dashboard": d.get("title"), "tiles_with_query": tiles,
                    "findings": findings, "result": "fail" if findings else "pass"}, indent=2))
    return EXIT_FINDINGS if findings else EXIT_OK


def cmd_queries(args, out) -> int:
    manifest = write_queries(_load(args.dashboard), Path(args.out_dir))
    out(json.dumps({"ok": True, "out_dir": args.out_dir, "query_files": len(manifest["queries"]),
                    "tiles_without_query": len(manifest["tiles_without_query"])}, indent=2))
    return EXIT_OK


def cmd_export(args, out) -> int:
    cli = resolve_cli(args.looker_cli)
    if not cli:
        return _no_cli(out)
    p = run_cli(cli, ["dashboard", "cat", str(args.dashboard_id)] + conn_flags(args))
    if p.returncode != 0:
        out(json.dumps({"ok": False, "error": "export_failed", "exit": p.returncode,
                        "message": _err_text(p)}, indent=2))
        return EXIT_FINDINGS
    try:
        raw = json.loads(p.stdout)
    except json.JSONDecodeError:
        out(json.dumps({"ok": False, "error": "export_not_json"}, indent=2))
        return EXIT_FINDINGS
    if not isinstance(raw, dict) or "dashboard_elements" not in raw:
        out(json.dumps({"ok": False, "error": "export_not_a_dashboard"}, indent=2))
        return EXIT_FINDINGS
    d = normalise(raw)
    _write(args.out, dumps(d))
    out(json.dumps({"ok": True, "dashboard_id": str(args.dashboard_id), "out": args.out,
                    "title": d.get("title"), "tiles": len(d["dashboard_elements"]),
                    "suggested_path": suggested_path(d)}, indent=2))
    return EXIT_OK


def cmd_import(args, out) -> int:
    d = _load(args.file)
    argv = ["dashboard", "import", args.file, str(args.folder_id), "--plain"]
    if args.confirm_overwrite:
        argv.append("--force")
    argv += conn_flags(args)
    plan = {"command": ["looker-cli"] + argv, "file": args.file, "folder_id": str(args.folder_id),
            "title": d.get("title"), "slug": d.get("slug"), "tiles": len(d.get("dashboard_elements") or []),
            "overwrite": bool(args.confirm_overwrite),
            "note": ("looker-cli creates a dashboard unless the folder already holds one with this slug or title; "
                     "then it refuses, or with --confirm-overwrite backs it up and replaces it.")}
    if not (args.confirm or args.confirm_overwrite):
        out(json.dumps({"ok": True, "plan": plan, "ran": False,
                        "next": "Show the plan to the consultant. Run again with --confirm to import."}, indent=2))
        return EXIT_USAGE
    cli = resolve_cli(args.looker_cli)
    if not cli:
        return _no_cli(out)
    p = run_cli(cli, argv)
    if p.returncode != 0:
        msg = _err_text(p)
        code = "exists" if "already exists" in (p.stderr + p.stdout) else "import_failed"
        res = {"ok": False, "error": code, "exit": p.returncode, "message": msg, "plan": plan}
        if code == "exists":
            res["next"] = ("A dashboard with this slug or title is in the folder. Ask the consultant: overwrite it "
                           "(--confirm-overwrite; looker-cli keeps a backup), import into another folder, or change the title.")
        out(json.dumps(res, indent=2))
        return EXIT_FINDINGS
    new_id = (p.stdout or "").strip().splitlines()[-1].strip() if (p.stdout or "").strip() else None
    out(json.dumps({"ok": True, "ran": True, "dashboard_id": new_id, "plan": plan}, indent=2))
    return EXIT_OK


def _query_failed(stdout: str) -> str | None:
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        return "result is not JSON"
    rows = data if isinstance(data, list) else [data]
    for r in rows:
        if isinstance(r, dict) and r.get("looker_error"):
            return str(r["looker_error"])
    return None


def cmd_run_queries(args, out) -> int:
    cli = resolve_cli(args.looker_cli)
    if not cli:
        return _no_cli(out)
    qdir = Path(args.dir)
    manifest = json.loads((qdir / "queries.json").read_text(encoding="utf-8"))
    results = []
    for q in manifest.get("queries", []):
        p = run_cli(cli, ["query", "runquery", "--file", str(qdir / q["file"]), "--format", "json"] + conn_flags(args))
        entry = {"file": q["file"], "tile": q["tile"], "title": q["title"], "explore": q["explore"]}
        if p.returncode != 0:
            entry.update(result="fail", message=_err_text(p))
        else:
            err = _query_failed(p.stdout)
            if err:
                entry.update(result="fail", message=err)
            else:
                data = json.loads(p.stdout)
                entry.update(result="pass", rows=len(data) if isinstance(data, list) else None)
        results.append(entry)
    failed = [r for r in results if r["result"] != "pass"]
    # Row counts only: the rows themselves are client data and are not kept.
    out(json.dumps({"dashboard": manifest.get("dashboard"), "queries_run": len(results),
                    "failed": len(failed), "results": results,
                    "result": "fail" if failed else "pass"}, indent=2))
    return EXIT_FINDINGS if failed else EXIT_OK


def cli_version(cli_arg: str | None, pin_arg: str | None) -> dict:
    """Installed looker-cli version against the pin. Reporting only."""
    pin = read_pin(pin_arg)
    cli = resolve_cli(cli_arg)
    if not cli:
        return {"installed": None, "pin": pin, "status": "not_installed"}
    try:
        p = subprocess.run([cli, "version"], capture_output=True, text=True, timeout=10)
        m = re.search(r"(\d+\.\d+\.\d+)", p.stdout or "")
        installed = m.group(1) if m else None
    except (OSError, subprocess.SubprocessError):
        installed = None
    if not installed:
        status = "unknown_version"
    elif not pin:
        status = "no_pin"
    elif _vt(installed) == _vt(pin):
        status = "matches_pin"
    elif _vt(installed) < _vt(pin):
        status = "older_than_pin"
    else:
        status = "newer_than_pin"
    return {"installed": installed, "pin": pin, "status": status, "path": cli}


def cmd_cli_version(args, out) -> int:
    res = cli_version(args.looker_cli, args.pin)
    out(json.dumps(res, indent=2))
    return EXIT_OK if res["status"] in ("matches_pin", "newer_than_pin") else EXIT_FINDINGS


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def with_cli(p, conn=True):
        p.add_argument("--looker-cli", help="looker-cli binary (else $WIRE_LOOKER_CLI, else PATH)")
        if conn:
            p.add_argument("--profile", help="looker-cli profile to use")
            p.add_argument("--token-file", action="store_true", help="pass --token-file to looker-cli")

    p = sub.add_parser("normalise", help="strip per-export fields and sort keys")
    p.add_argument("export")
    p.add_argument("--out", required=True, help="output path, or - for stdout")
    p.set_defaults(fn=cmd_normalise)

    p = sub.add_parser("check", help="tile fields missing from the explore")
    p.add_argument("dashboard")
    p.add_argument("--fields", required=True, help="explore field list (JSON or one name per line)")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("queries", help="write one runquery file per tile query")
    p.add_argument("dashboard")
    p.add_argument("--out-dir", required=True)
    p.set_defaults(fn=cmd_queries)

    p = sub.add_parser("export", help="looker-cli dashboard cat, then normalise")
    p.add_argument("dashboard_id")
    p.add_argument("--out", required=True)
    with_cli(p)
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("import", help="plan, or with --confirm run looker-cli dashboard import")
    p.add_argument("file")
    p.add_argument("folder_id")
    p.add_argument("--confirm", action="store_true", help="run the import (creates a dashboard)")
    p.add_argument("--confirm-overwrite", action="store_true",
                   help="pass --force: replace a dashboard of the same slug or title in the folder")
    with_cli(p)
    p.set_defaults(fn=cmd_import)

    p = sub.add_parser("run-queries", help="looker-cli query runquery per file in queries.json")
    p.add_argument("dir")
    with_cli(p)
    p.set_defaults(fn=cmd_run_queries)

    p = sub.add_parser("cli-version", help="looker-cli version against the pin")
    p.add_argument("--pin", help="pin file (default wire/looker_cli/pinned_version.txt)")
    with_cli(p, conn=False)
    p.set_defaults(fn=cmd_cli_version)
    return ap


def main(argv=None, out=print) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args, out)
    except (OSError, ValueError) as e:
        out(json.dumps({"ok": False, "error": "input", "message": str(e)}, indent=2))
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
