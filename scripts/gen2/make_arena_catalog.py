"""[F5, 2026-11-19] Arena 산업 OOD 보조 집합(``test_arena``)의 카탈로그를 v2 스위트에 추가한다.

하는 일
-------
1. v1 스위트(``scale_suite_v1_20261023``)의 ``catalog.json``에서 ``split == "test_industrial_sim"``인 Arena NUS 3장을 읽는다.
   v1 파일은 **읽기만** 한다(복사·수정하지 않음).
2. 각 준비 파일(NPZ)의 SHA-256을 다시 계산해 v1 카탈로그의 ``prepared_sha256``·``sha256``과 v1 ``bundle_manifest.json``의 값과
   대조한다. 하나라도 다르면 멈춘다.
3. v2 스위트 폴더에 ``catalog_arena.json``(레코드 3개)을 쓴다. 레코드의 ``prepared_file``은 v2 폴더 기준 상대 경로
   (``../scale_suite_v1_20261023/prepared/...``), ``source_suite_file``은 v1 폴더 기준 경로다(환경변수 ``MA_SLAM_SUITE_V1_ROOT``로
   v1 위치를 바꿀 수 있다, ``sim2d_gen2.map_suite.arena_file_path``). 절대 경로는 넣지 않는다.
4. v2 ``bundle_manifest.json``의 ``files``에 ``catalog_arena.json``과 세 NPZ(같은 상대 경로 키)의 해시를 더하고, ``--refresh``가
   주어지면 ``README.md``의 해시도 다시 쓴다. 다른 항목은 바꾸지 않는다(바뀌면 멈춘다).

라이선스: 출처 ``arena_rosnav``는 ``assets/map/provenance/SOURCE_REGISTRY_20261022.json``에 "package.xml license TODO; dataset
license unresolved"로 되어 있다. 내부 연구 평가용으로만 쓰고 재배포하지 않는다(카탈로그 ``usage_restriction``).

사용: ``python scripts/gen2/make_arena_catalog.py [--suite-dir D] [--v1-dir D] [--refresh] [--check]``
(기본 위치는 ``sim2d_gen2.map_suite.default_suite_root()``와 그 옆의 v1 폴더). ``--check``는 아무것도 쓰지 않고 현재 파일이
다시 만든 내용과 같은지만 확인한다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

V1_DIRNAME = "scale_suite_v1_20261023"
V1_SPLIT = "test_industrial_sim"
SET_NAME = "test_arena"
CATALOG_NAME = "catalog_arena.json"
REGISTRY = "assets/map/provenance/SOURCE_REGISTRY_20261022.json"
USAGE = "internal research evaluation only; do not redistribute (source dataset licence unresolved)"
#: v1 레코드에서 그대로 옮기는 키(절대 경로 ``source_file``, ``path``, ``preview``는 옮기지 않는다).
COPY_KEYS = ("id", "dataset", "group", "kind", "shape_hw", "resolution_m_per_cell", "resolution_status", "origin",
             "coordinate_frame", "free_cells", "free_area_m2", "source_free_area_m2", "component_count_4",
             "largest_component_cells", "largest_component_fraction", "evaluation_target_cells",
             "reachable_target_cells", "spawn_feasible_cells", "spawn_component", "spawn_clearance_cells",
             "target_reachable_fraction", "best_target_component_cells", "coverage_scope", "geometry_hash",
             "geometry_d4_sha256", "source_shape_hw", "coarsening_factor", "padding_hw", "notes",
             "radius_0p20m_feasible_cells", "radius_0p20m_largest_component_cells", "radius_check_basis",
             "grid_connected_99pct", "source_sha256")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _dump(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def build_records(v1_dir: Path) -> Dict[str, Any]:
    """v1 Arena 레코드를 검증하고 v2 ``catalog_arena.json`` 내용을 만든다."""
    v1_dir = Path(v1_dir).resolve()
    cat_path = v1_dir / "catalog.json"
    cat = json.loads(cat_path.read_text(encoding="utf-8"))
    bundle = json.loads((v1_dir / "bundle_manifest.json").read_text(encoding="utf-8"))["files"]
    src = [r for r in cat["records"] if r.get("split") == V1_SPLIT]
    if len(src) != 3:
        raise SystemExit(f"expected 3 Arena records in {cat_path}, found {len(src)}")
    registry = json.loads((ROOT / REGISTRY).read_text(encoding="utf-8"))
    entries = registry if isinstance(registry, list) else (registry.get("sources") or registry.get("records") or [])
    prov = next((e for e in entries if isinstance(e, dict) and e.get("id") == "arena_rosnav"), None)
    if prov is None:
        raise SystemExit(f"arena_rosnav is not in {REGISTRY}")
    records: List[Dict[str, Any]] = []
    for r in sorted(src, key=lambda x: str(x["id"])):
        rel = str(r["prepared_file"])
        digest = sha256_file(v1_dir / rel)
        for label, want in (("v1 catalog prepared_sha256", r.get("prepared_sha256")), ("v1 catalog sha256", r.get("sha256")),
                            ("v1 bundle_manifest", bundle.get(rel))):
            if digest != want:
                raise SystemExit(f"{r['id']}: file hash {digest} != {label} {want}")
        h, w = (int(v) for v in r["shape_hw"])
        res = float(r["resolution_m_per_cell"])
        factor = int(r["coarsening_factor"])
        rec = {k: r[k] for k in COPY_KEYS if k in r}
        rec.update(
            family="arena_nus", suite_set=SET_NAME, split=SET_NAME,
            prepared_file=f"../{V1_DIRNAME}/{rel}", prepared_sha256=digest, sha256=digest,
            source_suite=V1_DIRNAME, source_suite_split=V1_SPLIT, source_suite_file=rel,
            free_ratio=int(r["free_cells"]) / float(h * w),
            source_resolution_m_per_cell=res / factor,
            source_resolution_basis=("resolution_m_per_cell / coarsening_factor; the v1 record states the source ROS "
                                     "map.yaml resolution times the integer conservative factor"),
            conversion_rule=("v1 coarse4: conservative integer pooling by 4 of the source ROS raster to 0.4 m/cell "
                             "(a coarse cell is free only if every source cell is free); no resizing, no padding, "
                             "ROS unknown cells stay non-traversable; prepared by assets/map/tools (v1 suite)"),
            provenance={"registry": REGISTRY, "id": "arena_rosnav", "repository": prov.get("repository"),
                        "commit": prov.get("commit"), "checked_on": prov.get("checked_on"),
                        "purpose": prov.get("purpose")},
            license_status=prov.get("license_status"), usage_restriction=USAGE,
            comparability=("held-out industrial OOD simulator buildings; map sizes differ from the 160x240 training "
                           "maps and are not directly comparable with the training distribution; not a site "
                           "measurement and not real RF evidence"))
        records.append(rec)
    return {"schema_version": 1, "date": "2026-11-19", "set": SET_NAME,
            "description": ("Arena NUS buildings (industrial OOD auxiliary held-out set). Same prepared files as the "
                            f"v1 suite split {V1_SPLIT}; the v1 files are referenced, not copied."),
            "source_suite": V1_DIRNAME, "source_catalog_sha256": sha256_file(cat_path),
            "source_bundle_manifest_sha256": sha256_file(v1_dir / "bundle_manifest.json"),
            "license_status": prov.get("license_status"), "usage_restriction": USAGE, "records": records}


def updated_manifest(suite_dir: Path, catalog_text: str, records: Sequence[Dict[str, Any]], *,
                     refresh_readme: bool) -> Dict[str, Any]:
    path = suite_dir / "bundle_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    files = dict(data["files"])
    files[CATALOG_NAME] = hashlib.sha256(catalog_text.encode("utf-8")).hexdigest()
    for r in records:
        files[r["prepared_file"]] = r["prepared_sha256"]
    if refresh_readme:
        files["README.md"] = sha256_file(suite_dir / "README.md")
    data["files"] = files
    return data


def main(argv: Optional[Sequence[str]] = None) -> int:
    from sim2d_gen2.map_suite import default_suite_root
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--suite-dir", default=None, help="v2 suite folder (default: sim2d_gen2.map_suite root)")
    ap.add_argument("--v1-dir", default=None, help=f"v1 suite folder (default: <suite-dir>/../{V1_DIRNAME})")
    ap.add_argument("--refresh", action="store_true", help="also re-record README.md in bundle_manifest.json")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if the files differ from a rebuild")
    args = ap.parse_args(argv)
    suite_dir = Path(args.suite_dir).resolve() if args.suite_dir else default_suite_root()
    v1_dir = Path(args.v1_dir).resolve() if args.v1_dir else (suite_dir.parent / V1_DIRNAME).resolve()
    catalog = build_records(v1_dir)
    text = _dump(catalog)
    cat_path = suite_dir / CATALOG_NAME
    old_manifest = json.loads((suite_dir / "bundle_manifest.json").read_text(encoding="utf-8"))
    new_manifest = updated_manifest(suite_dir, text, catalog["records"], refresh_readme=args.refresh)
    keep = set(old_manifest["files"]) - {CATALOG_NAME, "README.md"} - {r["prepared_file"] for r in catalog["records"]}
    changed = sorted(k for k in keep if old_manifest["files"].get(k) != new_manifest["files"].get(k))
    if changed:
        raise SystemExit(f"refusing: other bundle entries would change {changed[:5]}")
    same_catalog = cat_path.is_file() and cat_path.read_text(encoding="utf-8") == text
    same_manifest = old_manifest == new_manifest
    if args.check:
        print(json.dumps({"catalog_matches": same_catalog, "manifest_matches": same_manifest,
                          "n_records": len(catalog["records"])}))
        return 0 if (same_catalog and same_manifest) else 1
    if not same_catalog:
        cat_path.write_text(text, encoding="utf-8", newline="\n")
    if not same_manifest:
        (suite_dir / "bundle_manifest.json").write_text(_dump(new_manifest), encoding="utf-8", newline="\n")
    print(json.dumps({"catalog_written": not same_catalog, "manifest_written": not same_manifest,
                      "records": [r["id"] for r in catalog["records"]]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
