# Related Repos Schema

**Issue:** wire#381
**Script:** `wire/scripts/related_repos.py`
**Command:** `/wire:utils-repos` (`specs/utils/repos.md`)
**Test:** `wire/tests/core/validate_related_repos.py`

An engagement can list the client's other repositories once, so a session in
one repository can look up code and history in the others. Lookups are read
only and cited by repo and commit.

Three files hold the data. Only the first is committed.

| File | Committed | Holds |
|---|---|---|
| `.wire/engagement/context.md`, `related_repos:` | yes | The list: what each repo is and where it lives on GitHub |
| `.wire/local/repos.yml` | no (git-ignored) | Where this person's own clone of a repo is |
| `.wire/local/repos_state.json` | no (git-ignored) | The commit and time of the last refresh, per repo, written by the script |

## 1. `related_repos:` in `context.md` front matter

```yaml
related_repos:
  - id: airflow                       # short name used in commands and citations
    github_url: https://github.com/<org>/<repo>
    default_branch: main              # optional, default main
    role: orchestration               # see the list below
    paths: [dags_*/, plugins/]        # optional: where the relevant code is
    description: Airflow DAGs that land sources and schedule dbt runs
    lookup: on_request                # optional: on_request (default) | offer | auto
```

| Field | Required | Rule |
|---|---|---|
| `id` | yes | Lower case letters, digits, `-` and `_`. Unique. `client_repo` is reserved (below). |
| `github_url` | yes | `https://`, `git@host:org/repo` or `file://`. The last two path parts are the org and repo. Never a user, password or token: git uses the person's own access. |
| `default_branch` | no | The branch that is fetched and read. Default `main`. |
| `role` | yes | `code`, `dbt`, `orchestration`, `ingestion`, `lookml`, `omni`, `infrastructure`, `other`. `/wire:work` uses it to pick which repos to offer a lookup in. |
| `paths` | no | Globs for where the relevant code is. A glob ending in `/` means everything under that folder. `find` searches only these unless `--path` is given. |
| `description` | no | One line. |
| `lookup` | no | `on_request` (default): look only when the person asks. `offer`: a command may offer a lookup; it runs only if the person accepts. `auto`: reserved for later; treated as `offer` in this release. |

Grammar. The script reads this block without a YAML library, so keep to this
shape: a list of flat mappings, one key per line, `paths` as an inline list
(`[a, b]`) or a block list under `paths:`. Comments start with `#`.
`/wire:utils-repos add` writes entries in this shape.

**`client_repo` is one entry.** When `context.md` has `client_repo:` with a
`github_url` (from `repo_mode: dedicated_delivery`), it is read as one more
entry: `id: client_repo`, `role: code`, its `default_branch`, and its committed
`local_path` as the local copy. If a `related_repos` entry has the same URL,
`client_repo` is not listed a second time. `client_repo` is never written or
removed by the script; edit it by hand.

## 2. `.wire/local/repos.yml`

Where this person's own clone is, one line per repo, `id: path`:

```yaml
# Where my copies are. Personal: not committed.
dbt: /Users/me/code/analytics-dbt
airflow: ~/code/composer-dags
```

It overrides `client_repo.local_path`. A repo with no line here and no
committed `local_path` is cloned by Wire (section 4). The `.wire/local/`
folder must be git-ignored; `/wire:new` and `/wire:adopt` add the line, and
the script adds it the first time it writes there.

## 3. `.wire/local/repos_state.json`

Written by `refresh`. Never edited by hand. One record per repo id:

```json
{
  "airflow": {
    "status": "ready",
    "commit": "<full commit id>",
    "fetched_at": "2026-10-30T12:00:00Z",
    "refreshed_at": "2026-10-30T12:00:00Z",
    "kind": "cache",
    "path": "/Users/me/.wire/repos/<org>/<repo>"
  }
}
```

| `status` | Meaning |
|---|---|
| `ready` | The last refresh fetched the default branch; `commit` is what it read. |
| `stale` | The last refresh failed but an earlier one worked; `commit` and `fetched_at` are from that earlier one, `reason` says why this one failed. |
| `unreachable` | No refresh has worked; `reason` says why (no access, not found, not a git repository). |

`list` adds two states that are not stored: `not refreshed` (a local copy has
the branch but this engagement has not refreshed it; it is read at its current
tip) and `not fetched` (no local copy).

The state file holds no URL and no credential.

## 4. Local copies

| Kind | Where | Refresh runs | Read at |
|---|---|---|---|
| `own` | the path in `repos.yml`, or `client_repo.local_path` | `git fetch origin <branch>`: moves `refs/remotes/origin/<branch>` only | `origin/<branch>` (not the branch checked out) |
| `cache` | `~/.wire/repos/<org>/<repo>/` (`WIRE_REPOS_HOME` overrides the root) | first `git clone --bare --filter=blob:none --single-branch`, then `git fetch` of the branch | `refs/heads/<branch>` |

Git runs with `GIT_TERMINAL_PROMPT=0`, so it never asks for a password: a
repo the person cannot reach fails and is reported. `FETCH_HEAD` is not
written.

## 5. Rules

1. **Read only.** Nothing commits, pushes, checks out, branches, or writes a
   file in a related repo. In a person's own clone the only change is the
   remote-tracking ref a fetch moves.
2. **Fresh on request.** Only `refresh` touches the network. `list`, `find`
   and `check` read what is on disk.
3. **Cite.** A finding is cited as `<id>@<short commit>:<path>` (with
   `:<line>` for a line), using the commit the last refresh recorded.
4. **On request first.** A session looks in a related repo when the person
   asks, or when a command offers a lookup and the person accepts.
5. **Nothing private leaks.** The entries are client data in the client's
   repository. Nothing about them ships in Wire.
