"""Catalogue- and split-aware selection of the prepared *synthetic industrial* map suite.

The second map family of this project, alongside the HouseExpo library served by :mod:`sim2d.map_sources`. The
training distribution here is the synthetic industrial bundle of
``docs/documents/design/large_team_redesign_20261023.md``: globally non-uniform BSP layouts with varied
compartments, doors and obstacles, prepared for team sizes 4/8/16/32/64/128, explicitly *not* small residential
rasters and never built by repeating a tile or upscaling an image. The real Arena simulator buildings in the same
bundle are a held-out ``test_industrial_sim`` role and are unreachable from the default sampling path.

Like the HouseExpo module this is a thin, additive layer on top of :mod:`sim2d.external_maps`, which validates and
loads *one* NPZ file and is reused here unchanged. This module answers the questions the runtime asks:

  - "load map ``synthetic_office__n016_b11000``" -> :func:`load_map_by_id`;
  - "give me a random industrial *train* map for a 16-robot team" -> :func:`sample_train_map_id` /
    :func:`load_random_train_map`;
  - "which maps are the train/validation manifest of this team size and track" -> :func:`train_split_plan`.

Safety pattern, mirroring :mod:`sim2d.map_sources`: the per-record ``split`` of
``assets/map/scale_suite_v1_20261023/catalog.json`` is never believed on its own. It is cross-checked against

  1. ``bundle_manifest.json``, the bundle's own file ledger: ``catalog.json`` and every catalogued
     ``prepared_file`` must carry exactly the hash the manifest recorded, so a swapped or re-generated data file is
     an error rather than a silently different experiment;
  2. the building-level invariant the design document requires -- one ``(dataset, group)`` building group belongs
     to exactly one split, across every team-size profile -- so a group that straddles two splits is refused;
  3. an explicit split manifest when one exists (``splits.json``, the ``{split: [ids]}`` shape of
     ``assets/map/splits_20261022.json``). This bundle ships no such file, so the default is (1) + (2) and
     :attr:`IndustrialMapCatalog.split_source` says which sources were actually used; a map whose catalogue split
     disagrees with the manifest is refused exactly as in the HouseExpo module.

:func:`load_map_by_id` only returns a map whose split is in ``allowed_splits`` (``('train',)`` by default), so the
held-out families (``validation``, ``test_id``, ``test_family`` = the wide-compartment ``campus`` generator
holdout, ``test_industrial_sim`` = the coarsened Arena buildings) cannot reach a training run without being named
explicitly -- :func:`heldout_map_ids` exists to name them for a frozen evaluation.

**Two scale tracks, never silently chosen.** The design document keeps ``density_matched`` (map area grows with the
team: the ``agents_profile`` of the requested team size) separate from ``fixed_world`` (every team size explores the
same 256x192 m world: the ``agents_profile`` 128 maps). The catalogue has no ``track`` field -- it carries
``agents_profile`` -- so the track is a *caller decision* that every selecting function takes explicitly and stamps
into the loaded metadata (``scale_track``, ``team_size``) and into the provenance record. Loading an ID whose
``agents_profile`` contradicts the requested ``(team_size, track)`` pair is an error.

**Units.** Every map of this bundle is rasterised at 0.4 m/cell (the HouseExpo library is 0.05 m/cell). This module
adopts the same simplification the HouseExpo path already adopted: the resolution is reported as metadata only, and
lidar range, communication range and robot footprint stay the *cell-count* constants of the tile runtime. Distances
are therefore cells, not metres, and nothing here is a resolved metric calibration. Metre-based rescaling is a
separate, later task (``sim2d.research_environments.map_environment_kwargs``, driven from
``sim2d.scale_suite.training_options``, is the opt-in path).

What this module does **not** do: it never resizes, never carves seams or doors, never repairs walls (that
structural logic belongs to the built-in tile builder in :mod:`sim2d.maps` and must not touch a prepared map), and
it never converts physical units. The ground truth, the source ``unknown_mask`` and the ``evaluation_mask`` live in
the returned :class:`~sim2d.external_maps.ExternalMap` and are handed to ``MultiAgentExplorationEnv(map_source=...)``
-- the same parameter the HouseExpo path uses, unchanged. They are scoring and simulation state: the policy
observation is built from the robots' belief only.

Provenance: :func:`map_provenance` returns the identity of the map behind an episode (ID, content hash, split,
building group, raster shape, team size and scale track) in the record shape of
:func:`sim2d.map_sources.map_provenance`, with the industrial fields added, and :func:`append_provenance_record`
appends it as one JSONL line outside the read-only map library. One analysis can therefore read the records of both
map families without two formats.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Collection, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from sim2d.external_maps import PROJECT_ROOT, ExternalMap, default_map_root, load_external_map, sha256
from sim2d.industrial_maps import TEAM_SIZES
# One record shape for both map families: the unit contract and the JSONL writer are the HouseExpo module's.
from sim2d.map_sources import UNIT_CONTRACT
from sim2d.map_sources import append_provenance_record as _append_houseexpo_record
from sim2d.map_sources import map_provenance as _base_provenance

BUNDLE_DIRNAME = 'scale_suite_v1_20261023'
CATALOG_FILENAME = 'catalog.json'
SPLITS_FILENAME = 'splits.json'                  # optional: this bundle ships none (see the module docstring)
BUNDLE_MANIFEST_FILENAME = 'bundle_manifest.json'
MAP_ROOT_ENV = 'MA_SLAM_LARGE_MAP_ROOT'          # the design document's library override

TRAIN_SPLIT = 'train'
VALIDATION_SPLIT = 'validation'
# Reachable only by being named: the training distribution is the train split alone.
HELD_OUT_SPLITS = (VALIDATION_SPLIT, 'test_id', 'test_family', 'test_industrial_sim')
KNOWN_SPLITS = (TRAIN_SPLIT,) + HELD_OUT_SPLITS
TRAINING_DATASET = 'synthetic_industrial'        # the only family this track trains on; Arena stays held out
TRACKS = ('density_matched', 'fixed_world')
DEFAULT_TRACK = 'density_matched'
FIXED_WORLD_PROFILE = 128                        # fixed_world: every team size explores the 256x192 m profile

_CACHE: Dict[Tuple[str, str, str], Tuple[Tuple[Any, ...], 'IndustrialMapCatalog']] = {}


def default_large_map_root() -> Path:
    """Where the industrial bundle lives: ``MA_SLAM_LARGE_MAP_ROOT``, else the bundle inside the map library.

    No drive is hardcoded: the fallback follows ``MA_SLAM_MAP_ROOT`` through
    :func:`sim2d.external_maps.default_map_root`, so moving the library moves the bundle with it.
    """
    override = os.environ.get(MAP_ROOT_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return (default_map_root() / BUNDLE_DIRNAME).resolve()


def profile_for_track(team_size: int, track: str = DEFAULT_TRACK) -> int:
    """The ``agents_profile`` a given team size reads under a given track.

    ``density_matched`` -> the profile of that team size (world area grows with the team);
    ``fixed_world`` -> always profile 128 (the same big world for every team size).
    """
    if track not in TRACKS:
        raise ValueError(f'track must be one of {TRACKS}, got {track!r}')
    if isinstance(team_size, bool) or int(team_size) != team_size:
        raise ValueError(f'team_size must be an integer, got {team_size!r}')
    size = int(team_size)
    if size not in TEAM_SIZES:
        raise ValueError(f'team_size must be one of {TEAM_SIZES}, got {size}')
    return size if track == 'density_matched' else FIXED_WORLD_PROFILE


def _stamp(path: Path) -> Tuple[Any, ...]:
    stat = path.stat()
    return (stat.st_mtime_ns, stat.st_size)


@dataclass(frozen=True)
class IndustrialMapCatalog:
    """Read-only index of the prepared industrial bundle: ``id -> record`` plus ``split -> ids``."""

    root: Path
    catalog_path: Path
    splits_path: Optional[Path]
    bundle_manifest_path: Optional[Path]
    catalog_sha256: str
    splits_sha256: Optional[str]
    bundle_manifest_sha256: Optional[str]
    bundle: str
    team_sizes: Tuple[int, ...]
    profiles: Mapping[str, Mapping[str, Any]]
    records: Mapping[str, Mapping[str, Any]]
    splits: Mapping[str, Tuple[str, ...]]
    split_source: str

    def record(self, map_id: str) -> Mapping[str, Any]:
        try:
            return self.records[str(map_id)]
        except KeyError:
            raise KeyError(f'unknown map id: {map_id!r}') from None

    def split_of(self, map_id: str) -> str:
        return str(self.record(map_id)['split'])

    def prepared_path(self, map_id: str) -> Path:
        return (self.root / str(self.record(map_id)['prepared_file'])).resolve()

    def ids(self, split: str, dataset: Optional[str] = None, *, agents_profile: Optional[int] = None,
            families: Optional[Collection[str]] = None) -> Tuple[str, ...]:
        """IDs of one split, in catalogue order, optionally narrowed to a dataset, profile and layout families."""
        if split not in self.splits:
            raise KeyError(f'unknown split: {split!r}; have {sorted(self.splits)}')
        selected = []
        for map_id in self.splits[split]:
            record = self.records[map_id]
            if dataset is not None and record.get('dataset') != dataset:
                continue
            if agents_profile is not None and record.get('agents_profile') != int(agents_profile):
                continue
            if families is not None and record.get('family') not in set(families):
                continue
            selected.append(map_id)
        return tuple(selected)


def _read_records(catalog_file: Path) -> Tuple[dict, Dict[str, Mapping[str, Any]]]:
    catalog = json.loads(catalog_file.read_text(encoding='utf-8'))
    raw_records = catalog.get('records')
    if not isinstance(raw_records, list) or not raw_records:
        raise ValueError(f'{catalog_file}: no records')
    records: Dict[str, Mapping[str, Any]] = {}
    for record in raw_records:
        for field in ('id', 'prepared_file', 'split', 'prepared_sha256'):
            if not record.get(field):
                raise ValueError(f'{catalog_file}: record without {field}')
        map_id = str(record['id'])
        if map_id in records:
            raise ValueError(f'{catalog_file}: duplicate map id {map_id!r}')
        if str(record['split']) not in KNOWN_SPLITS:
            raise ValueError(f'{catalog_file}: {map_id} has unknown split {record["split"]!r}; '
                             f'have {KNOWN_SPLITS}')
        records[map_id] = record
    return catalog, records


def _split_index_from_records(records: Mapping[str, Mapping[str, Any]]) -> Dict[str, Tuple[str, ...]]:
    index: Dict[str, list] = {}
    for map_id, record in records.items():
        index.setdefault(str(record['split']), []).append(map_id)
    return {split: tuple(ids) for split, ids in index.items()}


def _read_split_manifest(splits_file: Path, records: Mapping[str, Mapping[str, Any]]) -> Dict[str, Tuple[str, ...]]:
    """The HouseExpo cross-check, verbatim in behaviour: the two sources must agree or the load is refused."""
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
    return splits


def _check_bundle_manifest(manifest_file: Path, catalog_file: Path, catalog_digest: str,
                           records: Mapping[str, Mapping[str, Any]]) -> None:
    """Second source of file identity: the bundle's own ledger must agree with the catalogue, map by map.

    Only the entries that decide an experiment are checked -- ``catalog.json`` and every catalogued prepared file.
    The ledger also lists documentation (``README.md``, figures), which may legitimately be edited after the data
    was frozen, and those entries are not an experiment input.
    """
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    files = manifest.get('files')
    if not isinstance(files, dict) or not files:
        raise ValueError(f'{manifest_file}: bundle manifest must carry a non-empty files object')
    catalog_entry = files.get(catalog_file.name)
    if catalog_entry is None:
        raise ValueError(f'{manifest_file}: no entry for {catalog_file.name}')
    if str(catalog_entry) != catalog_digest:
        raise ValueError(f'bundle manifest disagreement for {catalog_file.name}: manifest {catalog_entry} '
                         f'vs file {catalog_digest}')
    for map_id, record in records.items():
        relative = str(record['prepared_file']).replace('\\', '/')
        declared = files.get(relative)
        if declared is None:
            raise ValueError(f'{manifest_file}: no entry for {relative} ({map_id})')
        if str(declared) != str(record['prepared_sha256']):
            raise ValueError(f'bundle manifest disagreement for {map_id}: manifest {declared} '
                             f'vs catalogue {record["prepared_sha256"]}')


def _check_building_groups(records: Mapping[str, Mapping[str, Any]]) -> None:
    """One building group belongs to one split, across every team-size profile (the design document's rule)."""
    groups: Dict[Tuple[str, str], Dict[str, str]] = {}
    for map_id, record in records.items():
        if record.get('group') is None:
            continue
        key = (str(record.get('dataset', 'standalone')), str(record['group']))
        groups.setdefault(key, {})[str(record['split'])] = map_id
    for key, by_split in sorted(groups.items()):
        if len(by_split) > 1:
            detail = ', '.join(f'{split}={by_split[split]}' for split in sorted(by_split))
            raise ValueError(f'building group {key[0]}/{key[1]} spans several splits: {detail}')


def load_catalog(map_root=None, *, catalog_path=None, splits_path=None, bundle_manifest_path=None,
                 require_bundle_manifest: bool = True, use_cache: bool = True) -> IndustrialMapCatalog:
    """Parse the industrial catalogue and cross-check it against every other source the bundle provides.

    ``MA_SLAM_LARGE_MAP_ROOT`` (or ``map_root``) relocates the bundle; ``catalog_path``, ``splits_path`` and
    ``bundle_manifest_path`` are absolute or relative to that root. ``splits_path`` is optional: supplying it makes
    the split manifest mandatory, leaving it ``None`` uses ``splits.json`` when the bundle has one. Set
    ``require_bundle_manifest=False`` only for a bundle that genuinely ships no ledger -- the per-map hash
    cross-check is then not performed and :attr:`IndustrialMapCatalog.split_source` records that.
    """
    root = Path(map_root).expanduser().resolve() if map_root is not None else default_large_map_root()

    def resolve(supplied, default_name, *, required):
        if supplied is not None:
            path = Path(supplied).expanduser()
            path = (path if path.is_absolute() else root / path).resolve(strict=True)
            return path
        path = (root / default_name).resolve()
        if path.is_file():
            return path
        if required:
            raise FileNotFoundError(f'{path} is missing; point map_root at the prepared industrial bundle')
        return None

    catalog_file = resolve(catalog_path, CATALOG_FILENAME, required=True)
    splits_file = resolve(splits_path, SPLITS_FILENAME, required=False)
    manifest_file = resolve(bundle_manifest_path, BUNDLE_MANIFEST_FILENAME,
                            required=bool(require_bundle_manifest))

    key = (str(catalog_file), str(splits_file), str(manifest_file))
    stamp = tuple(_stamp(path) for path in (catalog_file, splits_file, manifest_file) if path is not None)
    if use_cache:
        cached = _CACHE.get(key)
        if cached is not None and cached[0] == stamp and cached[1].root == root:
            return cached[1]

    catalog, records = _read_records(catalog_file)
    catalog_digest = sha256(catalog_file)
    sources = ['catalogue records']

    derived = _split_index_from_records(records)
    if splits_file is not None:
        splits = _read_split_manifest(splits_file, records)
        if {s: set(ids) for s, ids in splits.items()} != {s: set(ids) for s, ids in derived.items()}:
            raise ValueError(f'{splits_file}: split membership differs from the catalogue')
        sources.append(f'{splits_file.name} manifest')
    else:
        splits = derived

    if manifest_file is not None:
        _check_bundle_manifest(manifest_file, catalog_file, catalog_digest, records)
        sources.append(f'{manifest_file.name} file hashes')
    _check_building_groups(records)
    sources.append('building-group split uniqueness')

    team_sizes = tuple(int(n) for n in catalog.get('team_sizes', TEAM_SIZES))
    # read-only views: one caller must not be able to edit a cached index another caller then trusts
    result = IndustrialMapCatalog(
        root=root, catalog_path=catalog_file, splits_path=splits_file, bundle_manifest_path=manifest_file,
        catalog_sha256=catalog_digest,
        splits_sha256=sha256(splits_file) if splits_file is not None else None,
        bundle_manifest_sha256=sha256(manifest_file) if manifest_file is not None else None,
        bundle=str(catalog.get('bundle', BUNDLE_DIRNAME)), team_sizes=team_sizes,
        profiles=MappingProxyType(dict(catalog.get('profiles') or {})),
        records=MappingProxyType(records), splits=MappingProxyType(splits),
        split_source='; '.join(sources))
    _CACHE[key] = (stamp, result)
    return result


def _catalog(catalog: Optional[IndustrialMapCatalog], map_root) -> IndustrialMapCatalog:
    if catalog is not None:
        if not isinstance(catalog, IndustrialMapCatalog):
            raise TypeError(f'catalog must be an IndustrialMapCatalog, got {type(catalog).__name__}')
        return catalog
    return load_catalog(map_root)


def _track_pair(team_size, track) -> Tuple[Optional[int], Optional[str], Optional[int]]:
    """``(team_size, track, agents_profile)``, refusing a half-declared track."""
    if team_size is None and track is None:
        return None, None, None
    if team_size is None or track is None:
        raise ValueError('team_size and track are declared together: a scale track must never be implied')
    size = int(team_size)
    return size, str(track), profile_for_track(size, str(track))


def train_map_ids(catalog: Optional[IndustrialMapCatalog] = None, *, team_size: int,
                  track: str = DEFAULT_TRACK, map_root=None, dataset: Optional[str] = TRAINING_DATASET,
                  families: Optional[Collection[str]] = None) -> Tuple[str, ...]:
    """The training-split IDs of one team size and track (synthetic industrial train by default)."""
    _, _, profile = _track_pair(team_size, track)
    return _catalog(catalog, map_root).ids(TRAIN_SPLIT, dataset, agents_profile=profile, families=families)


def heldout_map_ids(role: str, *, team_size: int, track: str = DEFAULT_TRACK,
                    catalog: Optional[IndustrialMapCatalog] = None, map_root=None,
                    families: Optional[Collection[str]] = None) -> Tuple[str, ...]:
    """IDs of one held-out role, which only exists to be named explicitly for a frozen evaluation.

    ``test_industrial_sim`` (the coarsened Arena buildings) has no team-size profile, so it ignores the track.
    """
    if role not in HELD_OUT_SPLITS:
        raise ValueError(f'held-out role must be one of {HELD_OUT_SPLITS}, got {role!r}')
    _, _, profile = _track_pair(team_size, track)
    index = _catalog(catalog, map_root)
    if role == 'test_industrial_sim':
        return index.ids(role)
    return index.ids(role, agents_profile=profile, families=families)


def load_map_by_id(map_id: str, *, catalog: Optional[IndustrialMapCatalog] = None, map_root=None,
                   allowed_splits: Collection[str] = (TRAIN_SPLIT,), spawn_clearance_cells: int = 0,
                   team_size: Optional[int] = None, track: Optional[str] = None) -> ExternalMap:
    """Load one catalogued industrial map, refusing any split that was not asked for.

    The catalogue's ``prepared_sha256`` is verified against the file and the catalogued raster shape against the
    loaded array, so a changed or swapped data file is an error rather than a silently different experiment.
    Declaring ``team_size`` and ``track`` together records the scale track in the metadata and refuses a map whose
    ``agents_profile`` contradicts that pair.
    """
    index = _catalog(catalog, map_root)
    record = index.record(map_id)
    split = str(record['split'])
    allowed = tuple(str(s) for s in allowed_splits)
    if not allowed:
        raise ValueError('allowed_splits must name at least one split')
    if split not in allowed:
        raise ValueError(f'{map_id} belongs to split {split!r}; this call allows {allowed}')
    size, chosen_track, profile = _track_pair(team_size, track)
    if profile is not None:
        declared = record.get('agents_profile')
        if declared is None:
            raise ValueError(f'{map_id} has no agents_profile: it cannot serve the {chosen_track!r} track')
        if int(declared) != profile:
            raise ValueError(f'{map_id} is an agents_profile {int(declared)} map; team_size {size} on the '
                             f'{chosen_track!r} track reads profile {profile}')
    loaded = load_external_map(index.prepared_path(map_id), expected_sha256=record.get('prepared_sha256'),
                               metadata=dict(record), spawn_clearance_cells=spawn_clearance_cells)
    shape = record.get('shape_hw')
    if shape is not None and tuple(int(v) for v in shape) != tuple(loaded.gt_map.shape):
        raise ValueError(f'{map_id}: catalogue shape {tuple(shape)} != loaded {tuple(loaded.gt_map.shape)}')
    loaded.metadata.update(catalog_path=str(index.catalog_path), catalog_sha256=index.catalog_sha256,
                           splits_path=str(index.splits_path) if index.splits_path else None,
                           splits_sha256=index.splits_sha256,
                           bundle=index.bundle, bundle_manifest_sha256=index.bundle_manifest_sha256,
                           split_source=index.split_source, prepared_file=str(record['prepared_file']),
                           split=split, unit_contract=UNIT_CONTRACT)
    if chosen_track is not None:
        loaded.metadata.update(scale_track=chosen_track, team_size=size)
    return loaded


def sample_train_map_id(*, team_size: int, track: str = DEFAULT_TRACK, seed: Optional[int] = None,
                        rng: Optional[np.random.Generator] = None,
                        catalog: Optional[IndustrialMapCatalog] = None, map_root=None,
                        dataset: Optional[str] = TRAINING_DATASET,
                        families: Optional[Collection[str]] = None) -> str:
    """One uniformly drawn training-split map ID of the requested team size and track.

    ``seed`` (or an explicit ``rng``) is the *map* stream and is deliberately separate from the environment's
    spawn, fault, sensing and task streams, so the same map can be replayed with a different task layout and the
    other way round. Giving both is an error: one source of randomness per call.
    """
    if rng is not None and seed is not None:
        raise ValueError('pass either seed or rng, not both')
    ids = train_map_ids(catalog, team_size=team_size, track=track, map_root=map_root, dataset=dataset,
                        families=families)
    if not ids:
        raise ValueError(f'no {TRAIN_SPLIT} maps for dataset {dataset!r} on the {track!r} track '
                         f'of team size {team_size}')
    generator = rng if rng is not None else np.random.default_rng(seed)
    return ids[int(generator.integers(len(ids)))]


def load_random_train_map(*, team_size: int, track: str = DEFAULT_TRACK, seed: Optional[int] = None,
                          rng: Optional[np.random.Generator] = None,
                          catalog: Optional[IndustrialMapCatalog] = None, map_root=None,
                          spawn_clearance_cells: int = 0, dataset: Optional[str] = TRAINING_DATASET,
                          families: Optional[Collection[str]] = None) -> ExternalMap:
    """``sample_train_map_id`` followed by :func:`load_map_by_id`; never returns a held-out map."""
    index = _catalog(catalog, map_root)
    map_id = sample_train_map_id(team_size=team_size, track=track, seed=seed, rng=rng, catalog=index,
                                 dataset=dataset, families=families)
    return load_map_by_id(map_id, catalog=index, allowed_splits=(TRAIN_SPLIT,),
                          spawn_clearance_cells=spawn_clearance_cells, team_size=team_size, track=track)


def train_split_plan(*, team_size: int, track: str = DEFAULT_TRACK,
                     catalog: Optional[IndustrialMapCatalog] = None, map_root=None,
                     train_ids: Optional[Sequence[str]] = None, validation_ids: Optional[Sequence[str]] = None,
                     dataset: Optional[str] = TRAINING_DATASET, families: Optional[Collection[str]] = None,
                     spawn_clearance_cells: int = 0, num_agents: Optional[int] = None,
                     target_coverage: float = 0.95) -> dict:
    """Map manifest of the industrial train/validation splits for the existing episode sampler.

    Delegates to :func:`sim2d.external_maps.build_map_plan`, which re-validates every file and refuses any
    train/validation overlap of path, content hash, D4 geometry or building group. The result is what
    ``EpisodeMapEnv`` and ``train.PPOConfig.map_manifest`` already consume, so this only decides *which* maps go
    in, for *which* team size, on *which* track. Pass explicit ``train_ids``/``validation_ids`` (a subset) to keep
    a check or a smoke run small; every ID is still checked against its split and against the track's profile.
    """
    from sim2d.external_maps import build_map_plan

    size, chosen_track, profile = _track_pair(team_size, track)
    index = _catalog(catalog, map_root)
    chosen: Dict[str, list] = {}
    for split, supplied in ((TRAIN_SPLIT, train_ids), (VALIDATION_SPLIT, validation_ids)):
        if supplied is None:
            chosen[split] = list(index.ids(split, dataset, agents_profile=profile, families=families))
        else:
            for map_id in supplied:
                actual = index.split_of(map_id)
                if actual != split:
                    raise ValueError(f'{map_id} is {actual!r}, not {split!r}')
                declared = index.record(map_id).get('agents_profile')
                if declared is None or int(declared) != profile:
                    raise ValueError(f'{map_id} is an agents_profile {declared} map; team_size {size} on the '
                                     f'{chosen_track!r} track reads profile {profile}')
            chosen[split] = list(supplied)
        if not chosen[split]:
            raise ValueError(f'{split} split is empty for dataset {dataset!r} on profile {profile}')
    plan = build_map_plan(map_root=index.root, catalog_path=index.catalog_path,
                          train_ids=chosen[TRAIN_SPLIT], validation_ids=chosen[VALIDATION_SPLIT],
                          spawn_clearance_cells=spawn_clearance_cells,
                          num_agents=size if num_agents is None else int(num_agents),
                          target_coverage=target_coverage)
    plan.update(splits_path=str(index.splits_path) if index.splits_path else None,
                splits_sha256=index.splits_sha256, bundle=index.bundle,
                bundle_manifest_sha256=index.bundle_manifest_sha256,
                selection=f'industrial catalogue split; {index.split_source}', dataset=dataset,
                scale_track=chosen_track, team_size=size, agents_profile=profile, unit_contract=UNIT_CONTRACT)
    return plan


# The industrial additions to the HouseExpo record; everything the two families share comes from the base record.
_INDUSTRIAL_FIELDS = ('bundle', 'scale_track', 'team_size', 'agents_profile', 'family', 'generator_seed',
                      'kind', 'geometry_construction', 'free_area_m2', 'rooms', 'doors', 'obstacles',
                      'coarsening_factor', 'source_sha256', 'bundle_manifest_sha256', 'split_source')


def map_provenance(source: Any, *, track: Optional[str] = None, team_size: Optional[int] = None) -> Dict[str, Any]:
    """Identity of the industrial map behind an episode, in the HouseExpo record shape plus the industrial fields.

    Accepts an :class:`~sim2d.external_maps.ExternalMap`, an environment carrying ``map_report`` (that is what
    ``MultiAgentExplorationEnv`` fills from the loaded metadata) or a metadata mapping. ``track``/``team_size``
    fill in a scale track the loader was not told about; they may not contradict a track already recorded.
    """
    out = _base_provenance(source)
    if isinstance(source, ExternalMap):
        metadata: Mapping[str, Any] = source.metadata
    elif isinstance(source, Mapping):
        metadata = source
    else:
        metadata = getattr(source, 'map_report', None) or getattr(source, 'metadata', {})
    for field in _INDUSTRIAL_FIELDS:
        if metadata.get(field) is not None:
            value = metadata[field]
            out[field] = list(value) if isinstance(value, (list, tuple)) else value
    for name, supplied in (('scale_track', None if track is None else str(track)),
                           ('team_size', None if team_size is None else int(team_size))):
        if supplied is None:
            continue
        recorded = out.get(name)
        if recorded is not None and recorded != supplied:
            raise ValueError(f'{name} {supplied!r} contradicts the loaded map ({recorded!r})')
        out[name] = supplied
    if out.get('scale_track') is not None and out.get('team_size') is not None:
        if profile_for_track(out['team_size'], out['scale_track']) != int(out.get('agents_profile') or -1):
            raise ValueError(f"map {out['map_id']} does not belong to team size {out['team_size']} "
                             f"on the {out['scale_track']!r} track")
    return out


def append_provenance_record(path, record: Mapping[str, Any]) -> Path:
    """Append one JSONL provenance line to ``path``, which must lie outside the read-only map libraries.

    Same writer and same line shape as :func:`sim2d.map_sources.append_provenance_record`; this only adds the
    industrial bundle root to the protected locations, because it can be relocated independently.
    """
    target = Path(path).expanduser().resolve()
    protected = [default_large_map_root(), PROJECT_ROOT / 'environment']
    if any(p == target or p in target.parents for p in protected):
        raise ValueError('provenance log must be outside the map library and vendor inputs')
    return _append_houseexpo_record(target, record)
