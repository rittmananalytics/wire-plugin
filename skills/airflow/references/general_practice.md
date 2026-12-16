# General Airflow practice

Guidance for Airflow 2.x (2.4 and later) and Cloud Composer 2 and 3 that
needs judgement, so no script checks it. The rules a script can check are in
`conventions/airflow.yml`. The general-practice ones (AF-101 to AF-106) and
the secrets and id rules (AF-008, AF-009) are listed at the end with their
false-positive notes. Sources: the Apache Airflow "Best Practices",
"Dynamic Task Mapping", "Tasks" and "Deferrable Operators" pages, and the
Cloud Composer guides on DAG authoring, troubleshooting DAGs and scaling.

## Tasks

1. **Idempotent tasks.** Running a task twice for the same logical date gives
   the same result. Write with partition overwrite, `MERGE` on a key, or
   delete-then-insert for the interval. Never a bare `INSERT` or append.
2. **Use the logical date, not the clock.** Read `{{ ds }}`,
   `{{ data_interval_start }}` and `{{ data_interval_end }}`, never
   `datetime.now()`, inside tasks. A re-run or backfill then processes the
   interval it is for.
3. **Safe re-runs and backfills.** Check that clearing a task, or running
   `catchup` or a backfill over a past range, does not double-load. If a task
   cannot be re-run safely, say so in its `doc_md`.
4. **Retries.** Set `retries` and `retry_delay` for tasks that call external
   systems. Composer may set `core.default_task_retries` for the environment;
   read it before adding retries to every task. Not script-checked: a missing
   `retries` is often deliberate or set environment-wide.
5. **Timeouts.** Set `execution_timeout` on tasks that can hang (API calls,
   long queries), so a stuck task fails and alerts instead of holding a slot.
6. **Owner.** Set `owner` to the team, so the UI shows who to ask. Not
   script-checked: many estates leave the default and track owners elsewhere.
7. **Log what the task did.** Tasks and the helpers they call log their
   inputs (the interval, the table or file list), row counts read and
   written, files written, and each decision that changes what runs (a
   skipped load, a branch taken, a retry of a partial batch). Use the task
   logger (`logging.getLogger(__name__)` or `airflow.task`), not `print`.
   A failed run can then be read from the task log alone, by a person or by
   an AI tool reading Cloud Logging. Never log a secret, or rows that may
   hold personal data. Not script-checked: what is worth logging is a
   judgement.
8. **Failure callbacks.** Set `on_failure_callback` on every DAG, in
   `default_args` or on the DAG, so a failure reaches the team without
   anyone opening the UI. Use the repo's alerting helper where it has one
   (AF-001). Add `on_retry_callback` only where a retry needs attention.
   Not script-checked: some estates alert from Cloud Monitoring instead.

## Data between tasks

9. **XCom is for small values.** Pass a path, a table name or a row count,
   not data. XCom lives in the metadata database (or a custom backend); large
   values slow the database and can fail. Composer's database is shared by
   the scheduler and the web server.
10. **No shared mutable state.** Do not change a module-level object (a
   shared `default_args` dict imported from a helper, a list) inside a DAG
   file; every DAG that imports it sees the change, in parse order. Copy it
   first (`{**SHARED_ARGS, "retries": 3}`). Not script-checked: telling a
   mutation from a read across modules needs more than one file.

## Concurrency and resources

11. **Pools for shared limits.** Use a pool when several DAGs call the same
   system (one warehouse, one API with a rate limit). Size it from the
   system's limit, not from the worker count.
12. **Caps per environment.** Fan-out caps, pool sizes and `max_active_runs`
    differ between dev and production. Read them from the environment's
    config so dev does not need production-sized workers.
13. **Deferrable operators.** For long waits (a job in another system, a
    file that arrives late), use the deferrable version of the operator or
    sensor (`deferrable=True`) so the wait runs in the triggerer, not in a
    worker slot. Composer needs a triggerer configured; check the
    environment before relying on it.
14. **Sensors or schedules.** A sensor that waits for an upstream DAG every
    day may be better as a dataset-triggered schedule (`schedule=[Dataset(...)]`,
    Airflow 2.4 and later), or as a fixed schedule after the upstream's
    known finish time. Use a sensor when the upstream time varies and the
    wait has a clear timeout.
15. **Map length.** A mapped task over a list longer than
    `core.max_map_length` (1024 by default) fails. Batch the inputs.

## Parsing

16. **Keep parse time short.** The DAG processor parses every file every
    `min_file_process_interval` (30 seconds by default) and times out a file
    after `dag_file_processor_timeout`. Heavy imports (pandas, cloud client
    libraries) belong inside tasks.
17. **Dynamic DAGs from config.** Generate several DAGs from a local YAML
    file at parse time if needed, but never from a network call or a
    database query. See "Several DAGs with the same logic" below.

## Several DAGs with the same logic

Mapped tasks cover inputs that vary within one run. When DAGs share their
logic but differ in schedule or settings (dbt runs on different schedules,
the same export for several partners), keep the logic once (AF-004):

18. **A DAG factory in a shared module.** A function that takes one config
    entry and returns the DAG. The entry holds what differs: `dag_id`,
    `schedule`, `start_date`, `catchup`, `tags`, `params`, caps.
19. **One YAML entry per DAG.** Adding a DAG means adding an entry, not
    copying a file. Each entry follows the rules a hand-written DAG does: a
    fixed `start_date` (AF-102), `schedule` (AF-105), caps from config
    (AF-005), no secrets (AF-008).
20. **A generator file in the DAGs folder.** It reads the YAML at parse
    time (a local file read, allowed under AF-104) and calls the factory
    once per entry. A DAG built inside `with DAG(...)` registers itself in
    Airflow 2.4 and later; otherwise assign it to `globals()[dag_id]`. The
    file must contain the words `airflow` and `dag` (AF-006).
21. **Protect by path.** DAG ids that come from YAML cannot be read by
    `airflow_deploy.py`, so protect such DAGs with `protected.paths` in the
    environment file, and set `unreadable_dag_ids: {allow: true, reason}` if
    `protected.dag_ids` is also used. AF-009 does not judge these ids.

## Composer specifics

22. **Bucket layout.** `dags/` is parsed; `plugins/` is loaded on the
    workers and scheduler; `data/` is synced to workers only. A file in the
    wrong folder is silently not seen.
23. **Sync delay.** Files in the bucket reach the scheduler and workers
    through a sync that can take a few minutes. Check the parse after upload
    before triggering a run.
24. **Environment upgrades.** Pin provider versions in the environment's
    PyPI packages and test an Airflow or Composer version upgrade in dev
    first.

## Airflow 3 changes to plan for

25. `schedule_interval` and `timetable` arguments are removed: use
    `schedule` (AF-105).
26. `airflow.contrib`, the `*_operator` modules, `DummyOperator` and
    `days_ago` are removed (AF-106). Standard operators move to the
    `apache-airflow-providers-standard` package.
27. `catchup` defaults to `False`. Set it on every DAG so behaviour does not
    change on upgrade.
28. Tasks no longer reach the metadata database directly; code that opens a
    database session in a task must move to the Task SDK or the REST API.
29. `execution_date` is replaced by `logical_date` in context and templates.

## Script-checked rules and their false-positive risk

| Rule | Detected with `ast` | False-positive risk |
|---|---|---|
| AF-008 secrets in code | A keyword, variable, dict key or YAML key named `password`, `token`, `api_key`, `secret`, `client_secret`, `private_key`, `access_key` (or ending `_<name>`) that holds a non-empty literal; a private key header or Google API key anywhere | Low to medium. A name like `split_token = ","` is flagged; disable with a reason or rename. Jinja, `${...}` and Secret Manager paths are not judged. The finding never prints the value. |
| AF-009 renamed ids | DAG and task ids in the base version of the changed and deleted files that no branch version has (`--changed-from` only) | Low. A rename the ticket asks for is expected: give it a disposition. Ids built at run time are not judged. |
| AF-101 `Variable.get` at module level | A call named `*.Variable.get` outside any function body | Low. A file that sets up a secrets backend cache may accept it; justify in the PR. |
| AF-102 moving `start_date` | A `start_date` keyword or dict key whose value calls `now`, `utcnow`, `today` or `days_ago` | Low. |
| AF-103 long poke sensor | A call named `*Sensor` with no `mode="reschedule"` and no `deferrable`, whose timeout is absent (7 days) or a literal over the limit | Medium. A sensor on a dedicated pool sized for waits is a choice; a client can disable the rule with a reason. Timeouts read from config are not judged. |
| AF-104 module-level I/O | A call starting `requests.`, `httpx.`, `urllib.request.`, `subprocess.`, or `bigquery.Client`/`storage.Client` outside a function | Low. Opening local config files is allowed. |
| AF-105 `schedule_interval` | The keyword on a `DAG(...)` or `@dag(...)` call | Low. |
| AF-106 deprecated imports | `import` and `from ... import` of the listed modules and names | Low. |

Considered and left to judgement (too many false positives for a script):
missing `retries` (often set environment-wide), tasks with no `owner`,
`catchup` not set explicitly (Composer can set the default), shared mutable
`default_args` (needs more than one file), and literal cron schedules (fine
in a single-environment estate; AF-003 covers estates that keep schedules in
config).
