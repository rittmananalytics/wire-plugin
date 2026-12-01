#!/usr/bin/env python3
"""Deploy target check for Airflow DAG files (wire#380, C3).

Plain script, no AI call, no network call except the copy commands `run`
executes. Reads the client's environment file
(.wire/engagement/airflow_environments.yml, schema in
wire/schemas/airflow-environments-schema.md) and decides, file by file,
whether a file may be copied to a target environment.

  check  Allow or refuse each file, with the reason. Exit 1 if any refused.
  plan   Print one copy command per file. Copies nothing. Refuses to plan if
         any file is refused.
  run    Run the plan, one file at a time, only when every file is allowed.
         Checks the bucket first (as verify-bucket). Stops on the first
         failed copy. --dry-run prints the plan only.
  verify-bucket
         Ask Cloud Composer for the target environment's DAG folder and
         compare it with the file's bucket and dags_prefix (wire#441).
         Exit 1 on a mismatch or when it cannot be checked.

A deploy never syncs a folder (no rsync) and never deletes.

Usage:
  python3 airflow_deploy.py check <env-file> <target> <file>... [--repo PATH] [--format json]
  python3 airflow_deploy.py plan  <env-file> <target> <file>... [--repo PATH]
  python3 airflow_deploy.py run   <env-file> <target> <file>... [--repo PATH] [--dry-run] [--gcloud BIN]
                                  [--skip-bucket-check]
  python3 airflow_deploy.py verify-bucket <env-file> <target> [--gcloud BIN]

gcloud is found on PATH (gcloud.cmd on Windows) unless --gcloud names it.

Files are repo-relative paths. --repo is the repository root (default: the
current directory).
"""
import argparse
import ast
import fnmatch
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import warnings

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(2)


def load_env_file(path):
    with open(path) as fh:
        doc = yaml.safe_load(fh) or {}
    if not isinstance(doc, dict) or not isinstance(doc.get("environments"), list) or not doc["environments"]:
        raise ValueError(f"{path}: no environments listed")
    names = [e.get("name") for e in doc["environments"] if isinstance(e, dict)]
    if len(names) != len(set(names)) or None in names:
        raise ValueError(f"{path}: every environment needs a unique name")
    if not isinstance(doc.get("deploy"), dict):
        raise ValueError(f"{path}: no deploy section (deploy.allowed, deploy.forbidden)")
    return doc


def _bucket(env):
    b = str(env.get("bucket") or "").strip()
    return b[5:] if b.startswith("gs://") else b


def _folder(value, default):
    v = str(value if value is not None else default).strip().strip("/")
    return v + "/" if v else ""


def target_refusal(doc, target):
    """Why the target itself is refused, or None."""
    env = next((e for e in doc["environments"] if e.get("name") == target), None)
    if env is None:
        return f"target '{target}' is not an environment in the file"
    deploy = doc.get("deploy") or {}
    if target in (deploy.get("forbidden") or []):
        return f"target '{target}' is in deploy.forbidden"
    if target not in (deploy.get("allowed") or []):
        return f"target '{target}' is not in deploy.allowed"
    if not _bucket(env):
        return f"environment '{target}' has no bucket"
    if not _folder(env.get("repo_root"), "dags/") and not _patterns(env.get("include")):
        return (f"environment '{target}' has an empty repo_root and no include patterns; "
                "with the repo root mapped onto the bucket, list the DAG folders in include "
                "(for example 'dags_*/**')")
    return None


# Never deployed, whatever the environment file says (wire#441).
BUILT_IN_EXCLUDE = (".git/", ".github/", ".wire/", ".claude/", ".codex/")


def _patterns(value):
    if isinstance(value, str):
        value = [value]
    return [str(v).strip() for v in (value or []) if str(v).strip()]


def _glob_match(path, pattern):
    """fnmatch on a repo path. A pattern ending in '/' covers everything under
    that folder; '*' also matches '/', so 'dags_*/**' covers every DAG folder."""
    if pattern.startswith("./"):
        pattern = pattern[2:]
    if pattern.endswith("/"):
        pattern += "*"
    return fnmatch.fnmatchcase(path, pattern)


def scope_refusal(env, path):
    """Why a repo path is outside what the environment deploys, or None."""
    for prefix in BUILT_IN_EXCLUDE:
        if path.startswith(prefix):
            return f"under '{prefix}', which is never deployed"
    for pattern in _patterns(env.get("exclude")):
        if _glob_match(path, pattern):
            return f"matches exclude pattern '{pattern}'"
    include = _patterns(env.get("include"))
    if include and not any(_glob_match(path, p) for p in include):
        return "matches no include pattern (" + ", ".join(f"'{p}'" for p in include) + ")"
    return None


def path_refusal(path):
    if not path or path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", path):
        return "absolute path; give a path relative to the repo root"
    if ".." in re.split(r"[\\/]", path):
        return "path contains '..'"
    return None


def _protected_match(path, entries):
    for entry in entries or []:
        p = str(entry.get("path") or "").strip().rstrip("/")
        if not p:
            continue
        # A folder matches with or without its trailing '/' (wire#441).
        if path == p or path.startswith(p + "/"):
            return entry
    return None


def _module_strings(tree):
    """Module-level NAME = <string expression> assignments, folded in order."""
    names = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            value = _fold(stmt.value, names)
            if value is not None:
                names[stmt.targets[0].id] = value
            else:
                names.pop(stmt.targets[0].id, None)
    return names


def _fold(node, names):
    """A string expression's value when it is fixed in the file: a literal, a
    module-level constant, an f-string or '+' of those. Otherwise None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)):
        return str(node.value)
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.FormattedValue):
                if v.format_spec is not None or v.conversion not in (-1, None):
                    return None
                v = v.value
            part = _fold(v, names)
            if part is None:
                return None
            parts.append(part)
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _fold(node.left, names), _fold(node.right, names)
        return None if left is None or right is None else left + right
    return None


def _fold_parts(node, names):
    """Like _fold, but a part fixed only at run time becomes None: a list of
    literal strings and None (unknown) parts. A wholly unknown id is [None]."""
    value = _fold(node, names)
    if value is not None:
        return [value]
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            inner = v.value if isinstance(v, ast.FormattedValue) else v
            folded = _fold(inner, names) if not (isinstance(v, ast.FormattedValue) and
                                                (v.format_spec is not None or v.conversion not in (-1, None))) else None
            parts.append(folded)
        return parts
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _fold_parts(node.left, names) + _fold_parts(node.right, names)
    return [None]


def _parts_regex(parts):
    return re.compile("".join(".*" if p is None else re.escape(p) for p in parts) + r"\Z", re.S)


def _parts_text(parts):
    return "".join("*" if p is None else p for p in parts)


def _name_of(func):
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)


def dag_ids_in(text):
    """DAG ids a Python file defines, read with ast: (ids, unreadable).

    An id written as a literal, a module-level constant, or an f-string or
    '+' of those is read into ids. unreadable lists (line, parts) for each
    DAG whose id is built at run time (a loop variable, a config value):
    parts keeps the literal pieces and None for each piece only known at run
    time, so f"monitoring_{env}" gives ["monitoring_", None] and a bare
    variable gives [None]. The caller refuses a file when a protected id
    could fit (wire#441). A file that does not parse gives (set(), []); the
    caller refuses it before this."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set(), []
    names = _module_strings(tree)
    decorator_calls = set()
    ids, unreadable = set(), []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                target = dec.func if isinstance(dec, ast.Call) else dec
                if _name_of(target) != "dag":
                    continue
                kw = next((k for k in dec.keywords if k.arg == "dag_id"), None) \
                    if isinstance(dec, ast.Call) else None
                if isinstance(dec, ast.Call):
                    decorator_calls.add(id(dec))
                if kw is None:
                    ids.add(node.name)
                else:
                    value = _fold(kw.value, names)
                    if value is None:
                        unreadable.append((dec.lineno, _fold_parts(kw.value, names)))
                    else:
                        ids.add(value)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or id(node) in decorator_calls:
            continue
        if _name_of(node.func) not in ("DAG", "dag"):
            continue
        expr = node.args[0] if node.args else \
            next((k.value for k in node.keywords if k.arg == "dag_id"), None)
        value = _fold(expr, names) if expr is not None else None
        if value is None:
            unreadable.append((node.lineno, _fold_parts(expr, names) if expr is not None else [None]))
        else:
            ids.add(value)
    return ids, sorted(unreadable, key=lambda u: u[0])


def tracked_files(repo):
    out = subprocess.run(["git", "ls-files", "-z"], cwd=repo, capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return {p for p in out.stdout.split("\0") if p}


def check(doc, target, files, repo):
    """One result per file: {file, allowed, reason, destination}."""
    refused_target = target_refusal(doc, target)
    env = next((e for e in doc["environments"] if e.get("name") == target), {})
    repo_root = _folder(env.get("repo_root"), "dags/")
    prefix = _folder(env.get("dags_prefix"), "dags/")
    bucket = _bucket(env)
    protected = doc.get("protected") or {}
    tracked = tracked_files(repo)
    results = []
    for raw in files:
        path = raw.replace("\\", "/")
        reason = path_refusal(raw) or refused_target
        dest = None
        if reason is None:
            path = posixpath.normpath(path)
            if not path.startswith(repo_root):
                reason = f"outside the environment's repo_root '{repo_root}'"
            else:
                reason = scope_refusal(env, path)
        if reason is None:
            dest = f"gs://{bucket}/{prefix}{path[len(repo_root):]}"
            bucket_path = f"{prefix}{path[len(repo_root):]}"
            hit = _protected_match(path, protected.get("paths")) or \
                _protected_match(bucket_path, protected.get("paths"))
            if hit:
                reason = f"protected path '{hit['path']}': {hit.get('reason', 'no reason given')}"
        full = os.path.join(repo, path)
        if reason is None and not os.path.isfile(full):
            reason = "file does not exist"
        if reason is None and tracked is None:
            reason = "not a git repository; cannot confirm the file is tracked"
        if reason is None and path not in tracked:
            reason = "not tracked by git"
        if reason is None and path.endswith(".py"):
            with open(full, encoding="utf-8") as fh:
                text = fh.read()
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    compile(text, path, "exec")
            except (SyntaxError, ValueError) as e:
                where = f" (line {e.lineno})" if getattr(e, "lineno", None) else ""
                reason = f"does not compile{where}: {getattr(e, 'msg', None) or e}"
        if reason is None and path.endswith(".py"):
            ids, unreadable = dag_ids_in(text)
            protected_ids = [e for e in protected.get("dag_ids") or [] if e.get("dag_id")]
            for entry in protected_ids:
                if entry["dag_id"] in ids:
                    reason = f"defines protected DAG '{entry['dag_id']}': {entry.get('reason', 'no reason given')}"
                    break
            allow_unknown = isinstance(protected.get("unreadable_dag_ids"), dict) and \
                protected["unreadable_dag_ids"].get("allow") is True and \
                str(protected["unreadable_dag_ids"].get("reason") or "").strip()
            for line, parts in unreadable if reason is None and protected_ids else []:
                if parts == [None] and allow_unknown:
                    continue
                fits = [e["dag_id"] for e in protected_ids if _parts_regex(parts).match(e["dag_id"])]
                if fits:
                    reason = (f"DAG id built at run time (line {line}, '{_parts_text(parts)}') could be "
                              f"protected DAG '{fits[0]}'; cannot confirm. Protect the DAG by file path "
                              "instead, or write its id as a string or module-level constant")
                    break
        results.append({"file": raw, "allowed": reason is None, "reason": reason or "allowed",
                        "destination": dest if reason is None else None})
    return results


def verify_bucket(doc, target, gcloud):
    """(ok, message). Compares Composer's DAG folder for the environment with
    the file's bucket and dags_prefix."""
    env = next((e for e in doc["environments"] if e.get("name") == target), None)
    if env is None:
        return False, f"target '{target}' is not an environment in the file"
    missing = [k for k in ("composer_environment", "project", "region") if not env.get(k)]
    if missing:
        return False, (f"cannot check the bucket: environment '{target}' has no "
                       + ", ".join(missing) + " (needed to ask Cloud Composer)")
    cmd = [gcloud, "composer", "environments", "describe", str(env["composer_environment"]),
           "--project", str(env["project"]), "--location", str(env["region"]),
           "--format", "value(config.dagGcsPrefix)"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as e:
        return False, f"cannot run gcloud: {e}"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        return False, f"Cloud Composer did not answer for '{env['composer_environment']}': {detail}"
    actual = proc.stdout.strip()
    expected = f"gs://{_bucket(env)}/{_folder(env.get('dags_prefix'), 'dags/')}".rstrip("/")
    if actual.rstrip("/") != expected:
        return False, (f"bucket mismatch for '{target}': the file says {expected}, "
                       f"Cloud Composer environment '{env['composer_environment']}' uses {actual or '(nothing)'}")
    return True, f"bucket confirmed: {actual} belongs to '{env['composer_environment']}'"


def find_gcloud(name):
    """The gcloud binary: shutil.which finds gcloud.cmd on Windows (wire#441)."""
    return shutil.which(name) or name


def copy_command(gcloud, file, destination):
    return [gcloud, "storage", "cp", file, destination]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["check", "plan", "run", "verify-bucket"])
    ap.add_argument("env_file")
    ap.add_argument("target")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--dry-run", action="store_true", help="run only: print the plan, copy nothing")
    ap.add_argument("--gcloud", default="gcloud", help="the gcloud binary (tests pass a stand-in)")
    ap.add_argument("--skip-bucket-check", action="store_true",
                    help="run only: copy without asking Cloud Composer for the bucket (self-managed Airflow)")
    args = ap.parse_args()
    if args.action != "verify-bucket" and not args.files:
        ap.error("give at least one file")
    gcloud = find_gcloud(args.gcloud)

    try:
        doc = load_env_file(args.env_file)
    except (OSError, ValueError, yaml.YAMLError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    if args.action == "verify-bucket":
        ok, message = verify_bucket(doc, args.target, gcloud)
        print(("  OK      " if ok else "  REFUSE  ") + message)
        return 0 if ok else 1

    results = check(doc, args.target, args.files, args.repo)
    refused = [r for r in results if not r["allowed"]]

    if args.action == "check":
        if args.format == "json":
            print(json.dumps({"target": args.target, "results": results,
                              "allowed": len(results) - len(refused), "refused": len(refused)}, indent=2))
        else:
            for r in results:
                if r["allowed"]:
                    print(f"  ALLOW   {r['file']} -> {r['destination']}")
                else:
                    print(f"  REFUSE  {r['file']}: {r['reason']}")
            print(f"\n{len(results) - len(refused)} allowed, {len(refused)} refused (target: {args.target})")
        return 1 if refused else 0

    if refused:
        for r in refused:
            print(f"  REFUSE  {r['file']}: {r['reason']}")
        print(f"\nNothing copied: {len(refused)} file(s) refused. Fix or drop them and check again.")
        return 1

    commands = [copy_command(gcloud, os.path.join(args.repo, r["file"]) if args.repo != "." else r["file"],
                             r["destination"]) for r in results]
    if args.action == "plan" or args.dry_run:
        # Print the command as typed, not this machine's resolved path.
        for c in commands:
            print(" ".join([args.gcloud] + c[1:]))
        print(f"\n{len(commands)} file(s), one copy each. Nothing deleted, no folder synced."
              + (" Dry run: nothing copied." if args.action == "run" else ""))
        return 0

    if args.skip_bucket_check:
        print("  NOTE    bucket not checked (--skip-bucket-check)")
    else:
        ok, message = verify_bucket(doc, args.target, gcloud)
        if not ok:
            print(f"  REFUSE  {message}")
            print("\nNothing copied. Correct the environment file, or pass --skip-bucket-check "
                  "for an Airflow that is not on Cloud Composer.")
            return 1
        print(f"  OK      {message}")

    for c, r in zip(commands, results):
        proc = subprocess.run(c, capture_output=True, text=True)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
            print(f"  FAILED  {r['file']}: {detail}")
            print("Stopped. Files after this one were not copied.")
            return 1
        print(f"  COPIED  {r['file']} -> {r['destination']}")
    print(f"\n{len(commands)} file(s) copied to {args.target}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
