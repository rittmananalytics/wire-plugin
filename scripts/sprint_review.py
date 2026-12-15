#!/usr/bin/env python3
"""sprint_review.py: totals, checks, tracker diff and bundle for a sprint
review deck (/wire:sprint-review-*) or a release review deck
(/wire:release-review-*, review.yaml scope: release), wire#462.

Plain Python (standard library plus PyYAML), no AI call. The same review
folder in gives the same output.

A review folder holds:

  review.yaml     scope, name, status_map, overrides, questions, style
  tickets.json    the tracker read: {"source": {...}, "tickets": [...]}
  totals.json     written by `totals`
  evidence.yaml   {"items": [{id, claim, value, total, source, ref,
                  captured_at, file}]}
  deck.json       {"title": ..., "order": [slide ids]}
  deck.css        the template stylesheet
  slides/<id>.html one <section> per slide
  shots/          screenshots

Sub-commands:

  totals <review-dir>
      Map each tracker status to a bucket (done, in_review, in_progress,
      blocked, to_do), apply the deck-only overrides and write totals.json.
      Exit 2 and write nothing when a status has no bucket; the consultant
      is asked which bucket it belongs to.

  widths <review-dir>
      Print the pixel widths the layouts need (points bar, glance bar,
      sprint bars) and the ticket squares for the glance slide, from
      totals.json, so nothing is worked out by hand.

  check <review-dir>
      Check the deck against its evidence and the writing rules. One line
      per finding, exit 1 on any. Also prints where the deck differs from
      the tracker (the overrides), which never fails.

  diff <old tickets.json> <new tickets.json>
      Tickets added, removed, or with a new status or estimate. Exit 3 when
      anything changed, 0 when nothing did.

  bundle <review-dir> [--out <file>]
      Copy the fonts and logos into assets/ and write one HTML file with
      every slide in order and the viewer (arrow keys, N for notes, print
      gives one slide per page).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from pathlib import Path

import yaml

BUCKETS = ("done", "in_review", "in_progress", "blocked", "to_do")

# Tracker statuses Wire maps without asking (compared in lower case). Anything
# else is asked about once and recorded in review.yaml status_map.
DEFAULT_STATUS_MAP = {
    "done": "done", "closed": "done", "resolved": "done", "complete": "done",
    "completed": "done", "released": "done",
    "in review": "in_review", "code review": "in_review", "review": "in_review",
    "peer review": "in_review", "ready for review": "in_review",
    "in progress": "in_progress", "in development": "in_progress", "doing": "in_progress",
    "blocked": "blocked",
    "to do": "to_do", "todo": "to_do", "backlog": "to_do", "open": "to_do",
    "selected for development": "to_do", "ready for development": "to_do",
}

NO_EPIC = "No epic"
EM_DASH = "—"

# Layout sizes, from the template (wire/decks/sprint_review/layouts/).
POINTS_BAR_PX = 1664
GLANCE_BAR_PX = 704
SPRINT_BAR_PX = 1200
RING_PX = 1571


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def pct(part: float, whole: float) -> int:
    """Whole percent, half rounded up (85 of 98 is 87)."""
    if not whole:
        return 0
    return int((Decimal(part) * 100 / Decimal(whole)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------------------
# totals
# ---------------------------------------------------------------------------

def status_map(review: dict) -> dict:
    mapping = dict(DEFAULT_STATUS_MAP)
    for status, bucket in (review.get("status_map") or {}).items():
        mapping[str(status).strip().lower()] = bucket
    return mapping


def compute_totals(review: dict, tickets_doc: dict) -> tuple[dict | None, list[dict], list[str]]:
    """Return (totals, unmapped, errors). totals is None when anything is unmapped or wrong."""
    mapping = status_map(review)
    errors: list[str] = []
    for status, bucket in (review.get("status_map") or {}).items():
        if bucket not in BUCKETS:
            errors.append(f"status_map: '{status}' maps to '{bucket}', which is not one of {', '.join(BUCKETS)}")
    overrides = {}
    for o in review.get("overrides") or []:
        key = o.get("key")
        if not key:
            errors.append("overrides: an entry has no key")
            continue
        if not o.get("exclude") and o.get("status") not in BUCKETS:
            errors.append(f"overrides: {key} needs exclude: true or a status from {', '.join(BUCKETS)}")
            continue
        overrides[key] = o

    tickets = tickets_doc.get("tickets") or []
    keys = {t.get("key") for t in tickets}
    for key in sorted(overrides):
        if key not in keys:
            errors.append(f"overrides: {key} is not in tickets.json")

    unmapped: dict[str, list[str]] = {}
    rows = []
    for t in tickets:
        tracker_bucket = mapping.get(str(t.get("status", "")).strip().lower())
        if tracker_bucket is None:
            unmapped.setdefault(str(t.get("status")), []).append(t.get("key"))
        rows.append((t, tracker_bucket))
    unmapped_list = [{"status": s, "count": len(k), "keys": sorted(k)} for s, k in sorted(unmapped.items())]
    if unmapped_list or errors:
        return None, unmapped_list, errors

    scope = review.get("scope", "sprint")
    zero = {b: 0 for b in BUCKETS}
    tickets_tot = dict(zero, excluded=0)
    points_tot = dict(zero, excluded=0)
    by_epic: dict[str, dict] = {}
    by_sprint: dict[str, dict] = {}
    unestimated: list[str] = []
    overridden: list[dict] = []

    for t, tracker_bucket in rows:
        key = t.get("key")
        o = overrides.get(key)
        deck_bucket = tracker_bucket
        if o:
            deck_bucket = "excluded" if o.get("exclude") else o["status"]
            overridden.append({
                "key": key,
                "tracker_status": t.get("status"),
                "tracker_bucket": tracker_bucket,
                "deck_bucket": deck_bucket,
                "reason": o.get("reason"),
                "by": o.get("by"),
                "date": str(o.get("date")) if o.get("date") is not None else None,
            })
        points = t.get("points")
        if points is None and deck_bucket != "excluded":
            unestimated.append(key)
        pts = points or 0
        tickets_tot[deck_bucket] += 1
        points_tot[deck_bucket] += pts
        if deck_bucket == "excluded":
            continue
        for group, name in ((by_epic, t.get("epic") or NO_EPIC), (by_sprint, t.get("sprint") or "No sprint")):
            g = group.setdefault(name, {"tickets": 0, "tickets_done": 0, "points": 0, "points_done": 0})
            g["tickets"] += 1
            g["points"] += pts
            if deck_bucket == "done":
                g["tickets_done"] += 1
                g["points_done"] += pts

    def finish(d: dict) -> dict:
        d["planned"] = sum(d[b] for b in BUCKETS)
        d["carryover"] = d["planned"] - d["done"]
        return d

    totals = {
        "scope": scope,
        "name": review.get("name"),
        "read_at": (tickets_doc.get("source") or {}).get("read_at"),
        "tickets": finish(tickets_tot),
        "points": finish(points_tot),
        "unestimated": sorted(unestimated),
        "overrides": sorted(overridden, key=lambda r: r["key"]),
        "by_epic": {k: by_epic[k] for k in sorted(by_epic)},
    }
    totals["points_done_pct"] = pct(totals["points"]["done"], totals["points"]["planned"])
    totals["tickets_done_pct"] = pct(totals["tickets"]["done"], totals["tickets"]["planned"])
    totals["epics_complete"] = sum(1 for g in by_epic.values() if g["tickets"] and g["tickets_done"] == g["tickets"])
    totals["epics"] = len(by_epic)
    if scope == "release":
        totals["by_sprint"] = {k: by_sprint[k] for k in sorted(by_sprint)}
    return totals, [], []


def cmd_totals(args) -> int:
    d = Path(args.review_dir)
    totals, unmapped, errors = compute_totals(load_yaml(d / "review.yaml"), load_json(d / "tickets.json"))
    for e in errors:
        print(f"error: {e}")
    for u in unmapped:
        print(f"unmapped status: '{u['status']}' on {u['count']} ticket(s): {', '.join(u['keys'])}")
    if totals is None:
        if unmapped:
            print("Ask which bucket each status belongs to (done, in_review, in_progress, blocked, to_do) "
                  "and add it to status_map in review.yaml.")
        return 2
    (d / "totals.json").write_text(json.dumps(totals, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    t, p = totals["tickets"], totals["points"]
    print(f"tickets {t['done']} of {t['planned']} done; points {p['done']} of {p['planned']} "
          f"({totals['points_done_pct']}%); excluded {t['excluded']}; unestimated {len(totals['unestimated'])}")
    return 0


# ---------------------------------------------------------------------------
# widths
# ---------------------------------------------------------------------------

def split_px(total_px: int, parts: list[int]) -> list[int]:
    """Share total_px across parts in proportion. The largest part takes the
    rounding remainder, so a part of 0 stays 0 and no width goes below 0."""
    whole = sum(parts)
    if not whole:
        return [0 for _ in parts]
    px = [int((Decimal(total_px) * p / whole).quantize(Decimal(1), rounding=ROUND_HALF_UP)) for p in parts]
    px[parts.index(max(parts))] += total_px - sum(px)
    return px


def compute_widths(totals: dict) -> dict:
    p = totals["points"]
    done, prog, rev, blk, todo = (p[b] for b in BUCKETS)
    bar = split_px(POINTS_BAR_PX, [done, prog, rev, blk, todo])
    out = {
        "points_bar": dict(zip(BUCKETS, bar)),
        "glance_bar": int((Decimal(GLANCE_BAR_PX) * done / (p["planned"] or 1)).quantize(Decimal(1), rounding=ROUND_HALF_UP)),
        "dots": ('<div class="dot-on"></div>' * totals["tickets"]["done"])
                + ('<div class="dot-off"></div>' * totals["tickets"]["carryover"]),
    }
    if "by_sprint" in totals:
        biggest = max((g["points"] for g in totals["by_sprint"].values()), default=0) or 1
        out["sprint_bars"] = {
            name: {
                "planned_px": int((Decimal(SPRINT_BAR_PX) * g["points"] / biggest).quantize(Decimal(1), rounding=ROUND_HALF_UP)),
                "done_px": int((Decimal(SPRINT_BAR_PX) * g["points_done"] / biggest).quantize(Decimal(1), rounding=ROUND_HALF_UP)),
            }
            for name, g in totals["by_sprint"].items()
        }
    return out


def ring_length(score: float) -> int:
    return int((Decimal(RING_PX) * Decimal(str(score)) / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def cmd_widths(args) -> int:
    totals = load_json(Path(args.review_dir) / "totals.json")
    out = compute_widths(totals)
    if args.score is not None:
        out["ring"] = ring_length(args.score)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class SlideParser(HTMLParser):
    """Collects what the checks need from one slide: evidence-tagged text,
    images, whether it has speaker notes, and all text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.open_evidence: list[tuple[int, str, list[str]]] = []
        self.evidence: list[tuple[str, str]] = []
        self.images: list[dict] = []
        self.has_aside = False
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "img":
            self.images.append(a)
        if tag == "aside":
            self.has_aside = True
        if tag in VOID:
            return
        self.stack.append(tag)
        if a.get("data-evidence") and tag != "img":
            self.open_evidence.append((len(self.stack), a["data-evidence"], []))

    def handle_endtag(self, tag):
        if tag in VOID or tag not in self.stack:
            return
        while self.stack:
            depth = len(self.stack)
            popped = self.stack.pop()
            while self.open_evidence and self.open_evidence[-1][0] == depth:
                _, eid, buf = self.open_evidence.pop()
                self.evidence.append((eid, "".join(buf).strip()))
            if popped == tag:
                break

    def handle_data(self, data):
        self.text.append(data)
        for _, _, buf in self.open_evidence:
            buf.append(data)


def normalise_number(text: str) -> str:
    return text.replace(",", "").replace("%", "").strip()


def dotted(totals: dict, path: str):
    cur = totals
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(path)
        cur = cur[part]
    return cur


def check_review(d: Path) -> tuple[list[str], list[str]]:
    """Return (findings, notes). Each finding starts with its check name."""
    findings: list[str] = []
    notes: list[str] = []
    review = load_yaml(d / "review.yaml")
    evidence_doc = load_yaml(d / "evidence.yaml")
    totals = load_json(d / "totals.json") if (d / "totals.json").exists() else None
    if totals is None:
        findings.append("totals: totals.json is missing; run sprint_review.py totals first")

    # Evidence entries
    items: dict[str, dict] = {}
    for item in evidence_doc.get("items") or []:
        eid = item.get("id")
        if not eid:
            findings.append("evidence_fields: an evidence entry has no id")
            continue
        if eid in items:
            findings.append(f"evidence_fields: id '{eid}' is used twice")
        items[eid] = item
        for field in ("source", "ref", "captured_at"):
            if not item.get(field):
                findings.append(f"evidence_fields: '{eid}' has no {field}")
        if item.get("total") and totals is not None:
            try:
                expected = dotted(totals, item["total"])
            except KeyError:
                findings.append(f"evidence_total: '{eid}' names total '{item['total']}', which totals.json does not have")
            else:
                if item.get("value") != expected:
                    findings.append(f"evidence_total: '{eid}' says {item.get('value')}, totals.json {item['total']} is {expected}")
        if item.get("source") == "screenshot":
            f = item.get("file")
            if not f or not (d / f).exists():
                findings.append(f"shot_file: '{eid}' names file '{f}', which does not exist")

    # Slide order
    deck = load_json(d / "deck.json") if (d / "deck.json").exists() else {}
    order = deck.get("order") or []
    if not order:
        findings.append("order: deck.json has no order")
    files = {p.stem for p in (d / "slides").glob("*.html")}
    for sid in order:
        if sid not in files:
            findings.append(f"order: slide '{sid}' is in deck.json but slides/{sid}.html does not exist")
    for sid in sorted(files - set(order)):
        findings.append(f"order: slides/{sid}.html is not in deck.json order")
    if len(set(order)) != len(order):
        findings.append("order: deck.json lists a slide twice")

    banned = [w for w in ((review.get("style") or {}).get("banned_words") or []) if w]

    for sid in order:
        path = d / "slides" / f"{sid}.html"
        if not path.exists():
            continue
        raw = path.read_text(encoding="utf-8")
        p = SlideParser()
        p.feed(raw)
        p.close()
        where = f"slides/{sid}.html"
        if "{{" in raw or "TODO" in raw:
            findings.append(f"placeholder: {where} still holds a {{{{...}}}} placeholder or TODO")
        if not p.has_aside:
            findings.append(f"notes: {where} has no <aside> speaker notes")
        text = " ".join(p.text)
        if EM_DASH in raw:
            findings.append(f"em_dash: {where} holds an em dash")
        for w in banned:
            m = re.search(r"\b" + re.escape(w) + r"\w*", text, flags=re.IGNORECASE)
            if m:
                findings.append(f"banned_word: {where} uses '{m.group(0)}'")
        for eid, shown in p.evidence:
            item = items.get(eid)
            if item is None:
                findings.append(f"evidence_ref: {where} uses data-evidence '{eid}', which evidence.yaml does not have")
                continue
            if item.get("value") is not None and normalise_number(shown) != normalise_number(str(item["value"])):
                findings.append(f"evidence_value: {where} shows '{shown}' for '{eid}', evidence.yaml says {item['value']}")
        for img in p.images:
            src = img.get("src") or ""
            if not img.get("alt"):
                findings.append(f"image_evidence: {where} has an image with no alt text ({src})")
            if src.startswith("assets/"):
                continue
            eid = img.get("data-evidence")
            if not eid:
                findings.append(f"image_evidence: {where} has an image with no data-evidence ({src})")
                continue
            item = items.get(eid)
            if item is None:
                findings.append(f"evidence_ref: {where} image uses data-evidence '{eid}', which evidence.yaml does not have")
            elif item.get("file") and item["file"] != src:
                findings.append(f"image_evidence: {where} shows {src} but '{eid}' names {item['file']}")

    for q in review.get("questions") or []:
        if q.get("status", "open") == "open":
            findings.append(f"open_question: '{q.get('id')}' is still open: {q.get('asked')}")
    for o in review.get("overrides") or []:
        missing = [f for f in ("reason", "by", "date") if not o.get(f)]
        if missing:
            findings.append(f"override_reason: {o.get('key')} has no {', '.join(missing)}")

    if totals is not None:
        for o in totals.get("overrides") or []:
            deck_state = "left out of the deck" if o["deck_bucket"] == "excluded" else f"deck says {o['deck_bucket']}"
            notes.append(f"{o['key']}: tracker says {o['tracker_status']}, {deck_state} ({o.get('reason')}; {o.get('by')}, {o.get('date')})")
    return findings, notes


def cmd_check(args) -> int:
    findings, notes = check_review(Path(args.review_dir))
    for f in findings:
        print(f)
    if notes:
        print("Deck differs from the tracker:")
        for n in notes:
            print(f"  {n}")
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------

def diff_tickets(old: dict, new: dict) -> list[str]:
    a = {t["key"]: t for t in old.get("tickets") or []}
    b = {t["key"]: t for t in new.get("tickets") or []}
    lines = []
    for key in sorted(b.keys() - a.keys()):
        lines.append(f"added: {key} ({b[key].get('status')}, {b[key].get('points')} points)")
    for key in sorted(a.keys() - b.keys()):
        lines.append(f"removed: {key} (was {a[key].get('status')})")
    for key in sorted(a.keys() & b.keys()):
        if a[key].get("status") != b[key].get("status"):
            lines.append(f"status: {key} {a[key].get('status')} -> {b[key].get('status')}")
        if a[key].get("points") != b[key].get("points"):
            lines.append(f"points: {key} {a[key].get('points')} -> {b[key].get('points')}")
    return lines


def cmd_diff(args) -> int:
    lines = diff_tickets(load_json(Path(args.old)), load_json(Path(args.new)))
    for line in lines:
        print(line)
    print(f"{len(lines)} change(s)")
    return 3 if lines else 0


# ---------------------------------------------------------------------------
# bundle
# ---------------------------------------------------------------------------

def find_decks_dir() -> Path:
    here = Path(__file__).resolve().parent
    for cand in (here.parent / "decks", here.parent.parent / "decks"):
        if (cand / "sprint_review" / "viewer.js").exists():
            return cand
    raise SystemExit("sprint review template not found (decks/sprint_review)")


FONTS = ("GoogleSans-Regular.ttf", "GoogleSans-Bold.ttf")
LOGOS = ("logo-black-blue.svg", "logo-white-blue.svg")


def bundle(d: Path, out: Path, decks: Path) -> list[str]:
    tpl = decks / "sprint_review"
    kickoff = decks / "kickoff"
    deck = load_json(d / "deck.json")
    order = deck.get("order") or []
    missing = [s for s in order if not (d / "slides" / f"{s}.html").exists()]
    if missing:
        return [f"slides missing: {', '.join(missing)}"]
    (d / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    for f in FONTS:
        shutil.copyfile(kickoff / "fonts" / f, d / "assets" / "fonts" / f)
    for f in LOGOS:
        shutil.copyfile(kickoff / "assets" / f, d / "assets" / f)
    css_path = d / "deck.css" if (d / "deck.css").exists() else tpl / "deck.css"
    sections = "\n".join((d / "slides" / f"{s}.html").read_text(encoding="utf-8").strip() for s in order)
    title = html.escape(deck.get("title") or "Sprint review")
    page = (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{title}</title>\n"
        f"<style>\n{css_path.read_text(encoding='utf-8')}\n</style>\n"
        f"<style>\n{(tpl / 'viewer.css').read_text(encoding='utf-8')}\n</style>\n"
        "</head>\n<body>\n<div id=\"deck\">\n"
        f"{sections}\n"
        "</div>\n<div id=\"notes\"></div>\n<div id=\"counter\"></div>\n"
        f"<script>\n{(tpl / 'viewer.js').read_text(encoding='utf-8')}\n</script>\n"
        "</body>\n</html>\n"
    )
    out.write_text(page, encoding="utf-8")
    return []


def cmd_bundle(args) -> int:
    d = Path(args.review_dir)
    out = Path(args.out) if args.out else d / "sprint-review.html"
    errors = bundle(d, out, Path(args.decks) if args.decks else find_decks_dir())
    for e in errors:
        print(f"error: {e}")
    if errors:
        return 1
    print(f"wrote {out}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("totals"); p.add_argument("review_dir"); p.set_defaults(fn=cmd_totals)
    p = sub.add_parser("widths"); p.add_argument("review_dir"); p.add_argument("--score", type=float)
    p.set_defaults(fn=cmd_widths)
    p = sub.add_parser("check"); p.add_argument("review_dir"); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("diff"); p.add_argument("old"); p.add_argument("new"); p.set_defaults(fn=cmd_diff)
    p = sub.add_parser("bundle"); p.add_argument("review_dir"); p.add_argument("--out"); p.add_argument("--decks")
    p.set_defaults(fn=cmd_bundle)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
