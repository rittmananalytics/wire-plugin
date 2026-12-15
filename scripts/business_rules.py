#!/usr/bin/env python3
"""Business rules register against client code (wire#478).

The register (`artifacts/business_rules.yaml`, written by
/wire:business-rules-generate) lists the rules a release builds on. This
script holds the parts of /wire:business-rules-validate Checks 6 and 11, and
of the build commands' rule capture step (`specs/utils/business_rule_capture.md`),
that are fixed rules rather than judgement.

Commands (plain script, no AI call; standard library plus PyYAML):

  register <release>
      Print the register path: status.md `business_rules.file` (its .yaml
      sibling), else artifacts/business_rules.yaml in the release. Exit 1
      when there is none.

  citations <release> --code <dir> [--code <dir>] [--development]
      Check 6 directions 1 and 2. Rules cited by a `BR-n` tag that the
      register does not have; `implemented_by` entries whose file or field
      is missing; with --development, `agreed` rules with nothing built.
      When no client file carries a tag, the evidence is the register's
      `implemented_by` and the output says so.

  markers <release> --code <dir> [--code <dir>]
      Check 6 direction 3. Decision markers in client code ("assumed",
      "working definition", "no business rule", "until <owner> confirms")
      whose code block cites no `assumed` rule and no rule with
      `open_assumptions`, by tag or by `implemented_by`.

  agreement <release> --code <dir> [--code <dir>] --release-id <id> [--development]
      Check 11. For each `agreed` rule that is built: code in its blocks
      that still says assumed or proposed; with --development, no
      `code_matches_rule` entry for this release; a `differs` result with
      no `code_errors` entry; a `code_errors` entry with no fix ticket.

  raise <release> --name N --statement S --decision D --confirmer C
        --confirm-by YYYY-MM-DD [--kind K] [--domain D] [--decision-ref D-n]
        [--implemented-by path[:field]] [--source TEXT] [--today YYYY-MM-DD] [--write]
      Add an `assumed` rule with the next id. Without --write, print it.

Exit codes: 0 no findings, 1 findings (or a refusal), 2 bad input.

Code blocks. A marker or a citation belongs to the item it sits in: a dbt
model or column entry, a LookML field, a Cube measure. The item is found by
indentation: the nearest line above with less indentation that is not a
bare key (`meta:`, `columns:`), or the line itself when the next line is
indented under it. The block runs from that line to the next line at the
same or less indentation.
"""

import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

import yaml

STATUSES = ("agreed", "disputed", "assumed", "unknown")
KINDS = ("metric_rule", "design_decision", "field_source")

CODE_SUFFIXES = {".sql", ".yml", ".yaml", ".lkml", ".lookml", ".py", ".js"}
SKIP_DIRS = {".git", ".wire", "target", "dbt_packages", "dbt_modules",
             "node_modules", "logs", "__pycache__", ".venv", "venv"}

# Direction 3: words that mark a decision made in the code.
DECISION_MARKERS = [
    ("assumed", re.compile(r"\bassumed\b", re.I)),
    ("working definition", re.compile(r"\bworking definition\b", re.I)),
    ("no business rule", re.compile(r"\bno business rule\b", re.I)),
    ("until ... confirms", re.compile(r"\buntil\s+[\w .'&-]{1,40}?\s+confirms?\b", re.I)),
]
# Check 11 also treats "proposed" as not yet agreed.
NOT_AGREED_MARKERS = DECISION_MARKERS + [("proposed", re.compile(r"\bproposed\b", re.I))]

RULE_ID = re.compile(r"\bBR-(\d+)\b")
TAG = re.compile(r"wire_business_rule\s*:\s*['\"]?BR-(\d+)")


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------
def release_dir(release):
    p = Path(release)
    if p.is_dir():
        return p
    q = Path(".wire/releases") / release
    return q if q.is_dir() else p


def _status_front_matter(rdir):
    path = rdir / "status.md"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    try:
        data = yaml.safe_load(m.group(1) if m else text) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def register_path(rdir):
    fm = _status_front_matter(rdir)
    entry = fm.get("business_rules") or (fm.get("artifacts") or {}).get("business_rules")
    named = entry.get("file") if isinstance(entry, dict) else None
    candidates = []
    if named:
        p = (rdir / named) if not Path(named).is_absolute() else Path(named)
        candidates.append(p.with_suffix(".yaml"))
    candidates.append(rdir / "artifacts" / "business_rules.yaml")
    for c in candidates:
        if c.exists():
            return c.resolve()
    return None


def load_rules(path):
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if isinstance(data, dict):
        data = data.get("rules") or []
    return [r for r in data if isinstance(r, dict) and r.get("id")]


def rule_num(rule_id):
    m = RULE_ID.search(str(rule_id))
    return int(m.group(1)) if m else None


def by_num(rules):
    return {rule_num(r["id"]): r for r in rules if rule_num(r["id"]) is not None}


def impl_entries(rule):
    """implemented_by as (path, field or None)."""
    out = []
    for e in rule.get("implemented_by") or []:
        if isinstance(e, dict):
            path, field = e.get("path") or e.get("file"), e.get("field") or e.get("name")
        else:
            s = str(e)
            path, _, field = s.partition(":")
            field = field or None
            if field and field.isdigit():  # path:line is a location, not a field
                field = None
        if path:
            out.append((path.strip(), field.strip() if field else None))
    return out


def open_assumptions(rule):
    return [a for a in rule.get("open_assumptions") or [] if a]


# ---------------------------------------------------------------------------
# Code
# ---------------------------------------------------------------------------
def code_files(roots):
    for root in roots:
        root = Path(root)
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in CODE_SUFFIXES:
                continue
            if any(part in SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
                continue
            yield root, p


def _indent(line):
    s = line.expandtabs(4)
    return len(s) - len(s.lstrip(" "))


def _blank(line):
    return not line.strip()


def owner_line(lines, i):
    """Index of the line that starts the item line i belongs to."""
    nxt = next((k for k in range(i + 1, len(lines)) if not _blank(lines[k])), None)
    if nxt is not None and _indent(lines[nxt]) > _indent(lines[i]):
        return i
    c = _indent(lines[i])
    for j in range(i - 1, -1, -1):
        if _blank(lines[j]):
            continue
        if _indent(lines[j]) < c:
            if lines[j].strip().endswith(":") and not lines[j].strip().startswith("-"):
                c = _indent(lines[j])
                continue
            return j
    return i


def block(lines, i):
    """(start, end) inclusive line indexes of the item line i belongs to."""
    o = owner_line(lines, i)
    oi = _indent(lines[o])
    end = o
    for k in range(o + 1, len(lines)):
        if _blank(lines[k]):
            continue
        if _indent(lines[k]) <= oi:
            break
        end = k
    return o, end


def block_text(lines, span):
    return "\n".join(lines[span[0]:span[1] + 1])


def owner_has_field(lines, span, field):
    return re.search(r"(?<![\w.])" + re.escape(field) + r"(?![\w])", lines[span[0]]) is not None


class Code:
    """The client code, read once."""

    def __init__(self, roots):
        self.files = []  # (rel, lines)
        for root, p in code_files(roots):
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            self.files.append((p.relative_to(root).as_posix(), text.splitlines()))
        self.by_rel = {rel: lines for rel, lines in self.files}

    def tags(self):
        """(rel, line index, rule number) for every wire_business_rule tag."""
        for rel, lines in self.files:
            for i, line in enumerate(lines):
                for m in TAG.finditer(line):
                    yield rel, i, int(m.group(1))

    def find(self, path):
        path = path.lstrip("./")
        if path in self.by_rel:
            return path
        hits = [rel for rel in self.by_rel if rel.endswith("/" + path)]
        return hits[0] if len(hits) == 1 else None


def rule_blocks(code, rule):
    """Spans of the code that builds a rule: blocks citing its id, and its
    implemented_by entries (a field's block, or the whole file)."""
    n = rule_num(rule["id"])
    spans = set()
    for rel, lines in code.files:
        for i, line in enumerate(lines):
            if any(int(m.group(1)) == n for m in RULE_ID.finditer(line)):
                spans.add((rel,) + block(lines, i))
    for path, field in impl_entries(rule):
        rel = code.find(path)
        if rel is None:
            continue
        lines = code.by_rel[rel]
        if field is None:
            spans.add((rel, 0, max(len(lines) - 1, 0)))
            continue
        for i, line in enumerate(lines):
            if re.search(r"(?<![\w.])" + re.escape(field) + r"(?![\w])", line):
                span = block(lines, i)
                if owner_has_field(lines, span, field):
                    spans.add((rel,) + span)
    return spans


# ---------------------------------------------------------------------------
# Check 6 directions 1 and 2
# ---------------------------------------------------------------------------
def citations(rules, code, development=False):
    """Return (findings, notes)."""
    known = by_num(rules)
    findings, notes = [], []
    tags = list(code.tags())
    for rel, i, n in tags:
        if n not in known:
            findings.append(f"unknown_rule: {rel}:{i + 1} cites BR-{n}, which the register does not have")
    for r in rules:
        for path, field in impl_entries(r):
            rel = code.find(path)
            if rel is None:
                findings.append(f"implementation_missing: {r['id']} implemented_by {path}: file not found in the client code")
            elif field and not any(re.search(r"(?<![\w.])" + re.escape(field) + r"(?![\w])", l) for l in code.by_rel[rel]):
                findings.append(f"implementation_missing: {r['id']} implemented_by {path}:{field}: no field '{field}' in {rel}")
    tagged = {n for _, _, n in tags}
    if development:
        for r in rules:
            if r.get("status") == "agreed" and not impl_entries(r) and rule_num(r["id"]) not in tagged:
                findings.append(f"agreed_not_built: {r['id']} is agreed and nothing builds it")
    if tags:
        notes.append(f"evidence: {len(tags)} wire_business_rule tag(s) in the client code, and the register's implemented_by")
    else:
        notes.append("evidence: no file in the client code carries a wire_business_rule tag; "
                     "implementations are read from the register's implemented_by")
    built = {s: 0 for s in STATUSES}
    for r in rules:
        if impl_entries(r) or rule_num(r["id"]) in tagged:
            built[r.get("status")] = built.get(r.get("status"), 0) + 1
    notes.append("built: " + ", ".join(f"{s} {built[s]}" for s in STATUSES if built.get(s)) if any(built.values()) else "built: none")
    return findings, notes


# ---------------------------------------------------------------------------
# Check 6 direction 3
# ---------------------------------------------------------------------------
def _marker_hits(lines, patterns):
    for i, line in enumerate(lines):
        for label, rx in patterns:
            if rx.search(line):
                yield i, label
                break


def markers(rules, code):
    """Return (findings, mapped). Each finding is one unrecorded decision."""
    known = by_num(rules)
    open_rule = {n for n, r in known.items() if r.get("status") == "assumed" or open_assumptions(r)}
    # implemented_by spans of rules that record an assumption
    impl_spans = {}
    for n in open_rule:
        for rel, s, e in rule_blocks(code, known[n]):
            impl_spans.setdefault(rel, []).append((s, e, n))
    findings, mapped = [], []
    for rel, lines in code.files:
        for i, label in _marker_hits(lines, DECISION_MARKERS):
            span = block(lines, i)
            cited = {int(m.group(1)) for m in RULE_ID.finditer(block_text(lines, span))}
            hit = sorted(cited & open_rule) or sorted(n for s, e, n in impl_spans.get(rel, []) if s <= i <= e)
            where = f"{rel}:{i + 1}"
            text = lines[i].strip()
            if hit:
                mapped.append(f"{where} \"{text}\" -> " + ", ".join(f"BR-{n}" for n in hit))
            elif cited and cited <= set(known) and all(known[n].get("status") == "agreed" for n in cited):
                mapped.append(f"{where} \"{text}\" -> " + ", ".join(f"BR-{n}" for n in sorted(cited)) + " (agreed: see Check 11)")
            else:
                findings.append(f"unrecorded_decision: {where} \"{text}\" ({label}): no assumed rule records it")
    return findings, mapped


# ---------------------------------------------------------------------------
# Check 11
# ---------------------------------------------------------------------------
def agreement(rules, code, release_id, development=False):
    """Return (findings, warnings, notes)."""
    findings, warnings, notes = [], [], []
    tagged = {n for _, _, n in code.tags()}
    for r in rules:
        if r.get("status") != "agreed":
            continue
        rid = r["id"]
        built = bool(impl_entries(r)) or rule_num(rid) in tagged
        if not built:
            continue
        others = {rule_num(x["id"]) for x in rules} - {rule_num(rid)}
        for rel, s, e in sorted(rule_blocks(code, r)):
            lines = code.by_rel[rel]
            for i in range(s, e + 1):
                for label, rx in NOT_AGREED_MARKERS:
                    if not rx.search(lines[i]):
                        continue
                    span = block(lines, i)
                    cited = {int(m.group(1)) for m in RULE_ID.finditer(block_text(lines, span))}
                    if cited & others and rule_num(rid) not in cited:
                        break  # the marker belongs to another rule's item
                    if open_assumptions(r) and label != "proposed":
                        notes.append(f"{rid}: {rel}:{i + 1} says '{label}', recorded as an open assumption")
                    else:
                        findings.append(f"code_says_assumed: {rid} is agreed; {rel}:{i + 1} still says '{label}': \"{lines[i].strip()}\"")
                    break
        reviews = [c for c in r.get("code_matches_rule") or [] if str(c.get("release")) == str(release_id)]
        errors = r.get("code_errors") or []
        if development and not reviews:
            findings.append(f"code_match_unreviewed: {rid} is agreed and built; no code_matches_rule entry for release {release_id}")
        for c in reviews:
            for f in ("reviewed_by", "date", "result"):
                if not c.get(f):
                    findings.append(f"code_match_unreviewed: {rid} code_matches_rule for {release_id} has no {f}")
            if c.get("result") == "differs" and not errors:
                findings.append(f"code_differs_from_rule: {rid} code differs from the rule ({c.get('note') or 'no note'}) and no code_errors entry records it")
        for err in errors:
            line = f"{rid}: rule says {err.get('rule_says')!r}; code does {err.get('code_does')!r} (PR {err.get('pr') or 'none'})"
            if err.get("fix_ticket"):
                warnings.append(f"code_error: {line}; fix {err['fix_ticket']}")
            else:
                findings.append(f"code_error_unticketed: {line}; no fix ticket")
    return findings, warnings, notes


# ---------------------------------------------------------------------------
# raise
# ---------------------------------------------------------------------------
def next_id(rules):
    nums = [rule_num(r["id"]) for r in rules if rule_num(r["id"]) is not None]
    return f"BR-{(max(nums) if nums else 0) + 1}"


def new_rule(rules, a, today):
    missing = [f for f in ("name", "statement", "decision", "confirmer", "confirm_by") if not getattr(a, f)]
    if missing:
        raise ValueError("an assumed rule needs " + ", ".join("--" + m.replace("_", "-") for m in missing))
    try:
        cb = _dt.date.fromisoformat(a.confirm_by)
    except ValueError:
        raise ValueError(f"--confirm-by '{a.confirm_by}' is not a date (YYYY-MM-DD)")
    if cb <= today:
        raise ValueError(f"--confirm-by {cb} is not after today ({today}); an assumption needs a date to come back to")
    if a.kind not in KINDS:
        raise ValueError(f"--kind must be one of {', '.join(KINDS)}")
    for r in rules:
        if str(r.get("name", "")).strip().lower() == a.name.strip().lower():
            raise ValueError(f"{r['id']} already has the name '{r['name']}'; cite it instead")
    rule = {
        "id": next_id(rules),
        "name": a.name,
        "kind": a.kind,
    }
    if a.domain:
        rule["domain"] = a.domain
    rule.update({
        "statement": a.statement,
        "status": "assumed",
        "variants": [],
        "disagreement": None,
        "decision": a.decision,
        "approver": None,
        "agreed_date": None,
        "confirmer": a.confirmer,
        "confirm_by": cb,
    })
    if a.decision_ref:
        rule["decision_ref"] = a.decision_ref
    rule["raised"] = {"by": a.source or "build command", "date": today}
    rule["implemented_by"] = list(a.implemented_by or [])
    rule["check"] = None
    return rule


def yaml_block(rule, indent):
    text = yaml.safe_dump([rule], sort_keys=False, allow_unicode=True, width=10 ** 6)
    pad = " " * indent
    return "".join(pad + line + "\n" if line else "\n" for line in text.splitlines())


def append_rule_yaml(text, rule):
    lines = text.splitlines()
    data = yaml.safe_load(text) if text.strip() else []
    if isinstance(data, dict):
        start = next((i for i, l in enumerate(lines) if re.match(r"^rules\s*:", l)), None)
        if start is None:
            raise ValueError("the register is a mapping with no rules: key")
        item = next((l for l in lines[start + 1:] if l.lstrip().startswith("- ")), None)
        indent = _indent(item) if item else 2
        end = len(lines)
        for k in range(start + 1, len(lines)):
            if lines[k].strip() and not lines[k].startswith((" ", "\t", "-", "#")):
                end = k
                break
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1
        new = lines[:end] + yaml_block(rule, indent).splitlines() + lines[end:]
        if re.match(r"^rules\s*:\s*\[\s*\]\s*$", lines[start]):
            new[start] = "rules:"
        out = "\n".join(new) + "\n"
    else:
        out = text.rstrip("\n") + ("\n" if text.strip() else "") + yaml_block(rule, 0)
    before = len(load_rules_text(text))
    after = load_rules_text(out)
    if len(after) != before + 1 or after[-1].get("id") != rule["id"]:
        raise ValueError("the register did not read back with the new rule; nothing written")
    return out


def load_rules_text(text):
    data = yaml.safe_load(text) if text.strip() else []
    if isinstance(data, dict):
        data = data.get("rules") or []
    return [r for r in data or [] if isinstance(r, dict) and r.get("id")]


def rule_markdown(rule):
    out = [f"### {rule['id']}: {rule['name']}", "",
           f"- **Status:** assumed (raised by {rule['raised']['by']} on {rule['raised']['date']})",
           f"- **Kind:** {rule['kind'].replace('_', ' ')}",
           f"- **Statement:** {rule['statement']}",
           f"- **Decision:** {rule['decision']}",
           f"- **Confirmer:** {rule['confirmer']}, by {rule['confirm_by']}"]
    if rule.get("decision_ref"):
        out.append(f"- **Design decision:** {rule['decision_ref']} in decisions.md")
    if rule.get("implemented_by"):
        out.append("- **Built in:** " + ", ".join(f"`{x}`" for x in rule["implemented_by"]))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _setup(release):
    rdir = release_dir(release)
    path = register_path(rdir)
    if path is None:
        print(f"no business rules register for {release} (looked for status.md business_rules.file and "
              f"artifacts/business_rules.yaml)")
        sys.exit(1)
    return rdir, path, load_rules(path)


def _print(findings, notes=(), warnings=()):
    for n in notes:
        print(f"note: {n}")
    for w in warnings:
        print(f"WARN {w}")
    for f in findings:
        print(f"FAIL {f}")
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("register"); p.add_argument("release")
    for name in ("citations", "markers", "agreement"):
        p = sub.add_parser(name); p.add_argument("release")
        p.add_argument("--code", action="append", required=True)
        if name != "markers":
            p.add_argument("--development", action="store_true")
        if name == "agreement":
            p.add_argument("--release-id", required=True)
    p = sub.add_parser("raise"); p.add_argument("release")
    for f in ("name", "statement", "decision", "confirmer", "confirm-by", "domain", "decision-ref", "source", "today"):
        p.add_argument("--" + f)
    p.add_argument("--kind", default="metric_rule")
    p.add_argument("--implemented-by", action="append")
    p.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "register":
        path = register_path(release_dir(a.release))
        if path is None:
            print(f"no business rules register for {a.release}")
            return 1
        print(path)
        return 0
    rdir, path, rules = _setup(a.release)
    if a.cmd == "citations":
        f, n = citations(rules, Code(a.code), a.development)
        return _print(f, n)
    if a.cmd == "markers":
        f, mapped = markers(rules, Code(a.code))
        return _print(f, [f"recorded: {m}" for m in mapped])
    if a.cmd == "agreement":
        f, w, n = agreement(rules, Code(a.code), a.release_id, a.development)
        return _print(f, n, w)
    # raise
    today = _dt.date.fromisoformat(a.today) if a.today else _dt.date.today()
    try:
        rule = new_rule(rules, a, today)
        new_yaml = append_rule_yaml(path.read_text(encoding="utf-8"), rule)
    except ValueError as e:
        print(f"refused: {e}")
        return 1
    print(yaml_block(rule, 0), end="")
    if not a.write:
        print("(not written: add --write)")
        return 0
    path.write_text(new_yaml, encoding="utf-8")
    md = path.with_suffix(".md")
    if md.exists():
        md.write_text(md.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + rule_markdown(rule), encoding="utf-8")
    print(f"wrote {rule['id']} to {path.name}" + (f" and {md.name}" if md.exists() else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
