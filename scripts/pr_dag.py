#!/usr/bin/env python3
"""pr_dag.py: a Mermaid DAG of the dbt models a branch changes, for the pull
request description (wire#479 E).

The diagram is built from the dbt manifest, never drawn by hand: a hand-drawn
DAG once showed several warehouse models feeding a model they did not feed.

Nodes are every model, snapshot and seed of the root project that the branch
adds or changes (its SQL, or the YAML that documents it), plus their direct
parents (sources included) and direct children. Edges are the manifest's
`depends_on` between those nodes. Each node is coloured by layer (source,
staging, intermediate, integration, warehouse, seed, snapshot); changed nodes
have a thick border, new ones a thick dashed border and `(new)` in the label.
A model the branch deletes is no longer in the manifest, so it is listed
under the diagram.

Same manifest and changes in, same text out. No AI call, no warehouse query.
Run `dbt parse` first so the manifest matches the branch. Stdlib only.

Usage:
    python3 pr_dag.py --manifest target/manifest.json --base <branch>
    python3 pr_dag.py --manifest target/manifest.json --changes changes.json
    options: --project-dir <dir>  the dbt project (default: the manifest's
                                  target folder's parent)
             --max-nodes <n>      above this, only the changed nodes are drawn (default 50)
             --format markdown|json

`--changes` is a JSON list of {"path": <path relative to the dbt project>,
"status": "A" | "M" | "D" | "R"}, as `git diff --name-status` gives them.
`--base` runs `git diff --name-status <base>...HEAD` in the project folder.

Exit 0, with nothing on stdout when no model, snapshot or seed changed.
Exit 2 on a bad argument or an unreadable manifest.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

DRAWN = ("model", "snapshot", "seed")

# Layer colours: the example agreed in wire#479, plus intermediate, seed and
# snapshot. Order is the order the classDef lines are written.
LAYERS = (
    ("src", "fill:#eeeeee,stroke:#999999"),
    ("stg", "fill:#dbeafe,stroke:#2563eb"),
    ("intm", "fill:#ede9fe,stroke:#7c3aed"),
    ("int", "fill:#dcfce7,stroke:#16a34a"),
    ("wh", "fill:#fef3c7,stroke:#d97706"),
    ("seed", "fill:#f1f5f9,stroke:#64748b"),
    ("snap", "fill:#fce7f3,stroke:#db2777"),
    ("other", "fill:#ffffff,stroke:#94a3b8"),
)
MARKS = (("changed", "stroke-width:3px"), ("new", "stroke-width:3px,stroke-dasharray:5 3"))


def layer(node):
    """The layer a node is drawn in, from Wire's naming rules and the folder
    it sits in (`specs` dbt conventions: stg_/base_, int_, wh_)."""
    rt = node.get("resource_type")
    if rt == "source":
        return "src"
    if rt == "seed":
        return "seed"
    if rt == "snapshot":
        return "snap"
    name = node.get("name", "")
    path = "/" + str(node.get("original_file_path", "")).replace("\\", "/")
    if name.startswith(("stg_", "base_")) or "/staging/" in path:
        return "stg"
    if "/intermediate/" in path or (name.startswith("int_") and name.count("__") >= 2):
        return "intm"
    if name.startswith("int_") or "/integration/" in path:
        return "int"
    if name.startswith("wh_") or "/warehouse/" in path or "/marts/" in path:
        return "wh"
    return "other"


def label(node):
    if node.get("resource_type") == "source":
        return f"{node.get('source_name')}.{node.get('name')}"
    return node.get("name", "")


def root_project(manifest, project_dir=None):
    """The root project's name: the manifest's metadata, else dbt_project.yml."""
    name = (manifest.get("metadata") or {}).get("project_name")
    if name:
        return name
    if project_dir:
        path = Path(project_dir) / "dbt_project.yml"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("name:"):
                    return line.split(":", 1)[1].strip().strip("'\"")
    return None


def _norm(path):
    path = str(path).replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def changed_nodes(manifest, changes, project=None):
    """{unique_id: "new" | "changed"} and the names of deleted models.
    A SQL or CSV file added on the branch makes its node new; changed, or a
    change to the YAML that documents it (`patch_path`), makes it changed."""
    nodes = manifest.get("nodes") or {}
    by_file, by_patch = {}, {}
    for uid, n in nodes.items():
        if n.get("resource_type") not in DRAWN:
            continue
        if project and n.get("package_name") != project:
            continue
        by_file.setdefault(_norm(n.get("original_file_path", "")), []).append(uid)
        patch = n.get("patch_path") or ""
        if "://" in patch:
            by_patch.setdefault(_norm(patch.split("://", 1)[1]), []).append(uid)
    out, removed = {}, []
    for ch in changes:
        path, status = _norm(ch["path"]), str(ch.get("status", "M"))[:1]
        if status == "D":
            if path.endswith((".sql", ".py", ".csv")):
                removed.append(Path(path).stem)
            continue
        for uid in by_file.get(path, []):
            out[uid] = "new" if status == "A" else "changed"
        for uid in by_patch.get(path, []):
            out.setdefault(uid, "changed")
    return out, sorted(set(removed))


def _lookup(manifest, uid):
    return (manifest.get("nodes") or {}).get(uid) or (manifest.get("sources") or {}).get(uid)


def _drawable(manifest, uid):
    n = _lookup(manifest, uid)
    return n is not None and n.get("resource_type") in DRAWN + ("source",)


def build(manifest, changes, project=None, max_nodes=50):
    """The graph to draw: {nodes: [...], edges: [[parent, child], ...],
    removed, omitted}, every list in a fixed order."""
    marked, removed = changed_nodes(manifest, changes, project)
    parents = {}
    for uid, n in (manifest.get("nodes") or {}).items():
        if n.get("resource_type") in DRAWN:
            parents[uid] = [p for p in (n.get("depends_on") or {}).get("nodes") or [] if _drawable(manifest, p)]
    children = {}
    for child, ps in parents.items():
        for p in ps:
            children.setdefault(p, []).append(child)
    keep = set(marked)
    for uid in marked:
        keep.update(parents.get(uid, []))
        keep.update(children.get(uid, []))
    omitted = 0
    if len(keep) > max_nodes:
        omitted = len(keep) - len(marked)
        keep = set(marked)
    ids = {uid: f"n{i}" for i, uid in enumerate(sorted(keep))}
    out_nodes = []
    for uid in sorted(keep):
        n = _lookup(manifest, uid)
        out_nodes.append({"id": ids[uid], "unique_id": uid, "label": label(n), "layer": layer(n),
                          "mark": marked.get(uid)})
    edges = sorted({(ids[p], ids[c]) for c in keep for p in parents.get(c, []) if p in keep},
                   key=lambda e: (int(e[0][1:]), int(e[1][1:])))
    return {"nodes": out_nodes, "edges": [list(e) for e in edges], "removed": removed, "omitted": omitted}


def _quote(text):
    return '"' + str(text).replace('"', "#quot;") + '"'


def mermaid(graph):
    """The Markdown for the pull request: the fenced diagram, then one line
    saying how to read it, then any removed models and nodes left out."""
    if not graph["nodes"] and not graph["removed"]:
        return ""
    lines = ["```mermaid", "flowchart LR"]
    used = {n["layer"] for n in graph["nodes"]}
    for name, style in LAYERS:
        if name in used:
            lines.append(f"  classDef {name} {style}")
    marks = {n["mark"] for n in graph["nodes"] if n["mark"]}
    for name, style in MARKS:
        if name in marks:
            lines.append(f"  classDef {name} {style}")
    for n in graph["nodes"]:
        text = n["label"] + (" (new)" if n["mark"] == "new" else "")
        shape = f"[({_quote(text)})]" if n["layer"] == "src" else f"[{_quote(text)}]"
        lines.append(f"  {n['id']}{shape}")
    for p, c in graph["edges"]:
        lines.append(f"  {p} --> {c}")
    for name, _ in LAYERS:
        members = [n["id"] for n in graph["nodes"] if n["layer"] == name]
        if members:
            lines.append(f"  class {','.join(members)} {name}")
    for name, _ in MARKS:
        members = [n["id"] for n in graph["nodes"] if n["mark"] == name]
        if members:
            lines.append(f"  class {','.join(members)} {name}")
    lines.append("```")
    lines.append("")
    n_changed = sum(1 for n in graph["nodes"] if n["mark"])
    lines.append(f"{n_changed} model{'s' if n_changed != 1 else ''} added or changed on this branch "
                 "(thick border; dashed when new), with their direct parents and children. Built from the dbt manifest.")
    if graph["removed"]:
        lines.append("Removed on this branch: " + ", ".join(f"`{r}`" for r in graph["removed"]) + ".")
    if graph["omitted"]:
        lines.append(f"{graph['omitted']} parents and children are left out to keep the diagram readable.")
    return "\n".join(lines) + "\n"


def git_changes(project_dir, base):
    """`git diff --name-status <base>...HEAD`, with paths made relative to the
    dbt project folder. Renames give their new path."""
    prefix = subprocess.run(["git", "-C", str(project_dir), "rev-parse", "--show-prefix"],
                            capture_output=True, text=True, check=True).stdout.strip()
    out = subprocess.run(["git", "-C", str(project_dir), "diff", "--name-status", f"{base}...HEAD"],
                         capture_output=True, text=True, check=True).stdout
    changes = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status, path = parts[0], parts[-1]
        if prefix and not path.startswith(prefix):
            continue
        changes.append({"path": path[len(prefix):], "status": status[:1]})
    return changes


def main(argv=None):
    p = argparse.ArgumentParser(description="Mermaid DAG of the dbt models a branch changes (wire#479 E).")
    p.add_argument("--manifest", required=True)
    p.add_argument("--project-dir")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--base", help="branch the pull request merges into")
    src.add_argument("--changes", help="JSON file: [{path, status}]")
    p.add_argument("--max-nodes", type=int, default=50)
    p.add_argument("--format", choices=("markdown", "json"), default="markdown")
    a = p.parse_args(argv)
    try:
        manifest = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"Cannot read the manifest {a.manifest}: {e}. Run `dbt parse` first.", file=sys.stderr)
        return 2
    project_dir = Path(a.project_dir) if a.project_dir else Path(a.manifest).resolve().parent.parent
    try:
        changes = json.loads(Path(a.changes).read_text()) if a.changes else git_changes(project_dir, a.base)
    except subprocess.CalledProcessError as e:
        print(f"git diff against {a.base} failed: {e.stderr.strip()}", file=sys.stderr)
        return 2
    graph = build(manifest, changes, root_project(manifest, project_dir), a.max_nodes)
    if a.format == "json":
        print(json.dumps(graph, indent=2))
        return 0
    text = mermaid(graph)
    if not text:
        print("No dbt model, snapshot or seed changed on this branch: no DAG.", file=sys.stderr)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
