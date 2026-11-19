"""Thin loader of the gen3 map suite ``assets/map/scale_suite_v2_20261118`` by v2 set name.

Why this file exists: ``sim2d.map_sources_industrial`` (not modified) accepts only the split names ``train``,
``validation``, ``test_id``, ``test_family`` and ``test_industrial_sim`` and refuses every other name while
parsing a catalogue, so it cannot read ``test_external`` and does not know the v2 set names ``train_v2`` and
``val_v2``. The four sets stored in ``catalog.json`` are still readable with the old loader (same files, old split
names); this module adds the v2 set names and the separate ``catalog_external.json``.

Safety rules copied in spirit from the old loader: every catalogued file is checked against ``bundle_manifest.json``
and the catalogue hash, a building group may belong to one set only, and only the sets named in
``allowed_sets`` are returned (``train_v2`` and ``val_v2`` by default, the held-out sets must be named). Nothing is
resized and no wall is repaired. Coordinates are raster cells, as in the rest of the project.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Collection, Dict, Mapping, Optional, Tuple

from sim2d.external_maps import ExternalMap, default_map_root, load_external_map, sha256

BUNDLE_DIRNAME = 'scale_suite_v2_20261118'
ROOT_ENV = 'MA_SLAM_SUITE_V2_ROOT'
SETS = ('train_v2', 'val_v2', 'test_id', 'test_family', 'test_external')
DEFAULT_ALLOWED = ('train_v2', 'val_v2')
HELD_OUT_SETS = ('test_id', 'test_family', 'test_external')

# [F5, 2026-11-19] Arena industrial OOD auxiliary set. ``catalog_arena.json`` (in this bundle) points at the three
# prepared Arena NUS files of the v1 suite (its ``test_industrial_sim`` split; the v1 files are read, never copied or
# changed). The set is held out (``test_`` prefix) and is only loaded when asked for (``include_arena=True``), so the
# five generated sets above keep their counts, statistics and README contract. Internal research evaluation only:
# the source dataset licence is unresolved (``assets/map/provenance/SOURCE_REGISTRY_20261022.json``), do not
# redistribute. Map sizes differ from the 160 x 240 training maps.
ARENA_CATALOG = 'catalog_arena.json'
ARENA_SETS = ('test_arena',)
ALL_SETS = SETS + ARENA_SETS
ALL_HELD_OUT_SETS = HELD_OUT_SETS + ARENA_SETS
V1_ROOT_ENV = 'MA_SLAM_SUITE_V1_ROOT'


def default_suite_root() -> Path:
    override = os.environ.get(ROOT_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return (default_map_root() / BUNDLE_DIRNAME).resolve()


def arena_file_path(root: Path, record: Mapping) -> Path:
    """Where an Arena record's prepared file lives. ``MA_SLAM_SUITE_V1_ROOT`` (the v1 suite folder) overrides the
    default, which is ``prepared_file`` relative to this bundle (``../scale_suite_v1_20261023/prepared/...``)."""
    override = os.environ.get(V1_ROOT_ENV)
    if override and record.get('source_suite_file'):
        return (Path(override).expanduser() / str(record['source_suite_file'])).resolve()
    return (Path(root) / str(record['prepared_file'])).resolve()


@dataclass(frozen=True)
class SuiteCatalog:
    root: Path
    records: Mapping[str, Mapping]
    sets: Mapping[str, Tuple[str, ...]]
    catalog_sha256: Mapping[str, str]

    def ids(self, suite_set: str, family: Optional[str] = None) -> Tuple[str, ...]:
        if suite_set not in self.sets:
            raise KeyError(f'unknown set {suite_set!r}; have {sorted(self.sets)}')
        ids = self.sets[suite_set]
        if family is not None:
            ids = tuple(i for i in ids if self.records[i].get('family') == family)
        return ids

    def set_of(self, map_id: str) -> str:
        return str(self.records[str(map_id)]['suite_set'])


def load_suite_catalog(root=None, *, include_arena: bool = False) -> SuiteCatalog:
    """Read the bundle catalogues. ``include_arena=True`` also reads ``catalog_arena.json`` (set ``test_arena``),
    checked against ``bundle_manifest.json`` like the other catalogues; without it the Arena set is absent."""
    root = Path(root).expanduser().resolve() if root is not None else default_suite_root()
    manifest = json.loads((root / 'bundle_manifest.json').read_text(encoding='utf-8'))['files']
    records: Dict[str, Mapping] = {}
    digests: Dict[str, str] = {}
    names = ('catalog.json', 'catalog_external.json') + ((ARENA_CATALOG,) if include_arena else ())
    if include_arena and not (root / ARENA_CATALOG).is_file():
        raise ValueError(f'{root} has no {ARENA_CATALOG}: the test_arena set is not available in this bundle')
    for name in names:
        path = root / name
        digest = sha256(path)
        if manifest.get(name) != digest:
            raise ValueError(f'bundle manifest disagreement for {name}')
        digests[name] = digest
        allowed_sets = ARENA_SETS if name == ARENA_CATALOG else SETS
        for record in json.loads(path.read_text(encoding='utf-8'))['records']:
            map_id = str(record['id'])
            if map_id in records:
                raise ValueError(f'duplicate map id {map_id!r}')
            if record.get('suite_set') not in allowed_sets:
                raise ValueError(f'{map_id}: unknown suite_set {record.get("suite_set")!r} in {name}')
            declared = manifest.get(str(record['prepared_file']))
            if declared is None or declared != record['prepared_sha256']:
                raise ValueError(f'bundle manifest disagreement for {map_id}')
            records[map_id] = record
    groups: Dict[Tuple[str, str], set] = {}
    for record in records.values():
        groups.setdefault((str(record['dataset']), str(record['group'])), set()).add(record['suite_set'])
    for key, owners in groups.items():
        if len(owners) > 1:
            raise ValueError(f'building group {key} spans sets {sorted(owners)}')
    sets: Dict[str, list] = {}
    for map_id, record in records.items():
        sets.setdefault(record['suite_set'], []).append(map_id)
    return SuiteCatalog(root=root, records=records, sets={k: tuple(v) for k, v in sets.items()}, catalog_sha256=digests)


def load_map(map_id: str, *, catalog: Optional[SuiteCatalog] = None, root=None,
             allowed_sets: Collection[str] = DEFAULT_ALLOWED, spawn_clearance_cells: int = 0) -> ExternalMap:
    """Load one map, refusing a set that was not named (the held-out sets must be requested explicitly)."""
    index = catalog if catalog is not None else load_suite_catalog(root)
    record = index.records[str(map_id)]
    suite_set = str(record['suite_set'])
    if suite_set not in tuple(allowed_sets):
        raise ValueError(f'{map_id} belongs to set {suite_set!r}; this call allows {tuple(allowed_sets)}')
    path = (arena_file_path(index.root, record) if suite_set in ARENA_SETS
            else index.root / record['prepared_file'])
    loaded = load_external_map(path, expected_sha256=record['prepared_sha256'],
                               metadata=dict(record), spawn_clearance_cells=spawn_clearance_cells)
    shape = record.get('shape_hw')
    if shape is not None and tuple(int(v) for v in shape) != tuple(loaded.gt_map.shape):
        raise ValueError(f'{map_id}: catalogue shape {tuple(shape)} != loaded {tuple(loaded.gt_map.shape)}')
    loaded.metadata.update(suite_set=suite_set, bundle=BUNDLE_DIRNAME, split=str(record['split']))
    return loaded


def arena_summary(root=None, *, team_size: int = 16, reference_set: str = 'train_v2') -> Dict[str, object]:
    """[F5] Catalogue-only statistics of ``test_arena`` next to the training set (no map pixels are opened: the
    set is held out). Per map: shape, free cells, free ratio over the whole raster, free area at the declared
    resolution and free area per robot for ``team_size``; ``reference`` summarises ``reference_set`` the same way."""
    index = load_suite_catalog(root, include_arena=True)
    rows = []
    for map_id in sorted(index.ids('test_arena')):
        r = index.records[map_id]
        h, w = (int(v) for v in r['shape_hw'])
        res = float(r['resolution_m_per_cell'])
        free = int(r['free_cells'])
        rows.append(dict(id=map_id, shape_hw=[h, w], cells=h * w, free_cells=free, free_ratio=free / float(h * w),
                         resolution_m_per_cell=res, free_area_m2=free * res * res,
                         free_m2_per_robot=free * res * res / float(team_size),
                         source_resolution_m_per_cell=r.get('source_resolution_m_per_cell'),
                         coarsening_factor=r.get('coarsening_factor')))
    ref = [index.records[i] for i in index.ids(reference_set)]
    areas = sorted(int(r['free_cells']) * float(r['resolution_m_per_cell']) ** 2 for r in ref)
    ratios = sorted(int(r['free_cells']) / float(int(r['shape_hw'][0]) * int(r['shape_hw'][1])) for r in ref)

    def _median(xs):
        n = len(xs)
        return (xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])) if n else None
    shapes = sorted({tuple(int(v) for v in r['shape_hw']) for r in ref})
    reference = dict(set=reference_set, n=len(ref), shapes_hw=[list(s) for s in shapes],
                     free_ratio_median=_median(ratios), free_area_m2_median=_median(areas),
                     free_m2_per_robot_median=(_median(areas) / float(team_size)) if areas else None,
                     free_m2_per_robot_min=(areas[0] / float(team_size)) if areas else None,
                     free_m2_per_robot_max=(areas[-1] / float(team_size)) if areas else None)
    return dict(team_size=int(team_size), maps=rows, reference=reference)
