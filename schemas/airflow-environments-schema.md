# Airflow Environments Schema, v1

`.wire/engagement/airflow_environments.yml` describes a client's Airflow
environments: where each one lives, which branch feeds it, and where Wire may
copy files. It lives in the client's repo and is edited by the client's team.
Wire ships no environment values; every value the Airflow skill, the deploy
check and the tested-in-dev check use comes from this file.

Read by:

| Reader | Uses |
|---|---|
| `wire/skills/airflow/SKILL.md` | Environment names, projects, regions, worker sizes, the fan-out cap |
| `wire/scripts/airflow_deploy.py` and `/wire:utils-dev-deploy` | `deploy`, `protected`, each environment's `bucket`, `dags_prefix` and `repo_root` |
| `/wire:utils-dev-test-evidence` | The dev environment's bucket and project, to fetch the deployed copies and read Cloud Logging |

`/wire:adopt` proposes a first version from an existing Airflow repo (Cloud
Build files, branch rules); the client's team checks it and commits it. If
the file is missing, the skill and both commands stop and say so. They never
guess an environment.

---

## Structure

```yaml
schema_version: 1
environments:
  - name: dev                              # short name, used on the command line
    composer_environment: example-composer-dev
    project: example-data-dev
    region: europe-west1
    bucket: example-composer-dev-bucket    # with or without gs://
    dags_prefix: dags/                     # folder in the bucket that holds DAGs
    repo_root: dags/                       # repo folder that maps onto dags_prefix
                                           # ("" with include: ["dags_*/**"] when the repo
                                           #  root maps onto dags/)
    exclude: ["dags/tests/"]               # never deployed (with .git/, .github/, .wire/,
                                           #  .claude/, .codex/)
    branch: develop                        # branch that deploys here through CI
    airflow_version: "2.10"
    workers: {cpu: 2, memory_gb: 7.5, min_count: 1, max_count: 3}
    max_mapped_tasks: 8                    # the fan-out cap for this environment
  - name: prod
    composer_environment: example-composer-prod
    project: example-data-prod
    region: europe-west1
    bucket: example-composer-prod-bucket
    dags_prefix: dags/
    repo_root: dags/
    branch: main
    workers: {cpu: 4, memory_gb: 15, min_count: 2, max_count: 6}
    max_mapped_tasks: 32

deploy:
  allowed: [dev]                           # environments Wire may copy files to
  forbidden: [prod]                        # never, whatever allowed says

protected:
  paths:                                   # repo or bucket paths Wire never writes
    - path: dags/live_only/
      reason: "Runs live in dev only; changed by the platform team."
    - path: dags/vendor_sync.py
      reason: "Not in the repo; uploaded by the vendor."
  dag_ids:                                 # DAGs whose files Wire never deploys
    - dag_id: finance_month_end
      reason: "Owned by finance; deployed by their own pipeline."
```

---

## Field reference

### `environments` (required, at least one)

| Field | Required | Notes |
|---|---|---|
| `name` | yes | Unique. The target named on the command line. |
| `composer_environment` | no | Cloud Composer environment name. Absent for a self-managed Airflow. |
| `project` | yes | Cloud project that holds the environment and its logs. |
| `region` | no | Composer region. |
| `bucket` | yes | The environment's bucket. `gs://` is optional. |
| `dags_prefix` | no | Folder in the bucket for DAG files. Default `dags/`. |
| `repo_root` | no | Repo folder that maps onto `dags_prefix`. Default `dags/`. A file outside it is refused. `""` maps the repo root onto `dags_prefix`; it needs `include`. |
| `include` | with an empty `repo_root` | Glob patterns on repo paths. When set, a file must match one. `*` also matches `/`; a pattern ending in `/` covers its folder. Example: `["dags_*/**"]` for DAGs in top-level `dags_*` folders. |
| `exclude` | no | Glob patterns on repo paths that are never deployed, for example `["dags_*/tests/"]`. `.git/`, `.github/`, `.wire/`, `.claude/` and `.codex/` are always excluded. |
| `branch` | no | The branch whose CI deploys to this environment. Read by `/wire:adopt` and the skill; the deploy check does not use it. |
| `airflow_version` | no | Read by the skill to pick version-specific advice. |
| `workers` | no | Worker sizes, for the skill's capacity advice. |
| `max_mapped_tasks` | no | The fan-out cap DAGs read from config (rule AF-005). |

### `deploy` (required)

| Field | Notes |
|---|---|
| `allowed` | Environment names Wire may copy files to. Normally one: dev. |
| `forbidden` | Environment names Wire never copies to. A name in both lists is forbidden. |

### `protected` (optional)

| Field | Notes |
|---|---|
| `paths` | List of `{path, reason}`. A path names a file, or a folder and everything under it (with or without a trailing `/`). Matched against the repo path and the bucket path of each file. |
| `dag_ids` | List of `{dag_id, reason}`. A file that defines one of these DAG ids is refused. Ids are read with `ast` from `DAG("x")`, `DAG(dag_id="x")`, `@dag(dag_id="x")` and functions decorated with `@dag`, including ids built from module-level string constants, f-strings and `+`. An id built at run time (a loop variable, a config value) is read as a pattern: `f"stock_{region}"` is `stock_*`. The file is refused when a protected id fits the pattern, because the script cannot confirm it. |
| `unreadable_dag_ids` | `{allow: true, reason}`. Allows files whose DAG id is wholly unknown before run time (`dag_id=config["dag_id"]`), which are otherwise refused whenever `dag_ids` is not empty. Use it only when the team protects those DAGs by `paths`. A partly known id is still matched as a pattern. |

---

## Deploy rules (`wire/scripts/airflow_deploy.py check`)

Each file is allowed or refused, with the reason. A file is refused when:

1. Its path is absolute, or contains `..`.
2. The target is not an environment in the file, is not in `deploy.allowed`,
   or is in `deploy.forbidden`; or the environment has an empty `repo_root`
   and no `include`.
3. It is outside the environment's `repo_root`, under a built-in exclusion,
   matches an `exclude` pattern, or matches no `include` pattern.
4. It matches a `protected.paths` entry, in the repo or in the bucket.
5. Git does not track it, or it does not exist.
6. It is a Python file that does not compile.
7. It defines a DAG id in `protected.dag_ids`, or a DAG whose id is built at
   run time and could be one (see `protected.dag_ids` above).

If any file is refused, `plan` and `run` copy nothing. A deploy copies one
file at a time with `gcloud storage cp`, never syncs a folder, and never
deletes.

## Bucket check (`verify-bucket`, and the first step of `run`)

The script asks Cloud Composer for the environment's DAG folder
(`gcloud composer environments describe <composer_environment> --project
<project> --location <region> --format "value(config.dagGcsPrefix)"`) and
compares it with `gs://<bucket>/<dags_prefix>`. A mismatch, or an
environment without `composer_environment`, `project` or `region`, is
refused and nothing is copied. A self-managed Airflow, which has no Composer
environment to ask, passes `--skip-bucket-check` to `run`.

`gcloud` is found on `PATH` (as `gcloud.cmd` on Windows) unless `--gcloud`
names it.
