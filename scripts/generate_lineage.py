#!/usr/bin/env python3
"""
Wire — generate interactive dbt lineage HTML for a platform migration release.

Usage:
    python3 wire/scripts/generate_lineage.py \
        --dbt-path ./bigquery_source_dbt \
        --release-path .wire/releases/01-bigquery-to-snowflake

    # Optional title override:
    python3 wire/scripts/generate_lineage.py \
        --dbt-path ./dbt \
        --release-path .wire/releases/my-migration \
        --title "MyProject — BigQuery to Snowflake"

Outputs:
    <release-path>/audit/lineage/lineage.html      — interactive vis.js explorer
    <release-path>/audit/lineage/lineage_nodes.csv — flat node catalogue
    <release-path>/audit/lineage/lineage_edges.csv — flat edge catalogue

Requirements: Python 3.8+. PyYAML and Jinja2 are optional but strongly recommended —
without them the script falls back to static regex and will miss ref() calls that are
computed at runtime via var() (e.g. for-loops over var lists in integration models).

Layer detection uses directory names under models/:
  staging layer  — directories named: staging, sources, stg
  integration    — directories named: integration, intermediate, int
  warehouse      — directories named: warehouse, marts, mart, core, reporting

Nodes in the output layer show the physical table/view name (alias from
config(alias='...') when present, otherwise the model file name).
"""

import argparse
import csv
import json
import re
from collections import defaultdict, deque
from pathlib import Path

# ── CLI ───────────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description='Wire: generate dbt lineage HTML')
parser.add_argument('--dbt-path',     required=True,
                    help='Path to dbt project root (must contain dbt_project.yml)')
parser.add_argument('--release-path', required=True,
                    help='Path to Wire release folder (must contain status.md)')
parser.add_argument('--title',        default='',
                    help='Optional HTML page title override')
args = parser.parse_args()

DBT_ROOT      = Path(args.dbt_path).resolve()
RELEASE_PATH  = Path(args.release_path).resolve()
MODELS_DIR    = DBT_ROOT / 'models'
SEEDS_DIR     = DBT_ROOT / 'seeds'
OUT_DIR       = RELEASE_PATH / 'audit' / 'lineage'
OUT_HTML      = OUT_DIR / 'lineage.html'
NODES_CSV_OUT = OUT_DIR / 'lineage_nodes.csv'
EDGES_CSV_OUT = OUT_DIR / 'lineage_edges.csv'
SCRIPT_DIR    = Path(__file__).parent
TEMPLATE_HTML = SCRIPT_DIR / 'lineage_template.html'

# Accept dbt_audit.csv at either of these locations
AUDIT_CSV = RELEASE_PATH / 'audit' / 'dbt' / 'dbt_audit.csv'
if not AUDIT_CSV.exists():
    AUDIT_CSV = RELEASE_PATH / 'audit' / 'dbt_audit.csv'

OUT_DIR.mkdir(parents=True, exist_ok=True)

if not MODELS_DIR.exists():
    raise FileNotFoundError(f'models/ directory not found: {MODELS_DIR}')
if not TEMPLATE_HTML.exists():
    raise FileNotFoundError(
        f'HTML template not found: {TEMPLATE_HTML}\n'
        'Ensure lineage_template.html is in the same directory as this script.'
    )

# ── Layer / folder detection ──────────────────────────────────────────────────

STAGING_DIRS     = {'staging', 'sources', 'stg'}
INTEGRATION_DIRS = {'integration', 'intermediate', 'int'}
WAREHOUSE_DIRS   = {'warehouse', 'marts', 'mart', 'core', 'reporting'}
PLATFORM_DIRS    = {'bigquery', 'snowflake', 'agnostic', 'databricks', 'redshift'}
PLAT_RANK        = {'bigquery': 0, 'agnostic': 1, 'snowflake': 2}

def detect_layer(parts):
    first = parts[0].lower() if parts else ''
    if first in STAGING_DIRS:     return 'staging'
    if first in INTEGRATION_DIRS: return 'integration'
    if first in WAREHOUSE_DIRS:   return 'warehouse'
    return 'other'

def detect_folder(parts, layer):
    """Return grouping label for a model — the sub-folder within its layer."""
    for i, p in enumerate(parts[1:], 1):
        if p.lower() not in PLATFORM_DIRS and i < len(parts) - 1:
            return p
    return layer

def detect_platform(parts):
    for p in parts[1:]:
        if p.lower() in PLATFORM_DIRS:
            return p.lower()
    return 'agnostic'

def source_type_of(connector):
    c = connector.lower()
    if c.startswith('fivetran_'):  return 'Fivetran'
    if c.startswith('stitch_'):    return 'Stitch'
    if c.startswith('coupler_'):   return 'Coupler'
    if c.startswith('airbyte_'):   return 'Airbyte'
    if c.startswith('segment_'):   return 'Segment'
    if c.startswith('rudder'):     return 'RudderStack'
    if c in ('analytics', 'analytics_ops', 'analytics_seed', 'internal'):
        return 'Internal'
    return 'Other'

# ── Regex patterns ─────────────────────────────────────────────────────────────

REF_PAT    = re.compile(r"""\bref\s*\(\s*['"]([^'"]+)['"]\s*\)""")
SOURCE_PAT = re.compile(r"""\bsource\s*\(\s*['"]([^'"]+)['"]\s*,\s*['"]([^'"]+)['"]\s*\)""")
ALIAS_RE   = re.compile(r"""alias\s*=\s*['"]([^'"]+)['"]""")

# ── Jinja2 rendering helpers (optional — graceful fallback to static regex) ────

def load_dbt_vars(dbt_root):
    """Load vars: block from dbt_project.yml. Returns {} on any failure."""
    project_yml = dbt_root / 'dbt_project.yml'
    if not project_yml.exists():
        return {}
    try:
        import yaml
        with open(project_yml) as f:
            data = yaml.safe_load(f)
        return data.get('vars', {}) or {}
    except Exception as e:
        print(f'  [vars] PyYAML unavailable or parse error ({e}); using static parsing')
        return {}


def _build_jinja_env(vars_dict):
    """Build a shared Jinja2 Environment for dbt SQL rendering. Returns None if jinja2 unavailable."""
    try:
        from jinja2 import Environment, Undefined
    except ImportError:
        return None

    class SilentUndefined(Undefined):
        def _fail_with_undefined_error(self, *a, **k): return SilentUndefined()
        def __call__(self, *a, **k):                   return SilentUndefined()
        def __iter__(self):                             return iter([])
        def __str__(self):                              return ''
        def __bool__(self):                             return False
        def __len__(self):                              return 0
        def __add__(self, other):                       return str(other)
        def __radd__(self, other):                      return str(other)

    class _Target:
        type = 'bigquery'; schema = 'analytics'
        database = 'ra-development'; name = 'dev'; project = 'ra-development'

    class _MockObj:
        def __call__(self, *a, **k):  return ''
        def __getattr__(self, name):  return _MockObj()
        def __iter__(self):           return iter([])
        def __bool__(self):           return True

    env = Environment(undefined=SilentUndefined)
    env.globals.update({
        'var':    lambda n, d=None: vars_dict.get(n, d if d is not None else ''),
        'ref':    lambda m: f'__ref__{m}__',
        'source': lambda s, t: f'__src__{s}__{t}__',
        'config': lambda *a, **k: '',
        'target': _Target(), 'dbt_utils': _MockObj(), 'dbt': _MockObj(),
        'adapter': _MockObj(), 'modules': {}, 'builtins': {}, 'flags': _MockObj(),
        'graph': _MockObj(), 'this': _MockObj(),
        'env_var': lambda n, d='': vars_dict.get(n, d),
        'log': lambda *a, **k: '', 'print': lambda *a, **k: '',
        'execute': False, 'invocation_id': '', 'run_started_at': '',
        'schema': 'analytics', 'database': 'ra-development',
        'filter_stitch_relation': lambda relation='', **k: 'SELECT 1',
        'generate_schema_name':   lambda schema, node=None: schema,
        'generate_alias_name':    lambda alias, node=None: alias,
    })
    return env


def render_model_sql(sql_text, vars_dict, shared_env):
    """
    Render model SQL through Jinja2, collecting ref() and source() calls.

    Also scans string var values for embedded source() calls — handles the pattern
    where vars hold "{{ source('schema', 'table') }}" strings.

    Returns (refs: list[str], sources: list[tuple], alias: str|None)
    or None on render error (caller falls back to static regex).
    """
    if shared_env is None:
        return None

    refs_collected    = []
    sources_collected = []
    alias_collected   = [None]

    def var_fn(name, default=None):
        val = vars_dict.get(name, default)
        if val is None:
            val = '' if default is None else default
        if isinstance(val, str):
            for m in SOURCE_PAT.finditer(val):
                sources_collected.append((m.group(1), m.group(2)))
        return val

    def ref_fn(model_name):
        if isinstance(model_name, str) and model_name:
            refs_collected.append(model_name)
        return f'__ref__{model_name}__'

    def source_fn(schema, table):
        sources_collected.append((str(schema), str(table)))
        return f'__source__{schema}__{table}__'

    def config_fn(*args, **kwargs):
        alias = kwargs.get('alias')
        if alias is not None and isinstance(alias, str):
            alias_collected[0] = alias
        return ''

    shared_env.globals['var']    = var_fn
    shared_env.globals['ref']    = ref_fn
    shared_env.globals['source'] = source_fn
    shared_env.globals['config'] = config_fn

    try:
        shared_env.from_string(sql_text).render()
    except Exception:
        return None

    return refs_collected, sources_collected, alias_collected[0]


# ── 0. Load dbt vars and build Jinja2 env ────────────────────────────────────

dbt_vars  = load_dbt_vars(DBT_ROOT)
jinja_env = _build_jinja_env(dbt_vars) if dbt_vars else None
if dbt_vars and jinja_env:
    print(f'Loaded {len(dbt_vars)} vars from dbt_project.yml (Jinja2 rendering enabled)')
elif dbt_vars:
    print(f'Loaded {len(dbt_vars)} vars but jinja2 unavailable — using static regex')
else:
    print('No vars loaded — using static regex only')

# ── 1. Detect seeds from seeds/ directory ─────────────────────────────────────

seed_names = set()
if SEEDS_DIR.exists():
    for f in SEEDS_DIR.rglob('*.csv'):
        seed_names.add(f.stem)

# ── 2. Walk SQL model files ───────────────────────────────────────────────────

models       = {}
jinja_count  = 0
static_count = 0

for sql in MODELS_DIR.rglob('*.sql'):
    rel   = sql.relative_to(MODELS_DIR)
    parts = list(rel.parts)
    name  = sql.stem
    layer = detect_layer(parts)
    if layer == 'other':
        continue
    platform = detect_platform(parts)
    rank     = PLAT_RANK.get(platform, 9)
    if name not in models or rank < PLAT_RANK.get(models[name]['platform'], 9):
        try:
            text = sql.read_text(errors='replace')
        except OSError:
            continue

        rendered = render_model_sql(text, dbt_vars, jinja_env) if jinja_env else None
        if rendered is not None:
            jinja_refs, jinja_sources, jinja_alias = rendered
            alias_m = ALIAS_RE.search(text[:600])
            alias   = jinja_alias or (alias_m.group(1) if alias_m else name)
            refs    = jinja_refs
            sources = jinja_sources
            jinja_count += 1
        else:
            alias_m = ALIAS_RE.search(text[:600])
            alias   = alias_m.group(1) if alias_m else name
            refs    = REF_PAT.findall(text)
            sources = SOURCE_PAT.findall(text)
            static_count += 1

        models[name] = {
            'filepath': sql,
            'layer':    layer,
            'platform': platform,
            'refs':     refs,
            'sources':  sources,
            'folder':   detect_folder(parts, layer),
            'alias':    alias,
        }

print(f'Models parsed: {jinja_count} via Jinja2, {static_count} via static regex')

# ── 3. Build source nodes and all edges ───────────────────────────────────────

source_nodes = {}
edges = []  # (from_id, to_id, rel_type, from_layer, to_layer)

for mname, mdata in models.items():
    for sname, stable in mdata['sources']:
        sid = f'source__{sname}__{stable}'
        if sid not in source_nodes:
            source_nodes[sid] = {
                'label':       stable,
                'connector':   sname,
                'source_type': source_type_of(sname),
            }
        edges.append((sid, mname, 'source', 'source', mdata['layer']))

for mname, mdata in models.items():
    for r in mdata['refs']:
        if r not in models:
            seed_names.add(r)
        from_layer = models[r]['layer'] if r in models else 'seed'
        edges.append((r, mname, 'ref', from_layer, mdata['layer']))

# ── 4. Load dbt_audit.csv enrichment (optional) ───────────────────────────────

audit_map = {}
if AUDIT_CSV.exists():
    with open(AUDIT_CSV) as f:
        for row in csv.DictReader(f):
            audit_map[row['model_name']] = row
    print(f'Loaded {len(audit_map)} rows from {AUDIT_CSV.name}')
else:
    print('No dbt_audit.csv found — complexity/batch columns will be empty')

# ── 5. Build the node list ────────────────────────────────────────────────────

nodes = []

for sid, sd in sorted(source_nodes.items()):
    nodes.append({
        'id': sid, 'label': sd['label'], 'layer': 'source',
        'platform': 'external', 'complexity': '', 'batch_number': '',
        'feature_tags': '', 'has_tests': '',
        'source_connector': sd['connector'], 'source_type': sd['source_type'],
        'folder': sd['connector'], 'migration_notes': '', 'alias': sd['label'],
    })

for sname in sorted(seed_names):
    nodes.append({
        'id': sname, 'label': sname, 'layer': 'seed',
        'platform': 'agnostic', 'complexity': '', 'batch_number': '',
        'feature_tags': '', 'has_tests': '', 'source_connector': '',
        'source_type': '', 'folder': 'seeds', 'migration_notes': '',
        'alias': sname,
    })

for mname, mdata in sorted(models.items()):
    a = audit_map.get(mname, {})
    nodes.append({
        'id': mname, 'label': mname, 'layer': mdata['layer'],
        'platform': mdata['platform'],
        'complexity':       a.get('complexity', ''),
        'batch_number':     a.get('batch_number', ''),
        'feature_tags':     a.get('feature_tags', ''),
        'has_tests':        a.get('has_tests', ''),
        'source_connector': '',
        'source_type':      '',
        'folder':           mdata['folder'],
        'migration_notes':  a.get('migration_notes', ''),
        'alias':            mdata['alias'],
    })

# ── 6. Layout — X by layer, Y packed per folder ───────────────────────────────

LAYER_X    = {'source': -1000, 'seed': -500, 'staging': 0, 'integration': 500, 'warehouse': 1000}
Y_NODE     = 26
CONN_HDR   = 18; TYPE_HDR  = 22; CONN_GAP = 10; TYPE_GAP  = 16
FOLD_HDR   = 18; FOLD_GAP  = 12; MARGIN_TOP = 40

group_info = []

# Source: type → connector → table nodes
src_by_type = defaultdict(lambda: defaultdict(list))
for n in nodes:
    if n['layer'] == 'source':
        src_by_type[n['source_type']][n['source_connector']].append(n)

y = MARGIN_TOP
for stype in sorted(src_by_type):
    type_start_y = y
    y += TYPE_HDR
    for conn in sorted(src_by_type[stype]):
        conn_start_y = y
        y += CONN_HDR
        for n in sorted(src_by_type[stype][conn], key=lambda x: x['label']):
            n['x'] = LAYER_X['source']
            n['y'] = y
            y += Y_NODE
        group_info.append({
            'x': LAYER_X['source'] - 115, 'y': conn_start_y - 4,
            'w': 230, 'h': y - conn_start_y + 4,
            'label': conn, 'level': 'connector', 'layer': 'source',
        })
        y += CONN_GAP
    group_info.append({
        'x': LAYER_X['source'] - 125, 'y': type_start_y - 4,
        'w': 250, 'h': y - type_start_y + 4,
        'label': stype, 'level': 'source_type', 'layer': 'source',
    })
    y += TYPE_GAP

# Seeds: simple vertical list
seed_y = MARGIN_TOP
for n in sorted([n for n in nodes if n['layer'] == 'seed'], key=lambda x: x['label']):
    n['x'] = LAYER_X['seed']
    n['y'] = seed_y
    seed_y += Y_NODE

# dbt layers: staging → integration → warehouse, grouped by folder
for layer in ('staging', 'integration', 'warehouse'):
    folder_map = defaultdict(list)
    for n in nodes:
        if n['layer'] == layer:
            folder_map[n['folder']].append(n)
    y = MARGIN_TOP
    for fold in sorted(folder_map):
        fold_start = y
        y += FOLD_HDR
        for n in sorted(folder_map[fold], key=lambda x: x['label']):
            n['x'] = LAYER_X[layer]
            n['y'] = y
            y += Y_NODE
        group_info.append({
            'x': LAYER_X[layer] - 115, 'y': fold_start - 4,
            'w': 230, 'h': y - fold_start + 4,
            'label': fold, 'level': 'folder', 'layer': layer,
        })
        y += FOLD_GAP

# ── 7. Output layer — physical table/view names per warehouse folder ───────────

wh_nodes = {n['id']: n for n in nodes if n['layer'] == 'warehouse'}

# Topological depth for warehouse folders (to spread them horizontally when deps exist)
wh_folder_nodes = defaultdict(list)
for n in wh_nodes.values():
    wh_folder_nodes[n['folder']].append(n)

up_wh = defaultdict(set)
dn_wh = defaultdict(set)
for e in edges:
    if e[0] in wh_nodes and e[1] in wh_nodes:
        f_src = wh_nodes[e[0]]['folder']
        f_dst = wh_nodes[e[1]]['folder']
        if f_src != f_dst:
            up_wh[f_dst].add(f_src)
            dn_wh[f_src].add(f_dst)

folders    = sorted(wh_folder_nodes)
in_deg     = {f: len(up_wh[f]) for f in folders}
depth      = {f: 0 for f in folders}
queue      = deque(f for f in folders if in_deg[f] == 0)
while queue:
    f = queue.popleft()
    for dep in dn_wh.get(f, []):
        depth[dep] = max(depth[dep], depth[f] + 1)
        in_deg[dep] -= 1
        if in_deg[dep] == 0:
            queue.append(dep)

max_depth = max(depth.values(), default=0)
BASE_WH_X = 1000
X_STEP    = 200 if max_depth > 0 else 0
folder_x  = {f: BASE_WH_X + depth[f] * X_STEP for f in folders}
OUTPUT_X  = BASE_WH_X + (max_depth + 1) * X_STEP + 500

# Spread warehouse nodes horizontally
for n in nodes:
    if n['layer'] == 'warehouse':
        n['x'] = folder_x.get(n['folder'], BASE_WH_X)

# Spread warehouse group boxes
for g in group_info:
    if g['layer'] == 'warehouse' and g['level'] == 'folder':
        g['x'] = folder_x.get(g['label'], BASE_WH_X) - 115

# Build output nodes, edges, groups
NODE_SPACING  = 28
GROUP_PAD_OUT = 12
GROUP_GAP_OUT = 24

sorted_folders = sorted(folders, key=lambda f: (depth.get(f, 0), f))
cur_y          = MARGIN_TOP
output_nodes   = []
output_edges   = []
out_group_info = []

for folder in sorted_folders:
    fn = sorted(wh_folder_nodes[folder], key=lambda n: n.get('y', 0))
    if not fn:
        continue
    group_top = cur_y
    for n in fn:
        alias  = n['alias'] if n['alias'] and n['alias'] != n['id'] else n['label']
        out_id = f'output__{folder}__{alias}'
        output_nodes.append({
            'id': out_id, 'label': alias, 'layer': 'output',
            'x': OUTPUT_X, 'y': cur_y, 'folder': folder,
            'complexity': n.get('complexity', ''),
            'batch': n.get('batch_number', ''),
            'features': '', 'connector': folder,
            'platform': 'target',
            'batch_number': '', 'feature_tags': '', 'has_tests': '',
            'source_connector': folder, 'source_type': '',
            'migration_notes': '', 'alias': alias,
        })
        output_edges.append((n['id'], out_id, 'output', 'warehouse', 'output'))
        cur_y += NODE_SPACING
    group_h = (cur_y - group_top) + GROUP_PAD_OUT * 2
    out_group_info.append({
        'x': OUTPUT_X - 115, 'y': group_top - GROUP_PAD_OUT,
        'w': 230, 'h': group_h,
        'label': folder, 'level': 'folder', 'layer': 'output',
    })
    cur_y += GROUP_GAP_OUT + GROUP_PAD_OUT * 2

nodes.extend(output_nodes)
edges.extend(output_edges)
group_info.extend(out_group_info)

# ── 8. Deduplicate edges ──────────────────────────────────────────────────────

seen_e    = set()
dedup_edges = []
for e in edges:
    k = (e[0], e[1])
    if k not in seen_e:
        seen_e.add(k)
        dedup_edges.append(e)

# ── 9. Write CSV outputs ──────────────────────────────────────────────────────

with open(NODES_CSV_OUT, 'w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=[
        'node_id', 'node_label', 'layer', 'platform',
        'complexity', 'batch_number', 'feature_tags',
        'has_tests', 'source_connector', 'migration_notes',
    ])
    writer.writeheader()
    for n in nodes:
        writer.writerow({
            'node_id':          n['id'],
            'node_label':       n['label'],
            'layer':            n['layer'],
            'platform':         n.get('platform', ''),
            'complexity':       n.get('complexity', ''),
            'batch_number':     n.get('batch_number', ''),
            'feature_tags':     n.get('feature_tags', n.get('features', '')),
            'has_tests':        n.get('has_tests', ''),
            'source_connector': n.get('source_connector', n.get('connector', '')),
            'migration_notes':  n.get('migration_notes', ''),
        })

with open(EDGES_CSV_OUT, 'w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=[
        'from_node_id', 'to_node_id', 'relationship_type', 'from_layer', 'to_layer',
    ])
    writer.writeheader()
    for e in dedup_edges:
        writer.writerow({
            'from_node_id':      e[0],
            'to_node_id':        e[1],
            'relationship_type': e[2],
            'from_layer':        e[3],
            'to_layer':          e[4],
        })

# ── 10. Build vis.js payload ──────────────────────────────────────────────────

vis_nodes = [
    {
        'id':       n['id'],
        'label':    n['label'],
        'layer':    n['layer'],
        'x':        n.get('x', 0),
        'y':        n.get('y', 0),
        'folder':   n.get('folder', ''),
        'complexity': n.get('complexity', ''),
        'batch':    n.get('batch_number', n.get('batch', '')),
        'features': n.get('feature_tags', n.get('features', '')),
        'connector': n.get('source_connector', n.get('connector', '')),
        'platform': n.get('platform', ''),
    }
    for n in nodes
]

vis_edges = [
    {'id': f'e{i}', 'from': e[0], 'to': e[1], 'rel': e[2],
     'from_layer': e[3], 'to_layer': e[4]}
    for i, e in enumerate(dedup_edges)
]

LAYER_COLOR = {
    'source':      '#607898',
    'seed':        '#8b6c2e',
    'staging':     '#3a6b96',
    'integration': '#2d7355',
    'warehouse':   '#8c5230',
    'output':      '#4e7468',
}
ICON_MAP = {
    'source':      '',
    'seed':        '',
    'staging':     '',
    'integration': '',
    'warehouse':   '',
    'output':      '',
}

# ── 11. Render HTML ───────────────────────────────────────────────────────────

title    = args.title or f'Data Lineage — {DBT_ROOT.name}'
template = TEMPLATE_HTML.read_text(encoding='utf-8')

html = (template
    .replace('__TITLE__',            title)
    .replace('__LAYER_COLOR_JSON__',  json.dumps(LAYER_COLOR,  separators=(',', ':')))
    .replace('__ICON_MAP_JSON__',     json.dumps(ICON_MAP,     separators=(',', ':')))
    .replace('__NODES_JSON__',        json.dumps(vis_nodes,    separators=(',', ':')))
    .replace('__EDGES_JSON__',        json.dumps(vis_edges,    separators=(',', ':')))
    .replace('__GROUPS_JSON__',       json.dumps(group_info,   separators=(',', ':')))
)

OUT_HTML.write_text(html, encoding='utf-8')

# ── Summary ───────────────────────────────────────────────────────────────────

counts = {
    layer: sum(1 for n in nodes if n['layer'] == layer)
    for layer in ('source', 'seed', 'staging', 'integration', 'warehouse', 'output')
}
print(f'Written: {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)')
print(f'Nodes:   {counts}')
print(f'Edges:   {len(dedup_edges)} (after dedup)')
print(f'Groups:  {len(group_info)}')
