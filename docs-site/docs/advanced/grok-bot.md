---
sidebar_position: 21
title: Grok Bot (experimental)
---

# Grok Bot (experimental)

Grok Bot loads Grok Build plugins. The Claude Code plugin is a different package, so it does not load there. Wire ships a separate package for Grok Bot. It is experimental. The Claude Code plugin remains the reference runtime for client delivery.

## What Grok Bot loads

A Grok Build plugin has a `.cursor-plugin/plugin.json` manifest, skills, agents, rules, command hooks and `mcp.json`.

The Claude Code package differs on each of those:

| Grok Bot expects | The Claude Code package ships |
|---|---|
| `.cursor-plugin/plugin.json` | `.claude-plugin/plugin.json` |
| A small set of skills | One command file per Wire command |
| Command hooks that read JSON on stdin | TypeScript function hooks in the Wire mod |
| One markdown file per agent | `AGENT.md` directories |
| `mcp.json` with working server addresses | `.mcp.json` (Fathom is added by each organisation) |

The Grok CLI can read Claude plugins. That still leaves the function hooks and the command files, so the Claude package is the wrong artifact.

## What the package contains

The package is `wire/dist/grok-plugin/` (a marketplace, with the plugin in `wire/`), built by `wire/scripts/build-packages.sh` from `wire/packaging/grok-plugin/`.

- One `/wire` skill. It reads the command catalogue and then the single specification it needs.
- The dbt, LookML and Cube authoring skills.
- The 13 lane agents as `agents/*.md`.
- 14 slash commands for the top-level Wire commands (`/wire-start`, `/wire-new`, `/wire-status`, `/wire-work`, `/wire-help` and others). Each hands off to the `/wire` skill.
- A plain-language rule, applied on every turn, and a Wire guide rule, loaded when the conversation is about Wire.
- The three lane rules (no sub-agent, writes only under `Owns:`, no writes to `status.md` or `execution_log.md`) and the convention lint, run by the `/wire` skill in a lane and as command hooks where the host runs them. The rules apply only when `WIRE_INVOKED_BY=lane`.
- `mcp.json` for Atlassian, Context7, Coupler.io, Airbyte and Amplitude. Fathom has no public URL, so each organisation adds its own.

## Install

The package is published on its own, at [rittmananalytics/wire-grok-plugin](https://github.com/rittmananalytics/wire-grok-plugin). That repository is public. The Wire source repository is not required.

```bash
git clone https://github.com/rittmananalytics/wire-grok-plugin.git
grok --plugin-dir wire-grok-plugin/wire
```

Or copy `wire-grok-plugin/wire` to `~/.grok/plugins/wire`.

For a team in Grok Bot, a team admin imports the repository as a team marketplace. Its `.cursor-plugin/marketplace.json` lists the `wire` plugin in the `wire/` folder. The hooks run `python3`. Grok loads them from the plugin's `hooks/hooks.json`, which needs `"version": 1` (Wire 4.6.15 and later). Do not also copy them into a user-level hooks file: both would load and each hook would run twice.

Maintainers build the same tree at `wire/dist/grok-plugin/` and the release script pushes it to the public repository.

## Run a command

Start with `/wire-start`, or `/wire-new` on a repository with no `.wire/` folder. Any other command runs through the skill:

```text
/wire status 02-data-foundation
/wire dbt-generate 02-data-foundation
```

The skill reads `skills/wire/references/commands.json`, then the matching file under `specs/`, and follows it.

## What is not in this package

- The Wire mod: the status band, the release-context prompt section, and `/wire-approve`, `/wire-park` and `/wire-handoff`. The command specifications carry the same record keeping.
- Usage telemetry.
- The orchestrator, the release claim and the spend ledger. Those stay in the Wire CLI. Set `WIRE_INVOKED_BY=lane` and the lane variables, and the `/wire` skill and the hooks enforce the three lane rules.

`WIRE_ENFORCE=false` turns the lane rules off. `WIRE_LINT=false` turns the convention lint off.

`WIRE_HOOK_LOG=<path>` appends one JSON line per hook call: time, event, tool, the files a write names, the lane label, the decision and its reason, and on a write the number of lint notes. It is the record that the hooks ran on a lane's own tool calls. An orchestrator can check it before it accepts a lane's work, rather than probing the hook afterwards. A failed write to the log never blocks a call.

Grok Build cloud agents do not run a loaded plugin's own `hooks.json` (wire#473). So in a lane the `/wire` skill runs the same checks itself through `scripts/grok_hooks.py`: `lane-start` before any other step, `check-write` before each write, `check-shell` before a shell command that writes (the command on standard input through a quoted heredoc), `check-spawn` before a sub-agent, and `lint` after writing a dbt, LookML, Cube, dbt Charts or Airflow file. Exit 2 is a refusal. Each call writes a `WIRE_HOOK_LOG` line with `"source": "command"`; a line from a host hook has `"source": "hook"`. `lane-start` records whether any hook line is in the log yet, so the log shows whether the host ran the hooks. The checks read the lane from the environment (`WIRE_LANE_BRIEF`, or `WIRE_LANE_LABEL` and `WIRE_LANE_OWNS`), so the orchestrator must set it; a brief only in the prompt makes `lane-start` exit 1. Where the host runs them, the hooks are a second layer. Do not add a `.cursor/hooks.json` to the client repository to make them run.
