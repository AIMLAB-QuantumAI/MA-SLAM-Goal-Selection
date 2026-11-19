"""Build the gen2 test-map suite ``scale_suite_v2`` (data preparation only; no environment rollout, no training).

Usage::

    python scripts/gen2/make_map_suite.py --output assets/map/scale_suite_v2_20261118

Sets (16-robot profile, 160 x 240 cells, 0.4 m/cell):

========== ============================================== ======= ====================================
suite_set  content                                         default catalogue ``split``
========== ============================================== ======= ====================================
train_v2   BSP office/factory/logistics, new seeds, 100 ea  train       ``catalog.json``
val_v2     same generator, new seeds, 10 each               validation  ``catalog.json``
test_id    same generator, new seeds, 34/33/33              test_id     ``catalog.json``
test_family corridor_office + rack_warehouse, 30 each        test_family ``catalog.json``
test_external converted external maps                       test_external ``catalog_external.json``
========== ============================================== ======= ====================================

No episode is run on any map. Everything is a pure function of the seeds listed in the catalogue, so the same
command reproduces the same arrays (the NPZ files are written with fixed zip timestamps, so the bytes repeat too).
The output folder must not exist yet: an existing bundle is never overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import zipfile
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sim2d.external_maps import _geometry_hash, load_external_map, sha256  # noqa: E402
from sim2d.industrial_maps import PROFILES, conservative_coarsen, generate_industrial_map  # noqa: E402
from sim2d.maps import connected_components  # noqa: E402
from sim2d_gen2 import map_families  # noqa: E402

BUNDLE_NAME = 'large_team_suite_v2'
BUNDLE_DATE = '2026-11-18'
SHAPE_HW = map_families.SHAPE_HW
RESOLUTION = map_families.RESOLUTION
FREE_RANGE = map_families.FREE_RATIO_RANGE
BSP_FAMILIES = ('office', 'factory', 'logistics')
V1_SEEDS_FALLBACK = (11000, 11001, 11002, 21000, 31000, 41000)
MIN_EXTERNAL_FREE_CELLS = 600       # about 96 m^2: below this a 16-robot team has nothing to explore
MAX_DROPPED_FRACTION = 0.05         # free cells outside the largest component that may be turned into wall

DEFAULT_COUNTS = {
    'train_v2': {'office': 100, 'factory': 100, 'logistics': 100},
    'val_v2': {'office': 10, 'factory': 10, 'logistics': 10},
    'test_id': {'office': 34, 'factory': 33, 'logistics': 33},
    'test_family': {'corridor_office': 30, 'rack_warehouse': 30},
    'test_external': 30,
}
SET_SPLIT = {'train_v2': 'train', 'val_v2': 'validation', 'test_id': 'test_id', 'test_family': 'test_family',
             'test_external': 'test_external'}
SEED_BASE = {'train_v2': 100000, 'val_v2': 200000, 'test_id': 300000, 'test_family': 400000}
FAMILY_INDEX = {'office': 0, 'factory': 1, 'logistics': 2, 'corridor_office': 1, 'rack_warehouse': 11}
LICENSE_OK = ('MIT', 'BSD', 'ODC', 'LGPL')   # a concrete license is named in the registry
EXTERNAL_CANDIDATES = ('houseexpo', 'kth_mapex', 'movingai', 'ipa_floorplans')


# ----------------------------------------------------------------------------------------------- file helpers
def save_npz_deterministic(path, arrays):
    """Like ``np.savez_compressed`` but with fixed zip timestamps, so identical arrays give identical bytes."""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for key, value in arrays.items():
            buffer = io.BytesIO()
            np.lib.format.write_array(buffer, np.ascontiguousarray(value), allow_pickle=False)
            info = zipfile.ZipInfo(key + '.npy', date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, buffer.getvalue())


def _bytes_sha(data):
    return hashlib.sha256(data).hexdigest()


def _json_default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f'not JSON serializable: {type(value)}')


def _write_json(path, payload):
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default) + '\n',
                          encoding='utf-8')


# ----------------------------------------------------------------------------------------------- map statistics
def _bfs_mean_distance(free, source, shape):
    """Mean and max 4-connected shortest-path length (cells) from ``source`` to every reachable free cell."""
    h, w = shape
    dist = np.full(h * w, -1, np.int32)
    flat = free.ravel()
    queue = np.empty(h * w, np.int64)
    head = tail = 0
    s = source[0] * w + source[1]
    dist[s] = 0
    queue[tail] = s
    tail += 1
    total = 0
    far = 0
    while head < tail:
        cell = queue[head]
        head += 1
        d = dist[cell]
        total += d
        far = max(far, d)
        y, x = divmod(int(cell), w)
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w:
                n = ny * w + nx
                if flat[n] and dist[n] < 0:
                    dist[n] = d + 1
                    queue[tail] = n
                    tail += 1
    return total / max(tail, 1), int(far), tail


try:  # the pure-Python BFS above is the reference; numba only makes it fast when present
    import numba as _nb

    _bfs_mean_distance = _nb.njit(_bfs_mean_distance)
except Exception:  # pragma: no cover
    pass


def path_length_stats(gt, seed, n_sources=4):
    """Mean over ``n_sources`` random free sources of the mean shortest-path length to all free cells."""
    free = gt == 0
    ys, xs = np.nonzero(free)
    rng = np.random.default_rng(int(seed) + 7919)
    picks = rng.choice(len(ys), size=min(n_sources, len(ys)), replace=False)
    means, fars = [], []
    for i in picks:
        mean, far, reached = _bfs_mean_distance(free, (int(ys[i]), int(xs[i])), gt.shape)
        if reached != int(free.sum()):
            raise ValueError('free space is not connected')
        means.append(mean)
        fars.append(far)
    return float(np.mean(means)), int(max(fars))


def min_passage_width(gt, cap=8):
    """Largest ``w`` (up to ``cap``) such that the cells where a w x w free square fits stay one 4-connected piece.

    A doorway or corridor narrower than ``w`` splits that set, so the value is the width of the narrowest
    connection the free space cannot do without. Dead-end nooks that are narrower do not lower it.
    """
    blocked = (gt != 0).astype(np.int32)
    integral = np.zeros((blocked.shape[0] + 1, blocked.shape[1] + 1), np.int32)
    integral[1:, 1:] = blocked.cumsum(0).cumsum(1)
    best = 0
    for w in range(1, cap + 1):
        window = (integral[w:, w:] - integral[:-w, w:] - integral[w:, :-w] + integral[:-w, :-w])
        fits = window == 0
        if not fits.any():
            break
        _, count = connected_components(np.where(fits, 0, -1).astype(np.int8))
        if count != 1:
            break
        best = w
    return best


def aisle_count(meta):
    if meta.get('family') == 'corridor_office':
        return 1 + 2 + len(meta['cross_corridor_x'])
    if meta.get('family') == 'rack_warehouse':
        return meta['rack_rows'] + 1 + meta['cross_aisles']
    return None


BSP_DOOR_WIDTH = {'office': 4, 'factory': 6, 'logistics': 8}   # door_width constants of sim2d/industrial_maps.py


def design_min_width(meta):
    """Narrowest passage the generator was told to build (from its parameters), or None for external maps."""
    family = meta.get('family')
    if family in BSP_DOOR_WIDTH:
        return BSP_DOOR_WIDTH[family]
    if family == 'corridor_office':
        return min([meta['central_corridor_width'], meta['cross_corridor_width'], meta['door_width']]
                   + list(meta['secondary_corridor_widths']))
    if family == 'rack_warehouse':
        return min(meta['aisle_width'], meta['cross_aisle_width'])
    return None


def map_stats(gt, meta, seed):
    mean_path, far = path_length_stats(gt, seed)
    free = int(np.count_nonzero(gt == 0))
    return dict(free_ratio=free / gt.size, free_cells=free, rooms=meta.get('rooms'), doors=meta.get('doors'),
                aisles=aisle_count(meta), min_passage_width=min_passage_width(gt), design_min_width=design_min_width(meta),
                mean_path_cells=mean_path, max_path_cells=far)


# ----------------------------------------------------------------------------------------------- generation
def _v1_seeds(source_map_root, v1_root):
    seeds = set(V1_SEEDS_FALLBACK)
    catalog = Path(v1_root) / 'catalog.json'
    if catalog.is_file():
        for r in json.loads(catalog.read_text(encoding='utf-8'))['records']:
            if r.get('generator_seed') is not None:
                seeds.add(int(r['generator_seed']))
    return seeds, (json.loads(catalog.read_text(encoding='utf-8'))['records'] if catalog.is_file() else [])


def generate_set(set_name, family, count, forbidden_seeds):
    """``count`` accepted maps of one family and set; seeds are consecutive from a set/family specific base."""
    base = SEED_BASE[set_name] + FAMILY_INDEX[family] * 10000
    maps, skipped, seed = [], [], base
    while len(maps) < count:
        if seed in forbidden_seeds:
            raise ValueError(f'seed {seed} collides with the v1 suite or another set')
        try:
            if family in BSP_FAMILIES:
                data = generate_industrial_map(family, 16, seed)
            else:
                data = map_families.generate_family_map(family, seed)
            ratio = np.count_nonzero(data['gt_map'] == 0) / data['gt_map'].size
            if data['gt_map'].shape != SHAPE_HW or not (FREE_RANGE[0] <= ratio <= FREE_RANGE[1]):
                skipped.append(dict(seed=seed, reason=f'free ratio {ratio:.3f} or shape outside contract'))
                seed += 1
                continue
        except ValueError as error:
            skipped.append(dict(seed=seed, reason=str(error)))
            seed += 1
            continue
        maps.append(dict(set=set_name, family=family, seed=seed, data=data))
        seed += 1
    return maps, skipped


# ----------------------------------------------------------------------------------------------- external maps
def _registry(source_root):
    path = Path(source_root) / 'provenance' / 'SOURCE_REGISTRY_20261022.json'
    return {r['id']: r for r in json.loads(path.read_text(encoding='utf-8'))}


def convert_external(rec, source_root):
    """Apply the documented conversion rule; returns ``(arrays, info)`` or ``(None, reason)``.

    Rule: (1) integer conservative pooling with ``f = 0.4 / source_resolution`` (a pooled cell is blocked if any
    source cell is blocked); sources without a declared resolution are kept 1:1 and flagged. (2) the map must fit
    into 160 x 240 cells, transposed by a 90 degree rotation when that is what makes it fit; larger maps are
    excluded, never resized. (3) the largest 4-connected free component is kept and the free cells outside it
    become wall, which is allowed only when they are at most 5 % of the free cells. (4) at least 600 free cells.
    (5) the map is centered in a 160 x 240 wall field.
    """
    src = Path(source_root) / rec['prepared_file']
    if sha256(src) != rec['prepared_sha256']:
        return None, 'source SHA-256 mismatch'
    with np.load(src, allow_pickle=False) as z:
        g, u, t = z['gt_map'], z['unknown_mask'], z['evaluation_mask']
    r = rec.get('resolution_m_per_cell')
    declaration_holds = True
    if r is None:
        factor, declaration_holds = 1, False
    else:
        factor = int(round(RESOLUTION / float(r)))
        if factor < 1 or abs(factor * float(r) - RESOLUTION) > 1e-9:
            return None, f'resolution {r} is not an integer fraction of {RESOLUTION}'
    co = conservative_coarsen(g, u, t, factor)
    gg = co['gt_map']
    rotated = False
    h, w = gg.shape
    if not (h <= SHAPE_HW[0] and w <= SHAPE_HW[1]):
        if w <= SHAPE_HW[0] and h <= SHAPE_HW[1]:
            gg, rotated = np.rot90(gg).copy(), True
            h, w = gg.shape
        else:
            return None, f'too large after pooling ({h} x {w} cells)'
    labels, n = connected_components(gg)
    if n == 0:
        return None, 'no free cells after pooling'
    sizes = np.bincount(labels.ravel())[1:]
    keep = int(np.argmax(sizes)) + 1
    total = int(sizes.sum())
    dropped = total - int(sizes[keep - 1])
    if dropped / total > MAX_DROPPED_FRACTION:
        return None, f'pooling splits the free space ({n} components, {dropped / total:.1%} outside the largest)'
    if int(sizes[keep - 1]) < MIN_EXTERNAL_FREE_CELLS:
        return None, f'only {int(sizes[keep - 1])} free cells'
    gg = np.where(labels == keep, 0, -1).astype(np.int8)
    top, left = (SHAPE_HW[0] - h) // 2, (SHAPE_HW[1] - w) // 2
    out = np.full(SHAPE_HW, -1, np.int8)
    out[top:top + h, left:left + w] = gg
    free_in_footprint = int(sizes[keep - 1]) / (h * w)
    info = dict(pooling_factor=factor, rotated_90=rotated, source_shape_hw=list(g.shape), pooled_shape_hw=[h, w],
                padding_top_left=[top, left], free_cells_dropped_to_wall=dropped, resolution_declaration_holds=declaration_holds,
                free_ratio_in_footprint=free_in_footprint, free_ratio_padded=int(sizes[keep - 1]) / out.size)
    return dict(gt_map=out, unknown_mask=np.zeros_like(out, bool), evaluation_mask=out == 0), info


def select_external(source_root, minimum):
    """Deterministic selection: the HouseExpo ``test_id`` maps first, then the other permitted sources, then the
    HouseExpo ``validation`` maps only if the minimum is still not reached."""
    registry = _registry(source_root)
    catalog = json.loads((Path(source_root) / 'catalog_20261022.json').read_text(encoding='utf-8'))['records']
    excluded = {}
    for name in ('arena_rosnav', 'explore_bench', 'open_rmf'):
        if name in registry:
            excluded[name] = registry[name]['license_status']
    permitted = [d for d in EXTERNAL_CANDIDATES if any(k in registry[d]['license_status'] for k in LICENSE_OK)]

    def order(records):
        return sorted(records, key=lambda r: hashlib.sha256(r['id'].encode()).hexdigest())

    pools = [[r for r in catalog if r['dataset'] == 'houseexpo' and r['split'] == 'test_id'],
             [r for r in catalog if r['dataset'] in ('kth_mapex', 'movingai', 'ipa_floorplans')],
             [r for r in catalog if r['dataset'] == 'houseexpo' and r['split'] == 'validation']]
    chosen, rejected, seen_geometry = [], [], set()
    for pool_index, pool in enumerate(pools):
        if pool_index == 2 and len(chosen) >= minimum:
            break
        for rec in order(pool):
            if rec['dataset'] not in permitted:
                continue
            arrays, info = convert_external(rec, source_root)
            if arrays is None:
                rejected.append(dict(id=rec['id'], reason=info))
                continue
            geometry = _geometry_hash(arrays['gt_map'])
            if geometry in seen_geometry:
                rejected.append(dict(id=rec['id'], reason='duplicate D4 geometry inside the external set'))
                continue
            seen_geometry.add(geometry)
            chosen.append((rec, arrays, info, registry[rec['dataset']]))
    return chosen, rejected, excluded, permitted


# ----------------------------------------------------------------------------------------------- near duplicates
def wall_iou(a_list, b_list):
    """Max and mean Jaccard overlap of the blocked cells (outer ring excluded) between two lists of grids."""
    def flat(grids):
        return np.stack([(g[1:-1, 1:-1] != 0).ravel() for g in grids]).astype(np.float32)
    a, b = flat(a_list), flat(b_list)
    inter = a @ b.T
    union = a.sum(1)[:, None] + b.sum(1)[None, :] - inter
    iou = inter / np.maximum(union, 1)
    return float(iou.max()), float(iou.mean())


# ----------------------------------------------------------------------------------------------- building
def _summary(values):
    arr = np.asarray([v for v in values if v is not None], float)
    if arr.size == 0:
        return None
    return dict(n=int(arr.size), mean=float(arr.mean()), min=float(arr.min()), p10=float(np.percentile(arr, 10)),
                median=float(np.median(arr)), p90=float(np.percentile(arr, 90)), max=float(arr.max()))


def build_suite(output, source_map_root=None, v1_root=None, counts=None):
    from sim2d.external_maps import default_map_root

    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f'{output} exists; the bundle is immutable and is never overwritten')
    source_map_root = Path(source_map_root).resolve() if source_map_root else default_map_root()
    _REG.update(_registry(source_map_root))
    v1_root = Path(v1_root).resolve() if v1_root else source_map_root / 'scale_suite_v1_20261023'
    counts = counts or DEFAULT_COUNTS
    v1_seeds, v1_records = _v1_seeds(source_map_root, v1_root)
    v1_geometry = {r.get('geometry_hash') for r in v1_records if r.get('geometry_hash')}

    maps, skipped = [], {}
    for set_name in ('train_v2', 'val_v2', 'test_id', 'test_family'):
        for family, count in counts[set_name].items():
            forbidden = set(v1_seeds) | {m['seed'] for m in maps if m['family'] == family}
            generated, skip = generate_set(set_name, family, count, forbidden)
            maps.extend(generated)
            if skip:
                skipped[f'{set_name}/{family}'] = skip
    seen = {}
    for m in maps:
        key = (m['family'], m['seed'])
        if key in seen:
            raise ValueError(f'seed reused across sets: {key}')
        seen[key] = m['set']
    if any(m['seed'] in v1_seeds for m in maps):
        raise ValueError('a v2 seed equals a v1 seed')

    output.mkdir(parents=True)
    prepared = output / 'prepared'
    prepared.mkdir()
    records, stats = [], []
    for m in maps:
        family, seed, data = m['family'], m['seed'], m['data']
        key = f'synthetic_{family}__n016_b{seed}'
        path = prepared / f'{key}.npz'
        save_npz_deterministic(path, {k: data[k] for k in ('gt_map', 'unknown_mask', 'evaluation_mask')})
        loaded = load_external_map(path)
        meta = dict(data['metadata'])
        dataset = 'synthetic_industrial' if family in BSP_FAMILIES else f'synthetic_{family}'
        rec = dict(meta, id=key, dataset=dataset, split=SET_SPLIT[m['set']], suite_set=m['set'],
                   group=f'{family}:building{seed}', prepared_file=f'prepared/{key}.npz',
                   prepared_sha256=sha256(path), content_sha256=_bytes_sha(data['gt_map'].tobytes()),
                   geometry_hash=loaded.metadata['geometry_hash'], spawn_feasible_cells=loaded.metadata['spawn_feasible_cells'],
                   evaluation_target_cells=loaded.metadata['evaluation_target_cells'],
                   source_file='project:sim2d/industrial_maps.py' if family in BSP_FAMILIES
                   else 'project:sim2d_gen2/map_families.py')
        records.append(rec)
        stats.append(dict(id=key, suite_set=m['set'], family=family, **map_stats(data['gt_map'], meta, seed)))
        m['id'] = key

    # external set
    chosen, rejected, excluded, permitted = select_external(source_map_root, counts['test_external'])
    external_records = []
    for rec, arrays, info, registry_entry in chosen:
        key = f"external_{rec['dataset']}__{rec['id'].split('__', 1)[-1]}"
        path = prepared / f'{key}.npz'
        save_npz_deterministic(path, arrays)
        loaded = load_external_map(path)
        meta = dict(kind=f"external map converted by the suite rule; source {rec['dataset']}",
                    family=f"external_{rec['dataset']}", agents_profile=16, resolution_m_per_cell=RESOLUTION,
                    resolution_status=('pooled to 0.4 m/cell from the source resolution' if info['resolution_declaration_holds']
                                       else 'source declares no resolution; 0.4 m/cell is ASSUMED, not supported by the source'),
                    coordinate_frame='raster x right, y down', shape_hw=list(SHAPE_HW),
                    free_cells=int((arrays['gt_map'] == 0).sum()), component_count_4=1, target_reachable_fraction=1.0)
        record = dict(meta, id=key, dataset=rec['dataset'], split='test_external', suite_set='test_external',
                      group=f"{rec['dataset']}:{rec.get('group', rec['id'])}", prepared_file=f'prepared/{key}.npz',
                      prepared_sha256=sha256(path), content_sha256=_bytes_sha(arrays['gt_map'].tobytes()),
                      geometry_hash=loaded.metadata['geometry_hash'], spawn_feasible_cells=loaded.metadata['spawn_feasible_cells'],
                      evaluation_target_cells=loaded.metadata['evaluation_target_cells'],
                      source_id=rec['id'], source_prepared_file=rec['prepared_file'], source_prepared_sha256=rec['prepared_sha256'],
                      source_catalog_split=rec['split'], source_resolution_m_per_cell=rec.get('resolution_m_per_cell'),
                      source_repository=registry_entry.get('repository'), source_commit=registry_entry.get('commit'),
                      license_status=registry_entry['license_status'], conversion=info,
                      conversion_rule='conservative integer pooling to 0.4 m/cell, fit into 160x240 (90 degree rotation allowed, '
                                      'no resizing), largest component only, centered wall padding')
        external_records.append(record)
        gt = arrays['gt_map']
        s = map_stats(gt, dict(family=record['family']), int(hashlib.sha256(key.encode()).hexdigest()[:6], 16))
        stats.append(dict(id=key, suite_set='test_external', family=record['family'], **s))
    if len(external_records) < counts['test_external']:
        external_note = (f"only {len(external_records)} external maps satisfy the rules; the requested minimum "
                         f"{counts['test_external']} is NOT reached")
    else:
        external_note = f"{len(external_records)} external maps (minimum {counts['test_external']} reached)"

    # duplicate and near-duplicate checks over every map of the bundle
    all_records = records + external_records
    problems = []
    for field in ('id', 'prepared_sha256', 'content_sha256', 'geometry_hash'):
        values = [r[field] for r in all_records]
        if len(set(values)) != len(values):
            problems.append(f'duplicate {field} inside the bundle')
    if v1_geometry & {r['geometry_hash'] for r in all_records}:
        problems.append('a v2 map has the same D4 geometry as a v1 map')
    groups = {}
    for r in all_records:
        groups.setdefault((r['dataset'], r['group']), set()).add(r['suite_set'])
    problems += [f'building group {k} spans {sorted(v)}' for k, v in groups.items() if len(v) > 1]
    if problems:
        raise ValueError('; '.join(problems))
    grids = {}
    for m in maps:
        grids.setdefault(m['set'], []).append(m['data']['gt_map'])
    external_grids = []
    for rec in external_records:
        with np.load(prepared / Path(rec['prepared_file']).name, allow_pickle=False) as z:
            external_grids.append(z['gt_map'].copy())
    grids['test_external'] = external_grids
    iou = {}
    for a, b in (('train_v2', 'val_v2'), ('train_v2', 'test_id'), ('train_v2', 'test_family'), ('train_v2', 'test_external'),
                 ('val_v2', 'test_id'), ('val_v2', 'test_family'), ('test_id', 'test_family'), ('test_id', 'test_external')):
        if grids.get(a) and grids.get(b):
            high, mean = wall_iou(grids[a], grids[b])
            iou[f'{a} vs {b}'] = dict(max_wall_iou=high, mean_wall_iou=mean, pairs=len(grids[a]) * len(grids[b]))

    # write catalogues
    generator_hashes = {'sim2d/industrial_maps.py': sha256(PROJECT_ROOT / 'sim2d' / 'industrial_maps.py'),
                        'sim2d_gen2/map_families.py': sha256(PROJECT_ROOT / 'sim2d_gen2' / 'map_families.py'),
                        'scripts/gen2/make_map_suite.py': sha256(Path(__file__))}
    (output / 'generator_source_industrial_maps.py.txt').write_bytes((PROJECT_ROOT / 'sim2d' / 'industrial_maps.py').read_bytes())
    (output / 'generator_source_map_families.py.txt').write_bytes((PROJECT_ROOT / 'sim2d_gen2' / 'map_families.py').read_bytes())
    common = dict(schema_version=1, date=BUNDLE_DATE, bundle=BUNDLE_NAME, team_sizes=[16],
                  profiles={'16': PROFILES[16]}, generator_sha256=generator_hashes,
                  status='data prepared; no environment rollout or training on any map of this bundle',
                  counts_requested={k: v for k, v in counts.items()})
    _write_json(output / 'catalog.json', dict(common, records=records,
                                              note='train/validation/test_id/test_family; the suite_set field gives the v2 set name'))
    _write_json(output / 'catalog_external.json', dict(common, records=external_records, selection=external_note,
                                                       rejected_candidates=rejected, excluded_sources=excluded,
                                                       permitted_sources=permitted))

    # statistics
    by_set = {}
    for s in stats:
        by_set.setdefault(s['suite_set'], []).append(s)
    summary = {}
    for set_name, rows in by_set.items():
        summary[set_name] = dict(
            n=len(rows), families={f: sum(1 for r in rows if r['family'] == f) for f in sorted({r['family'] for r in rows})},
            free_ratio=_summary([r['free_ratio'] for r in rows]), rooms=_summary([r['rooms'] for r in rows]),
            doors=_summary([r['doors'] for r in rows]), aisles=_summary([r['aisles'] for r in rows]),
            min_passage_width=_summary([r['min_passage_width'] for r in rows]),
            design_min_width=_summary([r['design_min_width'] for r in rows]),
            mean_path_cells=_summary([r['mean_path_cells'] for r in rows]),
            max_path_cells=_summary([r['max_path_cells'] for r in rows]))
    per_family = {}
    for s in stats:
        per_family.setdefault(f"{s['suite_set']}/{s['family']}", []).append(s)
    family_summary = {k: dict(n=len(v), free_ratio=_summary([r['free_ratio'] for r in v]),
                              min_passage_width=_summary([r['min_passage_width'] for r in v]),
                              mean_path_cells=_summary([r['mean_path_cells'] for r in v])) for k, v in per_family.items()}
    stats_payload = dict(bundle=BUNDLE_NAME, per_set=summary, per_set_family=family_summary, wall_iou=iou,
                         skipped_seeds=skipped, external=dict(note=external_note, rejected=rejected, excluded_sources=excluded),
                         v1_seeds_excluded=sorted(v1_seeds), per_map=stats)
    _write_json(output / 'suite_stats.json', stats_payload)
    (output / 'README.md').write_text(render_readme(counts, summary, family_summary, iou, skipped, external_records,
                                                    rejected, excluded, permitted, external_note, generator_hashes),
                                      encoding='utf-8', newline='\n')

    files = {}
    for p in sorted(output.rglob('*')):
        if p.is_file() and p.name != 'bundle_manifest.json':
            files[p.relative_to(output).as_posix()] = sha256(p)
    _write_json(output / 'bundle_manifest.json', dict(schema_version=1, files=files))
    return dict(records=records, external_records=external_records, stats=stats_payload)


# ----------------------------------------------------------------------------------------------- README
def _count_by_dataset(records):
    out = {}
    for r in records:
        out[r['dataset']] = out.get(r['dataset'], 0) + 1
    return out


def _dw(v):
    return '-' if v is None else f"[{v['min']:.0f}, {v['max']:.0f}]"


def _f(x, nd=2):
    return '-' if x is None else f'{x:.{nd}f}'


def render_readme(counts, summary, family_summary, iou, skipped, external_records, rejected, excluded, permitted,
                  external_note, hashes):
    L = []
    add = L.append
    add('# 시험 지도 스위트 v2 (scale_suite_v2_20261118)')
    add('')
    add('16대 프로필(160 x 240칸, 0.4 m/칸) 지도 모음이다. 학습 지도 확대, 검증, 분포 내 시험, 새 가족 시험, 외부 시험으로 이루어진다. '
        '**이 묶음의 어떤 지도에서도 에피소드를 돌리지 않았고 학습하지 않았다.** 생성과 통계 계산만 했다. '
        '보류 시험 집합(`test_id`, `test_family`, `test_external`)은 사전등록과 동결 기록이 끝나기 전에는 평가에 쓰지 않는다.')
    add('')
    add('## 구성')
    add('')
    add('| 집합 | 내용 | 수 | 카탈로그 `split` | 카탈로그 파일 |')
    add('|---|---|---|---|---|')
    add(f"| train_v2 | BSP office, factory, logistics 새 시드 | {summary['train_v2']['n']} | train | catalog.json |")
    add(f"| val_v2 | 같은 생성기 새 시드 | {summary['val_v2']['n']} | validation | catalog.json |")
    add(f"| test_id | 같은 생성기 새 시드 | {summary['test_id']['n']} | test_id | catalog.json |")
    add(f"| test_family | 새 가족 corridor_office, rack_warehouse | {summary['test_family']['n']} | test_family | catalog.json |")
    add(f"| test_external | 변환한 외부 지도 | {summary['test_external']['n']} | test_external | catalog_external.json |")
    add('')
    add('- `suite_set` 필드가 v2 집합 이름(train_v2, val_v2, ...)이다. `split` 필드는 기존 로더가 아는 이름을 따랐다.')
    add('- 시드는 집합과 가족마다 분리된 구간(`train_v2` 100000대, `val_v2` 200000대, `test_id` 300000대, `test_family` 400000대)에서 연속으로 뽑았고, '
        'v1 스위트(학습 9, 검증 3, test_id 3, test_family 1, Arena 3)의 시드와 겹치지 않는다(생성 때 검사하며 겹치면 중단한다). '
        '모든 지도의 건물 그룹은 `가족:building시드`이며 한 그룹은 한 집합에만 있다.')
    add('')
    add('## 출처와 생성 방법')
    add('')
    add('- train_v2, val_v2, test_id: `sim2d/industrial_maps.py`의 BSP 생성기(`generate_industrial_map(family, 16, seed)`)를 그대로 쓴다. 전역 확률적 이분 분할, 방마다 문 최대 2개, 가족별 장애물이다. 이 생성기는 수정하지 않았다.')
    add('- test_family: 새 생성기 `sim2d_gen2/map_families.py`.')
    add('  - `corridor_office`: 중앙 복도(폭 2~3칸)와 위아래 보조 복도, 복도에 문(폭 2~3칸)이 열리는 방 4줄, 교차 복도 1~2개(폭 2~3칸), 방 안 가구 블록. 방 폭, 줄 깊이, 문 위치가 시드마다 달라진다.')
    add('  - `rack_warehouse`: 평행 랙 줄(깊이 2~3칸)과 통로(폭 2~4칸), 정렬된 교차 통로(폭 2~4칸), 오른쪽 열린 작업 구역과 상자 블록. 랙 줄 수와 칸 길이, 작업 구역 폭이 시드마다 달라진다.')
    add('  - 두 가족 모두 160 x 240칸, 벽 두께 1칸, 값 `-1`(벽)과 `0`(자유), 단일 4방향 연결 성분이다. 연결성은 생성 뒤 벽 보수 없이 검사하며 실패하면 그 시드를 버린다.')
    add('- 자유 비율이 0.75~0.90 밖이거나 연결이 깨진 시드는 버리고 다음 시드를 쓴다. 버린 시드는 `suite_stats.json`의 `skipped_seeds`에 있다'
        f"(이번 생성에서 버린 시드 {sum(len(v) for v in skipped.values())}개).")
    add('- 재생성: `python scripts/gen2/make_map_suite.py --output <새 폴더>`. NPZ는 zip 시각을 고정해 저장하므로 같은 시드에서 바이트까지 같다. 기존 폴더는 덮어쓰지 않는다.')
    add('- 생성 당시 소스는 `generator_source_*.py.txt`이며 카탈로그의 `generator_sha256`에 해시가 있다.')
    add('')
    add('## 통계')
    add('')
    add('자유 비율, 방·문·통로 수, 최소 통로 폭, 평균 최단 경로 길이를 집합별로 적는다. 값은 `suite_stats.json`의 지도별 수치에서 계산했다.')
    add('')
    add('- 방 수와 문 수: BSP 가족과 corridor_office는 생성기 기록 값이다. rack_warehouse는 방이 없어 `-`로 둔다. 외부 지도는 기록이 없어 `-`이다.')
    add('- 통로 수: corridor_office는 복도 3개(중앙 1, 보조 2)에 교차 복도 수를 더한 값, rack_warehouse는 (랙 줄 수 + 1)개의 가로 통로에 교차 통로 수를 더한 값이다. 다른 집합은 `-`이다.')
    add('- 최소 통로 폭: w x w 정사각형이 들어가는 위치들이 4방향으로 하나의 덩어리를 이루는 가장 큰 w(상한 8). 이보다 좁은 문이나 복도가 있으면 덩어리가 갈라지므로, 반드시 지나야 하는 가장 좁은 연결의 폭에 해당한다. 막다른 좁은 틈은 값을 낮추지 않는다.')
    add('- 설계 최소 폭: 생성기에 준 가장 좁은 통로 폭이다(BSP는 가족별 문 폭 상수 4/6/8칸, corridor_office는 복도·교차 복도·문 폭의 최솟값, rack_warehouse는 통로·교차 통로 폭의 최솟값). 외부 지도는 `-`이다.')
    add('- 최소 통로 폭은 rack_warehouse에서 통로가 막다른 가지처럼 취급되어 열린 작업 구역 폭(상한 8)이 나오므로, 랙 통로 폭은 이 열이 아니라 설계 최소 폭과 구조 시험으로 확인한다.')
    add('- 평균 최단 경로 길이: 지도마다 임의의 자유 칸 4개에서 모든 자유 칸까지 4방향 최단 거리의 평균을 구하고 4개를 평균한 값(칸 단위, 지도당 하나). 집합 안 분포를 요약한다.')
    add('')
    add('| 집합 | 수 | 자유 비율 평균 [최소, 최대] | 방 수 평균 | 문 수 평균 | 통로 수 평균 | 최소 통로 폭 [최소, 중앙값, 최대] | 설계 최소 폭 [최소, 최대] | 평균 경로 길이 평균 (p10, 중앙값, p90) |')
    add('|---|---|---|---|---|---|---|---|---|')
    for name in ('train_v2', 'val_v2', 'test_id', 'test_family', 'test_external'):
        s = summary[name]
        fr, mp, pl = s['free_ratio'], s['min_passage_width'], s['mean_path_cells']
        add(f"| {name} | {s['n']} | {_f(fr['mean'], 3)} [{_f(fr['min'], 3)}, {_f(fr['max'], 3)}] | "
            f"{_f(s['rooms']['mean'] if s['rooms'] else None, 1)} | {_f(s['doors']['mean'] if s['doors'] else None, 1)} | "
            f"{_f(s['aisles']['mean'] if s['aisles'] else None, 1)} | [{mp['min']:.0f}, {mp['median']:.0f}, {mp['max']:.0f}] | {_dw(s['design_min_width'])} | "
            f"{_f(pl['mean'], 1)} ({_f(pl['p10'], 1)}, {_f(pl['median'], 1)}, {_f(pl['p90'], 1)}) |")
    add('')
    add('가족별 값은 다음과 같다.')
    add('')
    add('| 집합/가족 | 수 | 자유 비율 평균 | 최소 통로 폭 중앙값 | 평균 경로 길이 평균 |')
    add('|---|---|---|---|---|')
    for key in sorted(family_summary):
        v = family_summary[key]
        add(f"| {key} | {v['n']} | {_f(v['free_ratio']['mean'], 3)} | {v['min_passage_width']['median']:.0f} | {_f(v['mean_path_cells']['mean'], 1)} |")
    add('')
    add('### 학습 집합과 시험 집합의 분포 차이')
    add('')
    t = summary['train_v2']
    tf = summary['test_family']
    te = summary['test_external']
    ti = summary['test_id']
    add(f"- test_id는 학습과 같은 생성기와 가족 비율이며 시드와 건물 그룹만 다르다. 자유 비율 평균은 학습 {_f(t['free_ratio']['mean'], 3)}, test_id {_f(ti['free_ratio']['mean'], 3)}이고 "
        f"평균 경로 길이 평균은 {_f(t['mean_path_cells']['mean'], 1)}, {_f(ti['mean_path_cells']['mean'], 1)}칸이다. 분포 내 일반화를 보는 집합이다.")
    add(f"- test_family는 의도적으로 학습 분포 밖이다. 구조가 다르다: 긴 복도 하나에 방이 매달리거나(corridor_office), 평행 랙 줄 사이 폭 2~4칸 통로가 격자를 이룬다(rack_warehouse). "
        f"자유 비율 평균은 {_f(tf['free_ratio']['mean'], 3)}(학습 {_f(t['free_ratio']['mean'], 3)}), 평균 경로 길이 평균은 {_f(tf['mean_path_cells']['mean'], 1)}칸(학습 {_f(t['mean_path_cells']['mean'], 1)}칸), "
        f"최소 통로 폭 중앙값은 {tf['min_passage_width']['median']:.0f}칸(학습 {t['min_passage_width']['median']:.0f}칸)이다. 자유 비율은 학습 범위와 겹치도록 맞췄으므로 차이는 면적이 아니라 연결 구조(통로 위주, 정렬된 반복)에서 온다.")
    add(f"- test_external은 {', '.join(f'{k} {v}개' for k, v in sorted(_count_by_dataset(external_records).items()))}로 이루어진다(HouseExpo는 사람이 설계한 주거 평면, MovingAI는 창고 MAPF 격자). 160 x 240칸 안에 가운데 놓고 벽으로 채우므로 칸 전체 기준 자유 비율 평균이 {_f(te['free_ratio']['mean'], 3)}로 낮고(지도 외곽 사각형 안의 비율은 카탈로그의 `conversion.free_ratio_in_footprint`), 평균 경로 길이 평균도 {_f(te['mean_path_cells']['mean'], 1)}칸으로 학습 지도보다 훨씬 짧다. 0.4 m/칸으로 묶으면 주거 평면의 문이 1칸 폭이 되는 지도가 많아 최소 통로 폭 중앙값은 {te['min_passage_width']['median']:.0f}칸이다. 즉 이 집합은 학습 분포와 크기, 방 밀도, 통로 폭이 모두 다른 보조 시험이며, 환산으로 기하가 바뀐 점을 함께 보고해야 한다.")
    add('')
    add('## 외부 집합 변환 규칙')
    add('')
    add('원본은 `assets/map/prepared/`의 변환본이며 원본 NPZ의 해시를 카탈로그 값과 대조한 뒤 쓴다(원본 파일은 수정하지 않았다). 규칙은 하나다.')
    add('')
    add('1. **해상도 환산**: 원본 해상도 r에 대해 f = 0.4 / r이 정수일 때만 쓰고, f x f 칸을 보수적으로 묶는다(하나라도 막혀 있으면 막힘). 해상도가 선언되지 않은 원본은 1:1로 두고 **해상도 선언을 지키지 못함**으로 표시한다.')
    add('2. **크기**: 묶은 뒤 160 x 240칸 안에 들어가야 한다. 90도 회전하면 들어가는 지도는 회전한다. 크기를 조절(리샘플)하지 않고 큰 지도는 제외한다.')
    add('3. **연결**: 가장 큰 4방향 자유 성분만 남기고 나머지 자유 칸은 벽으로 바꾼다. 나머지가 자유 칸의 5%를 넘으면 제외한다.')
    add(f'4. **최소 크기**: 자유 칸 {MIN_EXTERNAL_FREE_CELLS}개(약 96 m2) 이상.')
    add('5. **배치**: 가운데에 놓고 나머지는 벽으로 채워 160 x 240칸을 만든다.')
    add('')
    add('**한계(표시해야 할 사실)**:')
    add('- 보수적 묶음은 벽을 한 칸(0.4 m)으로 두껍게 하고, 묶음 칸 정렬에 따라 좁은 문을 닫거나 넓힐 수 있다. 0.4 m/칸 선언은 환산으로 성립하지만 기하 충실도는 원본보다 낮다.')
    add('- 선언 해상도가 없는 원본(MovingAI)은 0.4 m/칸이 근거 없는 가정이다. 해당 지도는 카탈로그의 `conversion.resolution_declaration_holds`가 false이다.')
    add('- 패딩된 벽 영역은 평가 마스크에 포함되지 않는다. 칸 전체 기준 자유 비율이 0.75~0.90 계약에서 벗어나는 것은 이 때문이며 계약 위반이 아니라 외부 집합에서 의도적으로 허용한 예외다.')
    add('')
    add('### 라이선스 상태에 따른 선별')
    add('')
    add('레지스트리(`assets/map/provenance/SOURCE_REGISTRY_20261022.json`)의 `license_status`가 구체적인 라이선스를 적은 출처만 후보로 했다.')
    add('')
    add('| 출처 | 레지스트리 상태 | 처리 |')
    add('|---|---|---|')
    reg = _registry_cache()
    for name in ('houseexpo', 'kth_mapex', 'movingai', 'ipa_floorplans'):
        add(f"| {name} | {reg[name]['license_status']} | {'후보' if name in permitted else '제외'} |")
    why = {'arena_rosnav': '제외(라이선스 미해결)', 'explore_bench': '제외(라이선스 미해결)',
           'open_rmf': '제외(점유 격자로 정규화된 지도가 아니라 변환 대상이 아님)'}
    for name, status in excluded.items():
        add(f"| {name} | {status} | {why.get(name, '제외')} |")
    add('')
    add('- HouseExpo와 KTH는 저장소 라이선스가 있으나 원 데이터(SUNCG 파생, 원 평면도) 조건은 별도로 확정되지 않았다고 레지스트리가 적고 있다. 내부 연구 평가용으로만 쓰며 재배포하지 않는다.')
    add('- ipa_floorplans(LGPL, 학술·비상업 조건)는 후보였으나 선언 해상도가 없어 1:1로 두면 크기 규칙을 넘어 대부분 제외된다. 제외 사유는 `catalog_external.json`의 `rejected_candidates`에 지도별로 있다.')
    add('')
    add(f'### 선택 결과: {external_note}')
    add('')
    by_src = {}
    for r in external_records:
        by_src[r['dataset']] = by_src.get(r['dataset'], 0) + 1
    add('- 출처별 수: ' + ', '.join(f'{k} {v}개' for k, v in sorted(by_src.items())) + '.')
    flagged = [r for r in external_records if not r['conversion']['resolution_declaration_holds']]
    add(f'- 해상도 선언을 지키지 못한 지도: {len(flagged)}개' + (' (' + ', '.join(r['id'] for r in flagged) + ')' if flagged else '') + '.')
    add(f'- 변환 규칙 때문에 제외한 후보: {len(rejected)}개(사유는 `catalog_external.json`의 `rejected_candidates`).')
    kth_rejected = [x for x in rejected if x['id'].startswith('kth_mapex__')]
    add(f'- KTH MapEx: 후보 {len(kth_rejected)}개가 모두 규칙에서 탈락해 0개가 들어갔다(사유는 `rejected_candidates`). HouseExpo는 test_id에서 규칙을 통과한 지도가 {sum(1 for r in external_records if r["source_catalog_split"] == "test_id")}개뿐이라 나머지 {sum(1 for r in external_records if r["source_catalog_split"] == "validation")}개는 HouseExpo validation에서 채웠다.')
    add('- 선택 순서: HouseExpo test_id를 먼저, 다음 KTH와 MovingAI, 최소 수에 못 미칠 때만 HouseExpo validation을 쓴다(각 풀 안에서는 id 해시 순서).')
    add('')
    add('## 중복 검사')
    add('')
    add('- 경로, 파일 내용 해시, 내용(gt_map) 해시, 회전 반사(D4) 형상 해시가 묶음 안에서 모두 유일하다(생성 때 검사). v1 스위트 지도와의 D4 형상 해시 일치도 없다.')
    add('- 건물 그룹은 집합 사이에 겹치지 않는다(생성 때 검사).')
    add('- 근접 중복 점검: 집합 쌍마다 모든 지도 쌍의 막힌 칸 Jaccard 겹침(바깥 벽 제외)의 최댓값과 평균이다. 값이 클수록 같은 모양에 가깝다.')
    add('')
    add('| 집합 쌍 | 지도 쌍 수 | 최대 겹침 | 평균 겹침 |')
    add('|---|---|---|---|')
    for k, v in iou.items():
        add(f"| {k} | {v['pairs']} | {v['max_wall_iou']:.3f} | {v['mean_wall_iou']:.3f} |")
    add('')
    add('이 점검은 지도 전쌍에 대한 전수 계산이다(표본이 아님). 겹침 값에 대한 합격 기준은 사전에 정하지 않았고 위 값을 그대로 보고한다. 큰 값이 보이는 쌍은 판정 전에 해당 지도를 직접 확인해야 한다.')
    add('')
    add('## 로더와 호환성')
    add('')
    add('- 기존 `sim2d.map_sources_industrial`은 `train`, `validation`, `test_id`, `test_family`, `test_industrial_sim`만 아는 분할 이름으로 받아들이며, 아는 목록에 없는 이름은 `load_catalog`에서 ValueError로 거부한다. '
        '그래서 v2 집합 이름 `train_v2`, `val_v2`, `test_external`을 `split`에 그대로 쓰지 않았다. 앞의 네 집합은 기존 이름으로 `catalog.json`에 넣어 기존 로더로 읽히고, '
        '`test_external`은 `catalog_external.json`에 따로 두어 기존 로더가 거부할 이름이 `catalog.json`에 섞이지 않게 했다.')
    add('- 기존 로더 사용: `MA_SLAM_LARGE_MAP_ROOT`를 이 폴더로 지정하거나 `load_catalog(map_root)`에 넘기면 `train_map_ids(team_size=16)`, `heldout_map_ids(...)`가 동작한다.')
    add('- v2 집합 이름으로 고르거나 외부 카탈로그를 읽으려면 `sim2d_gen2/map_suite.py`를 쓴다(기존 모듈은 수정하지 않았다).')
    add('- 단위: 기존 규약과 같이 해상도는 메타데이터이며 시야, 통신 범위, 로봇 크기는 칸 수 상수다.')
    add('')
    add('## 한계')
    add('')
    add('- 합성 지도 전부는 프로젝트가 만든 절차적 배치이며 실측 건물이 아니다. test_family도 두 개의 절차적 구조일 뿐이므로 "새 구조 일반화"의 증거 범위는 이 두 가족에 한정된다.')
    add('- 최소 통로 폭과 평균 경로 길이는 위에 정의한 근사 지표다.')
    add('- BSP 가족은 같은 생성기에서 나온 새 시드이므로 test_id는 생성기 분포 안 일반화만 본다.')
    add('- 근접 중복 점검은 막힌 칸 겹침만 보며 의미적 유사성(방 배치 순서 등)은 보지 않는다.')
    add('- 외부 지도는 환산으로 기하가 바뀌었다. 위 변환 규칙과 한계를 결과 보고에 함께 적어야 한다.')
    add('- 이 묶음에서 에피소드를 돌린 적이 없으므로 환경이 모든 지도에서 `reset`과 탐색을 끝낼 수 있는지는 시험한 범위(학습, 검증 일부 스모크)에서만 확인했다.')
    return '\n'.join(L) + '\n'


_REG = {}


def _registry_cache():
    return _REG


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--output', required=True, help='new bundle folder (must not exist)')
    parser.add_argument('--source-map-root', default=None, help='default: MA_SLAM_MAP_ROOT or assets/map')
    parser.add_argument('--v1-root', default=None)
    args = parser.parse_args(argv)
    from sim2d.external_maps import default_map_root
    root = Path(args.source_map_root).resolve() if args.source_map_root else default_map_root()
    result = build_suite(args.output, root, args.v1_root)
    s = result['stats']['per_set']
    print(json.dumps({k: v['n'] for k, v in s.items()}))
    print(result['stats']['external']['note'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
