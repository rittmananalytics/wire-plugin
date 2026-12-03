---
sidebar_position: 7
title: Dashboard Extension
---

# Dashboard Extension Release

:::tip[You do not have to type these commands]

Since v4.0.0, on Claude Code, you can direct this release in plain language
instead: say what you want done and Wire works out which command that is from
this release type's definition, runs it, tells you what it did and stops at
every review gate for your decision. The commands, the artifacts and the record
on disk are identical either way, and typing them still works. See
[The Release Director Model](../advanced/release-director).

:::


When the semantic layer already holds the data and what the client wants is new dashboards on top of it, there is no model or pipeline work to do. Use this release type for that case, where you are adding dashboards to a semantic layer that is already in place.

**In-scope artifacts**: `requirements`, `mockups`, `dashboards`, `uat`

## Workflow

At a high level, the release runs as follows, with the business rules step optional and the rest in order:

```
/wire:new                                         # release_type: dashboard_extension

/wire:business-rules-generate <release-folder>     # Optional, new in 4.0
/wire:business-rules-validate <release-folder>
/wire:business-rules-review <release-folder>

/wire:requirements-generate <release-folder>      # Focus on dashboard/user requirements
/wire:requirements-validate <release-folder>
/wire:requirements-review <release-folder>

/wire:mockups-generate <release-folder>           # Wireframes for review with end users
/wire:mockups-review <release-folder>

/wire:dashboards-generate <release-folder>
/wire:dashboards-validate <release-folder>
/wire:dashboards-review <release-folder>

/wire:uat-generate <release-folder>
/wire:uat-review <release-folder>

/wire:archive <release-folder>
```

:::info[Tutorial available]

A worked example of a Dashboard Extension engagement, using a fictional client scenario with realistic command output, agent delegation and reviewer decisions, is available in the [Tutorial: Dashboard Extension](../tutorials/dashboard-extension).

:::


**Tips**:
- Add existing LookML view files to `requirements/` before generating dashboards, since the AI needs to know which dimensions and measures are available
- Screenshots of existing Looker explores also help

## Optional: Looker Data App (experimental)

Where the new page is better served as an interactive app than a dashboard grid (tabs, cross-filtering, a freeform layout), the optional `data_app` artifact builds a [Looker Data App](../advanced/data-apps) from the approved mockup: `/wire:data_app-generate <release>` after `mockups-review`, then `-validate`, `-review` and the confirmed `-publish`. It reads the same catalog and spec as `dashboards`, so the two can be delivered together from one approved mockup. Looker only; a Data App cannot be embedded, printed or scheduled, so keep `dashboards` for anything that goes out by email.

Where AI agents will query the warehouse, the optional `agents_schema` artifact runs after the dashboards pass validation and publishes the platform's metadata into the warehouse's `AGENTS` schema through dbt Labs' [Agents Schema](../advanced/agents-schema): the dbt manifest and the LookML already in the repository, with this release's dashboards, and skills including a completed warehouse guide. This release type builds no dbt project or semantic layer, so the plan reads the existing ones; a repository holding only LookML gets a Looker-only plan. Run `/wire:agents_schema-generate <release>`, then `-validate` and `-review`.

## Optional: save Looker UI dashboards as JSON

A dashboard built or edited in the Looker UI has no copy in git. `/wire:dashboards-generate <release> --from-looker <dashboard_id>` saves it to the client repo as `dashboards/<model>/<slug>.dashboard.json`, so it can be reviewed in a pull request, compared between releases and loaded into another folder.

| Step | What happens |
|---|---|
| Save | [looker-cli](https://github.com/looker-open-source/looker-cli) exports the dashboard. Wire removes ids, timestamps, view counts, user names, alerts and schedules, and sorts the file, so a diff shows only real changes. Tile queries, table calculations, filters and layout are kept. |
| Check | `/wire:dashboards-validate` checks that every tile's fields exist in the explore, and runs each tile's query once. It keeps row counts, not rows. |
| Load | `--import-to <folder_id>` creates the dashboard in a named folder. Wire shows the plan first and runs it only after you confirm. If the folder already holds a dashboard with the same title, Wire asks whether to overwrite it, use another folder or change the title. It never deletes a dashboard. |

Notes:

- looker-cli is community supported, not a Google product. Wire pins v1.3.0 and its release checksums in `wire/looker_cli/pinned_version.txt`; `wire doctor` reports the version you have.
- looker-cli signs in on its own: `looker-cli session login --oauth` on Looker 26.10 and later, or `LOOKERSDK_CLIENT_ID` and `LOOKERSDK_CLIENT_SECRET` in your shell. Wire never asks for or stores a key.
- Whether an import into a folder that already holds the dashboard updates it or makes a copy is not yet checked on a live instance. Until it is, treat every import as making a new dashboard.
- Wire never uses `looker-cli project file create` or `update`; LookML changes go through a pull request. The Looker MCP is still used for reading and querying.

## Business rules discovery (optional first phase)

Before the design work begins, there is a question that is easy to skip and expensive to leave open: what do the numbers actually mean? New in 4.0, `/wire:business-rules-generate` runs before design and establishes this, one business domain at a time.

It reads the definitions that already exist, in dbt, in LookML and, through `--import`, from systems Wire cannot read such as SAP BW, Hana or SAC, and then asks the people who own the numbers to settle the ones that disagree. The output is a register with one entry per rule, holding every competing definition with the file it came from, what they disagree on, the decision, the named approver and a reconciliation query that runs at generate time rather than in QA.

A rule nobody has decided is recorded with status `unknown`, which passes validate. That is the point of it: a register has to be able to say "nobody has agreed whether in-store orders are in this figure", because that sentence is what stops the number being wrong nine months later.

**The gate is advisory.** ``mockups-generate`` warns when the register has not been reviewed, asks for a one-line reason, records it as an `advisory_skip` and proceeds. Skipping is a real choice; what matters is that the choice is visible.

Full reference: [Business rules discovery](../advanced/business-rules.md).
