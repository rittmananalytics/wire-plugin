"""Which files an artifact owns: the trees a lane may write, and the files
whose change after a passing validate makes the validate stale (wire#481).

Moved here from the Wire CLI (cli/wire_cli/lanes.py) so the gate script and
the Grok and Codex packages, which ship studio/ but not always cli/, give the
same answer. The release type's `owns:` decides when it is declared.
"""

from __future__ import annotations

from pathlib import Path

# Artifacts whose code lives in a dbt project; the project may sit in a
# folder of the repository (`dbt/dbt_project.yml`) rather than at its root.
DBT_ARTIFACTS = ("dbt", "data_refactor", "data_quality")


def _dbt_dirs(repo: Path | None) -> list:
    """Top-level folders holding a dbt_project.yml, besides the root."""
    if repo is None or not Path(repo).is_dir():
        return []
    return sorted(p.parent.name for p in Path(repo).glob("*/dbt_project.yml"))


# The client-code trees a development artifact writes, beside its release
# folders. Only the ones that exist in the repository are granted. A dbt lane
# refused for writing models/ (seen live) is a lane that cannot do its job.
CODE_TREES = {
    "dbt": ("models", "tests", "macros", "seeds", "snapshots", "analyses", "dbt_project.yml", "packages.yml"),
    "data_refactor": ("models", "tests", "macros", "seeds", "snapshots", "dbt_project.yml"),
    "data_quality": ("models", "tests", "macros"),
    "pipeline": ("pipelines", "ingestion", "functions", "src", "cloud_functions"),
    "semantic_layer": ("models", "views", "explores", "lookml", "dashboards", "cube", "semantic_models"),
    "lookml_model": ("views", "explores", "models", "dashboards"),
    "looker_content": ("dashboards", "looks", "views"),
    "orchestration": ("dags", "orchestration", "dagster", "airflow", "jobs", ".github/workflows"),
    "dbtcharts": ("charts",),
    "agents_schema": ("agents.yml", ".github/workflows", "skills"),
    "data_app": ("apps",),
    "deployment": (".github/workflows", "deploy", "infra", "terraform"),
    "omni_model": ("omni", "models"),
    "omni_content": ("omni", "documents"),
}


def default_owns(release: str, artifact: str, graph_entry: dict, repo: Path | None = None) -> list:
    """The trees a lane for `artifact` may write, when the release type does
    not say: the artifact's folder under the release, the release's dev/ (and
    test/, deploy/) tree for development-phase work, and the client-code
    trees the artifact writes (CODE_TREES) that exist in the repository."""
    declared = (graph_entry or {}).get("owns")
    if isinstance(declared, list) and declared:
        # The release type says (`owns:` per artifact in the registry). Paths
        # under .wire/ are always the lane's; a client-code path counts only
        # where it exists in the repository, as with CODE_TREES below.
        out = []
        for o in declared:
            path = str(o).replace("{release}", release).replace("{artifact}", artifact).rstrip("/")
            if path.startswith(".wire/") or repo is None or (repo / path).exists():
                out.append(path)
            if artifact in DBT_ARTIFACTS and not path.startswith(".wire/"):
                # the dbt project may sit in a folder: dbt/models for models
                for sub in _dbt_dirs(repo):
                    if (repo / sub / path).exists():
                        out.append(f"{sub}/{path}")
        return out
    owns = [f".wire/releases/{release}/artifacts/{artifact}"]
    phase = (graph_entry or {}).get("phase", "")
    if phase in ("development", "testing", "deployment"):
        owns.append(f".wire/releases/{release}/dev")
    if phase == "testing":
        owns.append(f".wire/releases/{release}/test")
    if phase == "deployment":
        owns.append(f".wire/releases/{release}/deploy")
    if "design" in phase or phase in ("requirements",):
        owns.append(f".wire/releases/{release}/{phase}")
    for tree in CODE_TREES.get(artifact, ()):
        if repo is None or (repo / tree).exists():
            owns.append(tree)
        if artifact in DBT_ARTIFACTS:
            for sub in _dbt_dirs(repo):
                if (repo / sub / tree).exists():
                    owns.append(f"{sub}/{tree}")
    return owns
