---
wire_schema: "1.0"
command: generate
artifact: sprint_review
domain: sprint_review
release_types: []
action_type: artifact
logs_execution: true
inputs:
  required:
    - name: release_folder
      description: "Path to the release folder"
  optional:
    - name: sprint
      description: "--sprint \"<tracker sprint name>\"; asked for when not given"
mcp_contextual:
  - jira
  - linear
  - github
produces:
  - type: deck
    path: "sprint_reviews/<review-slug>/sprint-review.html"
    description: "Sprint review deck with an evidence file behind every number and screenshot"
preconditions: []
auto_validate: true
valid_next:
  - validate
description: Generate a sprint review deck from the tracker, merged pull requests and screenshots, with evidence for every number
argument-hint: "<release-folder> [--sprint <name>]"

---

# Sprint Review Deck: Generate

## Purpose

Builds the review deck a team shows at the end of a sprint. The deck reports what was planned, what closed, where the points landed, what shipped (with real screenshots) and what carries over.

Every number and every screenshot on a slide points to an entry in an evidence file. Nothing is estimated or filled in to make a slide look complete. When the command is not sure of something (a status, a ticket's place, what to screenshot, why a score is below target), it asks the consultant and records the answer.

For the same deck across a whole release, use `/wire:release-review-generate` (spec: `specs/release_review/generate.md`). It follows this spec with the differences it lists.

## Inputs

**Required**:
- `.wire/releases/<release-folder>/status.md` (release name, tracker, `jira:` or `linear:` block)
- The tracker: Jira through the Atlassian MCP server, or Linear through the Linear MCP server
- The client code repository, read with `gh` (merged pull requests)

**Optional**:
- `.wire/releases/<release-folder>/tickets.yaml` (when `delivery: tickets`; gives each ticket's slices and Wire steps)
- `.wire/releases/<release-folder>/execution_log.md` and `iterations/*.md` (what Wire ran this sprint)
- A previous review of the same sprint in `sprint_reviews/<review-slug>/` (re-run; see Step 10)
- Browser automation (Claude in Chrome, Playwright or the built-in browser) for screenshots and the layout check

**Template** (installed with Wire), located in this order:
1. `wire/decks/sprint_review/` (Wire source repo)
2. `decks/sprint_review/` (plugin install)
3. `find ~/.claude -path "*decks/sprint_review/deck.css" 2>/dev/null | head -1`

If none resolves, stop: "The sprint review template was not found. Update the Wire plugin."

**Script**: `wire/scripts/sprint_review.py` (plugin install: `scripts/sprint_review.py`). Plain Python, no AI call. It computes totals, checks the deck against its evidence, compares two tracker reads and bundles the deck. Never compute a total by hand that the script can compute.

## Output

```
.wire/releases/<release-folder>/sprint_reviews/<review-slug>/
├── review.yaml          scope, dates, status map, deck-only overrides, questions and answers
├── tickets.json         the tracker read, normalised (Step 3)
├── prs.json             merged pull requests in the window
├── totals.json          written by sprint_review.py totals
├── evidence.yaml        one entry per number, screenshot and stated fact
├── deck.json            slide order and title
├── deck.css             copied from the template
├── slides/<id>.html     one <section> per slide
├── shots/               cropped screenshots
├── assets/              fonts and logos, copied by the bundle step
└── sprint-review.html   the bundled deck, opens in any browser
```

`<review-slug>` is the sprint name in kebab case (`sprint-3`).

## Rules

1. **Evidence first.** A number, screenshot or factual claim goes on a slide only if `evidence.yaml` has an entry for it with a source, a reference and a time read. The element that shows it carries `data-evidence="<id>"`.
2. **Ask, do not guess.** Each question in this spec is asked in chat, one at a time, with the options you found. The answer goes into `review.yaml` under `questions:`. An unanswered question stays `status: open` and validate fails on it.
3. **Deck-only changes are recorded, never written to the tracker.** If the consultant moves a ticket out of the sprint or marks it blocked for the deck, record it under `overrides:` with the reason, who said so and the date. This command never edits, transitions or comments on a ticket. At the end it lists every difference between the deck and the tracker and offers `/wire:utils-jira-sync` or the Linear equivalent; it runs nothing without a yes.
4. **Real screenshots only.** No mock-ups, no drawn stand-ins. Crop to the part that proves the point. No row-level personal data in any screenshot; if a table shows names, emails or phone numbers, crop them out or take the screenshot again.
5. **Below target means a reason on the slide.** A score, coverage figure or check below its target gets a short "Why not 100?" box. The reason comes from the tool's own logic (its source code, its help text or its detail page), is shown to the consultant, and is confirmed before it goes on the slide.
6. **Writing.** Plain words, short sentences, numbers over adjectives. No em dashes. Spelling follows the client's locale (ask once if unknown). Words the engagement bans go in `review.yaml` `style.banned_words`; validate checks them.
7. **The deck may be edited elsewhere.** Before rewriting any slide on a re-run, read the current files. Keep edits the consultant made (slide order, wording) unless they say otherwise.

## Workflow

### Step 1: Resolve the sprint

1. Read `status.md`. Note the tracker (`jira:` or `linear:` block), the project key and the release name.
2. Resolve the sprint:
   - `--sprint "<name>"`: the review covers that sprint.
   - Not given: list the tracker's active and most recent closed sprints for the project and ask:
     > "Which sprint is this review for? I found: Sprint 3 (active, 17 to 30 Nov), Sprint 2 (closed, 3 to 16 Nov)."
3. Read the sprint's start and end dates from the tracker. Confirm the dates with the consultant if the tracker has none.
4. Create the review folder. If it exists, this is a re-run: go to Step 10 first.

### Step 2: Ask the framing questions

Ask each of these that the release record does not already answer:

| Id | Question | Recorded as |
|----|----------|-------------|
| `audience` | Who is the deck for (client team, internal, steering group)? | `audience` |
| `label` | How should the client and platform be named on the slides? | `client_label` |
| `locale` | British or American spelling? | `style.spelling` |
| `banned` | Any words or terms to keep off the slides? | `style.banned_words` |

### Step 3: Read the tracker

**Jira**: `searchJiraIssuesUsingJql` with `project = <KEY> AND sprint = "<sprint name>"`. Ask for: summary, status, the story points field, the epic or parent, sprint, resolution date.

- The story points field id differs per Jira site. Look for a field named "Story Points" or "Story point estimate" on one issue (`getJiraIssue`). If there is not exactly one, ask the consultant which field holds points and record it in `review.yaml` as `points_field`.

**Linear**: list the cycle's issues, with state, estimate, project or parent and cycle.

Write `tickets.json`:

```json
{
  "source": {"tracker": "jira", "query": "<the JQL or filter>", "read_at": "<UTC ISO time>", "points_field": "customfield_10026"},
  "tickets": [
    {"key": "ABC-12", "summary": "Orders fact", "status": "Done", "points": 3, "epic": "Orders", "sprint": "Sprint 3"}
  ]
}
```

Use `null` for a ticket with no estimate. Never put assignee names, emails or comments in this file.

### Step 4: Map statuses and compute totals

Run:

```bash
python3 <scripts>/sprint_review.py totals <review-dir>
```

It maps each tracker status to one bucket (`done`, `in_review`, `in_progress`, `blocked`, `to_do`) with a fixed default list, plus any `status_map` in `review.yaml`, applies `overrides`, and writes `totals.json`.

- **Exit 2 means a status it could not map.** It prints each one. Ask the consultant which bucket each belongs to, for example:
  > "Jira status 'Ready for UAT' is on 3 tickets. Should the deck count it as done, in review, in progress, blocked or to do?"
  Record the answer in `review.yaml` `status_map` and run it again.
- Show the consultant the totals and the tickets that are not done, then ask:
  > "Is any ticket here not part of this sprint for the deck (moved to the next sprint), or in a different state than the tracker shows? For example, waiting on someone."
  Record each answer as an override (`status: <bucket>` or `exclude: true`) with `reason`, `by` and `date`, and run `totals` again.
- `totals.json` lists tickets with no estimate. They go on the points slide as a note.

### Step 5: Read pull requests and Wire activity

1. `gh pr list --repo <client repo> --state merged --search "merged:<start>..<end>" --json number,title,url,mergedAt,headRefName --limit 200`. Write `prs.json`.
2. Match pull requests to tickets by the key in the branch name or title. List done tickets with no pull request and ask whether each needs none (a decision, a document, a ticket closed by another ticket's pull request) or whether one was missed. Record the answers.
3. For releases built from tickets, read `iterations/*.md` and the execution log for the window to see which Wire steps ran. Use them for the "what shipped" list, not for totals.

### Step 6: Propose the slide plan and the screenshot list

Group the done work into shipped items (new tables, a catalogue, lineage, checks in CI, the semantic layer, dashboards, apps). For each item propose one slide and the screenshot that proves it, with where it is taken from:

| Item | Screenshot | Taken from |
|------|-----------|------------|
| New warehouse tables | Dataset list with the new tables | Warehouse console, production dataset |
| Checks on every pull request | Checks list on a merged pull request; the BI tool's validator run | GitHub pull request page; BI tool CI run |

Show the full slide plan (Step 8 lists the slide kinds) and the screenshot list, and ask the consultant to agree, change or drop items. Do not take screenshots before they agree.

### Step 7: Take the screenshots

For each agreed screenshot:

1. Open the page with the browser tool. Wait for it to load.
2. Take the screenshot and crop it to the part that proves the point. If the browser cannot resize the window, crop instead.
3. Check it for personal data (Rule 4).
4. Save it as `shots/<slide-id>.png` (or `.jpg`) and add an evidence entry:

```yaml
- id: shot-ci
  claim: All checks passed on the dealership history pull request
  source: screenshot
  file: shots/ci.png
  ref: https://github.com/<org>/<repo>/pull/45
  captured_at: 2026-11-30T12:10:00Z
```

If a screenshot cannot be taken as agreed (the page needs a sign-in, the production dataset does not exist yet, the feature is not deployed), stop and ask:
> "The production dataset does not exist yet. Use the development dataset and say so on the slide, take a different screenshot, or drop the slide?"

When a substitute is used, the slide footer says so (for example "Screenshot: development dataset").

**Scores and checks below target.** If a screenshot shows a score or coverage below target, find why from the tool's own logic. Show the consultant the reason in one or two sentences with the numbers (for example "10 of 11 checks are at 100%; the last has nothing to count yet and scores 0%, which takes 6 points off") and ask them to confirm it before it goes on the slide (Rule 5).

### Step 8: Write the evidence file and the slides

**Evidence.** Write `evidence.yaml` with one entry per number, screenshot and fact shown. An entry that restates a computed total names it with `total:` (a dotted path in `totals.json`), and validate checks the two agree:

```yaml
items:
  - id: points-done
    claim: Points done
    value: 85
    total: points.done
    source: jira
    ref: 'project = ABC AND sprint = "Sprint 3"'
    captured_at: 2026-11-30T12:00:00Z
  - id: prs-merged
    claim: Pull requests merged in the sprint window
    value: 18
    total: null
    source: github
    ref: 'gh pr list --state merged --search "merged:2026-11-17..2026-11-30"'
    captured_at: 2026-11-30T12:02:00Z
```

**Slides.** Copy `deck.css` from the template. Write each slide from the layout of the same kind in `layouts/`, replacing every `{{...}}` placeholder. Wrap each number in an element with `data-evidence="<id>"`. Every slide has an `<aside>` with speaker notes naming its sources.

Bar widths, the ticket squares on the glance slide and the score ring length come from the script, not from arithmetic by hand:

```bash
python3 <scripts>/sprint_review.py widths <review-dir> [--score <score>]
```

Slide kinds, in this order:

| Part | Slide | Layout | When |
|------|-------|--------|------|
| 1. In numbers | Cover: sprint number, dates, three headline pills (points done, tickets closed, pull requests merged) | `cover.html` | always |
| | At a glance: percent of planned points done, one square per ticket (filled when done), four stat tiles | `glance.html` | always |
| | Points: one bar split by done, in progress, in review and blocked, with tickets and points for each; unestimated tickets named | `points.html` | always |
| | Workstreams: one tile per epic, complete or open, with a short note on what is left | `workstreams.html` | always |
| 2. Shipped | Section break | `section.html` | always |
| | One slide per shipped item: a screenshot on a coloured mat with two or three callouts, or two screenshots side by side | `screenshot.html`, `screenshot-pair.html` | always |
| | Flow: counts from source to dashboard (lineage) | `flow.html` | optional |
| | Score: a ring with the score, the rows behind it and the "Why not 100?" box | `score.html` | when a score is shown |
| | Table: a list of tickets or models | `table.html` | optional |
| 3. Next | Section break | `section.html` | always |
| | Carry-over: tickets moving to the next sprint, with status and next step | `carryover.html` | always |
| | Next sprint focus: up to four proposed items, marked as a proposal | `next.html` | always |
| | Close | `close.html` | always |

Fixed layout rules (each one fixed a real overflow or clash):
- Slides are 1920 by 1080. Content stays above the footer band (the footer sits 64px from the bottom; keep 160px bottom padding).
- Stat tiles hold a short number. Put the "of 12" part in the label line under it, or it wraps.
- Do not add CSS classes whose names clash with the template's (`.grow` is a layout helper; the animation class is `.pop`).
- Four workstream tiles per row; shorten notes to one line rather than shrink the text below 24px.
- No text below 24px.

Write `deck.json`:

```json
{"title": "<client label> Sprint 3 Review", "order": ["cover", "glance", "points", "workstreams", "shipped", "..."]}
```

### Step 9: Compute, bundle and check

```bash
python3 <scripts>/sprint_review.py totals <review-dir>
python3 <scripts>/sprint_review.py bundle <review-dir>
python3 <scripts>/sprint_review.py check <review-dir>
```

`bundle` copies the fonts and logos into `assets/` and writes `sprint-review.html` (arrow keys move between slides, `N` shows the speaker notes, printing gives one slide per page). Fix every finding `check` reports before going on.

Then open `sprint-review.html` in the browser tool at 1920 by 1080 and look at every slide: nothing overlaps the footer, no label wraps onto a second line by accident, every screenshot is readable. Fix and repeat. If no browser tool is available, ask the consultant to open the file and confirm, and record their answer as question `layout`.

**Publishing as a hosted deck (optional).** If the session has a slides artifact type (for example Claude Slides on claude.ai), offer to publish the deck there as a private artifact using the client's design system when one is listed. Upload screenshots as assets. The local files stay the source of truth: before republishing, read the published version and keep any changes made there (Rule 7). Tell the consultant the deck is private until they share it.

### Step 10: Re-run (sync with the tracker)

When the review folder already exists:

1. Keep the old read: `cp tickets.json tickets.previous.json`.
2. Read the tracker again (Step 3) and run:
   ```bash
   python3 <scripts>/sprint_review.py diff <review-dir>/tickets.previous.json <review-dir>/tickets.json
   ```
3. Show the consultant what changed: tickets added or removed, status changes, point changes, and the change in totals. Ask whether each existing override still applies; drop the ones they say no to.
4. Update only the slides, evidence entries and speaker notes the changes touch. Keep the consultant's edits.
5. Run Step 9 again.

### Step 11: Update status

Add or update in `status.md`:

```yaml
sprint_review:
  generate: complete
  validate: not_started
  review: not_started
  last_review: sprint_reviews/<review-slug>
  generated_date: <today>
```

### Step 12: Report

Tell the consultant:
- The deck path (absolute) and, if published, the link.
- The totals: tickets planned and done, points planned and done, percent.
- Every difference between the deck and the tracker (overrides), with the offer from Rule 3.
- Any question still open.
- Next step: `/wire:sprint-review-validate <release-folder>` (runs automatically unless the generate stopped early).
