"""Catalogue- and split-aware selection of the prepared public occupancy maps.

A thin, additive layer on top of :mod:`sim2d.external_maps`. That module validates and loads *one* NPZ file;
this one answers the two questions the runtime actually asks:

  - "load map ``houseexpo__<id>``" -> :func:`load_map_by_id`;
  - "give me a random HouseExpo *train* map" -> :func:`sample_train_map_id` / :func:`load_random_train_map`.

Both go through ``assets/map/catalog_20261022.json`` (shape, source, hash, split per map) and
``assets/map/splits_20261022.json`` (split -> map IDs). The two files are cross-checked on every load: a map whose
catalogue ``split`` disagrees with its membership in the splits file is refused rather than silently believed, and
:func:`load_map_by_id` only returns a map whose split is in ``allowed_splits`` (``('train',)`` by default). The
held-out families (``test_id``, ``validation``, ``test_ood_real`` = KTH, ``test_ood_floorplan`` = IPA,
``test_industrial_sim`` = Arena, ...) therefore cannot reach a training run through this module without being named
explicitly, which is what the building-level split in ``assets/map/ADOPTION_PLAN_20261022.md`` requires.

What this module does **not** do: it never resizes, never carves seams or doors, never repairs walls (that structural
logic belongs to the built-in tile builder in :mod:`sim2d.maps` and must not touch an external map), and it never
converts physical units. The map resolution is reported as metadata only: lidar range, communication range and robot
footprint stay the cell-count constants of the tile runtime, so distances are *cells*, not metres. Metre-based
rescaling is a separate, later task (``sim2d.research_environments.map_environment_kwargs`` is the opt-in path).

The ground truth, the source ``unknown_mask`` and the ``evaluation_mask`` live in the returned
:class:`~sim2d.external_maps.ExternalMap` and are handed to ``MultiAgentExplorationEnv(map_source=...)``. They are
scoring and simulation state: the policy observation is built from the robots' belief only. Unknown source cells are
blocked ground truth (the loader rejects a file where they are not) and are excluded from the evaluation mask, so
they are never counted as covered free space, never spawned on and never used as task targets.

Provenance: :func:`map_provenance` returns the identity of the map behind an episode (ID, content hash, split,
building group, raster shape, evaluation-mask size) and :func:`append_provenance_record` appends such a record to a
JSONL log outside the read-only map library, so a later analysis can trace a result back to its source building.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Collection, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from sim2d.external_maps import PROJECT_ROOT, ExternalMap, default_map_root, load_external_map, sha256

CATALOG_FILENAME = 'catalog_20261022.json'
SPLITS_FILENAME = 'splits_20261022.json'
TRAIN_SPLIT = 'train'
VALIDATION_SPLIT = 'validation'
TRAINING_DATASET = 'houseexpo'     # the only family this task trains on; the rest stay held out
# Cells, not metres: the tile runtime's sensing/communication constants are reused unchanged.
UNIT_CONTRACT = 'cell units; lidar/communication/footprint constants unchanged from the tile runtime'

_CACHE: Dict[Tuple[str, str], Tuple[Tuple[Any, ...], 'MapCatalog']] = {}


def _stamp(path: Path) -> Tuple[Any, ...]:
    stat = path.stat()
    return (stat.st_mtime_ns, stat.st_size)


@dataclass(frozen=True)
class MapCatalog:
    """Read-only index of the prepared map library: ``id -> record`` plus ``split -> ids``."""

    root: Path
    catalog_path: Path
    splits_path: Path
    catalog_sha256: str
    splits_sha256: str
    records: Mapping[str, Mapping[str, Any]]
    splits: Mapping[str, Tuple[str, ...]]

    def record(self, map_id: str) -> Mapping[str, Any]:
        try:
            return self.records[str(map_id)]
        except KeyError:
            raise KeyError(f'unknown map id: {map_id!r}') from None

    def split_of(self, map_id: str) -> str:
        return str(self.record(map_id)['split'])

    def prepared_path(self, map_id: str) -> Path:
        return (self.root / str(self.record(map_id)['prepared_file'])).resolve()

    def ids(self, split: str, dataset: Optional[str] = None) -> Tuple[str, ...]:
        """IDs of one split, optionally of one dataset only, in catalogue order."""
        if split not in self.splits:
            raise KeyError(f'unknown split: {split!r}; have {sorted(self.splits)}')
        ids = self.splits[split]
        if dataset is not None:
            ids = tuple(i for i in ids if self.records[i].get('dataset') == dataset)
        return tuple(ids)


def load_catalog(map_root=None, *, catalog_path=None, splits_path=None, use_cache: bool = True) -> MapCatalog:
    """Parse and cross-check the catalogue and the split manifest.

    ``MA_SLAM_MAP_ROOT`` relocates the library (the data may live on another drive); ``catalog_path`` and
    ``splits_path`` are absolute or relative to that root.
    """
    root = Path(map_root).expanduser().resolve() if map_root is not None else default_map_root()
    paths = []
    for supplied, default in ((catalog_path, CATALOG_FILENAME), (splits_path, SPLITS_FILENAME)):
        path = Path(supplied).expanduser() if supplied is not None else Path(default)
        paths.append((path if path.is_absolute() else root / path).resolve(strict=True))
    catalog_file, splits_file = paths
    key = (str(catalog_file), str(splits_file))
    stamp = (_stamp(catalog_file), _stamp(splits_file))
    if use_cache:
        cached = _CACHE.get(key)
        if cached is not None and cached[0] == stamp and cached[1].root == root:
            return cached[1]

    catalog = json.loads(catalog_file.read_text(encoding='utf-8'))
    raw_records = catalog.get('records')
    if not isinstance(raw_records, list) or not raw_records:
        raise ValueError(f'{catalog_file}: no records')
    records: Dict[str, Mapping[str, Any]] = {}
    for record in raw_records:
        for field in ('id', 'prepared_file', 'split'):
            if not record.get(field):
                raise ValueError(f'{catalog_file}: record without {field}')
        if record['id'] in records:
            raise ValueError(f'{catalog_file}: duplicate map id {record["id"]!r}')
        records[str(record['id'])] = record

    raw_splits = json.loads(splits_file.read_text(encoding='utf-8'))
    if not isinstance(raw_splits, dict) or not raw_splits:
        raise ValueError(f'{splits_file}: split manifest must be a non-empty object')
    splits: Dict[str, Tuple[str, ...]] = {}
    seen: Dict[str, str] = {}
    for split, ids in raw_splits.items():
        if not isinstance(ids, list):
            raise ValueError(f'{splits_file}: split {split!r} must be a list of map ids')
        for map_id in ids:
            if map_id in seen:
                raise ValueError(f'{splits_file}: {map_id} appears in {seen[map_id]!r} and {split!r}')
            if map_id not in records:
                raise ValueError(f'{splits_file}: {map_id} is not in the catalogue')
            if str(records[map_id]['split']) != str(split):
                raise ValueError(f'split disagreement for {map_id}: catalogue {records[map_id]["split"]!r} '
                                 f'vs manifest {split!r}')
            seen[map_id] = str(split)
        splits[str(split)] = tuple(str(i) for i in ids)
    missing = sorted(set(records) - set(seen))
    if missing:
        raise ValueError(f'{splits_file}: {len(missing)} catalogued maps have no split entry (e.g. {missing[0]})')

    # read-only views: one caller must not be able to edit a cached index another caller then trusts
    result = MapCatalog(root=root, catalog_path=catalog_file, splits_path=splits_file,
                        catalog_sha256=sha256(catalog_file), splits_sha256=sha256(splits_file),
                        records=MappingProxyType(records), splits=MappingProxyType(splits))
    _CACHE[key] = (stamp, result)
    return result


def _catalog(catalog: Optional[MapCatalog], map_root) -> MapCatalog:
    if catalog is not None:
        if not isinstance(catalog, MapCatalog):
            raise TypeError(f'catalog must be a MapCatalog, got {type(catalog).__name__}')
        return catalog
    return load_catalog(map_root)


def train_map_ids(catalog: Optional[MapCatalog] = None, *, map_root=None,
                  dataset: Optional[str] = TRAINING_DATASET) -> Tuple[str, ...]:
    """The training-split IDs this task may use (HouseExpo train by default)."""
    return _catalog(catalog, map_root).ids(TRAIN_SPLIT, dataset)


def load_map_by_id(map_id: str, *, catalog: Optional[MapCatalog] = None, map_root=None,
                   allowed_splits: Collection[str] = (TRAIN_SPLIT,), spawn_clearance_cells: int = 0) -> ExternalMap:
    """Load one catalogued map, refusing any split that was not asked for.

    The catalogue's ``prepared_sha256`` is verified against the file, and the catalogued raster shape against the
    loaded array, so a changed or swapped data file is an error rather than a silently different experiment.
    """
    index = _catalog(catalog, map_root)
    record = index.record(map_id)
    split = str(record['split'])
    allowed = tuple(str(s) for s in allowed_splits)
    if not allowed:
        raise ValueError('allowed_splits must name at least one split')
    if split not in allowed:
        raise ValueError(f'{map_id} belongs to split {split!r}; this call allows {allowed}')
    loaded = load_external_map(index.prepared_path(map_id), expected_sha256=record.get('prepared_sha256'),
                               metadata=dict(record), spawn_clearance_cells=spawn_clearance_cells)
    declared = record.get('shape_hw')
    if declared is not None and tuple(int(v) for v in declared) != tuple(loaded.gt_map.shape):
        raise ValueError(f'{map_id}: catalogue shape {tuple(declared)} != loaded {tuple(loaded.gt_map.shape)}')
    loaded.metadata.update(catalog_path=str(index.catalog_path), catalog_sha256=index.catalog_sha256,
                           splits_path=str(index.splits_path), splits_sha256=index.splits_sha256,
                           prepared_file=str(record['prepared_file']), split=split, unit_contract=UNIT_CONTRACT)
    return loaded


def sample_train_map_id(*, seed: Optional[int] = None, rng: Optional[np.random.Generator] = None,
                        catalog: Optional[MapCatalog] = None, map_root=None,
                        dataset: Optional[str] = TRAINING_DATASET) -> str:
    """One uniformly drawn training-split map ID.

    ``seed`` (or an explicit ``rng``) is the *map* stream and is deliberately separate from the environment's spawn,
    fault, sensing and task streams, so the same map can be replayed with a different task layout and the other way
    round. Giving both is an error: one source of randomness per call.
    """
    if rng is not None and seed is not None:
        raise ValueError('pass either seed or rng, not both')
    ids = train_map_ids(catalog, map_root=map_root, dataset=dataset)
    if not ids:
        raise ValueError(f'no {TRAIN_SPLIT} maps for dataset {dataset!r}')
    generator = rng if rng is not None else np.random.default_rng(seed)
    return ids[int(generator.integers(len(ids)))]


def load_random_train_map(*, seed: Optional[int] = None, rng: Optional[np.random.Generator] = None,
                          catalog: Optional[MapCatalog] = None, map_root=None, spawn_clearance_cells: int = 0,
                          dataset: Optional[str] = TRAINING_DATASET) -> ExternalMap:
    """``sample_train_map_id`` followed by :func:`load_map_by_id`; never returns a held-out map."""
    index = _catalog(catalog, map_root)
    map_id = sample_train_map_id(seed=seed, rng=rng, catalog=index, dataset=dataset)
    return load_map_by_id(map_id, catalog=index, allowed_splits=(TRAIN_SPLIT,),
                          spawn_clearance_cells=spawn_clearance_cells)


def train_split_plan(*, catalog: Optional[MapCatalog] = None, map_root=None,
                     train_ids: Optional[Sequence[str]] = None, validation_ids: Optional[Sequence[str]] = None,
                     dataset: Optional[str] = TRAINING_DATASET, spawn_clearance_cells: int = 0,
                     num_agents: int = 4, target_coverage: float = 0.95) -> dict:
    """Map manifest of the HouseExpo train/validation splits for the existing episode sampler.

    Delegates to :func:`sim2d.external_maps.build_map_plan`, which re-validates every file and refuses any
    train/validation overlap of path, content hash, D4 geometry or building group. The result is what
    ``EpisodeMapEnv`` and ``train.PPOConfig.map_manifest`` already consume, so this only decides *which* maps go in.
    Pass explicit ``train_ids``/``validation_ids`` (a subset) to keep a check or a smoke run small; every ID is still
    checked against its split.
    """
    from sim2d.external_maps import build_map_plan

    index = _catalog(catalog, map_root)
    for split, supplied in ((TRAIN_SPLIT, train_ids), (VALIDATION_SPLIT, validation_ids)):
        if supplied is None:
            continue
        for map_id in supplied:
            if index.split_of(map_id) != split:
                raise ValueError(f'{map_id} is {index.split_of(map_id)!r}, not {split!r}')
    chosen = {}
    for split, supplied in ((TRAIN_SPLIT, train_ids), (VALIDATION_SPLIT, validation_ids)):
        chosen[split] = list(supplied) if supplied is not None else list(index.ids(split, dataset))
        if not chosen[split]:
            raise ValueError(f'{split} split is empty for dataset {dataset!r}')
    plan = build_map_plan(map_root=index.root, catalog_path=index.catalog_path,
                          train_ids=chosen[TRAIN_SPLIT], validation_ids=chosen[VALIDATION_SPLIT],
                          spawn_clearance_cells=spawn_clearance_cells, num_agents=num_agents,
                          target_coverage=target_coverage)
    plan.update(splits_path=str(index.splits_path), splits_sha256=index.splits_sha256,
                selection='catalogue split manifest; building-level groups', dataset=dataset,
                unit_contract=UNIT_CONTRACT)
    return plan


_PROVENANCE_FIELDS = ('dataset', 'split', 'group', 'prepared_file', 'shape_hw', 'geometry_hash',
                      'evaluation_target_cells', 'reachable_target_cells', 'target_reachable_fraction',
                      'spawn_feasible_cells', 'spawn_clearance_cells', 'resolution_m_per_cell',
                      'resolution_status', 'coordinate_frame', 'coverage_scope', 'catalog_sha256',
                      'splits_sha256', 'unit_contract')


def map_provenance(source: Any) -> Dict[str, Any]:
    """Identity of the map behind an episode: ``map_id``, content hash and the catalogued source description.

    Accepts an :class:`~sim2d.external_maps.ExternalMap`, an environment carrying ``map_report`` (that is what
    ``MultiAgentExplorationEnv`` fills from the loaded metadata) or a metadata mapping.
    """
    if isinstance(source, ExternalMap):
        metadata = source.metadata
    elif isinstance(source, Mapping):
        metadata = source
    else:
        # ``map_report`` first: ``gym.Env`` already owns a class attribute called ``metadata``
        metadata = getattr(source, 'map_report', None)
        if metadata is None:
            metadata = getattr(source, 'metadata', None)
    if not isinstance(metadata, Mapping):
        raise TypeError('expected an ExternalMap, an environment with map_report, or a metadata mapping')
    if 'id' not in metadata or 'sha256' not in metadata:
        raise ValueError('metadata without map identity: not an external-map episode')
    out: Dict[str, Any] = {'map_id': str(metadata['id']), 'prepared_sha256': str(metadata['sha256'])}
    for field in _PROVENANCE_FIELDS:
        if metadata.get(field) is not None:
            value = metadata[field]
            out[field] = list(value) if isinstance(value, (list, tuple)) else value
    out.setdefault('unit_contract', UNIT_CONTRACT)
    return out


def append_provenance_record(path, record: Mapping[str, Any]) -> Path:
    """Append one JSONL provenance line to ``path``, which must lie outside the read-only map library."""
    target = Path(path).expanduser().resolve()
    protected = [default_map_root(), PROJECT_ROOT / 'environment']
    if any(p == target or p in target.parents for p in protected):
        raise ValueError('provenance log must be outside the map library and vendor inputs')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(dict(record), ensure_ascii=False, sort_keys=True) + '\n')
    return target
