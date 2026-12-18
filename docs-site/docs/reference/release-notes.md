---
sidebar_position: 7
title: Release Notes
---

# Release Notes

Recent release history for the Wire Framework. For full changelog detail from v3.0.0 onwards, see [CHANGELOG.md](https://github.com/rittmananalytics/wire-plugin/blob/main/CHANGELOG.md).

---

## v4.6.24: Jira release marker finished, ticket links in pull requests, and a DAG of the change

**Released**: December 2026

**Each release's Jira release, finished** (wire#423 steps 2.7 to 2.10). `/wire:utils-jira-create` puts every issue it raises in the release's Jira release, and creates the Jira release first if you agree. A release imported before it had a Jira release is offered one by the next `/wire:tickets-import`, with the tickets already in its map added after one question for the whole list; each ticket keeps its existing Fix versions. Log rows written under the wrong release are copied to the release the ticket belongs to by `/wire:status-sync` (new Step 4k), or offered by `/wire:work` when you switch release: the copy time goes in Timestamp and the original time in Detail, the original rows stay, and one row says where they went. `/wire:status` and the Tickets view in Wire Studio show each release's Jira release and any ticket two releases both hold. New `ticket_delivery.py` sub-commands: `marker`, `backfill`, `misplaced`, `copy-rows`. See [Issue tracking](../advanced/issue-tracking.md).

**Ticket links in pull requests and commits** (wire#479 K1, K2). On a ticket's branch, `/wire:utils-pr-create` starts the title with the ticket key (`ABC-117: ...`) and links the ticket in the tracker section, or in a `Ticket:` line when the client's template has none; the placeholder is never left in. The key and link come from the ticket record, then the branch name, then `tickets.yaml` and `status.md` (`ticket_delivery.py ticket-ref`). A ticket's code and record pull requests link each other. In a release built from tickets, a ticket's pull request is not opened without its link. `/wire:utils-commit` starts commit messages with the key.

**A DAG of the change in pull requests** (wire#479 E). When a branch changes dbt models, `/wire:utils-pr-create` runs `dbt parse` and adds a Mermaid diagram of the models added or changed, with their direct parents and children, coloured by layer, under the template's DAG heading or `## Changes to DAG`. It is drawn by a new script, `scripts/pr_dag.py`, from the dbt manifest, never by hand. Above 50 nodes only the changed models are drawn.

---

## v4.6.23: Grok Bot record keeping, and a warning before reviewing changed work

**Released**: December 2026

**Grok Bot package runs what its commands call** (wire#481 Phase 0). The Grok package now ships the scripts, templates, schemas, review decks and Studio resolver that its command specifications call; 25 of them were missing. `wire_gate.py` now refuses, with exit 3, when it cannot read the framework, rather than allowing the command. The `/wire` skill runs the convention lint after every dbt, LookML, Cube, dbt Charts or Airflow write in any session, not only in lanes. A new test runs every script the specifications name from the built package.

**Grok Bot writes the execution log the same way as Claude Code** (wire#481 Phase 1). A new script, `scripts/execution_log.py`, writes each row: Command as `/wire:<command>`, a Result from the closed list, the person who asked for the run in By (never the bot), `typed` or `orchestrator` in Session with the persona, and measured Duration. It never edits an earlier row, and `check --base <commit>` reports rows that were. Usage telemetry is now sent from Grok, with `runtime: grok`. See [Grok Bot](../advanced/grok-bot.md#record-keeping).

**The log check is stricter on every runtime.** The log-shape check (and the Wire checks CI action) now reports a Result outside the closed list, such as `updated` or `linked`, and a Command not written `/wire:<command>`. CI checks only rows a pull request adds, so existing logs are not affected.

**Review warns when work changed after validate.** Before a review, the precondition gate lists files the artifact owns that changed after its last passing validate, and asks whether to validate again or review anyway with a recorded reason. It never blocks. `/wire:new` now records `wire_plugin_version` on every new release.

---

## v4.6.22: /wire:upgrade queued once per repository, and only after a status template change

**Released**: December 2026

**Worktrees no longer queue the upgrade again** (wire#482). The Wire mod queues `/wire:upgrade` at session start once per repository per plugin version. It kept that mark per folder, so each new git worktree of a repository queued the upgrade again. The mark is now kept per repository (`git rev-parse --git-common-dir`), so all worktrees share it.

**Queued only when there is something to add.** The mod used to call a release behind whenever its `wire_plugin_version` was older than the plugin, so every plugin update queued an upgrade that usually found nothing to add. It now compares with the status schema version: the last plugin version that changed a status template, recorded in `wire/TEMPLATES/status_schema.json` and set by the release script when a template changes. This release changes no template, so a release last upgraded at 4.6.6 or later is not queued.

**An off switch.** The plugin option "Queue /wire:upgrade at session start", or `WIRE_AUTO_UPGRADE=false`, stops the queuing. The session note still names releases that need the upgrade.

---

## v4.6.21: Airflow secrets rule, DAG factories and changing existing DAGs

**Released**: December 2026

**No secrets in code (AF-008)** (wire#483). A new error rule flags a literal password, token, API key, client secret or private key in Python or YAML: a keyword, variable, dict key or YAML key with one of those names (or ending `_<name>`, such as `db_password`) that holds a value. Jinja, `${...}` references and Secret Manager paths are not flagged, nor are names that only refer to a secret (`secret_id`, `token_conn_id`). A private key header or a Google API key is flagged under any name. The finding never prints the value. The on-write lint now also checks YAML files in a `dags/` folder.

**Several DAGs with the same logic (AF-004).** Where DAGs share their logic but differ in schedule or settings, such as dbt runs on different schedules, the rule now asks for one DAG factory in a shared module and one YAML entry per DAG, so adding a DAG means adding an entry. The skill's general practice guide explains the factory, the generator file and how to protect such DAGs by path.

**Changing an existing DAG.** The Airflow skill has a new section for DAGs that already run: keep DAG and task ids, check `catchup` before a new start date or schedule, treat a key moved out of `default_args` as a behaviour change, keep shared helper signatures backward compatible, add new config keys to every environment, use Jinja only in templated arguments, and check downstream tasks before mapping a task. A new warning rule, AF-009, runs with `--changed-from` and lists DAG and task ids that a branch removes or renames. A DAG that moves to another file gives no finding.

**Logging and failure callbacks.** The general practice guide now asks tasks and helpers to log inputs, row counts, files written and key decisions, and DAGs to set `on_failure_callback`. This is advice; no script checks it.

Thanks to Gauri Karnik for the review that asked for these changes.

---

## v4.6.20: Business rules captured during the build and checked against the code

**Released**: December 2026

**Build commands ask for the rule behind a new measure** (wire#478). The dbt, semantic layer, dashboards and dbt Charts generate commands now check every new measure, filter or derived column that decides what a number means. Each one cites a rule in the register, or is raised as an `assumed` rule with a decision, a confirmer and a date, or is not written. `scripts/business_rules.py raise` adds the rule with the next id to the register's `.yaml` and `.md`. Under `/wire:work` the new rule id goes in the ticket's plan and record. Before, a measure could ship described in the code as a "working definition" with no rule anywhere.

**Validate finds decisions in the code.** `/wire:business-rules-validate` Check 6 now searches the client code for "assumed", "working definition", "no business rule" and "until &lt;owner&gt; confirms", and fails each one that no `assumed` rule records. Where the client's code carries no `wire_business_rule` tags, the register's `implemented_by` (`path:field`) is the evidence, and the report says so.

**Validate compares agreed rules with their code (Check 11).** Code that still calls an agreed rule "assumed" or "proposed" fails. Once the release is building, each built agreed rule needs a review entry for the release (`code_matches_rule`), written by `/wire:business-rules-review` after a person reads the code against the rule. Code that does not do what the rule says is recorded in `code_errors` with the pull request and a fix ticket.

**Design decisions and field sources get rule ids.** A design decision or a question about where a field comes from that something is built on becomes a rule (`kind: design_decision` with `decision_ref`, or `kind: field_source`), so it is counted with the other assumptions.

**Register path fixed.** `/wire:work`, `dbtcharts-generate` and `agents_schema-generate` read the register at `artifacts/business_rules.yaml`, where `/wire:business-rules-generate` writes it, not `business_rules/register.md`. See [Business rules discovery](../advanced/business-rules.md).

---

## v4.6.19: Sprint and release review decks

**Released**: December 2026

**Review decks built from the tracker** (wire#462). Six new commands build the deck a team shows at the end of a sprint or a release. `/wire:sprint-review-generate` reads one Jira or Linear sprint, the pull requests merged in its window and real screenshots of what shipped, and writes one HTML deck: what was planned, what closed, where the points landed, what shipped and what carries over. `/wire:release-review-generate` builds the same deck across every sprint of a release, with a tile per Wire artifact. Each has a validate and a review command. They run in any release type.

**Every number has evidence behind it.** Each number and screenshot on a slide has an entry in `evidence.yaml` with its source and the time it was read. `scripts/sprint_review.py` computes the totals and bar widths, checks the deck against its evidence and the writing rules, compares two tracker reads and bundles the deck. A status Wire cannot place is asked about, not guessed. A change made for the deck only (a ticket moved to the next sprint, for example) is recorded with a reason and never written to the tracker; the review offers to bring the tracker in line. A score below target carries a reason from the tool's own logic. See [Sprint and release review decks](../advanced/review-decks.md).

**The Gemini extension now ships the deck templates.** The kickoff, findings playback and sprint review templates were in the Claude Code plugin only.

---

## v4.6.18: Recording steps left out of a release

**Released**: December 2026

**Steps left out are recorded for you** (wire#437). Since 4.6.13 a step recorded as `not_applicable` in `status.md` no longer holds the work that depends on it, but someone had to write those values by hand. Now `/wire:new` asks which steps of the release type are left out, who decided and why. `/wire:tickets-import` lists the required steps no ticket covers and asks which are left out. Both record the answer with `scripts/leave_out.py`, which writes the ruling to `decisions.md` (with a `Leaves out:` line naming the steps) and `not_applicable` on each of their actions in `status.md` in one step, so the two records cannot disagree.

**A hold on a step that was left out says how to fix it.** If a ruling left a step out but `status.md` was never updated, the hold now reads "left out by R-4 but not recorded as not_applicable: run /wire:status-sync" instead of reporting a missing review. `/wire:status-sync` finds these (Step 4j) and records them with your confirmation. It does not change a step that already has recorded work; it asks which stands.

---

## v4.6.17: Grok lane checks without host hooks

**Released**: December 2026

**Lane checks run by the `/wire` skill.** Grok Build cloud agents do not run a plugin's own `hooks/hooks.json`. So on those agents the lane rules and `WIRE_HOOK_LOG` never ran, and lane work stopped at the pre-flight hook check. In a lane, the `/wire` skill now runs the same checks itself through `scripts/grok_hooks.py`: `lane-start` before any other step, `check-write` before each write, `check-shell` before a shell command that writes (the command goes on standard input through a quoted heredoc), `check-spawn` before a sub-agent, and `lint` after writing a dbt, LookML, Cube, dbt Charts or Airflow file. A refusal exits with code 2. Each check writes a `WIRE_HOOK_LOG` line with `"source": "command"`, and lines from host hooks now carry `"source": "hook"`. `lane-start` records whether any hook line is in the log yet. The orchestrator must set the lane as a brief file (`WIRE_LANE_BRIEF`) or as lane variables (`WIRE_LANE_LABEL`, `WIRE_LANE_OWNS`). A brief only in the prompt makes `lane-start` stop. Do not add a `.cursor/hooks.json` to a client repository to make the hooks run.

**Version tags on wire-grok-plugin.** Each release now tags the public `wire-grok-plugin` repository with `v<version>`, so a cloud agent can pin a version. Tags `v4.6.15` and `v4.6.16` were added for the earlier releases. See [Grok Bot](../advanced/grok-bot.md).

---

## v4.6.16: Grok Bot marketplace, slash commands and no Fathom placeholder

**Released**: December 2026

**Grok Bot marketplace.** The public `wire-grok-plugin` repository is now a marketplace. `.cursor-plugin/marketplace.json` at its root lists one plugin, `wire`, which now lives in the `wire/` folder. Before this, registering the repository in Grok Bot failed with "Failed to fetch marketplace.json". With the plugin at the repository root, Grok also refused team installation settings ("Marketplace plugin policies can only be set for marketplace-owned or canonical public plugins"). The plugin is now in a subfolder, which is the layout Grok's docs show. A team admin should remove the old team marketplace and import the repository again. For a local install, point Grok at the subfolder: `grok --plugin-dir wire-grok-plugin/wire`.

**Grok Bot slash commands.** 14 slash commands for the top-level Wire commands: `/wire-start`, `/wire-new`, `/wire-status`, `/wire-work`, `/wire-help`, `/wire-autopilot`, `/wire-delegate`, `/wire-persona`, `/wire-mcp`, `/wire-adopt`, `/wire-migrate`, `/wire-upgrade`, `/wire-archive` and `/wire-remove`. Each hands off to the `/wire` skill. The `wire-` prefix keeps Grok's own `/new`, `/status`, `/help` and `/mcp` working. The other commands still run as `/wire <command>`.

**Wire guide for Grok Bot.** A new rule, `rules/wire-guide.mdc`, tells Grok Bot which command to suggest, the order of work and how to run commands. It loads when the conversation is about Wire, not on every turn. The package README has a matching "Using Wire in Grok Bot" section for people.

**No placeholder Fathom connector.** The Claude Code and Codex plugins no longer register Fathom with the placeholder URL `https://your-fathom-mcp-server/mcp`. Installers treat a hostname that does not resolve as a private address and stop for review. Fathom has no public URL, so each organisation adds its own server, for example `wire mcp add fathom <url>`. The Wire CLI still lists Fathom as a server that needs a URL. See [Grok Bot](../advanced/grok-bot.md).

---

## v4.6.15: Grok loads the plugin's hooks

**Released**: December 2026

**Grok hook file version.** The Grok Bot plugin's `hooks/hooks.json` now starts with `"version": 1`. Without it, Grok did not load the plugin's hooks, so the lane rules, the convention lint and `WIRE_HOOK_LOG` ran only when a person copied the hooks into a user-level hooks file. With 4.6.15 installed, remove any such copy: if both load, every hook runs twice. The package check now refuses a hooks file without the key. See [Grok Bot](../advanced/grok-bot.md).

---

## v4.6.14: Grok hook log and marts/ in the dbt lint

**Released**: December 2026

**Grok hook log.** The Grok Bot plugin's hook script writes `WIRE_HOOK_LOG`: one JSON line per hook call, with the time, the tool, the files a write names, the lane, the decision and its reason, and the number of lint notes. It is the record that the lane rules ran on a lane's own tool calls, so an orchestrator can check it before accepting a lane's work. A failed log write never blocks a call. Only the Codex hook script wrote this log before. See [Grok Bot](../advanced/grok-bot.md).

**marts/ in the dbt lint.** The convention lint reads a `models/marts/` folder as the warehouse layer. A model added there is held to the warehouse rules: the `wh_` name, table or incremental materialization, and a description on every column. Existing marts models are not: their findings from these rules apply only to files added on the branch, or to every file with `--new-project`, and the edit hooks, which run without a scope, leave them out. Before, a model under `marts/` was checked against no layer.

Both came from a review of a Grok Bot cluster's test release.

---

## v4.6.13: Steps left out of a release no longer hold the work behind them

**Released**: December 2026

**Steps left out of a release** (wire#437). A release type with no profiles, such as `full_platform`, leaves a step out by recording `not_applicable` for it in `status.md`. The runnable set treated a dependency on that step as unmet, so a data model ticket, and every ticket behind it, waited on a conceptual model the release had left out. A dependency on a step recorded as `not_applicable`, or on an artifact recorded wholly as `not_applicable`, is now met. This applies in `ticket_delivery.py runnable`, in Wire Studio and in the precondition gate, which now state the same rule (`runnable_set.md` Step 3 rule 7). A ticket that merges with a step recorded as `not_applicable` (`conceptual_model: not_applicable`) counts that step as done. An artifact left out entirely shows as not applicable rather than ready to generate.

---

## v4.6.12: Release 12 follow-ups and Looker dashboards as JSON

**Released**: December 2026

**Running a deployment.** A new command, `/wire:deployment-run`, records each production step with its result and evidence. Production work waits until the deployment review is approved: `wire_gate.py production-ready` refuses it before then, and `/wire:work` runs that check before any production step. A pull request into the default branch waits for the UAT and data quality reviews (`wire_gate.py default-branch-ready`), unless it names a ruling.

**Milestone exits.** `/wire:utils-milestone-exit` gathers the evidence for a milestone and records its sign-off in `status.md` and `milestones/<id>.md`. A ticket of kind `milestone_exit` is no longer treated as a plain ticket.

**Execution log.** Ticket rows rolled up after a merge are no longer dropped when two runs share a minute, command and result, and Detail is copied in full. Skill rows have nine cells. `status_file.py check-log` finds rows of the wrong shape, the precondition gate shows them as warnings, and `/wire:status-sync` repairs them with confirmation.

**Release summary.** `ticket_delivery.py phase`, `artifact-summary` and `summary` compute the current phase and the artifact table, and write `summary.md` for each release. `/wire:work` reads the summary first.

**Ticket delivery and the release claim.** A release built from tickets (`delivery: tickets`) holds no release claim. The runnable set and the single-writer roll-up of `status.md` and `execution_log.md` still apply (wire#455).

**Reviews through an assistant.** A review comment that starts with an assistant prefix, such as `[Grokbot for Mark]`, is recorded as the assistant acting for the person, with the comment text kept as evidence.

**Looker dashboards as JSON** (wire#457). `/wire:dashboards-generate --from-looker` saves a dashboard built in the Looker UI to the client repository as JSON, without ids, timestamps or counts, so a pull request shows only real changes. `--import-to <folder>` loads it into a folder. `/wire:dashboards-validate` checks every tile's fields against the explore and runs each tile's query once. Both use [looker-cli](https://github.com/looker-open-source/looker-cli) 1.3.0, pinned with its checksums; `wire doctor` reports whether it is installed.

---

## v4.6.11: Grok Bot plugin (experimental)

**Released**: December 2026

**Grok Bot.** Grok Bot loads Grok Build plugins, not the Claude Code plugin. Wire publishes that package on its own, at [rittmananalytics/wire-grok-plugin](https://github.com/rittmananalytics/wire-grok-plugin): one `/wire` skill over the command catalogue, the dbt, LookML and Cube authoring skills, the lane agents, a plain-language rule, and command hooks for the lane rules and the convention lint. The Wire source repository stays private. It is experimental. The Claude Code plugin remains the reference runtime. See [Grok Bot](../advanced/grok-bot.md).

---

## v4.6.10: Airflow fixes from the first client review

**Released**: December 2026

**Repositories with DAGs in `dags_<area>/` folders.** Where the repository root maps onto the bucket's `dags/` folder, set `repo_root: ""` and list the DAG folders in a new `include` setting, for example `dags_*/**`. A new `exclude` setting lists folders never to deploy. An empty `repo_root` without `include` is refused, and `.git/`, `.github/`, `.wire/`, `.claude/` and `.codex/` are never deployed. AF-006 now checks files in `dags` and `dags_*` folders by default, and a client can give its own folder patterns.

**The bucket is checked before every deploy.** A new `verify-bucket` step asks Cloud Composer for the environment's DAG folder and stops if it differs from the environment file. Every deploy runs it before copying; pass `--skip-bucket-check` for a self-managed Airflow. `/wire:adopt` now marks a dev bucket that another environment shares, or that no build file names, for the team to check.

**Protected DAGs.** A protected folder matches with or without the trailing `/`. A file that does not compile is refused. DAG ids built from constants and f-strings are read; an id only known at run time is read as a pattern, such as `stock_*`, and the file is refused if a protected id fits it. An id taken wholly from config is refused while any DAG id is protected, unless the file sets `protected.unreadable_dag_ids` with a reason and the team protects those DAGs by path.

**Existing code and Windows.** On a branch check, a fault on a line the branch did not change is a warning marked "existing code"; only faults on changed lines fail. The deploy script finds `gcloud.cmd` on Windows, and the plan prints the command as typed.

**Paths.** The specs and the Airflow skill say what `<wire>` means, and the four schemas for files a client writes now ship in the Claude plugin, the Gemini extension and the Codex plugin. See [Airflow](../advanced/airflow.md).

Thanks to Gauri Karnik for the review that found these issues.

---

## v4.6.9: Wire checks in CI, and the Atlassian server at its v2 address

**Released**: November 2026

**Wire checks in CI.** A client repository can now run Wire's checks on every pull request, whoever wrote it: a person, a hosted agent or a client's own agent. The check runs the release record check and the convention lint on the files the pull request adds or changes, and needs no AI call. In a file the pull request only changed, a problem fails the check only when it is on a line the pull request touched. Older problems are listed as warnings. Copy `ci/wire-checks.yml` from the plugin into `.github/workflows/`. See [Wire checks in CI](../advanced/wire-checks-ci.md).

**The Atlassian server at its v2 address.** Wire now connects to `https://mcp.atlassian.com/v2/mcp` over HTTP. Atlassian removes the v1 address on 1 March 2027. Wire's commands use the v2 tool names, and `/wire:mcp` and `wire mcp check` warn when a project still lists the v1 address. After updating, run `/mcp`, choose `atlassian` and sign in again. A server added by hand with `claude mcp add`, and the Atlassian connector on claude.ai, need removing and adding again. See [Installing and upgrading](../tutorials/installing-and-upgrading.md).

**Fixes.** The Wire CLI and Studio read the personal secrets file from the home folder of the session they start, not the process running them. Studio's session test no longer fails on its second local run.

---

## v4.6.8: command front matter is valid YAML

**Released**: November 2026

**Command front matter is valid YAML.** The Claude Code plugin's command files now write each command's description and argument hint as quoted text. Before, 71 of 375 files had front matter that a strict YAML reader could not read, or read a hint such as `[<command>]` as a list. Claude Code read them correctly before and reads them the same way now; the change matters for other tools that read the command files. A new check stops a release if any command's front matter is not valid YAML.

---

## v4.6.7: Gemini CLI commands load again

**Released**: November 2026

**Gemini CLI commands load again.** In 4.6.5 and 4.6.6, Gemini CLI could not load 14 Wire commands, among them `/wire:dbt-generate`, `/wire:work`, `/wire:help`, `/wire:upgrade` and `/wire:migrate`, and showed `Failed to parse TOML file` at start-up. Backslashes in the command text (regular expressions and shell examples) were written into the command files without escaping. They are escaped now, and every Gemini command carries the same text as its spec. The telemetry step in each Gemini command also sends its data in the right form again.

**Argument hints with alternatives.** 16 commands whose argument hint lists alternatives, such as `[--batch N | --wave id]`, showed only part of the hint in Claude Code and Gemini CLI, and had no execution-logging step. Most are platform migration commands; `/wire:droughty-generate` and `/wire:tickets-import` were affected too. They show the full hint and log their runs again.

---

## v4.6.6: one Jira release per Wire release, and `/wire:work` keeps your model

**Released**: November 2026

**One Jira release per Wire release.** One Jira project often holds the tickets of several Wire releases. [`/wire:tickets-import`](./management-commands#wiretickets-import) now asks once which tickets belong to the release: a Jira release (Fix versions), a label or a JQL clause. It saves the answer in the release's `status.md` and `tickets.yaml`, and every `--refresh` reads only those tickets. The import lists tickets that another release already holds, and tickets in no Jira release or in two, and asks before it maps or changes any of them. `/wire:work` checks which release holds a ticket before it writes anything, and offers to switch when it is another release. See [Releases built from tickets](../advanced/issue-tracking#releases-built-from-tickets-420).

**`/wire:work` keeps your model.** `/wire:work` no longer switches to the planning model part way through a session. It plans and then runs the plan on the model the session is using. `/wire:tickets-import` and the other planning commands are routed as before. See [Model routing](../advanced/model-routing).

**Agents Schema on dashboard extensions.** The optional [`agents_schema`](../advanced/agents-schema) artifact is now available on [`dashboard_extension`](../release-types/dashboard-extension) releases. It runs after the dashboards pass validation and publishes the dbt manifest and LookML already in the repository, with the release's dashboards.

**Fixes.** The Claude Code plugin now ships the full set of command specs.

---

## v4.6.5: Settings in Wire Studio, and MCP sign-ins shared with the Wire CLI

**Released**: November 2026

**Settings.** [Wire Studio](../advanced/wire-studio) has one Settings page with three sections. **API keys** saves your Claude and OpenAI API keys in the macOS Keychain (on Linux and WSL, in `~/.wire/secrets.env`), never in the repository, and shows only the last four characters. You need neither key when Claude Code is installed and signed in: the Wire CLI then runs on your Claude Code sign-in. **MCP sign-ins** lists the engagement's MCP servers and, on **Check sign-ins**, whether a Wire CLI run can use each one. **This machine** shows what `wire doctor` reports and checks for a newer Wire CLI.

**One MCP sign-in.** For the MCP servers the Wire plugin includes (Atlassian, Context7, Coupler.io, Airbyte, Amplitude), a sign-in with `/mcp` in Claude Code now also works in [Wire CLI](../wire-cli/what-is-the-cli) runs. A server the plugin does not include, such as Notion, still needs its own sign-in.

**The + menu.** Besides Add Files to release, the `+` in the Wire CLI box adds or removes an MCP server for the engagement, checks the MCP servers a release needs, sets your persona, and lists or refreshes related repositories. The session makes each change, as if you had typed it.

**Fixes.** "Create a new release" now runs `/wire:new` (it ran onboarding before). `new`, `adopt`, `start` and `help` run without a release. When a step ends on a question with numbered options, the Wire CLI waits for your answer, and Studio shows the options as buttons. The + menu opens above the box when the conversation fills the page. A **Wire docs** link sits beside Settings in the menu.

---

## v4.6.4: the Wire CLI ships in the Claude Code plugin

**Released**: November 2026

**Nothing else to install.** The Claude Code plugin now carries the [Wire CLI](../wire-cli/what-is-the-cli) beside [Wire Studio](../advanced/wire-studio), with its list of Wire commands, so Studio's Wire CLI view works as soon as the plugin is installed. Before, the view said the CLI was not installed. The `wire-agent` download, needed only for OpenAI or local models, stays with the separate installer.

**Claude Code sign-in.** With Claude Code installed and no API key set, the Wire CLI (in Studio and in a terminal) runs its steps on Claude Code, on your own sign-in and plan limits, and the model list offers the Claude models, starting on Claude Opus 5.5. `ANTHROPIC_API_KEY` in `~/.wire/secrets.env` gives API billing as before; an OpenAI key on its own keeps the OpenAI default.

**Clear messages.** With no key and neither Claude Code nor the Wire CLI's agent installed, the Wire CLI view says what to install or set. A plugin from before this release says to update the plugin.

---

## v4.6.3: the Wire CLI in Wire Studio

**Released**: November 2026

**Wire CLI view (experimental, local mode).** [Wire Studio](../advanced/wire-studio) runs the [Wire CLI](../wire-cli/what-is-the-cli)'s session in the page. Open **Wire CLI** in the menu: it opens on one box, "What do you want to build today?", and after the first line the page becomes the console, with the output above and the box at the bottom. Conversations are kept in `.wire/local/sessions/` and can be resumed, renamed, exported as Markdown or deleted; the menu lists the last ten. The session writes the record exactly as a terminal session does; Studio relays.

**Model and suggested commands.** The box names the model the next command runs on, in light grey at its right, and lists the models the keys in `~/.wire/secrets.env` allow. A pick is kept with the conversation. With nothing configured and `ANTHROPIC_API_KEY` set, the Wire CLI's default (in the terminal too) is now Claude Opus 5.5, on Claude Code when it is installed; without that key it stays GPT-6.1 Sol. Under the opening box, five commands: the release's runnable commands in the order `next` takes them, then waiting reviews, then `status`, `next`, `plan`, `releases`, `help`. A click runs one.

**Add Files to release.** The `+` at the left of the box opens your computer's own file picker, then its save dialog, starting in the release's folder (macOS, or Linux with `zenity`). The file is copied only inside the repository, never into `.git/` and never onto a release's `status.md` or `execution_log.md`. This is the one place Studio writes to the repository.

**Layout.** A release selector at the top of the menu; **Console** opens the selected release's overview (the page listing releases is gone); a System, Light and Dark theme switcher; the Wire logo; the page name level with it; and links to these docs.

---

## v4.6.2: approved data model names win over the dbt naming convention

**Released**: November 2026

**Approved names stand (all runtimes).** When a release's data model specification is approved, `/wire:dbt-generate` and the three per-layer generate commands use the model and column names it gives, even where they do not follow the dbt naming convention, and list those names in the generate report. They no longer rename them or stop to ask. `/wire:dbt-validate` and the per-layer validates record a naming finding on such a name as accepted ("approved in the data model specification"), so it no longer sets status FAIL. Findings that are not about the name keep their severity. With the specification not yet approved, generate uses the convention's form and lists each difference for the data model review. A name the specification does not give follows the convention.

**What each step may write.** Every artifact in every release type now declares `owns:`, the folders a lane working it may write. The Wire CLI scopes each lane to them. The lists match the rule the CLI used before, so nothing changes in behaviour; the field is described in `wire/schemas/release-type-schema.md`, and a check refuses any list that would let a lane write `status.md`, `execution_log.md` or another release's folder.

**Wire CLI (experimental).** The `claude` harness was run live for the first time and now runs each step on the engagement repository's settings only, so your own Claude Code plugins and claude.ai connectors no longer load into Wire steps (`WIRE_CLAUDE_USER_SETTINGS=true` keeps them). The tiers eval suite has thirteen cases; results are in `wire/cli/EVALS.md`, and model routing is unchanged.

## v4.6.1: the Wire CLI streams, keeps a live panel, and carries the framework in its agent

**Released**: November 2026

**Replies stream.** In the Wire CLI's session, and for `wire <command>` and `wire exec` in a terminal, the reply appears as it is written, and each command, file edit and tool call shows as a dimmed line as it starts. On the `codex` harness the agent can ask you a question inside a turn, with numbered options, and carries on with your answer. Lanes in `wire run` are unchanged. `WIRE_STREAM=false` turns streaming off.

**A live panel.** The session keeps the bottom two rows of the terminal for the status line and what is happening: the running command and its time, the agent's last command or edit, each lane during `wire run` with the 30-minute stall flag, and the next action when idle. `WIRE_PANEL=false` turns it off.

**The framework travels in the agent.** The standalone `wire-agent` now carries the Wire specifications, command list, skills and lane agents, and installs them as its own `wire` plugin. `wire codex-install` no longer copies the plugin into the engagement repository; `--copy` keeps the old behaviour, and a copy left by 4.6.0 can be removed.

**Evals and routing.** A second eval suite, `wire eval tiers`, has harder cases for each workload tier. On its results, the Claude plugin's `mechanical` tier and the lane economy model move from Claude Haiku 4.5 to Claude Haiku 5.5, and OpenAI's GPT-6-Luna takes the CLI's mechanical work on the `codex` harness. Results are in `wire/cli/EVALS.md`.

**Smaller fixes.** OpenAI through the standalone agent no longer fails sign-in on the new streaming path. The Codex install's `AGENTS.md` no longer runs its session greeting in runs started by the CLI. The panel says "could not resolve the release" plainly for a broken `status.md`.

**For plugin users.** The model-routing change above is the only one: `/wire:migrate`, `/wire:utils-session-summary` and `/wire:help` run on Claude Haiku 5.5, and releases in economy mode dispatch eligible lanes on it.

## v4.6.0: the Wire CLI (experimental)

**Released**: November 2026

**What it is.** A second way to run Wire, as a terminal program called `wire` that does not need Claude Code. It owns the release loop in code: it reads `status.md`, works out what can run next with the same resolver Wire Studio uses, runs each step as a lane in its own git worktree, checks what the lane changed, merges clean work and writes the record. Each step runs through an agent harness: the standalone `wire-agent` (OpenAI's open-source Codex with Wire's changes) on OpenAI models, on Claude through an Anthropic API key, or on a local model through LM Studio or Ollama; or Claude Code. `wire` alone opens a session where plain English is direction, bare command names run Wire commands, and `/approve`, `/park` and `/rule` record the director's decisions. It is experimental: the Claude Code plugin remains the reference way to run Wire, and nothing changes for people who use only the plugin.

**What comes with it.** An installer (`curl`, or a Homebrew tap on the public `wire-plugin` repository) and the standalone agent for Macs (Apple silicon and Intel; Linux to follow). MCP servers chosen once per engagement (`wire mcp`) and passed to every run, plus Wire's own tools (`wire_status`, `wire_gate`, `wire_lint`, `dbt`). An operating-system sandbox for each lane on macOS, the warehouse spend ledger and cap, and one dbt build per project at a time. `wire eval`, a five-case suite to compare models before they are used. A Codex plugin target (`wire/dist/codex-plugin`) built with the other packages. A new docs section, **Wire CLI (experimental)**, covers installing, API connections, MCP servers, platforms and limitations, and a session walked through.

**Changes for plugin users.**
- The Wire mod's lane rules no longer refuse two cases they refused by mistake: an owned folder written with a trailing slash (`models/`), and a read of `status.md` with `2>/dev/null`.
- The gate script (`wire_gate.py`) reads the artifacts of a 3.x-format `status.md` from its body, as Studio does, instead of reading every artifact as not started.
- Wire Studio shows "Run in Wire CLI" beside "Run in Claude Code" when `wire` is installed.
- The plugin release keeps the Homebrew formula (`Formula/`) on `wire-plugin`.

**Evidence.** A concept run on a real engagement release with three harness and model combinations (`wire/cli/CONCEPT_RUN.md`), the fork decision (`wire/cli/FORK_DECISION.md`) and the roadmap record (`wire/cli/ROADMAP.md`). Tracked in [wire#408](https://github.com/rittmananalytics/wire/issues/408).

## v4.5.3: The Wire mod loads on Claude Code 2.1.287 again

**Released**: November 2026

**What went wrong.** A host running Claude Code 2.1.287 refused the 4.5.0 to 4.5.2 hooks module: its validator follows `$` only into functions declared in the hook's own file, and the mod's concern files took `$` across imports. On that host the mod did not load at all: no telemetry, no execution-log metrics, no release context, no enforcement. Claude Code 2.1.316 allows the cross-file layout, which is why local validation and CI passed. The CI pin bump in 4.5.0 was the wrong fix.

**The fix.** Every function that takes `$` now lives in `register.ts`; the concern files hold only pure logic. Behaviour is unchanged and the same 139 plugin tests pass. The mod check now fails on a `$` parameter outside `register.ts` and validates the module with Claude Code 2.1.287 as well as the current version. 2.1.287 is the minimum again, and `/wire:start` says so when the mod is not loaded.

**If you saw the error.** Update the plugin and the mod loads on the next session; nothing else needs doing. The hosted agents pick it up when their plugin pin moves.

## v4.5.2: Releases behind the plugin are upgraded through the real command

**Released**: November 2026

**`/wire:upgrade` is queued for you.** At session start, when a release's `wire_plugin_version` is older than the installed plugin or absent, the Wire mod now runs `/wire:upgrade --from-mod <release> ...` as the session's next turn. The command shows the `status.md` changes for each release and asks before writing, exactly as a typed run does; the mod itself never writes `status.md`. It queues once per repository per plugin version, so declining is remembered until the plugin changes; only in an interactive session (a headless run queues nothing); and never for a release another person holds with a live claim, which the note names instead. A version the mod cannot read on either side compares equal, so it never calls a release behind when it cannot tell. `upgrade.md` gains the `--from-mod` form: the folders after the flag, in order, one confirmation each, with the "which release" question skipped. Closes [wire#400](https://github.com/rittmananalytics/wire/issues/400).

**Studio reads the mod's new files correctly.** The mod writes session handoffs (`lanes/handoff-<session>.md`) and the warehouse spend ledger (`lanes/_spend.jsonl`) into the folder Studio reads lane state files from. A handoff would have shown as a lane, stalled after 30 minutes. Handoffs are now listed in their own card on the Lanes view, newest first, and the ledger is summed on the Overview beside the AI spend.

See [The Wire mod](../advanced/wire-mod) and [Wire Studio](../advanced/wire-studio).

## v4.5.1: Repositories upgrade themselves

**Released**: November 2026

**The safe upgrade steps run at session start.** Most engagement repositories never have `/wire:upgrade` run on them. The Wire mod now applies the two steps that need no judgment itself, every time a session starts in a Wire repository: it removes the 4.0 session-check hook from `.claude/settings.json` with its script (every other hook and setting stays), and extends an execution-log header that still has four or six columns to the nine-column shape, leaving every data row as it was. Both are idempotent, so a current repository sees nothing. When something changed, one note says what and asks for it to be committed with the next pull request. The same note names any release whose `wire_plugin_version` is older than the plugin, or absent, so you run `/wire:upgrade <release>` for it; that command changes `status.md` and asks first, which the mod never does. A log on a release another person holds with a live claim is left alone. Queuing the full command automatically is [wire#400](https://github.com/rittmananalytics/wire/issues/400).

See [The Wire mod](../advanced/wire-mod).

## v4.5.0: The Wire mod, releases 2 to 4

**Released**: November 2026

**Enforcement before a breach.** In orchestrated mode, on a release this session holds, the Wire mod refuses what the release director's lane rules forbid at the moment it is attempted: a lane writing `status.md` or `execution_log.md` (with the write tools, or Bash by redirect, `sed -i`, `tee` or `python3 -c`), a lane writing outside its `Owns:` trees (judged on the real path, so a symlink into the tree is allowed), a lane spawning a sub-agent, a fifth lane under `lanes_max: 4`, a warehouse call or dbt build under `warehouse_spend: none`, two lanes building one project at once, and a gated command whose blocking precondition is unmet. Each refusal names the rule and what to do instead. A lane brief lacking `Owns:`, `State file:` or `Resume:` is refused naming the line. Every warehouse call from a lane is recorded in `lanes/_spend.jsonl`; past `cap:<amount>` a parked decision is raised and the next call is refused. Manual mode, an unclaimed release and Gemini CLI never see a refusal.

**Release context without a command.** The status line shows the active release by `/wire:start`'s resolution order (two live releases show "say which", never a guess). The system prompt gains one session-scoped section: the release's parked decisions and their questions, the last ten rulings, the business-rules register by domain with any assumed rule past its confirm-by date, iterations in flight, the claim and the next command. The next command is suggested in the empty prompt box. The context percentage joins the status line, with one toast at 85 percent. The session-check hook and the status-line script are superseded.

**Lint on write.** `lint_conventions.py` runs on every write to a dbt, LookML, Cube, dbt Charts or Airflow file and hands the findings back in the same turn. The skills keep their own call for files written another way.

**The commands band and rule 7.** A band above the prompt lists the Wire commands the session ran, in full, with result, tokens and cost, and the steps the precondition gate stopped as `Not run:` rows. `/wire-ran` prints the same. A reply that ran Wire commands without a `Ran:` line naming each in full is flagged, and the miss is measurable in telemetry.

**Review and session commands with no model turn.** `/wire-approve` appends a typed review event to the artifact (`--final` sets `review: approved`); `/wire-park` appends a parked decision. A lane silent for 30 minutes raises one stall note. Compaction uses Wire's handoff template; `/wire-handoff` writes the summary to the release's `lanes/` folder through one forked request. The drift watch is opt-in.

**Tests.** 125 plugin tests across eleven files (`claude plugin test`), a contract check that every state key, option and gated command matches the types, the manifest and the specs, and a test of the new `wire_gate.py`, the deterministic front on Studio's runnable-set resolver that the hard gate and the next-action suggestion read.

See [The Wire mod](../advanced/wire-mod).

## v4.4.7: Data app push after a publish

**Released**: November 2026

**A push after a publish was refused.** Google's publisher writes a blank ` *` separator line into the app's header before its tags. `data_app_toolkit.py push` compared the toolkit copy with the last push after removing the tag lines but not that separator, so every push after a first publish was refused as an edit made in the toolkit, and a re-publish ran on the previous copy. The separator is now removed with the tags; the stand-in publisher in the test fixture writes the header the way the real one does, and the test covers a push after a publish.

**The worked example carries the Wire logo.** The tutorial app has the wordmark inline as SVG in the hero band (a tile cannot load images from another host), and the four screenshots are refreshed.

## v4.4.6: Looker Data Apps (experimental)

**Released**: November 2026

**A new artifact, `data_app`.** A Looker Data App is an interactive page on the Looker semantic layer: one JavaScript file in Google's Lit runtime, published into Looker as a dashboard with a single extension tile, every widget querying a LookML explore as the viewer. Wire builds one from the same design chain as a dashboard. `/wire:data_app-generate` reads the visualization catalog, the dashboard spec and the mockup, reads the explore's fields once, plans one widget per catalog row through a fixed table with stable ids and resolved fields (what cannot be mapped or resolved is listed, never guessed), writes the app following Google's own authoring skill, lints it, runs Google's verification and starts the local preview. `/wire:data_app-validate` runs twelve checks, with Google's verify among them; a toolkit that is not installed makes it `unverified`, which is a fail. `/wire:data_app-review` records the decision. `/wire:data_app-publish` shows the target and the exact command, asks, runs Google's publisher and brings the dashboard id back into the source; a lane, the orchestrator or autopilot is refused. Optional in `full_platform`, `dbt_development`, `dashboard_first` and `dashboard_extension`, gated as `dashboards` is. Looker only; `bi_tool: omni` stops.

**Rules checked by script.** Sixteen rules in `conventions/data_apps.yml`, checked by `lint_conventions.py --domain data_apps`: Google's tile sandbox rules (no inline handlers, no storage, no `window.open`, no second import, no outbound network) and Wire's own (a header, the runtime import, no literal rows on a widget, no credential in the file, unique widget ids). A client extends or switches off a rule in `.wire/conventions/data_apps.yml` with `extends: wire`.

**Google's toolkit, pinned, never vendored.** `data_app_toolkit.py` checks the installed toolkit against `wire/data_apps/pinned_toolkit_version.txt` (1.2.0), reports its config by key name with the secrets masked, copies the app between the client repo and the toolkit (refusing to overwrite a copy edited there), runs `verify-app.py` and wraps `publish-data-app.py` in a plan and a confirmed run. The source of truth is the client repo.

**Run live before release.** The artifact was run end to end on Rittman Analytics' own Looker instance: a three-tab Web Traffic app with KPI cards floating over a hero band, a metric switcher, a slider, a search box, a detail drawer, a gauge, a treemap and a heat-mapped scorecard, verified by Google's tool and published. The run found three defects the unit tests could not, and each is now a rule in the skill or a fix in the code. The experimental marker stays until the artifact has run on a client estate.

**The mockup spec has four fixed interaction lines.** `mockups-generate` now writes tabs, cross-filter, drill and presentation as four lines the data app generator reads.

See [Looker Data Apps](../advanced/data-apps) and [Tutorial: A Looker Data App](../tutorials/looker-data-app).

## v4.4.5: Airflow support, and lookups across related repositories

**Released**: October 2026

**Airflow rules checked by script.** `lint_conventions.py --domain airflow` checks DAG code against a new Airflow rule set: no project or bucket names written into Python, every mapped task capped, DAG arguments kept out of `default_args`, no `Variable.get()` or network calls at module level, a fixed `start_date`, sensors that do not hold a worker slot for hours, and no imports removed in Airflow 3. Run it on a whole repository to list what to fix in existing code; findings there are warnings. On a pull request, `--changed-from` holds the changed files to each rule's severity.

**Client rules on top of Wire's.** A rule file in `.wire/conventions/<domain>.yml` can now say `extends: wire`. Wire's rules still apply, the client's are added, and a Wire rule can be switched off with a reason. This works for dbt, LookML, Cube and dbtcharts as well as Airflow. A client file without `extends` still replaces Wire's, as before.

**An Airflow and Cloud Composer skill.** Wire writes and changes DAGs to the rules, deploys changed files to dev, checks that Airflow synced and parsed them before a run is triggered, and reads run and task outcomes through Cloud Logging, for teams that cannot run the Airflow command line. Every environment value comes from the client's `.wire/engagement/airflow_environments.yml`. `/wire:adopt` proposes that file from the repository's CI files.

**Safe deploys to dev.** `/wire:utils-dev-deploy` copies a branch's changed files to dev one at a time, after a check that refuses staging, prod, protected paths and protected DAGs. If any file is refused, nothing is copied. It never syncs a folder and never deletes.

**Tested in dev.** `/wire:utils-dev-test-evidence` says, per changed file, whether the dev copy is the pull request's version, whether it parsed, and whether a run after the upload succeeded with every mapped task. The verdict (`yes`, `partially` or `no`) goes in the pull request body.

**Review rules.** Pull requests from `/wire:work` list rule findings as fixed, justified or acknowledged, never blocking, and carry a requirements table per ticket. The client's PR template, tracker and review mode come from `.wire/engagement/review_profile.yml`.

**Airflow in pipeline and ticket work.** `pipeline_tool: airflow` covers building and changing ingestion DAGs in an existing estate, and the orchestration specs have an existing-estate mode. A ticket for a new `ingestion` slice maps to `/wire:pipeline-generate`, plus `/wire:orchestration-generate` when it changes a schedule.

**Related repositories.** An engagement can list the client's other repositories in `related_repos:` in `context.md`, and `/wire:utils-repos` looks up code in them, read only, citing each hit as `<id>@<short commit>:<path>`. A session in the dbt repository can find the DAG that loads a source, and the other way round. Wire uses each person's own clone or git access, never stores a credential, and never writes to a related repository. Lookups run only when asked, or when `/wire:work` offers one for a repository set to `lookup: offer`. `/wire:new` and `/wire:adopt` now git-ignore `.wire/local/`.

See [Airflow](../advanced/airflow), [Convention rules](../advanced/convention-rules), [Review profile](../advanced/review-profile) and [Related Repos](../advanced/related-repos).

## v4.4.4: Duplicate keys in status.md are caught

**Released**: October 2026

**Duplicate keys stop the command.** When a key appears twice in the same block of `status.md` (two `reviewed_date` lines under one artifact, say), YAML keeps only the last copy and gives no error, so an older value could quietly replace a newer one. Every command that runs the precondition gate now checks the file first. It stops on a duplicate key or a file that does not parse, lists the lines, and points to `/wire:status-sync`. No override or ruling gets past it.

**Status sync repairs them.** `/wire:status-sync` deals with duplicates and parse errors before any other drift. For each duplicate it shows both values, with the log rows and the date each line was written, proposes which to keep and asks.

**Keys are updated in place.** Commands update an existing key rather than adding a second copy, keep earlier values in a `prior_<key>` field or the execution log, and check the file after writing it.

**Director mode.** The orchestration agent checks the file before it hands out any work, so you are asked once. A lane that finds a duplicate reports blocked and leaves the fix to the orchestration agent.

**Wire Studio and the ticket script.** Studio shows a duplicate as an error on the release, with the lines, instead of showing the last value. `ticket_delivery.py` prints a warning.

**A check for your own CI.** `python3 <wire plugin>/scripts/status_file.py check .` lists every duplicate key and parse error in a repository's status files and ticket records, and exits 1 when it finds any. Add it to CI or a pre-commit hook to stop duplicates at the pull request.

## v4.4.3: Review gates enforced on ticket-built releases, one time zone in the log, and data model design checks

**Released**: October 2026

**Review gates on releases built from tickets.** A step that depends on another step's review now waits until that review is approved. Before, a merged ticket counted as done even when its review had not run, so a data model could be built on requirements nobody had reviewed. Every dependency now checks the action and outcome it names (for example `requirements.review` approved), from the ticket's results or the release status.

**One time zone in the execution log.** New rows are written in UTC with a `Z` suffix (`2026-10-17 14:05Z`). Older rows without a zone stay valid and are read as zone unknown, never converted by guesswork. The order check allows for an unknown zone, and roll-ups never write a time earlier than the last UTC row.

**Review results recorded from a pull request say so.** When a merged, approved pull request stands as an artifact's review, the log row names the approver and the pull request (`recorded from PR #12 approved by ...`), and `status.md` records `reviewed_by`, the date and the pull request link. With no approving review, the review is reported as still owed.

**Data model design checks.** A new guide, [Conceptual model design](../guides/conceptual-model-design), sets out how to decide which warehouse tables to build. `data_model-validate` now checks that every new dimension and fact maps to exactly one entity in the conceptual model, and that every new extended aggregate (`_xa`) records why it exists. Before drafting, `conceptual_model-generate` asks the business questions the model must answer, and `data_model-generate` confirms the grain of each fact rather than assuming it from source tables. The dbt development skill gains a checklist to run before adding a warehouse model.

**Hosted agents (Rittman Analytics only).** The hosted agents now run Wire 4.4.3 (hosted agents 1.1.0), with the review gate and the record rules above. Their own release history is at [Hosted agents release history](../hosted-agents/release-history).

**Two new guides.** [Session discipline](../guides/session-discipline) (one task per session, what Wire keeps between sessions, when to hand over) and [Advisory discovery](../guides/advisory-discovery) (running advisory engagements on the discovery release type).

**Registry path check.** A new test fails when a data model registry path written in the specs or docs matches no file, so a registry restructure cannot silently empty a comparison again.

## v4.4.2: One unit test rule, lane models from the routing file, and hosted agents memory, ticket templates and release view

**Released**: October 2026

**One unit test rule.** Which dbt models need unit tests is now stated once, in the dbt development skill's testing reference, and the other skills point to it: recommended on staging models with non-trivial logic, required on integration models with business logic (entity resolution, matching, deduplication, merging sources, derived flags) and on every warehouse dimension and fact with business logic. The data quality gap scan covers every layer, and validate fails on a missing required unit test in any layer.

**Lane models come from the routing file.** The specialist subagents (lanes) no longer carry a fixed model. `wire/model-routing.yaml` is the only place models are set; it now names the economy model (`lane_economy`) and ships in the plugin. A lane runs on its command's tier model, else the economy model when economy mode is on and the command produces nothing the client sees, else the session default. See [Model routing](../advanced/model-routing).

**Ticket import and Wire Studio.** `/wire:tickets-import` reads a ticket's stated kind and Wire steps when the ticket carries them; other tickets work as before. Wire Studio gains a read-only hosted mode that loads a release from a GitHub repository and branch.

**Hosted agents (Rittman Analytics only).** The delivery manager writes every ticket from a template with goal, scope, decisions needed from a person and testable acceptance criteria. Agents keep a memory per project and per agent, with every write checked. The agents console shows each project's release, as Wire Studio does. Pod and project settings can be changed only on the console. See [Hosted agents](../hosted-agents/overview).

## v4.4.1: Governance kinds for reviews and skipped steps, and hosted agents fixes

**Released**: October 2026

**Governance templates.** Two decision kinds are added: `artifact_review`, the review of a generated Wire artifact in QA (the engagement lead under the light template, a person under the strict one), and `precondition_override`, a request to skip a required Wire step, which is refused unless a person allowed it. Templates can now list kick-off questions (`settings.kickoff_questions`) and say which decision wins when work is two kinds at once (`precedence`). The schema and validator cover both. See [Governance](../hosted-agents/governance).

**Hosted agents (Rittman Analytics only).** The delivery manager now checks every hour that each ticket has a role, assigns ready work by role and free capacity, and starts it. Required Wire steps are planned in order and never skipped without a person's say-so; reviews go through QA; the delivery manager rolls each merged ticket into the release record, including standing decisions, so Wire Studio shows them. A ticket blocked on a person now asks that person. Standing decisions are written only through the console, by the engagement lead or delivery manager. The hosted agents section gains a Platform architecture page and the diagrams and screenshots from the overview deck; the separate Diagrams page is removed. See [Hosted agents](../hosted-agents/overview).

## v4.4.0: Governance templates and hosted agents documentation

**Released**: October 2026

**Governance templates.** The process registry has a fourth entry type alongside release types, command specs and conventions. A governance template says, for each of 17 kinds of decision met on a delivery project, who takes it: the delivery manager, the engagement lead or a person. Two ship: lightly governed, where the engagement lead decides all but the most significant decisions, and strictly governed, where a person decides everything except routine, non-destructive choices. Five kinds are a person's in every template: scope changes, security and access, client data, production changes and merging code into the default branch. Templates are synced into Wire like the other registry content and checked by a validator that enforces those five. See [Governance](../hosted-agents/governance).

**Hosted agents documentation (Rittman Analytics only).** A new section of the technical reference describes the hosted agents Rittman Analytics runs on its own engagements: pods and roles, the delivery process with a swim-lane diagram of who does each step and takes each decision, governance, sprints and the backlog, and how the agents use Jira and Slack. Hosted agents are not part of the plugin or extension and cannot be run outside Rittman Analytics; the section explains how they work for clients and consultants on those engagements. See [Hosted agents](../hosted-agents/overview).

**Registry sync.** `sync-process-registry.sh` mirrors the registry's `governance/` folder as an optional fourth directory, covered by the same pinned commit and content hash as the other three.

---

## v4.3.1: Personas

**Released**: October 2026

**Commands that know your role.** Every Wire command used to show the same thing to everyone, but a delivery manager and an analytics engineer need different things from the same command. A persona is the role you play on an engagement: delivery manager, analytics engineer, data engineer or engagement lead. A command with a variant for your role shows what that role needs, and every other command is unchanged. A persona changes what a command shows, never what it writes, and with none set Wire behaves as before.

**Setting yours.** `/wire:persona set delivery-manager` records your role in the engagement's team roster, `.wire/engagement/team.yml`, which is committed with the record and matched on your git email. Your persona therefore follows you to any clone on any machine, each person on the engagement has their own, and the same person can hold a different role on another engagement. `--local` sets one for a single clone, and `--as <persona>` on a command gives a role's view for one run.

**A delivery manager's status report.** The first variant is `/wire:status` for a delivery manager, built from a worked example on a live engagement. It opens with a summary table of tickets, points, sprint, schedule, blockers and the steps that need you, each marked Green, Amber or Red with a reason, then lists the work slices, the artifacts not yet ready, the open questions you can answer and the steps waiting on you, naming who each one waits on. Wire works out the release from your branch, including the release branch a ticket branch was cut from, and asks when it cannot tell. See [Personas](../advanced/personas).

---

## v4.3.0: Internal tooling

**Released**: October 2026

**No change to the plugin.** This release adds internal Rittman Analytics tooling. The plugin's commands, skills and release types are unchanged; only the version number moves.

---

## v4.2.6: Progress inside each ticket in Wire Studio

**Released**: October 2026

**Optional steps in scope.** Some release types have optional steps, such as business rules and the semantic layer. Wire Studio showed an optional step as not applicable unless the release profile switched it on, even when the step was already generated or tickets covered it. On a release built from tickets, this made the release type look like a poor fit for the work. An optional step is now in scope when you ask for it, when the record shows progress on it, or when a ticket covers it. The rule is in the runnable set, so `/wire:start`, `/wire:delegate` and the release-director skill give the same answer as Studio.

**Progress inside each ticket.** Studio's Tickets page now shows, for each ticket, a grid of its Wire steps with generate, validate and review, each marked recorded, found but not recorded, or not done. It also lists the files the ticket's branch changed, grouped by kind, each opening in Studio, and the ticket's activity. On the overview, each step shows how many slices are done and in progress. `#/r/<release>/tickets/<ticket>` opens one ticket.

**Results found but not recorded.** Work done by a direct edit, or before a release was built from tickets, left no result in the ticket record, so Studio and the status table could not see it. The new `ticket_delivery.py progress` command reads a ticket's log rows and changed files and lists the results its record does not hold. `/wire:status-sync` proposes them, with their evidence, and writes them only on confirmation. Ticket records now hold one result per action (`dbt: {generate: complete, validate: pass}`); the short form still reads. `/wire:work` records a result for a step done by direct edit too, and records the ticket's branch.

---

## v4.2.5: Metabase, Looker Studio and Omni to Looker

**Released**: October 2026

**Metabase to Looker (experimental).** The BI Tool Migration release type has a fourth pair, `metabase_to_looker`. Wire takes a snapshot of a Metabase instance through its API, with an API key, and converts it to LookML. Views are typed and keyed from Metabase's table metadata, and joins come from its foreign keys. Questions built in the query builder become dashboard elements with their filters, sorts and date windows, and saved metrics become measures that keep their filters. Native SQL questions and saved models become views on their SQL, and simple single-table SQL is also lifted onto the table's view as a proposal. Dashboards keep their grid, with one LookML dashboard per tab and their filters wired with `listen`.

**Looker Studio to Looker (experimental).** A fifth pair, `looker_studio_to_looker`, uses the Looker Studio capture, audit and metric catalogue of the Omni pair, then converts each report to LookML. BigQuery tables and custom SQL become views, calculated fields become BigQuery SQL, and charts on Looker Studio's Looker connector point at the existing explores. Each page becomes a LookML dashboard, and the date range and filter controls become dashboard filters.

**Omni to Looker (experimental).** An eighth pair, `omni_to_looker`, added to 4.2.5 after its first release. Wire takes a snapshot of an Omni shared model and its dashboards through the Omni CLI, read only, and converts it to LookML. Omni views keep their table or SQL, topics become explores with joins from Omni's relationships, and time fields become dimension groups. Omni's model files carry no column types, so the snapshot reads them from the warehouse's `INFORMATION_SCHEMA` through Omni. Each dashboard keeps its grid, its tile filters and simple table calculations, with its controls wired as dashboard filters with `listen`. Mustache templating, workbook-only fields, field-selection controls and SQL tiles are listed for a person. On Rittman Analytics' own Omni model, three dashboards were deployed to Looker and all 39 tiles matched Omni.

**Tested on live content.** Both pairs ran end to end into a Looker instance. Metabase: four BigQuery questions, two in native SQL and two built in the query builder, all matching. Looker Studio: two reports, with every converted chart matching except one, which differs only in the current month because its range ends today. The runs found faults in the shared Looker Studio scripts, now fixed for the Omni pair too. The extractor missed custom SQL and did not read the Looker connector's model and explore. The chart recordings treated Record Count as a key column.

**Shared changes.** The parity comparator can compare a date key at a declared grain, because tools print a month differently. Lint fails on a field defined twice, which Looker's validator would reject. The BI Tool Migration page has a new Migrating to Looker section with architecture diagrams, and a new tutorial follows one terminal session that moves Tableau, Metabase and Looker Studio reports to Looker.

---

## v4.2.4: Tableau as a BI migration source

**Released**: October 2026

**Tableau to Looker (experimental).** The BI Tool Migration release type has a third pair, `tableau_to_looker`. Wire takes a snapshot of a Tableau Cloud or Server site through the REST API (or reads a folder of Desktop workbooks), classifies every construct, and converts the supported part to LookML: views, explores with joins, row-level calculations translated to SQL for BigQuery or Snowflake, parameters, groups, bins, and LookML dashboards. Sheets on no dashboard become one-tile dashboards. Duplicate data sources are grouped by fingerprint so they become one explore. LOD expressions, table calculations, sets, blends and extracts are listed for a person, never translated.

**Parity.** Each Tableau sheet's rows come from Query View Data and are compared with the Looker tile through the standard comparator, which now reads displayed values such as `$3,338`.

**Tested on a live site.** The pair ran end to end once on a Tableau Cloud trial site: a BigQuery sheet was converted, deployed to Looker as its own model and matched row for row. The runs found fourteen faults that the hand-written fixtures had missed; each is fixed and tested. It has not yet run on a client estate.

**Tool-neutral record.** The Tableau scripts write a tool-neutral intermediate record (`wire/schemas/bi_ir-schema.md`) that later pairs are expected to share. The Looker to Omni pair is unchanged. The full list of limitations is in [Tutorial: Tableau to Looker](../tutorials/tableau-to-looker#limitations).

---

## v4.2.3: Looker Studio source marked experimental

**Released**: October 2026

**Experimental.** The Looker Studio to Omni pair added in 4.2.2 is now marked experimental wherever it appears: when it is offered at release creation, in its profile name and command descriptions, at the start of each of its commands, in its pair files and in the docs. It reads undocumented Looker Studio endpoints and has not yet been run end to end into Omni on a client estate.

---

## v4.2.2: Looker Studio as a BI migration source

**Released**: October 2026

**Looker Studio to Omni (experimental).** The BI Tool Migration release type has a second pair, `looker_studio_to_omni`. Looker Studio has no API for report definitions, so Wire reads them from the editor in a Chrome window signed in as the consultant: pages, layout, components, data sources, calculated fields, blends and filters. It navigates only and changes nothing. It also records the values each chart showed, which become the expected results for parity on every connector, including Funnel.io, GA4 and Sheets, and reads BigQuery job history for the SQL and usage of BigQuery charts where access allows.

**Metric catalogue.** Looker Studio reports often define the same metric several ways. A new metric catalogue step groups every calculated field by name, marks copies, aliases and conflicts, flags charts that add up per-row ratios, and asks the client to rule on one definition per metric before the Omni model is built.

**Model route.** For this pair the plan decides, per subject area, whether the Omni model maps onto existing warehouse tables or needs a linked dbt release first. Data with no warehouse copy becomes a pipeline task in the plan.

**Limitations.** The capture uses undocumented Looker Studio endpoints, needs an interactive Google sign-in and recorded client consent, and Edit access on each data source for its formulas. The full list is in [Tutorial: Looker Studio to Omni](../tutorials/looker-studio-to-omni#limitations).

---

## v4.2.1: Wire Studio shows releases built from tickets

**Released**: October 2026

**Tickets view.** For a release built from tickets, Wire Studio shows one row per slice with each step's state and covering tickets, every ticket with whether it can start or what it waits on, and the tracker's missing "blocked by" links, with a `/wire:work` directive per ticket. The overview shows tickets closed and tickets that can start, and merged tickets waiting to be rolled up appear in the decision inbox. Studio uses the same script as the Wire session, so the answers match.

**Docs.** The Working a Ticket chapter now walks through a whole release built from tickets, from setting it up from the tracker to the roll-up after each merge.

---

## v4.2.0: releases built from tickets

**Released**: October 2026

**Tickets as slices of a release.** A release can now be set up from its Linear or Jira tickets with `/wire:tickets-import`. Wire proposes, for each ticket, the part of the release it covers and the Wire steps it covers, and writes the ticket map once the lead consultant confirms. The release status then shows one row per slice, and what can start next is worked out per slice, with missing tracker "blocked by" links reported.

**One record per ticket.** `/wire:work` accepts a ticket that builds a new table when the table is in the ticket map, runs each command with `--slice`, and on the ticket branch writes only the ticket's own record and log. When the pull request merges, `/wire:status-sync` adds the ticket's work to the release record. Ticket branches no longer clash on the record files.

**Modality optional.** Where the design is in Modality, Wire reads the physical model as the table design and lists gaps against its naming rules. Without Modality, Wire proposes slices from ticket text and designs each table one slice at a time.

---

## v4.1.2: dbt development reference adopted for new and changed code

**Released**: October 2026

**New dbt conventions, nothing renamed.** Wire now follows the team's dbt development reference (version 0.0.1) when it writes and checks dbt code: plural staging names, entity-prefixed columns such as `user_is_active`, base models, snapshots, macros, complete source declarations, a `Grain:` line on every model, every column documented, unit suffixes, and `_xa` as extended aggregate. The new rules apply to models added or changed on the branch only. Wire never renames or moves an existing model, column, seed or snapshot, and `/wire:dbt-validate` still accepts the older forms.

**Held back.** Natural keys are not lowercased, and `dbt_utils.at_least_one` is added alongside `not_null`, not in place of it.

**Checker fixes.** `lint_conventions.py` gains `--changed-from` and `--new-project`, and its filename, boolean, timestamp and date checks are fixed.

---

## v4.1.1: client names removed from published material

**Released**: October 2026

**Made-up names in examples.** The worked example now follows a made-up client, Northfield Sixth Form College, and example paths and skill references that named clients now use made-up names. No command behaves differently.

---

## v4.1.0 — Wire Studio returns, and the Wire mod measures every command

**Released**: October 2026

- **Wire Studio 4.x**: a local console for the release director: release overview with the runnable set and AI spend recorded, decision inbox, lanes, rulings and record, document preview. It never writes the release record; **Run in Claude Code** opens a session with the directive typed. See [Wire Studio](../advanced/wire-studio).
- **The Wire mod**: telemetry and execution-log metrics as Claude Code function hooks. `invoked_by` now comes from the event that ran the command (`typed`, `orchestrator`, `lane`, `autopilot`, `studio`), metrics are attributed per model request and filled when the command's turn ends, `/wire-usage` lists the session's runs, and `/wire-studio start|restart|stop|status` runs Wire Studio for the current repository. See [Telemetry and metrics](../advanced/wire-mod).
- **Third-party licence notices** ship in every package.
- **Fixed**: five bundled MCP servers (Atlassian, Fathom, Context7, Coupler.io, Airbyte) that Claude Code silently dropped because of an unrecognised transport type now load.
- **Requires** Claude Code 2.1.287 or later for the mod.

---

## v4.0.0 — The release director model, precondition gate, process/data-model registries, Autopilot rewrite

**Released**: September 2026

Wire's release types are process definitions — an ordered graph of artifacts, each depending on specific ones before it. Until now that graph existed only as prose: a spec might say "requires `data_model` to be approved," but nothing shared actually checked it, and nothing stopped a step being skipped or a status file being hand-edited around a gate.

This release turns that graph into data — a `wire/release-types/<type>.yaml` per release type, with real `depends_on`/`sequence` edges — and builds two things on top of it that weren't possible before: a shared gate that enforces the graph deterministically, and an Autopilot that reads the same graph instead of maintaining its own copy of it. Because the graph now has real behavioral consequences, it also moves to a private, branch-protected repo instead of living inside this one.

**The precondition gate makes phase discipline enforceable instead of advisory.** Every `-generate`/`-validate`/`-review` command now auto-delegates to a shared `precondition_gate` utility before doing anything else. It resolves the command's declared preconditions — a static list, or a `dynamic` sentinel for the handful of artifacts whose correct precondition genuinely varies by release type — and **blocks by default** if they're unmet. An override is still possible, but only explicitly: it requires a real name and reason, both recorded in `status.md` and `execution_log.md`. See [Core Concepts: The precondition gate](../getting-started/core-concepts#the-precondition-gate).

**Release-type sequencing and command specs move to a private, branch-protected `wire-process-registry`.** `wire/release-types/*.yaml` and `wire/specs/**/*.md` are now a synced, pinned mirror rather than edited in place — one required approval, admin enforcement on, never fetched live. This is the same content the precondition gate and Autopilot both read at runtime, so getting it wrong now breaks an actual engagement rather than a doc. See [The Process and Data Model Registries](../advanced/registries).

**Autopilot no longer maintains a shadow copy of Wire's process.** It resolves artifact execution order dynamically from each release type's YAML instead of ~700 lines of hardcoded sequences (which, among other things, had silently omitted the `orchestration` artifact from `full_platform` entirely), and now runs the real `/wire:*` commands rather than a parallel implementation of their logic. Self-Review Mode reads each artifact's real review spec and decides from its own stated criteria. See [Wire Autopilot](../advanced/autopilot) — substantially rewritten for this release.

**An optional, automatic canonical data model registry.** `wire-data-model-registry` is a private library of canonical entity/schema definitions and worked-example dbt SQL for six industry verticals plus cross-vertical patterns. `data_model-generate` detects it automatically — no opt-in flag — infers a plausible vertical match from the requirements already gathered, and proposes it as a starting baseline (never auto-adopted); `data_model-validate` compares against an accepted match advisorily. Because `wire-plugin`/`wire-extension` are public repos, this content is deliberately never bundled into either package — RA staff get personal-machine access via new `/wire:utils-data-model-registry-setup`, gated by their own GitHub access rather than anything Wire ships.

**`pipeline_only`, `dashboard_extension`, and `enablement` gain formal process definitions.** These release types were previously documented conceptually without a machine-readable `wire/release-types/*.yaml` backing them — the precondition gate and Autopilot's order resolution now work correctly for all twelve release types.

**Packaging fix**: `wire/release-types/*.yaml` is now actually bundled into the distributable plugin and extension — it previously wasn't, so the precondition gate and Autopilot's order resolution silently only worked inside the Wire source repo, never for a real installed-plugin engagement.

**Two fixes to the data model registry, found via an Autopilot dry run on an RA staff member's own machine.** First: the registry was only ever checked for, never fetched — so even a consultant with genuine GitHub access got it silently skipped forever unless they'd separately run `/wire:utils-data-model-registry-setup` manually first. `/wire:new` and Autopilot now attempt the clone automatically and silently, once per machine, only for release types that actually use `data_model`. Second: with no dedicated `saas` vertical in the registry, a SaaS client previously got no proposal at all. `data_model-generate` now proposes an explicitly-labeled **adjacent** vertical match when no confident one exists, and checks cross-vertical patterns independently of any vertical match.

**Omni community patterns folded into the framework.** Three additions sourced from Omni's community Patterns category: `bi_pairs/looker_to_omni/omni_patterns.md` gives the migration agent documented Omni idioms for the constructs the converter refuses (Mustache replacements for common Liquid uses, filtered-measure and control patterns for parameter-driven tiles, merged-results alternatives, navigation and theme recipes); `wire/skills/omni/patterns.md` adds the tool-agnostic authoring cookbook (table-calc idioms, LoD cohorting, per-dialect date spines, sessionization, multi-tenant and EAV patterns); and a new `specs/utils/omni_ai_quality.md` enablement workflow tunes the model's AI surface and gates it against 10 to 20 real user questions with a deterministic verdict, run by `training-generate` on Omni engagements and tested in `wire/tests/utils/`. `omni-target-setup` also derives a dashboard theme JSON from the client brand at setup.

**Workload model routing, stage 1.** Commands are tagged with a workload tier (`mechanical`, `templated-generation`, `judgment`, `planning`) in their spec frontmatter, and the build stamps each tier's model into the generated Claude Code command — mechanical work (help, session summaries, layout migration) runs on Haiku, planning work (`/wire:new`, `/wire:autopilot`, `/wire:adopt`, sprint planning) on the top tier, everything else on the session model as before. The tag→model map is one file, `wire/model-routing.yaml`; Tier 0 lint enforces the vocabulary and a dedicated test verifies the chain through to the shipped commands. Claude Code only — Gemini CLI has no per-command model field. Distinct from the director budget's `model_tier: economy` lane override. See [Model routing](../advanced/model-routing).

**Per-command run metrics in the execution log.** Every `execution_log.md` row now carries three more columns: `Duration`, `Tokens`, and `Cost (USD)`. Duration is measured by the command itself (`date +%s` at start and finish). Token count and estimated cost are backfilled by a new plugin `Stop` hook (`hooks/wire-metrics.sh`) that reads the measured usage from the Claude Code session transcript after each turn — the model never writes an estimated figure, so a cell is either a measured value or `n/a`. Cost is priced from a built-in per-model table; an unrecognised model gets tokens but no cost. On Gemini CLI, which has no hook mechanism, duration is still recorded and the two metric cells stay `n/a`. Logs created before this change keep their shorter rows unchanged; the header gains the new columns on the next write. Opt out with `WIRE_METRICS=false`. See [Core Concepts: The execution log](../getting-started/core-concepts#the-execution-log).

**Detailed execution tracing, opt-in.** `execution_log.md`'s one-row-per-command, 120-character-capped summary can't show what happened *inside* a command. Setting `WIRE_TRACE=true` now makes every command write a step-by-step trace with unlimited-length detail to `.wire/releases/<release>/trace.jsonl` — off by default, local-only, injected once at build time into all ~260 commands via the same mechanism Telemetry already used. See [Detailed Execution Tracing](../advanced/tracing).

**Fathom Call Sync, automatic by default, safeguarded against internal engagements.** Generalises a previously per-client, hand-maintained script (raw Fathom REST API, a hardcoded email domain) into a proper Wire feature, using the Fathom MCP server instead. `/wire:new` now asks for the client's email domain as a normal part of engagement setup — giving one turns sync on automatically (derived, not a separate opt-in question); leaving it blank keeps it off, with no free-text fallback to a name-based search. A new `fathom-sync` skill (Claude Code only) activates once per session and pulls any new call transcripts for the engagement's client into `.wire/engagement/calls/`, with a genuine analytical findings write-up per call. **Refuses to enable itself for internal RA engagements** — if the domain resolves to `rittmananalytics.com` or the client name is self-referential, sync stays off, checked at setup and on every subsequent run — since RA's own domain matches every meeting RA has and would otherwise pull unrelated, possibly confidential internal meetings into the repo. `/wire:utils-fathom-sync` provides the same logic as a manual command for backfills or Gemini CLI users. See [Fathom Call Sync](../advanced/fathom-sync).

**A third data model registry coverage gap, found by re-testing the fix rather than trusting it.** A follow-up dry run confirmed the adjacent/cross-vertical matching works, but found the auto-clone-attempt — already correct in `/wire:new` and Autopilot — missing from `/wire:release-spawn`, the standard command for creating downstream delivery releases from an approved discovery brief. Since discovery releases never use `data_model` themselves, this path had no equivalent check, and a consultant working discovery-to-delivery manually (not through Autopilot) got the same silent-skip the original bug caused. Now fixed identically to the other two entry points.

**Cross-vertical pattern matching gets the same confident/adjacent tiering verticals already had.** `data_model-generate` Step 3 was rejecting a cross-vertical schema whenever its own description named a specific originating context — `crm_identity_resolution`'s YAML frames it as reconciling contacts "for a consultancy's or agency's own CRM operations," which read as a disqualifier for any client that isn't literally an agency. A real dry run for a B2B SaaS client with a genuine multi-CRM contact-mismatch problem declined it on exactly that basis, even though the underlying technique — union multiple CRM sources, resolve identity by email/domain match — doesn't care what kind of business is running it. Step 3 now asks the same question Step 2 already asks for verticals: is the entity shape and technique still structurally the same problem, regardless of who the schema's description says it was built for. A schema is proposed as an adjacent match, explicitly labeled as a reframe, whenever the technique applies — and only rejected for a genuine structural mismatch, like `finance_revenue_recognition`'s timesheet/engagement-billing model not applying to a subscription business.

**Automatic validation.** Validate used to be a separate step a consultant had to remember to run between generate and review. Every `-generate` command that has a matching `-validate` command for the same artifact now runs that validate step automatically once it finishes writing the artifact, folding the PASS/FAIL result into generate's own output. A new `auto_validate` front-matter field lets a generate command opt out of the default when its validate step is expensive — real compute or live external IO, like `dbt-validate`'s `dbt run`/`dbt test` or a migration/semantic-layer validate querying a live warehouse or BI tool directly — in which case generate states plainly why and that the consultant needs to trigger validate themselves. Injected at build time into the 96 of 106 `-generate` commands with a matching `-validate` counterpart, via the same mechanism [Tracing](../advanced/tracing) already uses. Nothing changes about the gate that actually matters: `review` already requires `validate: PASS` for its own artifact, so an opted-out artifact can never reach review unvalidated — the field only decides *when* validate runs, not *whether* it's required. See [Core Concepts → Automatic validation](../getting-started/core-concepts#automatic-validation).

**dbt Charts dashboards, with a design convention.** An optional `dbtcharts` artifact on `full_platform`, `dbt_development` and `dashboard_first` writes one dbt Charts dashboard per warehouse subject area as YAML in the dbt project: a deterministic scaffold inventories the folder's facts and the dimensions they join to, the agent designs each board to a shipped brief (`--auto` for every area at once, `--subject-area` for one), and `dct` validates, renders and serves them behind a generated landing page. How the boards look is a convention in the process registry, `conventions/dbtcharts.yml`, overridable per engagement at `.wire/conventions/dbtcharts.yml` like the dbt coding standards: theme, currency, KPI and trend windows, board shape, chart defaults, formats, and the naming, layout and SQL rules `lint_conventions.py --domain dbtcharts` checks. See [dbt Charts boards](#dbt-charts-boards) below and the [dbt Charts Boards](../advanced/dbt-charts) page.

**Agents Schema publication.** An optional `agents_schema` artifact on `full_platform`, `dbt_development`, `dashboard_first`, `agentic_data_stack` and `bi_migration` publishes a release's metadata into the warehouse's own `AGENTS` schema through dbt Labs' [Agents Schema](https://github.com/dbt-labs/agents_schema): the dbt manifest (models, columns, dependencies), the LookML or Omni semantic layer, and skills assembled from the release's knowledge, including a warehouse guide the consultant completes from the business rules register. A deterministic script plans the providers and writes the GitHub workflow pinned to one upstream tag, `agents.yml` and the skills; validate compares the warehouse against the plan's row counts; nothing written ever holds a credential.

### The release director model

Wire ships 313 commands. Two usage reviews found that the command surface, not the method, is what stops people using it.

| Observation | Where |
|---|---|
| Orientation commands (`start` 35 runs, `status` 19) were a third of all 182 executions | Migration engagement review, §3 |
| 969 of 1,646 free-form prompts were conversation, not commands | Second engagement review, §9 |
| Two client-side developers made 34 commits touching Wire artifacts and ran zero `/wire:` commands | Second engagement review, §9 |

On the migration engagement, the thing that worked was not more commands. One consultant directed in prose while an agent ran them. Typed `/wire:` prompts fell from 4.98% to 0.91% of all prompts while Wire executions per typed prompt rose from 1.10 to 2.56, and about 600 models reached merged in the period, 350 in the final seven days.

From 4.0.0 that is the default on Claude Code, on every release type. **Nothing about the record changes** — every step runs the real Wire command, so `status.md`, `execution_log.md`, the precondition gate, auto-validate, telemetry and the artifacts on disk are identical whether a command was typed or dispatched. What changes is who types.

**Three tiers.** A **release director** (one human per release) states intent, makes rulings and approves at gates. An **orchestrating session** computes what is runnable from the release-type graph, dispatches scoped work, and stops where a human decision is required. **Lane agents** — the thirteen specialists under `agents/` — each do one scoped task in their own tree and report once.

This is only possible now because of the other four mechanisms in this release: the release-type YAML gives a computable runnable set, the precondition gate means a step cannot be skipped silently, auto-validate makes generate-and-check one unit of work, and `enforcement: advisory` gives a director's ruling somewhere to attach.

**What is runnable comes from one place.** `specs/utils/runnable_set.md` reads the release-type YAML, the active profile, `status.md` and `decisions.md`, and returns per artifact one of `runnable: generate`, `runnable: validate`, `parked: needs ruling`, `blocked: <unmet precondition>`, `not applicable` or `complete`. `/wire:start`, `/wire:delegate`, Autopilot and the orchestrating session all read it, so they cannot disagree about what comes next. Autopilot kept its own copy until now, which is how its `full_platform` sequence lost the `orchestration` artifact.

**Reviews are never run without a ruling.** A review edge is never `runnable`. Wire presents the artifact, the validate result and the meeting or document-store context the review spec gathers, then asks for one of approve now, request changes, or park for client sign-off. Parked decisions are a list in `status.md`, not a single `paused_at` value, and their count is the first line of every session.

**Rulings are written when made.** A director's decision goes into `decisions.md` immediately, in a form the precondition gate reads: an advisory gate whose ruling names both this artifact and this dependency is satisfied without asking again, and the override row cites the ruling id. A blocking gate is never satisfied by a ruling — the recorded override, with a name and reason given at the time, remains the only way past one.

**One driver per release.** `status.md` carries a release claim: user, session, branch, `claimed_at`, `last_write`. A second orchestrating session offers join, take-over (only past a 30-minute stall) or move, and never dispatches into a claimed release. This is the file-based answer to a recorded failure — 46 commits in 24 hours across four people, one merge silently discarding 54 models of completed work. A person typing a command gets a warning, not a refusal.

**Lanes stop writing `status.md`.** In orchestrated mode the orchestrating session is the single writer of `status.md` and `execution_log.md`; a lane writes its own artifact tree and its own state file, and the consolidation pass fails a lane that wrote the record itself. Outside orchestrated mode, delegation behaves exactly as it did in 3.x.

**Budget.** An optional `budget:` block caps concurrent lanes, refuses warehouse-querying lanes under `warehouse_spend: none`, and says where to stop. You set it in prose; Wire writes the block. An absent block means the defaults, not a budget of zero.

**The run is set out before it starts.** Operating rule 8 (#265). A directive that would run two or more commands before the next stop point, or any command that queries a warehouse, is first shown as a run plan: the runnable set in order, each command in full, its scope, what it produces and the decision at which the run stops, with anything held back named alongside its gate, budget setting or ruling. The orchestrator waits for go, adjust or cancel, and the go is an execution-log row. A single command with no warehouse query gets its `Running:` line only. `/wire:work` and `/wire:delegate` already did this at their entry points; the rule makes "carry on" do the same, so a phase run from one word gets the same scrutiny as a ticket. The `release-director` skill now also follows rule 7 in full: `Running:` before, `Ran:` after, every command with its release folder and flags.

**RudderStack is no longer bundled.** The plugin's `.mcp.json` declared RudderStack through a local `mcp-remote` bridge, which opened a browser sign-in on every plugin load for every consultant. It is now added per engagement in `.claude/settings.json`, where the client uses it; the `rudderstack` skill has the block.

**Active release is resolved, not guessed.** Named release, then the git worktree or branch, then the only release written to in the last 7 days, then ask. The old rule — most recently modified — silently picked whichever of two in-flight releases was touched last.

**Attribution.** Execution-log rows gain `By` and `Session` columns, and telemetry replaces the hardcoded `autopilot: "false"` property with `invoked_by` (`typed`, `orchestrator`, `lane`, `autopilot`). Without it, an operating model that drives typed commands toward zero would make adoption unreadable. Legacy four-column log rows stay valid and are never rewritten.

**Co-existence.** No global switch. Gemini CLI stays command-driven. "You drive" hands control back for a session. `orchestration.mode: manual` in `.wire/engagement/context.md` restores pre-4.0 behaviour exactly, including `/wire:start` print-only. Typing any command always works. `/wire:upgrade` adds the new blocks to existing engagements with defaults, and nothing changes for them until a director gives a directive.

Eight behavioural tests under `wire/tests/core/` cover the runnable set, the claim, active-release resolution, the ruling gate, log ordering, mode precedence, the `/wire:work` iteration rules and the run plan. `platform_migration` behaviour under the fleet model is unchanged: its spec is now the migration profile of the general operating model, keeping its lane roster and carve-out additions. See [The Release Director Model](../advanced/release-director).

### dbt Charts boards

A new optional artifact, `dbtcharts`, on `full_platform`, `dbt_development` and `dashboard_first`, after the dbt models pass validation. `/wire:dbtcharts-generate` writes one [dbt Charts](https://dbtcharts.com) dashboard per warehouse subject area: YAML in the dbt project, queries through `ref()`, validated and rendered by the `dct` CLI, served locally with `dct serve` behind a generated landing page. A deterministic script (`scripts/dbtcharts_scaffold.py`) inventories the models from the dbt manifest and catalog using Wire's dbt naming conventions, covering every fact in the subject-area folder plus the dimensions those facts join to wherever they live; the agent then designs each board to a shipped brief (data profiled first, a KPI row with prior-period deltas, a hero trend over the last 24 months, ranked breakdowns, a detail table) and records every choice. `--auto` designs every subject area at once, one lane each, without pausing; `--subject-area <folder>` designs one. `/wire:dbtcharts-validate` runs `dct validate` (structure and warehouse dry-run), requires every board to render without warnings, and lints the boards against the design convention; `/wire:dbtcharts-review` presents the renders.

**Design conventions.** How a board looks is a convention like the dbt coding standards: `conventions/dbtcharts.yml` in the process registry, overridable per engagement at `.wire/conventions/dbtcharts.yml`. It sets theme, currency, KPI and trend windows, board shape, chart defaults and formats, and carries the naming, layout and SQL rules that `lint_conventions.py --domain dbtcharts` checks. Built and tested against a live 12-subject-area BigQuery warehouse with dct 0.8, whose gotchas (build the manifest with `dbt compile`; `DATE_TRUNC(d, MONTH)` misread by the static checker; `$`-only currency presets; no static file serving) are recorded in the skill. See [dbt Charts Boards](../advanced/dbt-charts).

### Agents Schema publication

A new optional artifact, `agents_schema`, on `full_platform`, `dbt_development`, `dashboard_first`, `agentic_data_stack` and `bi_migration`. dbt Labs' [Agents Schema](https://github.com/dbt-labs/agents_schema) is a standard schema, `AGENTS`, inside Snowflake, Databricks or BigQuery, in which an agent that queries the warehouse finds governed context next to the data: `AGENTS.ROOT` lists the providers, `AGENTS.DBT_*` hold the manifest's models, columns and dependencies, `AGENTS.LOOKML_*` and `AGENTS.OMNI_*` the semantic layer, and rows keyed `skill/...` hold markdown instructions for agents. `/wire:agents_schema-generate` runs a deterministic plan (`scripts/agents_schema_plan.py`) over the release's sources and writes the GitHub workflow that publishes on every merge, one job per provider pinned to `wire/agents_schema/pinned_version.txt`, `agents.yml` for the consumer skills, and the skills directory: each `DOMAIN_REFERENCE.md` from the agentic data stack becomes `skill/<domain>` with a `uses:` derived from its folder's models, and a warehouse guide is drafted from the manifest with two `wire: complete` markers for the business definitions and caveats only a person can write. When Looker's Git integration owns the LookML in a repository of its own, `--lookml-repo owner/repo[@ref]` writes that repository a one-job workflow of its own instead of a job in the dbt repository's, since the upstream Looker workflow checks out the repository that calls it. Because the two workflow secrets usually exist already in the consultant's dbt profile, generate offers to build them from it and set them on the repository (`scripts/agents_schema_secrets.py`: one profile and target only, values never printed), or to publish straight away; `--set-secrets` answers without asking. `/wire:agents_schema-validate` runs ten checks, four static (pinned workflow, sources unchanged, skills well formed and finished, no credentials) and five against the warehouse with the plan's own `checks.sql` (one `overview` row per provider, row counts equal to the manifest's, every skill row, no stale models, other publishers listed), plus `agents.yml`. The `agentic-data-stack-developer` agent runs the commands on every release type that carries the artifact. Tested by `wire/tests/development/validate_agents_schema_plan.py`, a fixture repository round-tripped byte for byte.

### Modelling-led discovery

`sop_discovery` now offers two routes through the same three discovery pillars — map the current state, map the target state, agree the roadmap — and the release type says which artifacts and which order each route uses.

`diagnostic` is the canonical playbook, unchanged: the Hierarchy of Needs, People–Process–Technology and Maturity Curve analyses, a findings playback, then the roadmap.

`modelling_led` is for a client who already knows their problems and is buying a model. The analyses come out. A `current_state_appraisal` goes in, factually recording what exists rather than diagnosing what is wrong, with every row carrying its evidence and a confidence rating — and an all-`confirmed` document fails validate, because an appraisal written without system access must separate what it was told from what it checked. A `logical_model` goes in: keys, cardinality, identity resolution with attributed precedence, normalisation, and attribution rules with their remainder handling. Those decisions were previously made implicitly inside `data_model-generate` and arrived already expressed as dbt models, which made them hard to review as decisions.

The roadmap moves ahead of the playback, because under this profile it is one of the five things the sponsor signs off, alongside the current state, the conceptual model, the logical model and the data flow.

That reordering is what required the underlying change. Release types can now declare `profiles[]` with `enable_phases`, `disable_phases` and `phase_overrides`, and the precondition gate resolves the active profile from `status.md` and applies the override. A single static graph per release type could not hold both orders, and leaving the difference in prose would have left the gate enforcing the wrong one.

Also: `--workshop` mode on `stakeholder-interview-generate` for group sessions, with speaker attribution and explicit Agreed and Unresolved sections; `--depth discovery` on `pipeline_design` plus a target platform architecture section; optional `business_value` and `roi_measure` columns and a `#question` tag on the requirements matrix; owner and priority per roadmap deliverable; and a profile-aware playback deck.

Engagement-specific content stays out of the framework: migration sizing and the like are free `--section` additions, not named parts of any artifact.

### Modality models as a design input

Modality writes client data models as `.mml` files into the client's repository. Wire's design commands could not read them, so entities that already existed got typed in again by hand and then diverged.

`/wire:utils-modality-link` points a release at an existing model. `conceptual_model-generate`, `logical_model-generate` and `pipeline_design-generate` then read entities, attributes, relationships, sources and entity resolutions from it, citing the `.mml` file per value. The requirements are still read, and the difference between the two is treated as a finding rather than resolved silently: an entity in the model but not the requirements is excluded with a reason, and one in the requirements but not the model becomes an open question.

The interesting part is that Modality's specification and its application export disagree, and both produce files in the wild. The specification puts cardinality on the conceptual `relationship` block; the export writes a separate `logical_relationship` block and uses different verbs and different entity types. A reader handling only one vocabulary gets the other wrong quietly, losing every cardinality on a hand-authored model and raising an open question per relationship. So `specs/utils/mml_import.md` accepts both, and resolves cardinality in a stated order before falling back to `undetermined`.

Absence is handled with the same care. `entity_resolution` is written by the export and undefined by the specification, so a missing `entity_resolutions.mml` is never a coverage failure — treating it as one would fail every model written to the specification.

The three validate commands gain a two-direction `modality_coverage` check, which reports SKIP with a reason when the release is not linked rather than reporting PASS.

Out of scope: data products, exposures, the physical model, and write-back. When the model is authored in Modality, Modality is where it is maintained.

### Business rules discovery

Wire had no step that established what a metric means before the build started. Requirements are read from documents; the workshops command runs after them and only resolves markers already written in. Neither looked at the data or at the competing definitions in the legacy systems, so a definition disagreement had nowhere to surface and QA was the first place it could appear.

`/wire:business-rules-generate` runs first in a release, one domain at a time, and produces a register: one entry per rule, holding every competing definition with the file or object it came from, what they actually disagree on, the decision, the named approver, and a reconciliation query comparing both readings against the legacy source. That query runs at generate time, which is usually enough to settle a dispute without a meeting.

Four statuses, and the important one is `unknown`, which passes validate. A command that only records what it found cannot record the *absence* of a decision, and that absence is what the register exists to hold. Assumptions expire: `assumed` needs a confirmer and a date, and validate fails once the date passes.

Definitions in systems Wire cannot read come in through `--import`, with the export date and the person who took it recorded, and an illegible export is recorded as unknown rather than guessed.

Rule ids reach into the build. A dbt model or LookML measure carries `wire_business_rule: BR-n`, and validate checks both directions: every agreed rule has an implementation once the release is building, and every citation names a rule that exists.

The gate on each release type's first design artifact is advisory rather than blocking. It warns, takes a one-line reason and records an `advisory_skip`. A hard gate on a team that already skips gates produces a bypass, and the thing that matters is that a skip is visible: an omitted gate and an overlooked one look identical afterwards.

`ads_metric-audit` is not replaced. The shared half — enumerating definitions and classifying the conflicts between them — moves to `specs/utils/definition_extract.md`, which both commands call, and the metric audit keeps its coverage-gap scoring and its semantic-layer promotion recommendations along with all six of its downstream consumers.
### BI tool migration: Looker to Omni

A new release type, `bi_migration` (issue #258), for the case where the BI tool changes and the warehouse does not. First pair: `bi_pair: looker_to_omni`. Nine artifacts: a Looker audit that classifies every LookML construct as `mechanical`, `assisted` or `redesign`; a plan whose rulings (parity or redesign per dashboard, the drop list, PDT disposition, permission mapping, topic architecture, batch order) are the release director's; Omni target setup on a model branch; model batches emitted by a deterministic converter (`scripts/lookml_to_omni.py`, which also keeps a typed intermediate representation and a dependency graph); content batches written through Omni's v2 document API; a tile-level parity loop; cutover; optional enablement.

**Parity is a script.** Each compared tile has a test contract (principal, timezone, pinned as-of, explicit row limit, key fields, a typed comparator per measure). `scripts/bi_parity.py` compares the Looker and Omni result sets and returns an outcome, `PASS`, `FAIL`, `BLOCKED`, `INCONCLUSIVE`, `NOT_RUN` or `ACCEPTED_DIFFERENCE`, mapped to the verdict taxonomy. A failed source query is `BLOCKED`, never a pass; a result at the row limit is `INCONCLUSIVE`; only a named approver turns a difference into `pass_declared_deviation`. Only `pass`, `pass_qualified` and `pass_declared_deviation` satisfy the cutover gate.

**Evidence stays tied to what it measured.** The plan writes `migration/baseline.yaml`; every verdict carries an evidence fingerprint over seven components (`scripts/bi_evidence.py`). When the LookML repo or the Omni model changes, `migration-drift-generate` recomputes the fingerprints and marks the tiles whose parity is stale; a presentation-only Omni edit costs no warehouse query.

**Both client repos stay in sync.** The LookML repo is registered and snapshotted, upstream drift is classified per view and dashboard, and `omni-model-reverse-port` brings client modellers' Omni edits back with a four-way rule that never writes a conflict.

See [BI Tool Migration](../release-types/bi-migration) and the tutorial [Looker to Omni Migration](../tutorials/looker-to-omni-migration), written for the release director model.

**`/wire:work` is the front door for ticket-sized work on a live platform (#265).** Most work after go-live arrives as a ticket against a release that already exists, and the team's feedback was that Wire assumed a release-shaped, sequenced piece of work every time, that session plans did not say which command each step would use, and that a release per ticket lost the context of earlier changes. `/wire:work <release> <ticket>` reads the release for what bears on the ticket, refuses requests larger than a ticket (new source, new concept, grain change, security, cutover, cross-deliverable, unbounded) and offers a formal release instead, plans with a Wire command or skill named for every step (a rule `/wire:session-plan` now follows everywhere), runs only the approved plan through the real commands and their gates, publishes through the client's PR with technical and business acceptance kept separate, then closes with a document patch pass and `/wire:status-sync`. A ticket is an iteration of its release, recorded in `iterations/<ticket>.md` and a new `## Iterations` table in `status.md`. Part 1 gains a chapter, [Working a Ticket](../using-wire/04-working-a-ticket.md); the deterministic rules are tested by `wire/tests/core/validate_work_iteration.py`.

---

## v3.11.10 — A same-instance repoint for the Metabase carve-out

**Released**: September 2026

One issue closed (#255), raised while planning a Metabase trial on a live tenant carve-out.

**The case the transport pipeline refuses.** `metabase-carveout-transport` moves cards to a second, separately-hosted Metabase deployment, and it hard-stops when the target resolves to the same instance as the source. That guard is right for transport, but it left two same-instance cases with no supported command: duplicating a card into a different collection on the same instance, and repointing an existing card's underlying warehouse project without moving or duplicating it at all. Both arise when a carve-out's target is a separate BigQuery project reachable from the *same* Metabase instance rather than a separate Metabase deployment — the `warehouse_layer` layer decision, which has always named the tenant view and the repoint but had no mechanic behind it.

**Three new commands, the same shape as transport.** `/wire:metabase-carveout-repoint-generate` plans, per in-scope card, the write mode, the destination and staging collections, the database-id remap, the field-filter tag remaps, and a SQL-text rewrite for every fully-qualified `project.dataset.table` reference to a source or shared project. That last class is the same gap #221 fixed for the cross-instance case, and it applies here unchanged: on BigQuery such a reference is a literal, not resolved through the Metabase connection, so remapping the connection alone leaves the card reading the shared project's data while the record says it was repointed. Being on one instance does not make the literal resolve differently. `/wire:metabase-carveout-repoint-validate` re-derives the scan from each card's own SQL and fails any unaccounted reference, any guessed mapping, any remap that does not resolve on the mapped database, and any in-place row with no staging collection. `/wire:metabase-carveout-repoint` executes only a plan the validate has passed.

**Two write modes, and a staged path for the risky one.** `duplicate` creates a second card in a target collection and never touches the source card. `in_place` replaces an existing card's query while keeping the card id, so dashboards, subscriptions and other cards that already reference it keep working — which is exactly why it never runs in a single step. An in-place repoint stages the rewritten copy in a restricted-access collection first, records the production card's current query verbatim as a rollback baseline, and promotes only once the staged copy has been reviewed and has a passing card-level equivalency verdict. A card missing the staged copy, the baseline, or the verdict is refused, and the production card is left as it was.

**What is deliberately absent.** No id-rewriting for cross-instance references: snippet, card and collection ids do not change on one instance, and nothing here creates a permission group or a sandboxing policy. One same-instance rule is additional instead — a card that reaches a source project only through a snippet body shared with cards outside the carve-out is parked for the consultant rather than rewritten, because that body is the same object every other card uses. The two pipelines are mutually exclusive by design: transport refuses a same-instance target, repoint refuses a cross-instance one, and each names the other in its stop message.

---

## v3.11.9 — Three carve-out closes from live client review

**Released**: August 2026

Three issues closed, all raised from the same live tenant carve-out engagement in the week after v3.11.8, two of them found by the client's own review rather than Wire's gates.

**The transported card that still read shared data.** The Metabase carve-out transport rewrote four kinds of ids but never the SQL text itself, and a BigQuery card usually names its table in full — `project.dataset.table` — straight in the query. That literal ignores the card's connection, so a transported card kept reading the shared project while the record said `transported`, and equivalency could not see it because both sides read the same literal table. Transport is now a plan, check, write pipeline (#221): `metabase-carveout-transport-generate` writes a complete dry-run plan including a SQL-text rewrite map (each source-project reference mapped to the tenant project, or `no_change_needed` with a recorded reason); `metabase-carveout-transport-validate` re-scans every card independently of the plan and fails on any unaccounted reference; the write step refuses a plan the validate has not passed and applies the SQL rewrites as its fifth rewrite item. One human gate as before — the rewrite is mechanical once the database mapping is confirmed, so it needed deterministic validation, not a second sign-off.

**A topology for destinations that were never shared.** The reverse-ETL migration offered three topologies, all assuming the new sync's destination is either the same live object the old sync writes to (hence the decoy mechanic and a three-PR cutover) or a from-scratch destination needing full re-auth. A carve-out's actual shape — dedicated destinations provisioned by the client before any sync exists — fitted none of them, forcing undocumented overrides. The fourth topology, `additive_dedicated_destination` (#220), points new syncs at the real destination id from the start (still authored paused), skips the decoy mapping outright, and collapses cutover to one PR. Eligibility is gated per destination by the same complete-destination-set machinery the validate already builds: membership in any existing sync's destination set refuses that sync to the decoy path, and an unreadable set refuses everything rather than assuming.

**Seven silent-pass defect classes, encoded.** Wave 1 of the carve-out shipped 88 models through every RA gate — parse, compile, lint, tests, pre-raise equivalency — and the client's reviewer still pushed eight fixing commits before approval. Each fix was a defect class Wire did not encode, and all seven now are (#219): a semantics check on derived tenant predicates (a column can be named like a tenant column and mean something else — one filtered a global app's install geography, tenant share zero); entity-grain predicates on SCD tables, with static lint rules for the two latent forms; a verified-reduction protocol for models that read foreign-market sources the sovereign project discards; `EXPECTED EMPTY` markers so zero-row models pass explicitly rather than vacuously; a `declared_deviations` record and `pass_declared_deviation` verdict for the case where the target is right and the source is provably wrong; project-hygiene checks (unread sources.yml entries, models falling through to the profile-default dataset); and a new-project coverage gate in batch-raise that checks the client's project-enumerating CI gates actually enumerate the new project and every enabled model is reachable from a DAG — the gap that would have merged 86 models as dead code.

---

## v3.11.8 — Eight field-raised closes: status reconciliation, reference legibility, and the carve-out gaps

**Released**: August 2026

Eight issues closed in one release, all raised from live engagements: two cross-cutting conventions from a custom-release build, three defects and three capability gaps from the tenant carve-out series (#191, #199 to #204 companion set).

**Status maintenance decoupled from command runs.** Wire's status tracking updates only when work runs through a command; conversational and agent-assisted delivery, the normal case in `custom` releases, left `status.md`, the execution log, and the sprint plan behind — two stale-status incidents in one engagement's first week, both caught by the consultant rather than the framework. `/wire:status-sync` (#204) is the repair path: it diffs the recorded state against evidence from git, disk, and the log, classifies the drift deterministically (`record_behind`, `record_ahead`, `fields_incomplete`, `last_updated_stale`, `totals_stale`, `history_gap`), and repairs the record only on explicit confirmation. A drift report alone is a valid, side-effect-free outcome; history is append-only; the record is never downgraded on absence of evidence alone.

**Reference legibility.** Wire artifacts mint codes (`FR-1`, `D3`, `PD-2`) and cite them across document boundaries, and nothing required a reader-facing definition anywhere. The convention (#205, `specs/utils/reference_legibility.md`) has two rules: every code is expanded in plain language at first mention, and any document citing codes defined in other artifacts carries a Reference key table (code, meaning, defining-document path). Eight document-chain validate commands run the named `reference_legibility` check at Major severity; a document read in isolation now resolves every code it contains without opening another file.

**The sync-verdict path is reachable.** `reverse-etl-equivalency-validate` expected register rows that `migration-register-generate` could not create and `migration-register-validate` rejected as orphans — 621 compliance checks and 8 tier-1 verdicts on one engagement, none with a row to land on. The register now seeds one `reverse_etl_sync` row per audit row, keyed on the normalised sync id (the raw-string join matched 6 of 609; the normalised join 575 of 643), and validate joins sync rows to the reverse-ETL audit (#191).

**Registry expressions survive commas.** 3.11.x registry writers truncated `expression` values at the first comma — every semi-join and regex predicate in the estate, 18 of 88 wave-1 models, all passing schema checks because the column count still looked right. Writers now quote at the CSV-writer level (RFC 4180, stated once in the registry contract), and every consuming validate blocks on a non-empty expression that fails a superficial well-formedness check: balanced parentheses, closed quotes, no dangling Jinja (#200).

**Physical targets are resolved, never guessed.** The register's `bq_target` was dbt-relative, so post-merge verification guessed physical tables and failed three ways in one run, including a 70,229-row false divergence from a wrong-dataset guess. `bq_target` is now the fully qualified `project.dataset.table` resolved from the manifest's schema + alias; a consumer that cannot resolve a target exactly reports `unresolved_target` instead of comparing, and `/wire:upgrade` backfills legacy registers (#201).

**Readiness-aware batching for staged carve-outs.** For a carve-out staged after a parent migration, neither the domain cut nor build order answers the scheduling question: which models are allowed to ship right now. The third partition mode, `readiness_waves` (#199), assigns waves from the rule's state in the predicate registry, the parent-release delivery state, and per-rule-group client approvals, with strict dependency closure, `B00` preserving shipped history, and named `PEN-*` holding pens — generalising the documented deviation that re-partitioned 1,494 models after the domain cut drifted within days.

**CI parity becomes environment-faithful.** The pre-raise gate re-ran the client's CI commands but in the operator's environment, and operator-env `dbt parse` and CI-env `dbt --warn-error parse` over every project dir are different checks — a raise bounced on exactly that. Each check now runs in a clean environment carrying only the config's variables plus `CI=true`, with the repo's toolchain pins and the config's own iteration scope; a pass with a recorded deviation is `pass_with_env_deltas`, never a bare `pass` (#202).

**Metabase carve-out transport.** All four Metabase command families were written against one instance; a live carve-out's target was a separately-provisioned deployment, and getting a signed-off card there was hand work. `/wire:metabase-carveout-transport` (#203) takes the signed-off manifest as its worklist and creates the objects on the target instance: source strictly read-only, target writes additive-only, database ids mapped through a consultant-confirmed table, idempotent by recorded target id, with cross-instance equivalency via the transport manifest's id map.

---

## v3.11.7 — A shipped token defect, two written contracts, and the post-merge sweep

**Released**: August 2026

Three items, ordered by what bites soonest, so the shipped defect leads (#195).

**A consumer keyed on a token the producer never emits.** Both `reverse-etl-twin-generate` and `reverse-etl-retire-generate` looked for a `migration_approach` value of `retire`. The producer, `reverse-etl-audit-generate`, writes a closed set of `repoint`, `rewrite_model`, `rebuild`, `decommission`, and has never written `retire`. On live releases that meant the twin command would have authored twins for all 182 syncs classified `decommission` (98 on one release, 84 on another), and the retirement command would have listed none of them. Neither command errored, because a consumer looking for a token the producer never emits sees an empty match and carries on: no exception, no warning, a plausible-looking empty result. This is the same defect class as the v3.11.6 rule that could not fire.

The fix is a written contract plus producer-side enforcement. `specs/utils/reverse_etl_approach.md` states the closed set, what each value means, the per-consumer routing table, and that there is no `retire` value. Both commands now key on `decommission`, which is a retirement ground rather than an exclusion from retirement: out of scope for migration, in scope for retirement, listed with no replacement evidence owed. `reverse-etl-audit-validate` Check 9 fails any row outside the closed set, because enforcing only in consumers means each consumer rediscovers the drift independently, one release at a time.

**The wave contract, and a correction to the premise.** The issue reported that the specs disagreed on wave-id form. They did not: `migration-batching/generate.md` documents `batch_id` as zero-padded (`B01`) and every consumer expected that. What happened is that a produced CSV carried `b1` through `b10` and nothing checked the token form, so a documented rule with no gate behind it drifted at the first opportunity. `specs/utils/wave_resolution.md` now records the canonical form (`B0N`, plus the reserved `NO-DEP`), the normalisation table, and the resolution steps. `migration-batching-validate` Check 2b enforces the form at the gate that writes it. Matching stays case- and pad-insensitive on both sides, so a release already holding a non-canonical CSV is not bricked mid-flight while still failing validate. The 18 specs that each restated the rule now reference the contract instead of being the only record of it.

**The post-merge sweep becomes a step with a state.** After a model's PR merges, the version on the client's default branch can differ from the delivery tree's copy: a CI fix applied in the PR, a reviewer's change, a conflict resolved at merge. Nothing carried that back, so the delivery tree that the next wave translates against, and that every later lint and comparison treats as the authored truth, quietly stopped being true. On one release 86 of 94 models had drifted this way, because the sweep existed only as a habit in an engagement process document. `/wire:dbt-migration-reverse-port` makes it a command with a recorded state.

It is a different axis from the drift gate. That gate compares the live source platform against `last_migrated_commit`, asking whether the thing we translated has changed underneath us. This asks whether the thing we shipped changed after we shipped it. Both can be true at once and neither substitutes for the other.

Classification is four-way against a common ancestor: `in_sync` (recorded, nothing written), `client_ahead` (the client's version is copied into the delivery tree), `delivery_ahead` (flagged, never written), `diverged` (flagged as a conflict, both diffs emitted, resolved by a person). `delivery_ahead` has no override flag, deliberately: the drift is a stale copy of something that also exists in the client repo, while an unraised local edit exists nowhere else, so a sweep that overwrote it would destroy more than the drift cost. A register row at `merged` whose file is absent from the client branch is reported as `merge_state_stale` and skipped rather than classified, since that is a register correction and not a port. Nothing is normalised before comparing, not even whitespace: a change the client's formatter made in CI is a real change to the authored file. A port supersedes the model's standing equivalence verdict and emits the re-verify as owed, because the verdict was bound to the file version the port replaced. The register gains `last_reverse_ported_commit`, and `migration-status exceptions` lists both merged models never swept and verdicts a port superseded.

---

## v3.11.6 — The reverse-ETL path closes at both ends

**Released**: August 2026

The reverse-ETL commands covered the middle of the process well — audit, plan, equivalence, PR — and stopped at both ends. Nothing authored the target-warehouse copies, nothing retired the superseded syncs, and the one rule guarding the worst failure mode was written down somewhere no command could evaluate it (#193).

**Nothing authored the twins.** `reverse-etl-migration-generate` produced the plan: topology, target source connection, decoy mapping, the additive first PR. Then a person wrote the copies. On one engagement, 575 of 643 were written directly, one file at a time, across unmerged branches — the single largest cost in the path and the only step in the sequence with no command behind it. The compounding problem is that because nothing generated them, nothing validated them either. `/wire:reverse-etl-twin-generate` authors them: one new config per in-scope sync, alongside the existing one, which is never opened for writing and stays the rollback until cutover. Each twin is paused, points at the same-type decoy from the plan's mapping, and carries the model translation the approved runbook already recorded rather than re-deriving it. It does not enable anything — that is the client's decision and the issue asks explicitly for it to stay outside the command set.

Four things make the command decline to author rather than improvise, because in each case the obvious fallback is worse than stopping: a missing or wrong-type decoy (never substitute a different type, never fall back to the production id), a Customer Studio `rebuild` approach (not a file copy), an unresolved tenant predicate under a carve-out, and a `primaryKey` that cannot be resolved against the target's actual columns. Each is recorded with its reason in the manifest.

The manifest keys on the **normalised sync id** — basename, extension stripped, trailing `-bq`/`-bigquery` marker stripped, lower-cased. That rule is pinned in one place because a raw-string join between authored twins and the audit matched 6 of 609 on one engagement, where the normalised join matched 575 of 643 with the residual explained (syncs classified `retire` never get a twin).

**A rule at error severity that nothing evaluated.** An engagement rule set carried `primaryKey` casing on BigQuery-source Hightouch syncs at **error** severity: any upper-case character makes the sync run successfully and send nothing. Green run, zero rows, no alert — the failure mode indistinguishable from success, whose only symptom is a destination quietly going stale. The command that loads engagement rules is `dbt-migration-lint`, which operates on the dbt project and contains no reverse-ETL path, so it never opened a sync config. The rule was written down, carried error severity, and could not fire. A later by-hand sweep of 621 authored twins found **22 with upper-case keys**, including every sync in one open PR; all 22 would have sent nothing. It is now Check 13 of `reverse-etl-migration-validate`, over the configs actually on the branch — which is what covers hand-authored twins, the population the defects came from — and it runs again at authoring time.

The generalisation matters more than the instance. Engagement rules may now declare `applies_to`, and `dbt-migration-lint` reports every loaded rule outside its own scope under **Rules not evaluated here**, naming the command that does evaluate it. A rule naming no evaluator raises `RULE_HAS_NO_EVALUATOR` at its own severity. People stop checking once they believe a rule exists, so a rule set loaded by a command that cannot evaluate part of it has to say so out loud.

**Destination safety is a set comparison, not a list.** Nothing answered "is this new copy pointed somewhere safe", and doing it by inspection produces the wrong rule. The first attempt on one engagement was a fixed list of Google Sheets destination ids: correct for 151 of 776 syncs and silently passing the other 625, which went to Google Ads customer match, DV360, Salesforce, Facebook custom audiences, Slack and Iterable. Check 14 now builds the complete destination set of every source-warehouse sync on the client repo's default branch **once**, then tests each twin against it. Per-file lookups are banned because they cannot see the whole. No destination type appears anywhere in the check — a destination type is not a safety property, membership of the live set is — and the test asserts that no type name leaks into the decision. An unreadable default branch makes the check `unverified`, never `pass`: an unknown set cannot clear a twin. Destinations shared between two twins are reported as information, since fan-in is legitimate in some designs and a copy-paste mistake in others, and the check cannot tell which.

**Nothing retired a superseded sync.** After switchover both the old sync and its copy exist, and nothing removed the old one or tracked what was owed retirement — 84 of 643 were classified `retire` outright, before counting those superseded by their own copies. The estate quietly doubles: two syncs per destination, one live and one dormant, with no record of which is which. `/wire:reverse-etl-retire-generate` produces the runbook. Eligibility is deterministic: classified `retire`, or superseded by a twin that is `production_verified` with a latest verdict of exactly `pass` and a clean-run window (`--min-clean-days`, default 7). `pass_qualified` is not sufficient, for the same reason it is not sufficient at `batch-raise`: a sync's output leaves the warehouse, and retiring the predecessor on a qualified verdict removes the rollback while the qualification is unexplained. Clean running is read from the sync-run history rather than inferred from the absence of a complaint, so a replacement that has never run cannot be clean however good its verdict. Order is classified-first then longest-clean-first, grouped so no destination is left served by a mix of old and new. Where the source warehouse has already been decommissioned, the runbook says per sync that there is no rollback, rather than describing a revert that would restore a sync pointing at nothing. Execution stays a client action throughout.

**Which syncs are blocked on an unmerged table.** A Hightouch model reads a warehouse table; if that table is not migrated and merged, the sync cannot be worked at all — and nobody could answer which syncs those were without deriving it by hand each time, so the answer was recomputed, inconsistently, by whoever was asked. `migration-status` gains a `blocked` sync partition, and a `blocked-syncs` subcommand that names every blocked sync with its blocking objects, grouped by the blocking object. That grouping is the useful direction: it turns a list of blocked syncs into a ranked list of tables worth merging next. Blocked is a partition rather than a stage, the same treatment `drifted` gets for models, because "where is this sync" and "can this sync be worked" are different questions and collapsing them loses one.

---

## v3.11.5 — Metabase reports become first-class migration objects

**Released**: August 2026

This release implements the Metabase gap review in full: cards and dashboards stop being a side-channel and join the migration estate.

**A BI-tool audit category, with the reverse index that makes card writes safe.** `metabase-audit` now connects via the Metabase MCP server where available (REST and serialization fallbacks produce the same catalog), and catalogues what the downstream commands actually need: per-card template tags with their field ids, snippets, card references, sandboxing policies, and the card-to-dashboards **reverse index**. Cards are shared objects — editing a card on one dashboard changes all of them — so no write decision is made without the index.

**Dialect migration behind a manifest gate.** Native cards transform across all five surfaces (the query as a transpiler draft, the connection id, template-tag field remaps, snippets, card references) in dependency order — snippets first, referenced cards before referrers — with MBQL cards split out as repoint-only. Every write is gated by a signed-off row in the card manifest, shared cards carry an explicit edit-vs-clone decision, and bulk write-back prefers serialization export/transform/import.

**A tenant carve-out path for the report estate.** `/wire:metabase-carveout-*` scopes the tenant's reports with the mechanical card edit as the last resort: data sandboxing, a warehouse-layer tenant view, or a dashboard parameter come first, recorded and adjudicated as layer decisions. Where cards must be edited, the filter resolves from the tenant predicate registry and is injected via AST at the outermost SELECT — never string-appended — and an unresolved card is flagged, never carved unfiltered. Cards with no tenant data lose their dashcards; the card always stays in its collection.

**Card-level equivalence gates the cutover.** `/wire:metabase-equivalency-validate` proves a migrated or carved card returns the same rows, in the model verdict taxonomy — a full migration compares the source-dialect query on the source connection against the translated query on the target; a carve-out compares the parent connection (registry-filtered) against the tenant connection. The production connection repoint requires every in-scope card at `pass`/`pass_qualified`.

Metabase objects now appear in the migration inventory (with model-to-card edges), the register, the verdict log, region tagging, the wave schedule, and `migration-status`. Four new commands, three behavioural test suites, and the 90-day carve-out example plan regenerated with per-wave card carve/migrate/prove rows.

---

## v3.11.4 — The migration gap backlog closes

**Released**: August 2026

This release implements every remaining item of the two migration gap reviews (#179 for `platform_migration`, #180 for `tenant_carveout`), closing both.

**Divergence with a proven benign cause stops being re-argued per PR.** Two structured qualifiers land in `equivalency-validate`. A **declared availability window** handles the target that holds less history than the source: the floor auto-derives from the target Bronze `MIN(loaded_at)` or partition metadata (or is declared explicitly with reasoned exclusions), the cap is the run's pinned as-of, and the verdict binds to it — `diff_availability` with mechanism `declared_window_availability` and the floor, cap, and exclusions carried as structured fields on the verdict row. It is claimable only when the in-window comparison passes exactly; an in-window divergence is never availability. A **connector-emission known-differences registry** (`migration/known_differences.yaml`) records each proven connector behaviour class once, with a detection query; a divergence classifies `pass_qualified` with the entry cited only when the query accounts for the entire delta. An unregistered surplus still fails.

**The carve-out and its parent release are now machine-linked.** Three register columns (`parent_release`, `parent_model`, `parent_verdict_ref`) tie every relocated model to the parent verdict that proves its SQL. The relocate step refuses to relocate a model whose parent verdict is `fail` — copying proven-wrong SQL into the tenant project is a defect transfer, not a relocation — and the relocate-mode comparator will not use the parent target as a comparison basis until the parent verdict is proven. `cross_release_triggers` in status.md make parent-to-carve-out dependencies ("closes when the parent completes its Bronze backfill") a condition the drift gate evaluates each run, and a parent defect-class sweep marks the relocated copies re-verify-owed through the linkage.

**One root-caused defect sweeps the whole estate.** `/wire:equivalency-sweep <release> --pattern <rule-id>` enumerates a defect pattern across the delivery tree, the client main (live read), and open PRs, classifying each site CORRECT, DEFECT-FREE-MODEL (fixed in tree, re-verify owed), DEFECT-MERGED (a quantified probe, then a fix-forward batch), or NOT-TRANSLATED-YET. A sweep that does not end with the pattern encoded as a lint rule is incomplete.

**Syncs get real verdicts.** `/wire:reverse-etl-equivalency-validate` compares the old sync's model output against its target twin at the sync grain — row set by primary key plus changed-field hashes, pinned vintage, differing keys named — with a tier-2 decoy-destination diff where a read-back path exists. Sync promotion requires an exact tier-1 pass.

**The status question gets one answer.** `/wire:migration-status` derives per-wave exclusive model and sync stages live from the dbt manifest, the register, and a fresh read of the client repos, never from a committed rollup — including the **authored-on-branch** sync stage that a main-only count misreads as not started, and a provenance header on every invocation. `--json` feeds reports and charts.

**The client-facing tail is productised.** `/wire:utils-client-watch` runs as a headless tick: channel replies land in the answers ledger with the client's words quoted verbatim, and a merged PR advances the register and fires post-merge verification. `/wire:utils-ask-list-generate` drafts the capped top-N ask list from the register's blocker taxonomy with a mechanical re-ask guard — anything the ledger already answers is refused a slot. Drafts only; nothing is auto-posted.

**History with no re-ingestion path moves safely.** `bulk-copy-migration-generate --mode bring-in` sizes every candidate table read-only, classifies against a configurable gate (COPYABLE chunk-ledgered copies with deterministic load-job ids, resumable mid-table; EXPORT client-run execute-packs — writes on the source platform are never run by the consultancy; CONNECTOR-ONLY skipped), and stamps register rows with the vintage pin and promotion route.

Rounding it out: `migration-register-generate --from region-tagging` bootstraps a carve-out register from the adjudicated carve-in set, `--ingest-merge-state` backfills delivery state from live repo reads (which always beat stale folder status) and ingests PR-body verdicts as marked, re-verify-owed evidence; and the fleet operating spec gains the rules the packaging fix alone did not carry — the report-once protocol, chunk ledgers, cost governance including the never-trust-a-0-byte-dry-run rule, and the worktree/lock/file-scoped-commit contention rules.

---

## v3.11.3 — A tenant predicate per item, and the carve-out review queue shrinks

**Released**: August 2026

Two more `tenant_carveout` gaps closed.

**One tenant predicate is not enough.** `migration.tenant_predicate` is a single string, and a real carve-out needs several mechanisms at the same time. One engagement's needed five on one release: a plain row predicate over most models, a differently-named column on a handful of globalised ones, an object-level schema-prefix carve on the Bronze layer where no row predicate exists at all, an enumerated advertising-account id list where the upstream platform carries no market column, and a derived expression over a composite key. Pinning that variety as prose inside one config field means every consumer re-parses it and reaches a different answer. `migration/tenant_predicate_registry.csv` resolves one item at a time across five mechanisms — `row_predicate`, `derived_expr`, `account_cascade`, `object_carve`, `inherited` — each with its expression, how it was resolved, its provenance and the date it was last verified. `region-tagging-generate` seeds it from the buckets, `region-tagging-review` is where a seed becomes a ruling, and four commands read it: `equivalency-validate` resolves the comparison filter per object, `bulk-copy-migration-generate` per copy step, `dbt-carveout-relocate-generate` injects from it, and `dbt-migration-defer-build` drops what it cannot resolve. `migration.tenant_predicate` stays, with a narrower job: the default value the seed uses, never something a consumer reads directly.

**An unresolved item is flagged, never compared or copied unfiltered.** This is the same rule in all four consumers, and it exists because unfiltered is the one wrong answer that looks like a real finding. A source-side query with no tenant filter returns every tenant's rows, so a comparison against a single-tenant target fails for a reason that has nothing to do with the migration and a reviewer spends the afternoon on a phantom. In a bulk copy the same mistake moves another tenant's data into the tenant's project, which is a residency incident rather than a test failure, and deleting the rows afterwards does not undo it.

**The relocate step now resolves the ambiguity it used to only flag.** `dbt-carveout-relocate-generate` detected shapes it could not safely inject into and emitted `manual_review_required` — correct, but it stopped one step short. On one wave that queue was 128 models, and triaging it by hand showed almost none needed open-ended judgment: it decomposed into named patterns, one repeatable data check, and one graph traversal that accounted for 102 of them. Step 1.8 is now a six-rung ladder: strip SQL comments before scanning (a commented-out column name was reading as a live one), parenthesize the existing `WHERE` body unconditionally (precedence-safe either way, so it removes depth-0 `OR` as a category rather than adding a case to detect), restructure a `WHERE` trapped inside a Jinja conditional so the tenant filter does not inherit the incremental condition, substitute a SELECT-list alias's defining expression where BigQuery cannot resolve the alias, probe the row distribution where live evidence is what decides, and resolve models with no tenant column of their own by inheritance from a covered upstream. Step 1.7 builds the wave's `ref()`/`source()` graph before any per-model work, because the two largest buckets are graph lookups and resolving them one model at a time re-derives the same graph each time. What falls off the end is `manual_review_required`, and on the reference wave that is single digits.

Rung 4's probes are evidence, not decisions: each is written to the registry at medium confidence with its query and result, ruled on at `dbt-carveout-relocate-review`, and checked by `-validate`. A probe result that contradicts an existing object-level ruling is routed back to `region-tagging-review` rather than settled in place. Registry rows carrying a human ruling are read and never overwritten by a re-run. Re-running after an upstream model gains a mechanism resolves its descendants without anyone re-triaging them.

Region tagging also gains a sibling-naming cross-check: a model named for an already-excluded family (a re-platform variant, a deprecated parallel build) is flagged as a scope question at tagging time, instead of falling through classification and adjudication to surface as an injection failure that looks like a SQL-shape problem. `/wire:upgrade` backfills the registry for a carve-out release created before v3.11.3.

---

## v3.11.2 — Shared specs actually ship, and batches stop stacking

**Released**: August 2026

Two gaps logged against the 3.11.1 migration release types, closed.

**The shared specs now ship.** A Wire command's own spec is inlined into its command file, so it needs no file on disk. The shared docs are different: specs say "follow `specs/utils/commit.md`", or cite the schema in `specs/migration/equivalency/verdict_schema.md`, and until now the build shipped none of them. It copied `TEMPLATES/`, `platform_pairs/` and `docs-site/`, and skipped `specs/` entirely, so all 30 shared paths dangled in an installed plugin. `specs/utils/migration_fleet.md` was the one that surfaced it — three references shipped across v3.11.0 and v3.11.1 with the file in neither package. Both the Claude plugin and the Gemini extension now carry the shared specs under `specs/`, in the same path form the references use, and every generated command's Path Configuration block says where they resolve (`${CLAUDE_PLUGIN_ROOT}/specs/` in the plugin; the extension folder in Gemini). The shipped set is derived by rule — referenced as `specs/<path>.md`, not registered as a command — so it cannot fall behind a new shared doc. Tier 0's lint gained check 8 to hold both halves: the build wiring, and the committed `wire/dist/` output.

**Batches do not stack.** `dbt-migration-batch-raise` now refuses to cut a batch branch from a branch that has not merged yet. `stack_depth` is the number of unmerged branches in the base chain, walked outward to the client's configured base branch; above `--allow-stack-depth` (default `0`) the run stops with `stack_depth_exceeded` and prints the chain branch by branch with each merge state. A merged ancestor counts for nothing — its commits are already in the base. An unmerged client branch counts the same as an unmerged RA one, because the deadlock comes from the dependency rather than the author. Overriding is allowed, on condition the chain's merge order goes in the PR body and in the post to the client: a stack whose order the client cannot see is a stack the client cannot merge. Two engagements a month apart each built a deep chain of dependent PRs and both ended the same way, with review stalled on the base of the chain and the whole thing consolidated late, one of them closing five PRs unmerged. Drop-on-defect batches are the replacement: an unready model is dropped and picked up by the next run, which raises independently, and the register carries the state between runs.

---

## v3.11.1 — Ship-and-verify for the tenant carve-out

**Released**: August 2026

Brings the v3.11.0 ship-and-verify machinery to the `tenant_carveout` variant, adapted to what a carve-out actually delivers: an isolation proof.

**Relocate-mode equivalency.** Models the carve-out relocated from an already-landed parent migration (`origin: relocate` in the register) no longer compare against the source platform — that re-proves the parent's translation, not the carve-out. Their comparison is now parent target project (tenant-predicate-scoped, from the new `migration.parent_target_project` key) against the tenant project's relation. Freshly-translated carve-out models keep the both-sides-predicated comparison, and every carve-out verdict records its scope and a hash of the exact predicate applied.

**Relocate feeds the pipeline.** `dbt-carveout-relocate-generate` now upserts relocated models into the migration register and chains the downstream gates by default (validate, lint, fix, pre-PR review; `--no-chain` opts out) — previously relocated models were invisible to `batch-raise` candidate derivation and the delivery stage ladder.

**Carve-out guardrails on the shipping commands.** `defer-build` gains a mechanical `tenant_write_guard` (every write lands inside the tenant project, no override) and a defer-state fallback chain ending at `--no-defer` when neither the tenant nor the parent has a usable prod manifest. `batch-raise` refuses `ship_then_verify` until the region-tagging adjudication and the DPO/legal residency review are complete. `utils-ci-parity --scaffold-from` derives parity checks from the parent repo's pipeline when the tenant repo has no CI yet.

**Fleet and spec debt.** Carve-out lane roster (region-tagging evidence, isolation verification scoped to RA-held credentials, bulk-copy monitor) with the park rule: human gates park items, they never stall lanes. And the region-tagging roles rule — a role with no name-suffix signal classifies by grant scope — closes the documented Step 2/Step 3 ambiguity; the test fixture that deliberately skipped it is now fully scored.

---

## v3.11.0 — The pipeline beyond "migrated": ship, verify, and the fleet operating model

**Released**: August 2026

The `platform_migration` release type used to end at "migrated" in the register; everything from a passing verdict to verified code on the client's main was free-form. v3.11.0 productises that tail, generalised from the first engagement to run the release at fleet scale — with the operating model itself written down: the director types intents and rulings, the orchestrating agent invokes the Wire commands and dispatches fleets of lane agents that report back through incremental state files (`specs/utils/migration_fleet.md`, including the mandatory consolidation/backstop pass over lane output).

**Four new commands.** `/wire:dbt-migration-defer-build` (cost-guarded sandbox builds: refs deferred to prod state, scratch-dataset writes only, exact-name selectors with graph operators refused by default, dry-run cost screen against per-run/daily budgets, per-project build-slot lock). `/wire:dbt-migration-batch-raise` (register-driven client PRs: deterministic eligibility table over gate policy x verdict x external-output exactness, smoke-build from the branch's own checkout, pre-raise comparison, drop-on-defect, evidence-first PR body). `/wire:utils-ci-parity` (detect the client repo's CI system and replicate its locally-runnable checks with the client's own config — the final pre-raise gate). `/wire:equivalency-post-merge-verify` (wait for the client pipeline to materialise merged models, compare production at the full bar, advance the register to `production_verified`).

**Verdict taxonomy and history.** `equivalency-validate` verdicts are now `pass` / `pass_qualified` / `diff_vintage` / `diff_availability` / `diff_schema_type` / `fail` — explanations qualify a fail, never upgrade it; every divergence is drilled to a named mechanism; verdicts bind to exact file versions and carry a run point (`standard` / `pre_raise` / `post_merge_prod`). An append-only verdict log (`migration/migration_verdict_log.csv`) preserves the dated history the current-state register cannot. Lane fan-out writes one JSON contract per lane with a deterministic single-writer merge. The register gains `delivery_stage` and `pr_url`, orthogonal to `state`.

Everything is additive: existing releases pick the new keys and columns up via `/wire:upgrade`, legacy `pass`/`fail` verdicts stay valid, and a release that never sets `gate_policy` or budgets behaves as before, minus the prose ending — `dbt-migration-fix` and `pre-pr-review` now hand off to `batch-raise` instead of "open the PR".

---

## v3.10.19 — Catch migration defects earlier, measure where they're caught, and fix the version check

**Released**: July 2026

Three changes, all following on from the widened migration gate (#150).

**Shift-left auto-fix in `dbt-migration-generate` (#167).** The per-model translation loop used to auto-fix only when the three-check equivalency comparison *failed* — so a defect that didn't break the sampled data (a bare `PARSE_JSON`, a `DIV0` NULL-coercion, an unpinned `SELECT *`, a dropped policy tag) passed and was left for a later gate, or the client, to catch. The loop now proactively applies the active pair's full deterministic rule set during translation and auto-rewrites the deterministic-and-safe ones inline, using the `dbt-migration-fix` auto/propose/decision policy — semantic, intent-dependent patterns are still only flagged, never rewritten. Four residual rules join the set: `MODEL_NOT_REGISTERED_FOR_DEPLOYMENT` (a new model missing from the deployment orchestrator's selection manifest — a documented no-op, never a false pass, when the manifest pointer isn't configured), `HARDCODED_TARGET_DATABASE_XPROJECT`, `CDC_SOURCE_NO_SOFT_DELETE_FILTER`, and `STALE_NULL_PAD_BRONZE_PRESENT` (in `migration-drift`, flag-for-restore only). And `generate` now chains `validate → lint → fix → pre-pr-review` by default (opt out with `--no-chain`), so a run leaves the gates already applied rather than stopping at "recommended next steps" — the skip that let defects reach the client on the early waves.

**Defect-provenance report (#168).** A new `migration-report-generate --lens defects` aggregates the structured findings every gate already emits into a per-wave view: which stage caught each defect (earliest of generate-inline / lint / validate / equivalency / pre-PR review), the auto-fixed vs escalated split, a client-caught count (explicitly `"not tracked"` when the optional client-review input is absent — never a silent zero), and a wave-over-wave trend so the leftward shift is visible at a glance. It surfaces a class that keeps reaching the client as a rule *candidate*; deciding to encode it stays a human call.

**`/wire:start` plugin version check fixed (#170).** The Phase 1 health check never actually detected anything — it looked for `~/.claude/plugins/wire/` and a `VERSION` file, neither of which exists, so it always reported "unknown" and never flagged an outdated plugin. It now reads the installed version from `~/.claude/plugins/installed_plugins.json` and the latest from the published plugin manifest, compares them with proper semver (so `3.10.9` reads as older than `3.10.18`), never nags when it simply couldn't reach the network, and hands you the correct current update commands.

---

## v3.10.18 — dbt snapshots migrate as a first-class object type

**Released**: July 2026

The migration commands only ever processed `models/` — dbt snapshots under snapshot-paths fell through, never audited, translated, or tested. That blocked downstream models that read them and risked silently losing SCD-2 history: re-running `dbt snapshot` from empty against the target keeps only the current state and drops every closed version. Snapshots are now a first-class migration object type across the `platform_migration` and `tenant_carveout` release types — catalogued, strategy-assigned, history-copied, translated, continued, tested, and ordered like any other object. Everything is dialect-agnostic; the SCD meta-column types and the `dbt_scd_id` hash computation are declared per platform pair.

Each snapshot is catalogued (`dbt-audit-generate` / `migration-inventory-generate`) with its strategy, keys, and dependency edges; assigned `copy_and_continue` (default) or `rebuild_from_T` (signed-off) in the strategy and register; history-copied to the exact target relation with the four `dbt_*` meta columns preserved (`bulk-copy-migration-generate`, frozen at baseline `T`); translated with its config kept byte-identical so `dbt_scd_id` doesn't re-hash and orphan the copied history, then continued with a single `dbt snapshot` run (`dbt-migration-generate`); and gated by a three-layer snapshot test — copy-parity, continuation, SCD integrity — that explicitly rejects a SELECT-only row-equivalence as sufficient (`dbt-migration-validate` / `equivalency-validate`). Batching orders each snapshot after its upstream ref and before its dependents.

**A `--snapshots` scope** (modelled on `--macros`) runs the snapshot-processing commands over snapshots alone. It makes the retrofit case clean: on a project whose models were already migrated wave-by-wave before snapshot support existed, re-run the catalog/strategy/batching steps (additive — models aren't re-translated), then migrate the snapshots on their own with `--snapshots` rather than re-running whole waves. The snapshot-history copy runs in both release types — tenant-filtered under carve-out, whole-history unfiltered in a full migration — while `bulk-copy`'s raw-table path stays carve-out-only. See the platform-migration guide for the full retrofit walkthrough.

---

## v3.10.17 — `column_order_drift` is now auto-fixed

**Released**: July 2026

Reordering a translated model's output projection back to source ordinal order is deterministic and parity-restoring — the column set is unchanged, only the order differs — so `dbt-migration-fix` now applies it automatically instead of drafting it for a consultant to confirm.

To keep that safe, `column_order_drift` is now reserved strictly for a **pure reorder**: the schema-equivalence check emits it only when the set already matches (all source columns present, every tail column allow-listed) and only the sequence differs. A set mismatch — an unexpected non-allow-listed column, or a missing source column — is the schema check's existing extra/missing-columns failure and stays escalated, since adding or dropping a column is intent-dependent. A `column_order_waived` reason still suppresses the finding, so an intentional reorder is never auto-reverted. `UNPINNED_SELECT_STAR` (W6a) stays a drafted suggestion.

---

## v3.10.16 — Column-order parity and the end of the unpinned `SELECT *`

**Released**: July 2026

In a lift-and-shift the target model's output schema is a contract — the column set *and* their order must match the source. Two gaps let that contract slip. The schema-equivalence check compared column *sets*, so a reordered projection passed clean while breaking positional consumers — UNION/INSERT by position, CSV/SAR exports, BI and reverse-ETL pinned to column order. And nothing banned an unpinned `SELECT *`, which silently gains, loses, or reorders columns as the upstream evolves. Both close the same way as the rest of the equivalency-gate work: declare the rule in the platform pair, enforce it in the command.

**W6a — unpinned `SELECT *` is now a lint error.** A model's final output projection must be an explicit column list. `SELECT *`, `SELECT <alias>.*`, and `SELECT * EXCEPT(...)` on the output projection are all `error` in `dbt-migration-lint` (`UNPINNED_SELECT_STAR`). Import and staging CTEs may `SELECT *` internally — detection tracks parenthesis depth, so only the model-producing projection is flagged, not a `*` inside a CTE, subquery, or `COUNT(*)`.

**W6b — the schema check now compares column order, not just the set.** The existing schema-equivalence check (`equivalency-validate` / `dbt-migration-generate`) reads both sides `ORDER BY ordinal_position` and compares the sequences. Source columns must come first in source order; a migration's own additions — audit/load-timestamp columns, then region/surrogate globalize keys — are allowed at the tail via a pair-declared allow-list. A positional mismatch fails as `column_order_drift`. An intentional, data-owner-signed-off reorder is recorded per model as `column_order_waived: <reason>` — mandatory by default, waivable per model, never globally off.

`dbt-migration-pre-pr-review` surfaces both before a PR is opened, and `dbt-migration-fix` drafts the fixes (reorder to source order; expand a banned `*` into the explicit source column list) as reviewable suggestions rather than committing them blind. Completes the W2–W6 equivalency-gate widening tracked on #150.

---

## v3.10.15 — Catching every spelling of the DIV0 NULL-coercion trap

**Released**: July 2026

Snowflake's `DIV0(a, b)` zeroes a zero divisor but propagates NULL inputs; `DIV0NULL(a, b)` also zeroes a NULL divisor. The faithful BigQuery forms are `IF(b = 0, 0, SAFE_DIVIDE(a, b))` and `IF(b = 0 OR b IS NULL, 0, SAFE_DIVIDE(a, b))`. Three wrong forms turn up in translated models — bare `SAFE_DIVIDE` (returns NULL on a zero divisor) and the two NULL-coercing wrappers `IFNULL(SAFE_DIVIDE(…), 0)` and `COALESCE(SAFE_DIVIDE(…), 0)` (both coerce NULL inputs to 0). The translation rule previously named only the `IFNULL` spelling, so the `COALESCE` spelling slipped through — and it is a silent divergence, so no row-level equivalency check catches it.

**The translation guide and reference now name all three wrong forms** for both `DIV0` and `DIV0NULL`, and state the faithful `IF(...)` forms explicitly.

**The divergence moved into the gate, not just the docs.** A new `DIV0_NULL_COERCION` pattern joins the snowflake_to_bigquery pair's edge-case runtime-failure set — the set `dbt-migration-pre-pr-review` reads. It is classified a silent divergence at severity `error`, because it corrupts NULL-sensitive downstream logic such as checksum and data-quality guards with no runtime error. `dbt-migration-fix` treats it as an `auto` fix: the `IF(...)` form is a deterministic, always-correct rewrite, so a flagged model is auto-corrected rather than hand-worked. Documented-but-not-enforced was the gap; the pattern set is what the automated gate actually consumes.

---

## v3.10.14 — Automating the pre-PR fix loop, so consultants adjudicate rather than hand-fix

**Released**: July 2026

The pre-PR faithfulness review (v3.10.12) finds the deploy-time defects and emits them as a structured list, but it is read-only by design — so acting on them meant a consultant hand-fixing each one and re-running the gate. That is mechanical toil for the majority of findings, which have deterministic fixes.

**A new `dbt-migration-fix` command** closes the loop. It ingests the pre-PR review findings, classifies each into one of three policies, and acts accordingly:

- **`auto`** — deterministic *and* semantically safe regardless of intent (prefix `SAFE.`, `SAFE_CAST`, re-anchor a regex, drop a redundant `TIMESTAMP()` wrap, add `IGNORE NULLS`, author a `policy_tags` when the tag map has an entry). Applied automatically, then the deterministic gate re-runs — looping, capped, until no auto-fixable finding remains.
- **`propose`** — deterministic to write but intent-dependent (a `TRIM()` on an `INT64` id might need a cast or might be spurious). Drafted into the escalation queue as a ready-to-apply suggestion, never committed silently.
- **`decision`** — needs information or judgment the loop does not have (DAG registration, an unconfirmed Bronze type, a parity-versus-correctness product call). Escalated, never guessed.

The consultant is left with only the `propose`/`decision` residue — the genuine decisions — instead of a wall of mechanical fixes. It mirrors `equivalency-fix`: detection stays read-only, fixing is a separate, explicit, re-runnable step. The expensive LLM client-review lens runs once at the end as confirmation, not inside the loop. The auto/propose/decision mapping lives in the platform pair and engagement overrides, so a client that trusts a pattern less can move it without a framework change. `--dry-run` reports the plan without editing. Ships with a behavioural test.

---

## v3.10.13 — Two more pre-PR translation guards from live migration review

**Released**: July 2026

Two additive checks in the migration pre-PR gate, both banked from a live Snowflake→BigQuery migration review where they slipped past the v3.10.12 checks. This is the feedback loop working as intended — a reviewer finding that a deterministic rule missed becomes a new rule, so the next migration inherits it.

`UNGUARDED_JSON_PARSE` now covers every unguarded JSON accessor — `JSON_VALUE`, `JSON_QUERY`, `JSON_EXTRACT*`, not just `PARSE_JSON`. An unguarded `JSON_VALUE` fails the whole incremental build on the first malformed or NULL row, where Snowflake simply returned NULL. Prefixing `SAFE.` restores the source's tolerance.

A new `STRING_FN_ON_NONSTRING` deployment type-divergence pattern flags a string function — `TRIM`, `UPPER`, `SUBSTR`, `SPLIT`, and the like — applied to a column that lands as a non-string type at the real deployment warehouse. The trigger case is a bare `TRIM()` on an id that arrives as `INT64`: it compiles fine against a validation warehouse where the column is a string, then errors at first run on the real Bronze. Only columns whose type was actually verified against deployment are safe to assume.

Both patterns are declared in each platform pair's `translation_guide.md` rule sections, so every migration inherits them, and both ship with behavioural tests.

---

## v3.10.12 — Closing the gap between "equivalent" and "deploys cleanly"

**Released**: July 2026

Wire's migration equivalency gate proves one thing well: the same rows come out, for the sampled data, on one default code path, in the validation warehouse. Deployment then fails on the surfaces that gate never exercises — a Jinja branch gated on `target.name` that a single full-refresh build never compiles, a generic test that `dbt run` never executes, an edge-case input row absent from the sample, a validation warehouse whose column types differ from the real deployment target, or a column masked at source that lands unprotected at target. A model Wire reported as equivalent could still come back from a client's PR review with defects that only fail at deploy time. This release widens the gate to cover that surface. Every check is driven by the active platform pair, so it generalises across every migration.

**`dbt-migration-validate` now exercises every rendered code path, not just one.** It compiles each model under every target profile the project defines — discovered from `profiles.yml`, never hardcoded — builds incremental models twice so the `is_incremental()` branch actually runs, and runs `dbt build` rather than `dbt run` so generic and singular tests execute. A per-model coverage report shows what was exercised rather than leaving a reviewer to assume it. A dev-only branch, an incremental-only predicate, or an unported test is now failed before a PR is opened.

**A deployment-warehouse type pre-flight**, shared by `dbt-migration-generate` and `equivalency-validate`, reads the real deployment warehouse's column types — not the scratch or sample warehouse a model was validated against — and flags the type-divergence patterns the platform pair declares: a `TIMESTAMP()` wrap on an already-typed column, a JSON function on a STRING-versus-JSON mismatch, an implicit cross-type join coercion. When the validation and deployment warehouses differ at all, it warns explicitly rather than passing silently.

**A column governance equivalence check**, separate from row-level equivalency. Row-level checks compare data and cannot see column-level security — a column masked at source but unprotected at target produces identical rows, so equivalency passes while the security posture regresses. The new check (equivalency check type 8) compares each column's protection at target against the source masking policy and fails when protection was dropped in translation.

**A new `dbt-migration-pre-pr-review` command** — a faithfulness review over the translated diff, run before a PR is opened. It composes the checks above plus the pair's edge-case runtime patterns — an uncast blank-string-to-numeric, an unguarded JSON parse, an unanchored regex — into a structured findings list with severity, `file:line`, and a suggested fix, so the defects are resolved locally instead of in the client's PR queue. Run it with `--format json --severity error` to gate CI.

Every enhancement ships with behavioural tests. The type-divergence patterns and masking mechanisms live in each platform pair's `translation_guide.md`, so a new pair inherits all four checks automatically.

---

## v3.10.11 — Catching a BigQuery clustering conflict before it ever reaches a build

**Released**: July 2026

BigQuery rejects a model that combines `cluster_by` with a top-level trailing `ORDER BY` on a full table rebuild (`Result of ORDER BY queries cannot be clustered`) — a pure static SQL-shape defect, deterministic every time the model goes through a real `CREATE TABLE ... CLUSTER BY (...) AS (...)`. Nothing caught it before this release. A model carrying the pattern could pass `dbt-migration-generate`'s inline materialisation step and `equivalency-validate`'s row-count/schema/sampling checks in one session and still fail outright the next time the same SQL ran through a real `dbt-bigquery` CTAS — whether it surfaced depended on incidental DDL-wrapping choices in how a given session executed the write, not on anything about the data. That was never a gap in equivalency validation (it correctly validates data that already materialised); it was a gap in what got checked before materialisation was attempted at all.

**New `CLUSTER_BY_ORDER_BY_CONFLICT` rule in `dbt-migration-lint`**, same category as the existing `MATERIALIZATION_DRIFT` rule — a pure static check, no BigQuery connection required. It reads `cluster_by`/`materialized` from the model's resolved manifest config (the same resolution `dbt-migration-generate` already uses), applying to `materialized: table` directly and to `incremental` too, since its first-run/full-refresh path issues the same CTAS shape. It does not grep for the `ORDER BY` keyword — it tracks parenthesis depth over the compiled SQL and only flags an `ORDER BY` at depth 0, the query's own outermost, unwrapped trailing clause. An `ORDER BY` nested inside a window function (`OVER (...)`), `QUALIFY ... OVER (...)`, an ordered aggregate like `ARRAY_AGG(x ORDER BY y)`, or a CTE's own subquery never reaches depth 0 and is correctly left alone. The fix is fully deterministic (strip the outer `ORDER BY` — clustering doesn't preserve physical row order, so it was never doing anything), surfaced as a suggested rewrite the same way every other rule in the catalogue is: never auto-applied, since `dbt-migration-lint` stays read-only.

Documented as a named gotcha in [`translation_reference.md`](https://github.com/rittmananalytics/wire-plugin/blob/main/wire/platform_pairs/snowflake_to_bigquery/translation_reference.md) — a BigQuery dialect quirk, not engagement-specific, so it fires for any migration that sets `cluster_by`.

---

## v3.10.10 — A BigQuery MCP fallback, so a known auth failure stops being handled inconsistently

**Released**: July 2026

`"Incompatible auth server: does not support dynamic client registration"` is a known, recoverable OAuth/dynamic-client-registration failure with a working alternative — the `bq` CLI, authenticated separately, does the same read/write job. Nothing in the spec told an agent to use it, so identical failures got handled inconsistently: some sessions improvised the CLI fallback and finished the batch, others hard-aborted or deferred to a manual checklist, with no record of which happened without reading every model's `.diff.md` by hand.

**New `specs/utils/bigquery_mcp_fallback.md`, referenced the same way as `migration_preflight.md` or `execution_log.md`.** It probes before every call, not once per batch — the connection has been observed to flap mid-run (works, breaks, works again), so a failed probe at the top of a batch isn't grounds to fall back the whole batch, and a fallback on one call isn't grounds to assume MCP is dead for the rest. On a probe failure it falls back to the `bq` CLI automatically — no user prompt, no silent defer — mapping compile-only checks to `bq query --dry_run`, real data reads to `bq query --format=json`, writes to `bq query` (no dry-run), and schema/listing calls to `bq show`/`bq ls`. It always passes `--location` explicitly, read from `migration.target_location` in status.md, never the CLI's own default — which caused silent US/EU dataset mismatches before this existed. Fallback usage is recorded as a per-run summary (`mcp_fallback_count`) folded into the calling artifact's own status.md/execution-log entry, not a separate log row per call. Only a genuine dual failure (MCP and the `bq` CLI both down) is still a hard abort.

**Wired into the three commands with a real hard-blocker BigQuery MCP dependency**: `dbt-migration-generate` (its MCP connectivity check and its per-model compile/run/equivalency queries), `target-setup-generate` (whose old "skip and defer to a manual checklist" behaviour on MCP failure is now the last resort, only after the `bq` CLI fallback also fails), and `equivalency-validate`. `dbt-carveout-relocate-generate`'s compile step uses local `dbt parse`/`compile` rather than the MCP directly, so it wasn't a candidate.

---

## v3.10.9 — `--wave` scoping across every migration execution command

**Released**: July 2026

`dbt-migration-generate` and `dbt-carveout-relocate-generate` were the only commands that could scope a run to one execution wave (`migration_batching.csv`'s authoritative build schedule) — despite that CSV assigning a wave to every object type it partitions, not just dbt models. `ingestion-migration-generate` and its siblings loaded every in-scope connector in one pass with no scoping flag at all.

**`--wave <id>` added to `ingestion-migration`, `reverse-etl-migration`, `orchestration-migration`, and `bulk-copy-migration`** (generate/validate/review), resolved identically to `dbt-migration-generate`'s existing wave logic but filtered to each command's own object type — connectors, reverse-ETL syncs, and orchestration jobs respectively. `orchestration-migration`'s "all dbt batches approved" prerequisite is now wave-aware too: a `--wave` run only needs that wave's dbt models approved, not the whole estate, which is what actually unblocks running orchestration migration per wave rather than only at the very end.

**`equivalency-validate` gained `--wave` alongside its existing `--batch`.** A wave spans every object type together (connectors, warehouse objects, dbt models, orchestration jobs, reverse-ETL syncs); `--batch` stays dbt-model-only, reading `dbt_audit.csv`'s topological scheme. The two are mutually exclusive. `migration-acceptance-pack-review` and `dbt-migration-review` now formally document `--wave` too — it was already usable in practice (the wave id substitutes directly into the same `batch_{N}` filename template) but had never been specified as a flag.

**Fixed a bug surfaced while doing this work**: `dbt-carveout-relocate-generate`'s manifest output was never wave-suffixed, so running it across multiple waves — the exact pattern its own tutorial worked example shows — would have silently overwritten the prior wave's manifest.

**Tenant Carve-out tutorial and reference updates.** A new tutorial section (Step 4a) walks through `dbt-carveout-relocate` for a carve-out staged after its parent migration has already landed, and every command mentioned in the tutorial now links to its definition in the [Platform Migration reference](../release-types/platform-migration#tenant-carve-out-variant).

---

## v3.10.8 — dbt-carveout-relocate, for a tenant carve-out staged after its parent migration

**Released**: July 2026

A tenant carve-out scoped **after** its parent platform migration has already landed doesn't need `dbt-migration`'s translate-and-equivalency loop — the target-dialect SQL for the carved-out tenant's models is already correct, sitting in the parent migration's dbt repo. This release adds the command that relocates it instead of re-deriving it.

**New `dbt-carveout-relocate-generate`/`-validate`/`-review` command triple.** Scope resolution mirrors `dbt-migration-generate`'s `--wave`/`--batch`/`--select` grammar, then filters to `region-tagging`'s adjudicated output (`item_type=dbt_model` and `adjudicated_ruling=carve_in`). Tenant-exclusive (`confident-region`) models are copied unchanged; models shared across every tenant (`shared-row-level`) get a `WHERE {tenant_predicate}` clause injected into their outermost `SELECT` — but only where the injection point is genuinely unambiguous (exactly one top-level `SELECT`, no top-level `UNION`/`INTERSECT`/`EXCEPT`). Anything more ambiguous is flagged `manual_review_required` rather than guessed, and any bucket that shouldn't have reached this scope at all aborts instead of being silently relocated. `-validate` re-derives every claim independently from the adjudicated CSV and the files actually on disk, never from the generate run's own report; `-review` is the human approval gate, blocked until every `manual_review_required` model is resolved.

**`region-tagging-review` now formalizes `region_tags_adjudicated.csv`** (`adjudicated_ruling`: `carve_in`/`split`/`defer`/`reassign`) as a real output artifact — this was previously only a manual spreadsheet convention on live carve-out engagements, and is now `dbt-carveout-relocate-generate`'s actual, checked input contract.

Ships with new Tier 1 behavioural tests covering the scope filter, the bucket-routing decision, and the round trip between generate's predicate injection and validate's independent re-derivation from the relocated file's own text — see [Testing Wire Itself](./testing).

---

## v3.10.7 — A tiered automated test suite for Wire itself

**Released**: July 2026

Wire's own workflow specs had never been tested against anything but eyeballing — this release builds a tiered automated test suite (Tier 0–3) covering every release type, fixes the dozen-plus spec bugs that testing immediately surfaced, aligns dbt conventions repo-wide against the company's canonical framework, and closes out a full verification pass of a real-engagement migration remediation.

**Tier 0 and Tier 1 now run on every push and PR, and gate `release.sh` itself.** Tier 0 (`wire/tests/lint_specs.py`) lints the whole spec corpus — frontmatter validity, the generate/validate/review triad shape, cross-references that actually resolve, and command registration in the packaging build script. Tier 1 extracts the deterministic logic embedded in spec prose (a coverage-classification rule, a tagging rule, a graph-selection grammar, a gating condition) into runnable Python fixture + expected-output tests, covering eight release types end to end — 28 checks in total via `wire/tests/run_all.sh`. `release.sh` now refuses to cut a release unless the full suite passes, and CLAUDE.md mandates a test for every new command, artifact, decision rule, or skill change going forward.

**That testing work surfaced and fixed a dozen-plus real spec bugs.** The dbt-development skill and all eight `dbt_*` workflow specs were quietly using a simpler, incomplete naming convention than the company's own canonical `ra_fw_core` dbt framework — realigned repo-wide, ~17 files. `droughty/generate.md` had a mode-determination bug that ignored an explicitly-set context; `workshops_review.md` was missing a meeting-context step every sibling spec has; `sprint_plan/validate.md` had two contradictory point-ceiling checks; four stub `validate.md`/`generate.md` templates had never been filled in with real content. Plus a command-registry cleanup (8 real commands added, 5 phantom ones removed) and several smaller typo/placeholder fixes.

**A real-engagement platform-migration remediation (wire#113) got a full verification pass.** All 23 tracked Wire-side fixes (W-1 through W-23) were checked against the actual codebase rather than trusting changelog prose — 21 confirmed fully implemented, 1 correctly not started and tracked separately (W-20, gated on a client decision), and the 2 that verification found partial were completed in this release.

**Two new Tier 0 regression guards close out gaps this release's own drafting process exposed.** The docs-site homepage version badge had silently drifted from the actual package version across four straight releases, because nothing in `release.sh` ever touched it — fixed at the root, and `lint_specs.py` now fails the build if the badge and the plugin manifest ever disagree again. Separately, a real client's name and engagement codename briefly leaked into this changelog, several skill files, and GitHub wiki pages during drafting — scrubbed throughout, and `lint_specs.py` gained a second permanent check that greps shipped content against a curated blocklist of confirmed-real client names so a leak like this can't ship unnoticed again. See [Testing Wire Itself](./testing) for how both checks fit into the full Tier 0–3 suite.

---

## v3.10.6 — Migration-lifecycle hardening from a real platform-migration delivery

**Released**: July 2026

A hardening pass across the platform-migration lifecycle, closing gaps a live client migration surfaced: validation order, orphan-connector handling, batching idempotency, and execution against the authoritative build schedule.

**dbt-audit-validate now catches a stale catalogue before anything else can pass against it.** Disk reconciliation — comparing the catalogue against the model files actually on disk — now runs as Check 1, first, instead of last. A substituted or stale catalogue used to be able to pass several count-based checks before the reconciliation check caught it; now nothing downstream runs against bad data.

**Orphan connectors and warehouse objects no longer default into wave 1.** `migration-batching-generate` previously fell back to placing any non-dbt object with no model consumer into wave/batch 1 — on one estate that put 105 of 168 connectors into wave 1 when only 31 belonged there, and wave 1 is what the client authenticates against first. Objects with no real model dependency now route to an explicit `NO-DEP` "no model dependency — review" bucket for human triage instead, in both partition modes. The command and its `review` companion also gained an idempotency guard, so a hand-corrected batching CSV is never silently overwritten by a blind re-run, plus a shared-reference build-priority rule, a secondary cutover-partition view, and configurable connector-alias normalization for its single-SCC build-ordered-waves fallback.

**dbt-migration-generate/lint/validate gain a `--wave` flag, resolving scope directly from `migration_batching.csv`'s build waves** — the authoritative execution schedule — instead of `dbt_audit.csv`'s finer-grained topological batches, which previously had no clean mapping to a wave. They also gained a `--config` overlay for isolated/validation runs without editing `status.md`, monorepo-aware manifest resolution via `dbt_manifest_parse.md`, a guard routing long-running builds through dbt instead of the `execute_sql` MCP tool (which enforces a hard ~3-minute timeout), a preference for `ref()` over `source()` when a source is already a migrated model, and a Bronze-schema column-existence check that substitutes `CAST(NULL AS type)` instead of emitting a reference that errors the build.

**New connective-tissue utilities**: `audit_baseline_check` fails loudly when an audit-generate command is handed a missing or empty baseline instead of silently generating off it; `utils-git-workflow` and `utils-session-summary` close the two largest "done by hand in chat" clusters from the engagement (branch-per-artifact + commit/PR sequencing, and drafting a Slack-shaped session summary from the execution log); `jira_sync` gained an opt-in full sync mode reconciling acceptance criteria and assignee. `ingestion-audit-generate` extended to Kleene, Funnel, and Amplitude, and `lineage-generate` — written but never registered in the package build — is now actually installable.

---

## v3.10.5 — Batch-zero macro & UDF pass, single-SCC batching fallback

**Released**: July 2026

Completes the batch-zero pass that `dbt-audit` has planned all along but nothing consumed, and makes migration batching reproduce the build-ordered plan that SCC-heavy estates always needed by hand.

**`dbt-migration-generate --macros` translates the shared macro layer.** The batch-zero macro plan (`audit/batch_zero_plan.json`) is the tiered list of shared macros and UDFs that must be translated before model batch 1 — a widely-used macro reaches models scattered across every batch, so it can't sit inside one. The new `--macros` scope mode reads that plan and translates the `layer: macro` Jinja/dispatched macro *definition* files in tier order (tier 0 first), mirroring the source `macros/` tree, reusing the same platform-pair guides and macro-first strategy as model translation. It's a standalone scope — not combinable with `--batch`/`--model`/`--select`, and it does not overload `--batch 0`. There's no row-equivalency loop: a macro is validated when the models that expand it compile, so it's a compile-only pass checked by `dbt-migration-validate --macros`.

**`target-setup-generate` now deploys the UDF layer.** UDFs (`create_udfs`, `fn_*` → `CREATE FUNCTION`) are warehouse DDL, not Jinja, so they belong with the other target objects rather than in `dbt-migration`. Each plan entry carries a `layer` field (`macro` | `udf`) that routes it; `target-setup-generate` translates the `layer: udf`, `action: translate` entries into tier-ordered `CREATE FUNCTION` statements in a new `05_udfs.sql`, run as target-setup Phase 1. A UDF with no direct target equivalent (`action: redesign`) is not mechanically translated — it surfaces in the MANIFEST's "UDF redesign decisions" section as an architecture choice (BigQuery ML / Vertex AI / remote UDF / in-model rewrite) that the `target-setup-review` safety gate must sign off before the affected models are translated.

**`migration-batching-generate` falls back to build-ordered waves for single-SCC estates.** When every domain cross-references every other — the domain graph is one strongly-connected component — no domain grouping can be both acyclic and declare every cross-batch edge, so the domain partition can never validate. The command now detects that and switches `partition_mode` to `build_ordered_waves`: it topologically sorts the model graph, cuts it into `--target-batches N` waves (default: the domain-group count), and makes each wave depend on the full prefix of earlier waves — trivially acyclic and edge-complete. The domain tag stays on every row for client and milestone rollup even though it's no longer the build order, and the fallback is recorded in the narrative and `status.md` (`scc_fallback: true`). `migration-batching-validate` reads `partition_mode` and applies mode-aware checks.

---

## v3.10.4 — Cube, Omni, and OAC semantic-layer options; Wire Studio and agentic_commerce removed

**Released**: July 2026

Three new semantic-layer/reporting-tool options, a real bug fix from live migration feedback, and a cleanup pass removing two low-usage features and their remaining references.

**Cube.dev, Omni Analytics, and Oracle Analytics Cloud (OAC) join LookML as semantic-layer options.** Each ships as a `wire/skills/` entry activated when the engagement's semantic layer is that tool rather than Looker: `cube` encodes RA's own Cube modeling conventions and coding standards alongside Cube's core concepts and MCP server; `omni` wraps the official `exploreomni/omni-agent-skills` and adds `omni-audit`/`omni-migration` reporting-layer migration commands (gated on `migration.reporting_tool: omni`); `dbt-to-smml` and `smml-semantic-modeling` generate and hand-author OAC's SMML (Semantic Modeler Markup Language) semantic model from a dbt project, with `oac-audit`/`oac-migration` commands for reporting-layer migration (gated on `migration.reporting_tool: oac`). OAC's dialect-specific SQL concentrates in the physical layer (connection pools, physical tables, physical joins), so its migration classification happens at the physical-table level, mirroring how Omni's classification happens at the model-view level rather than per-tile.

**`dbt-audit-generate` no longer misclassifies conditionally-enabled models as disabled.** Models whose `enabled` config resolves from a `var(...)` — in-model `config()` blocks or folder-level `+enabled` in `dbt_project.yml` — are now classified `conditional:<var_name>` and kept in migration scope regardless of the var's default resolution, with dependency edges resolved via a flags-on re-parse or a documented fallback rule. `dbt-audit-validate` independently re-scans for var-driven config to catch a model still marked `true`/`false`/null-batch that should be `conditional`.

**Wire Studio (the `wire-web-ui` browser interface) and the `agentic_commerce` release type are removed entirely**, along with every reference across docs, build scripts, and tests — both showed effectively no engagement usage against BigQuery telemetry. `USER_GUIDE_droughty.md` and `USER_GUIDE_platform_migration.md`, which duplicated content already in `USER_GUIDE.md`, are also removed, along with three stale feature-design docs for work that had already shipped.

---

## v3.10.3 — dbt audit hardening, migration batching, PII/equivalency fixes

**Released**: July 2026

A round of fixes and a new command trio, each traced back to specific feedback from a live Snowflake → BigQuery migration. Additive and backward compatible.

**`dbt-audit-generate` hard-fails on an unresolvable project** — no more silently substituting a prior release's catalogue, the failure mode that produced a stale, wrong audit undetected. It resolves nested dbt projects one level down when the configured path has no `dbt_project.yml` of its own, orders batches with a real topological sort over a parsed manifest (replacing a `ref_count` heuristic that produced hundreds of forward-reference violations), scans the macro layer for platform-specific SQL — classifying each hit macro `translate` / `redesign` / `manual-review-out-of-scope` — and produces a tiered **batch-zero macro translation plan** as a first-class artifact. `dbt-audit-validate` gains a disk-reconciliation check that independently re-derives the catalogue rather than trusting generate's self-report.

**New `/wire:migration-batching-*` trio** — partitions the migration inventory into named domain batches (independently-schedulable, multi-layer slices, distinct from `dbt_audit`'s translation batches) checked against the real dependency graph. `-review` is the client adjudication gate for composition and schedule; `-validate` re-derives the graph independently, catching a batch plan drifting out of sync with reality the way a hand-drawn plan can once the true dependencies are known.

**PII policy tags resolve automatically** — `dbt-migration-generate` looks up a tag map with a case-normalised lookup instead of requiring manual per-column authoring, flagging unresolved policies `MANUAL REVIEW REQUIRED` rather than dropping them silently.

**Equivalency pins relative-date models in live mode too** — not just under the opt-in `--baseline` freeze — closing a false-divergence gap that cost a real investigation cycle on a pilot migration. Reports are now organised at the table level with explicit column-completeness and value-match lines per table.

**Housekeeping** — Atlassian MCP endpoint updated from the deprecated `/v1/sse` path to `/v1/mcp`.

---

## v3.10.2 — Platform-migration hardening

**Released**: June 2026

Hardening from a Snowflake → BigQuery lift-and-shift: migrate models faithfully, validate them deterministically, and keep them in sync with a moving source. Additive and backward compatible.

**Faithful materialisation + override hook** — `dbt-migration-generate` now preserves each model's resolved materialisation (incremental stays incremental with its strategy/partition/cluster; table stays table), instead of a blanket `materialized: table`. An engagement can diverge via a declarative override file (`migration.materialization_overrides_path`: `default: preserve` + `overrides[]` with `select`/`exclude`/`force_materialized`); the framework ships no path, no layer names, no rules.

**Deterministic, frozen-baseline equivalency** — `migration-strategy` defines the frozen baseline (instant `T`, Snowflake zero-copy clone, BigQuery Bronze watermark, expected type-translation allow-list). `equivalency-validate` gains a baseline-pin mode (`--baseline`), a deterministic-build switch, a tier-3 value-level comparator (per-column fingerprints + normalised cross-platform row hash), run-metadata capture, and `--batch` fan-out. `migration.equivalency_baseline` is a release-level field.

**Per-model register + scheduled drift gate** — `/wire:migration-register-*` records per model: source path, last-migrated commit, BigQuery target, state, and last equivalence result. `/wire:migration-drift-*` diffs the live source against each model's last-migrated commit (`dbt ls --select state:modified`), classifies new/modified/removed, flags downstream Hightouch syncs (via a new `model_sync_map.json` from `lineage-generate`), and triggers a policy-tag regeneration when a source `meta.masking_policy` changes. Ships with on-change and scheduled CI templates.

**Housekeeping** — client engagement records relocated out of the framework repo; the client name removed from all specs, docs, templates, and fixtures.

---

## v3.10.1 — Tenant carve-out variant + Metabase reporting layer

**Released**: June 2026

A tenant carve-out variant for the platform migration release type, plus Metabase reporting-layer support. Both are additive and backward compatible — a full migration with no Metabase behaves exactly as before.

**Tenant carve-out variant** — platform migration now runs in `tenant_carveout` scope as well as the default `full_migration`, set by `migration.scope` with a `migration.tenant_predicate` captured at `/wire:new`. The carve-out reuses the whole migration command set and threads tenant scoping through equivalency — the existing checks gain the predicate on both source and target, with no new check types (min/max already lives in value sampling; checksum and aggregate totals already exist; schema stays structural) — and through the security/IAM chain: tenant-scoped vs shared role classification → a two-project / tenant-scoped IAM model with a row-level security predicate → tenant-scoped GRANTs and the RLS policy in `04_security.sql`, reusing the existing PII policy-tag taxonomy.

**New carve-out commands** — `/wire:region-tagging-*` classifies in-scope items into confident-region / shared-row-level / global-deferred buckets (candidates for adjudication, never a binary include/exclude or auto-removal; `-review` is the human adjudication gate). `/wire:data-residency-assessment-*` produces the GDPR and data-residency assessment including the legal review of the historical data window — RA prepares it as data processor and flags every point needing the client's DPO/legal determination, with `-review` as the client sign-off gate. `/wire:bulk-copy-migration-*` does a Snowflake → BigQuery bulk historical copy (BigQuery Data Transfer Service / GCS-staged) in place of re-ingestion, two-stage with an equivalency gate between pilot partition and remainder, under a scoped service account with a tenant guard. `/wire:logical-access-uat-*` proves region-scoped access isolation — `-validate` requires at least one negative test per IAM boundary in `04_security.sql`, and `-review` is the isolation-proof sign-off before cutover.

**Metabase reporting-layer support** — Wire's reporting-layer support was Looker-only. Set `migration.reporting_tool: metabase` to enable `/wire:metabase-audit-*` and `/wire:metabase-migration-*`, a general capability for any migration where the client uses Metabase, not gated by `migration.scope`. The audit catalogues collections, dashboards, cards (with SQL), database connections, and permission groups; the migration translates card SQL to BigQuery, remaps permission groups, validates on a throwaway decoy collection, and repoints the Metabase database connection from Snowflake to BigQuery in two stages with per-stage rollback (it requires a client-supplied query inventory). Both build on the imported `metabase` skill, wrapping the upstream `metabase/agent-skills`.

---

## v3.10.0 — Platform-migration hardening

**Released**: June 2026

Platform-migration hardening ahead of a full Snowflake → BigQuery migration. A series of pilot calls turned up ways the reverse-ETL and dbt-migration commands would have misfired at estate scale; this release fixes them. All changes are additive and backward compatible.

**Reverse-ETL topology — additive PR-gated syncs in the existing repo** — the default was a parallel workspace, which is wrong when Hightouch is managed by GitHub Sync: GitHub Sync carries models and syncs but not destinations, so a new workspace forces re-authenticating every destination. The default is now additive — branch the existing config repo, add target-warehouse syncs alongside the source-warehouse ones, reuse destinations in place, and stage every change as a pull request the client reviews and merges. RA never enables/disables syncs directly. Cutover is two client-merged PRs (disable source-origin, enable target-origin). Parallel-workspace and in-place re-point remain documented alternatives.

**Decoy destination mapping** — destination safety is now a decoy ID-mapping table plus a scoped credential, not a "disabled" flag. Each test sync carries a decoy destination of the same type; production destination IDs are absent until the cutover PR swaps them back; the credential can write to decoy targets only.

**Drift-aware translation** — the command reads a per-release drift manifest and won't apply the generic `VARIANT → JSON` / `JSON_VALUE` mapping to a column that lands as `STRING` under BigLake Iceberg, mirroring any reconciliation a `dbt_migration` diff already recorded.

**Re-verified audit tags and scope gate** — approach tags are re-checked before translating (re-scanning `repoint` syncs for `::`, `FLATTEN`, `QUALIFY`, `IFF`, `NVL`, `CONVERT_TIMEZONE`, and variant-path access, reclassifying to `rewrite_model` when found), and any sync whose source model isn't built on target is deferred rather than silently included.

**Reverse-ETL audit — table/custom source resolution** — `table` and `custom` model types now have their source objects resolved (previously only some `rawSql` models did, leaving ~37% of active syncs with no recorded object). The audit reports source-resolution coverage and lists unresolved syncs explicitly.

**dbt-migration — per-model transformation log to BigQuery** — a structured record per migrated object (object, batch, dialect changes, manual-review flags, confidence) is persisted to a configurable BigQuery audit table. The `.diff.md` output is unchanged; this is additive.

**New — shared migration pre-flight gate** — a shared spec referenced by both migration generate commands confirms, before a batch starts, that the source dbt project was freshly re-synced for this batch, source objects exist and have data on target, the target environment is prepared (not a playground), and (reverse-etl) the decoy mapping and scoped credential are in place. Any failure stops the command before generating.

---

## v3.9.9 — Iterative migration loop, source registration, batch DAGs, acceptance packs

**Released**: June 2026

Four improvements to the platform migration release type, driven by observations from a live engagement pilot.

**Iterative translation+equivalency loop** — `/wire:dbt-migration-generate` now embeds a per-model closed loop directly. For each model: translate → compile-check (LIMIT 0) → run on target → three equivalency checks (row count ±0.5%, schema, 1000-row column value sampling) → auto-diagnose and fix on failure → repeat up to 5 iterations. Both source and target platform MCPs must be connected before the command starts. No mid-loop manual review prompts — the loop runs autonomously for all models in the batch, then prints a results table.

**Source repository management** — two new commands manage the source dbt project snapshot: `/wire:migration-source-register <release>` records the git repo URL (or local path), branch, and models path in `status.md`. `/wire:migration-source-refresh <release>` pulls or clones the repo into a local cache. `dbt-migration-generate` checks `migration_source.last_refreshed` at startup and warns if the snapshot is older than 24 hours.

**Mermaid batch DAGs** — `/wire:migration-strategy-generate` now generates one Mermaid flowchart per batch at `artifacts/migration_strategy/dag_batch_N.md`. Initial state: all nodes grey (not started). As `dbt-migration-generate` processes each model, nodes update in-place: orange = translated/in-progress, green = equivalency passed, red = failed after 5 iterations. DAG files are embedded in the strategy document.

**Migration acceptance packs** — after all models in a batch reach terminal state, `dbt-migration-generate` auto-generates `acceptance_pack_batch_N.md` with a per-model results table, confirmation statements, Mermaid DAG embed, and sign-off block. New command `/wire:migration-acceptance-pack-review <release> [--batch N]` presents the pack for stakeholder sign-off (Approve/Reject/Hold), appends the completed sign-off to the document, and syncs to Jira and the document store.

---

## v3.9.8 — dbt node selectors for migration translation; quieter telemetry

**Released**: June 2026

`/wire:dbt-migration-generate` gains `--select` and `--exclude` flags accepting dbt's full node-selection grammar — graph operators (`+vehicles`, `vehicles+`, `+vehicles+`, `2+vehicles`, `@vehicles`), space-separated unions, comma-separated intersections, and `tag:` / `config.materialized:` / `path:` set selectors. This scopes which models a migration translates by their graph relationships — for example `--select +vehicles` translates `vehicles` plus everything upstream of it, the natural shape for a lift-and-shift pilot slice.

Wire resolves the selector itself over the source project's dependency graph — **no dbt binary is required**. The graph is read from the source project's `target/manifest.json` (a plain JSON artifact, no warehouse connection), with a fallback that parses `ref()`/`source()` and YAML config when no manifest is present. Before translating, Wire prints the resolved model list for confirmation and aborts if the selector matches nothing. `--select` cannot be combined with `--batch`/`--model`/`--models`; a bare `--select vehicles` behaves exactly like `--model vehicles`.

**Quieter telemetry** — anonymous usage tracking no longer runs as visible Bash tool calls inside every command. On the Claude Code plugin it moves to a `UserPromptExpansion` hook that fires when a `/wire:` command runs, so nothing clutters the console. Behaviour is unchanged: still anonymous, still opt-out with `WIRE_TELEMETRY=false`. The Gemini CLI extension, which has no hook system, uses a single backgrounded call instead.

---

## v3.9.7 — Migration reliability: post-execution hooks, stale artifact detection, Data Safety blocks, ingestion pre-flight

**Released**: June 2026

Post-execution hooks are now on every migration spec. All 16 migration generate and 16 migration validate commands run execution log → Jira sync → docstore sync → auto-commit after every run, bringing them into line with non-migration commands. A new `specs/utils/commit.md` utility handles the git commit step.

**Stale artifact detection** — all 16 migration generate commands now prompt before overwriting an already-complete artifact. If `generate: complete` is set in `status.md` or the output file already exists, the command asks for confirmation. First-time runs see no friction.

**Data Safety blocks** — `/wire:dbt-migration-generate`, `/wire:ingestion-migration-generate`, `/wire:equivalency-validate`, and `/wire:reverse-etl-migration-generate` now emit a named READ ONLY reminder before starting, listing blocked production project IDs from `data_safety.production_projects`. Production project IDs are collected during `/wire:new` setup for `platform_migration` releases.

**Ingestion pre-flight expanded** — `/wire:ingestion-migration-generate` now probes all ingestion tools in scope before starting, not just Fivetran. It reads the audit for every distinct tool with `include_in_migration: true` connectors and checks each one's MCP server or API credentials. Coverage: Fivetran, RudderStack, Coupler.io (MCP); Airbyte, Segment (API env vars); Stitch/other (runbook-only). Auth failures halt the run; unconfigured tools fall to the runbook path.

**`/wire:mcp` simplified** — `update` and `auth` subcommands removed (wrappers around `claude mcp` with no Wire-specific value). Now `list`, `view`, and `check` only. New `check [release-folder]` subcommand probes all MCP servers required by a release and reports CONNECTED / AUTH_REQUIRED / UNAVAILABLE / NOT_CONFIGURED per server. The platform_migration playbook session start sequence is now: `/wire:start` → `/wire:mcp check` → next command.

Other improvements: `/wire:start` adds a Recent Activity table from `execution_log.md`; `/wire:new` detects duplicate releases before creating; `/wire:target-setup-generate` outputs a `~/.dbt/profiles.yml` block to the console; Jira `state_mapping` in `status.md` overrides default workflow transition labels.

---

## v3.9.6 — MCP-driven ingestion migration, parallel dbt agents, Looker mockup refinements

**Released**: June 2026

**Ingestion migration is now MCP-driven.** `/wire:ingestion-migration-generate` probes the relevant ingestion tool's MCP server (Fivetran, Airbyte, etc.), creates new connectors on the target destination, and generates connect card URLs for credential entry — no manual UI steps beyond opening each link. Wire always creates new connectors; it never edits or re-points a source connector mid-parallel-run. The runbook fallback applies when the MCP server is unreachable.

**dbt migration now uses parallel agents within each batch.** Models are split into groups of ~5 and one `wire:migration-specialist` agent is spawned per group simultaneously — a 20-model batch runs as 4 agents in parallel. Translated models preserve the source project's folder structure (`models/staging/stripe/stg_x.sql` → `migration/dbt/staging/stripe/stg_x.sql`).

**Looker dashboard mockup** visual refinements: PNG image assets replace SVG placeholders for the logo, Create button, and toolbar strip; chart colours use the Google standard palette (`#4285F4`, `#EA4335`, `#FBBC04`, `#34A853`, `#FF6D00`, `#7E57C2`); font weight 400 globally on labels, tabs, table headers, and chart axes; KPI tile accent bars removed; tiles centred; no freshness label; no filter count badges.

---

## v3.9.5 — Auto-delegation for all generate commands + docs expansion

**Released**: June 2026

Every generate command now auto-delegates to its specialist agent — not just migration commands. v3.9.5 extends the delegation protocol to all 44 remaining generate specs across requirements, discovery, design, development, testing, deployment, and enablement.

**Key changes**:
- 11 new shared utility specs (`specs/utils/*_delegate.md`) — same 4-step protocol as the migration delegate: check agent definition, re-entrancy guard, dispatch to specialist, inline fallback
- Auto-delegation preamble added to all 44 non-migration generate specs
- Docs site: [How Wire Works](../getting-started/how-wire-works) page added to Getting Started
- Docs site: mermaid diagrams now centred sitewide
- Docs site: "First release?" info admonition added before `/wire:new` block in all 12 release-type tutorials
- Docs site: [Platform Migration](../release-types/platform-migration) `## MCP server connections` section — Snowflake, BigQuery, Fivetran, RudderStack, Coupler.io, Segment, Airbyte, Hightouch, VPC tunnel
- Homepage colour updated to `#4F60FF`, feature highlights corrected to 50+ slash commands
- `LICENSE` now included in the wire-plugin dist package

---

## v3.9.4 — Docs cleanup and bundling fix

**Released**: June 2026

Version strings and documentation pages updated to reflect v3.9.3/v3.9.4 changes. Docusaurus docs-site bundled into the plugin release via `build-packages.sh`. No spec or behaviour changes beyond v3.9.3.

---

## v3.9.3 — Migration generate commands auto-delegate to `migration-specialist`

**Released**: June 2026

All 16 migration `generate` commands now check for the `wire:migration-specialist` agent definition and dispatch to it automatically — closing the gap where `delegate.md` documented per-command auto-delegation but no individual migration spec implemented it.

**Key changes**:
- New shared utility spec `specs/utils/migration_agent_delegate.md` — 4-step delegation protocol: check for agent definition, re-entrancy guard, dispatch to `wire:migration-specialist`, inline fallback
- Auto-delegation preamble added to all 16 migration generate specs: `target-setup`, `dbt-migration`, `ingestion-migration`, `migration-strategy`, `migration-inventory`, `cutover`, `db-object-audit`, `dbt-audit`, `ingestion-audit`, `orchestration-audit`, `orchestration-migration`, `reverse-etl-audit`, `reverse-etl-migration`, `security-audit`, `migration-report`, `lineage`
- `utils/migration-agent-delegate` compiled as a registered command in the plugin so installed instances resolve the spec reference at runtime

See [Wire Agents](../advanced/wire-agents) and [Platform Migration](../release-types/platform-migration) for full details.

---

## v3.9.2 — `dashboard-mock-developer` and `mock-data-developer` agents

**Released**: June 2026

Two new specialist agents activate exclusively for `dashboard_first` releases, bringing the total to 14.

**`dashboard-mock-developer`** owns the interactive mockup phase. It generates an HTML mock immediately from requirements, iterates with you until approved, then produces three derived artifacts atomically: `dashboard_visualization_catalog.csv`, `dashboard_spec.md`, and `data_model_requirements.md`. The last file is the primary input for `data-designer` and `mock-data-developer`.

**`mock-data-developer`** handles seed data and data refactor — two time-separated phases. Phase 1: CSV seed files with referential integrity and domain-realistic distributions, allowing `dbt seed && dbt run` before any client data access. Phase 2: repoints staging models from seeds to real client sources once access is confirmed, with a written refactor plan before any code changes.

See [Wire Agents](../advanced/wire-agents) and [Dashboard-First](../release-types/dashboard-first) for full details.

---

## v3.9.1 — Fan-out parallelism for large dbt model sets

**Released**: June 2026

`/wire:delegate` gains fan-out parallelism: when a dbt layer has more than 5 models, it splits the layer into batches of 5 and runs one `dbt-developer` agent per batch in parallel. Layers remain sequential (staging → integration → warehouse); agents within each layer wave run concurrently. The same fan-out applies to `semantic-layer-developer` (by explore) and `migration-specialist` (by source system).

---

## v3.9.0 — Wire Agents Phase 1: 12 Specialists + `/wire:delegate`

**Released**: June 2026

The agent taxonomy expands to 12 specialists covering every Wire release type. The orchestration command is rewritten for local execution — no managed agents API required, no external API key beyond the user's existing Claude Code subscription.

### New specialist agents

| Agent | Release types |
|---|---|
| `discovery-analyst` | discovery, sop_discovery |
| `data-designer` | full_platform, pipeline_only, dbt_development |
| `pipeline-engineer` | full_platform, pipeline_only |
| `dbt-developer` | full_platform, pipeline_only, dbt_development |
| `semantic-layer-developer` | full_platform, dbt_development |
| `orchestration-engineer` | full_platform, pipeline_only |
| `data-quality-engineer` | full_platform, dbt_development |
| `migration-specialist` | platform_migration |
| `delivery-lead` | all release types |
| `agentic-data-stack-developer` | agentic_data_stack |
| `agentic-commerce-developer` | agentic_commerce |
| `qa-agent` | all release types |

### Key changes

- **`/wire:delegate`** replaces `/wire:orchestrate` — dispatches pending release work to specialist subagents using Claude Code's native Agent tool. Runs on the user's workstation, using their existing API key. No managed agents service needed.
- Each agent appends non-obvious decisions to `decisions.md` as it works — downstream agents and human reviewers use this as a lightweight audit trail.
- **Auto-delegation**: individual generate and validate commands now delegate to the appropriate specialist automatically. Review commands stay in the main session.
- All 12 agent definitions are bundled into the distributed plugin under `agents/`.

See [Wire Agents](../advanced/wire-agents) for full usage.

---

## v3.8.6 — Wire Agents Phase 1: Initial Eight Agents

**Released**: June 2026

First cut of the specialist agent system. Superseded by v3.9.0 which expanded the taxonomy and replaced the orchestration model.

- Eight initial agents: `dbt-developer`, `lookml-developer`, `dashboard-prototyper`, `migration-auditor`, `qa-agent`, `data-quality-agent`, `stakeholder-interviewer`, `playbook-generator`
- `/wire:orchestrate` command (replaced by `/wire:delegate` in v3.9.0)
- `status.md` gains an agents block: mode, active sessions, completed sessions
- `/wire:upgrade` surfaces `/wire:orchestrate` for releases created before v3.8.6

---

## v3.8.5 — Wire-Aware PR Template

**Released**: June 2026

- New **`/wire:utils-pr-create`** command — reads `execution_log.md` and `status.md` to auto-populate a pull request body
- `/wire:new` Step 10.5 now scaffolds `.github/pull_request_template.md` at engagement setup
- PR template sections: release folder, artifacts changed, Wire commands run, Wire commands next, Jira/Linear links

---

## v3.8.4 — dbt Migration Companion YAML Coverage

**Released**: June 2026

`dbt-migration-generate` and `dbt-migration-validate` now cover the companion schema/properties YAML alongside the model SQL.

- Explicit repointing of `sources.yml` to the target namespace (parameterised `database`/`schema`)
- Translation of source-dialect SQL inside singular tests, `where:` filters, and `dbt_utils`/`dbt_expectations` arguments
- Column-level `policy_tags`/`meta` authored into the YAML when column protection is dbt-managed
- New validate **Check 7**: enforces companion-YAML coverage — un-repointed `sources.yml`, untranslated test SQL, or dropped policy-tag config all fail

---

## v3.8.3 — Reverse ETL Parallel-Workspace Migration

**Released**: June 2026

Hightouch migration defaults changed to reduce production risk during warehouse migrations.

- **Parallel-workspace topology** (new default): clone the Hightouch config repo into a fresh workspace pointed at the target warehouse, validate with syncs disabled, then enable — leaving the source-backed workspace untouched until cutover. In-place source re-point retained as a fallback.
- Validation is now **preview-based against a frozen source baseline**: destination connections present but disabled; sync previews and record-level inspection only.
- Added **sync-level transformation review**: field mappings, computed fields, sync filters, match/identity-resolution rules, and audience inclusion/exclusion per sync — a matching model output doesn't guarantee a matching sync.

---

## v3.8.2 — `/wire:upgrade` and Wire Adoption Review

**Released**: June 2026

### `/wire:upgrade`

Brings an existing release `status.md` up to date with the current plugin version's schema.

- Adds missing YAML sections and keys from the canonical template for the release type
- Stamps `wire_plugin_version` and `last_upgraded_at`
- Surfaces new commands that weren't available when the release was created
- `--dry-run` flag to preview changes without modifying files
- Idempotent — safe to re-run. Complements `/wire:migrate` (which handles layout changes); `/wire:upgrade` handles schema drift within an already-correct layout.

### `cowork-wire-adoption-review` skill

New Wire Work plugin skill — generates structured Wire and Claude Code adoption reports from BigQuery telemetry (`ra-development.analytics.coding_agent_prompts_fact`).

Three report types:
- **Project-level**: adoption rate, command usage, session lifecycle compliance, discovery phase gap analysis, recurring manual patterns, recommendations
- **Consultant-level**: individual usage patterns across engagements, comparison to RA average
- **Company-wide**: cross-engagement analysis — what worked, what didn't, standardisation progress

Enriches from GitHub delivery repos, Jira, and Fathom meeting context when available.

---

## v3.8.1 — Platform Migration Translation Improvements

**Released**: June 2026

- Two new platform-pair translation examples: array-membership joins (`FLATTEN` / `IN UNNEST` / `ARRAY_CONTAINS`) and `ARRAY_AGG` null and struct-array semantics
- New `dbt_neutral_translation.md`: macro-first hierarchy (dbt built-in → `dbt_utils` → dispatched macro → `target.type` last) and equivalence-testing backbone for dual-target projects
- New `snowflake_to_bigquery/translation_reference.md`: exhaustive deep reference with a 25-item silent-behaviour-change checklist
- New **`/wire:dbt-migration-lint`**: static, offline pre-warehouse equivalence lint (dialect parse-check + silent-behaviour-change rules) run before the live equivalency loop
- New feature-detection tags: `flatten_join`, `array_agg`, `in_unnest`

---

## v3.8.0 — Droughty Integration

**Released**: June 2026

Integrates the Droughty schema-introspection toolkit as a first-class Wire release type. Droughty is a bottom-up, schema-driven complement to Wire's top-down document-driven workflow.

Nine new `/wire:droughty-*` commands:

| Command | What it does |
|---|---|
| `/wire:droughty-setup` | Install pinned Droughty, generate `profile.yaml` and `droughty_project.yaml` |
| `/wire:droughty-introspect` | Schema inventory: tables, columns, estimated row counts, PK/FK coverage |
| `/wire:droughty-dbml` | DBML entity-relationship diagram from live warehouse schema |
| `/wire:droughty-docs` | AI-generated field descriptions for all warehouse columns (requires OpenAI key) |
| `/wire:droughty-qa` | LangGraph data quality agent report (requires OpenAI key) |
| `/wire:droughty-stage` | dbt staging SQL + `sources.yml` from a BigQuery dataset |
| `/wire:droughty-dbt-tests` | Pattern-based `schema.yml` tests from deployed table schema |
| `/wire:droughty-lookml` | Base LookML views from deployed dbt tables; writes to `views/generated/` |
| `/wire:droughty-generate` | Full Droughty phase in sequence |

Two operating modes: **discovery/audit** (maps an existing warehouse — no dbt deployment needed) and **post-dbt** (generates the base LookML and test layer from deployed dbt models, feeding into `/wire:semantic_layer-generate`).

See the [Droughty release type](../release-types/droughty) for a full walkthrough.

---

## v3.7.x — Platform Migration, Agentic Data Stack, Snowflake

**Released**: June 2026

Major features added across the v3.7 series:

- **v3.7.7** — Full Snowflake support: estate audit via Snowflake MCP server; all Snowflake-native object types catalogued (Dynamic Tables, Streams, Tasks, Pipes, Semantic Views, masking/row-access policies). Hightouch reverse ETL audit added as a sixth `platform_migration` audit track.
- **v3.7.5** — Interactive lineage visualisation: `/wire:lineage-generate` produces a self-contained HTML dependency explorer showing the full dbt graph from raw source to warehouse object. Six layers: Ingestion → Seeds → Staging → Integration → Warehouse → DB Objects.
- **v3.7.4** — `agentic_data_stack` gains an explicit LookML views step (`/wire:ads_lookml-views-generate/validate/review`) between canonical models and the semantic layer build.
- **v3.7.3** — **Agentic Data Stack** release type: 41 new `ads_` commands across five phases (Audit, Design, Build, Validate, Deploy). Addresses governance failures — accuracy failures in analytics agents are almost always caused by too many tables or conflicting metric definitions.
- **v3.7.0** — **Platform Migration** release type: full warehouse-to-warehouse migration lifecycle (BigQuery ↔ Snowflake ↔ Databricks) with six parallel audit tracks: database objects, dbt models, dashboards, pipelines, orchestration, and reverse ETL.

---

## v3.5.x — Agentic Commerce, Droughty Preview

**Released**: May 2026

- **v3.5.0** — **Agentic Commerce** release type: AI-powered ecommerce storefront delivery. Uses Lovable for rapid base storefront generation (React 18 + Vite + Tailwind + Shopify Storefront API), GitHub bidirectional sync, and Supabase as the backend. Nine feature commands: `storefront`, `semantic_search`, `conversational_assistant`, `virtual_tryon`, `visual_similarity`, `llm_tools`, `personalisation`, `ucp_server`, `demo_orchestration`.

---

## v3.4.x — Discovery SOP, Jira/Linear, Dashboard-First

**Released**: March–May 2026

- **v3.4.9** — Dashboard-First release type: rapid Looker dashboard development from business questions without full upstream dbt build
- **v3.4.3** — Discovery SOP (canonical) release type: structured discovery following the RA Standard Operating Procedure
- **v3.4.0** — Jira and Linear issue tracking integration: one Epic per project, Tasks per artifact, Sub-tasks per lifecycle step; `/wire:utils-linear-create` for Linear project setup

---

## v3.3.x — Document Store Integration

**Released**: January–February 2026

- **v3.3.0** — Confluence and Notion document store integration: all generate commands publish artifacts to the configured store; review commands surface reviewer comments and document edits as review context. Configured at engagement setup via `/wire:new` Step 9.5.

---

## v3.0.0 — Initial Release

**Released**: October 2025

Wire Framework initial release.

- Six-phase delivery lifecycle: Requirements → Design → Development → Testing → Deployment → Enablement
- 12 release types covering the full data platform delivery scope
- Claude Code (Anthropic) and Gemini CLI (Google) runtimes
- Artifact generate/validate/review pattern with execution log and decision audit trail
- Fathom MCP integration for surfacing meeting context during reviews
