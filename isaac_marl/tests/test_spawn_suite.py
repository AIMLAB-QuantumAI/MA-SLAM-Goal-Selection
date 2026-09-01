"""Standard-library tests for TASK-014 fixed-map spawn-suite logic."""

from __future__ import annotations

import ast
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "isaac_marl" / "isaac_marl" / "evaluation" / "spawn_suite.py"
BUILD_TOOL = ROOT / "isaac_marl" / "tools" / "build_fixed_map_spawn_suite.py"
CAPTURE_TOOL = ROOT / "isaac_marl" / "tools" / "capture_spawn_scenario_reset.py"
VALIDATE_TOOL = ROOT / "isaac_marl" / "tools" / "validate_fixed_map_spawn_suite.py"
SPEC = importlib.util.spec_from_file_location("task014_spawn_suite_test", SOURCE)
assert SPEC is not None and SPEC.loader is not None
S = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = S
SPEC.loader.exec_module(S)


def _write_map(directory: Path, world_free: np.ndarray, *, resolution: float = 0.05) -> tuple[Path, Path]:
    pgm = directory / "map_pohang_open.pgm"
    yaml = directory / "map_pohang_open.yaml"
    stored = np.flipud(world_free)
    pixels = np.where(stored, 255, 0)
    rows = [" ".join(str(int(value)) for value in row) for row in pixels]
    pgm.write_text(f"P2\n# test map\n{world_free.shape[1]} {world_free.shape[0]}\n255\n" + "\n".join(rows) + "\n", encoding="latin-1")
    yaml.write_text(
        "image: map_pohang_open.pgm\n"
        f"resolution: {resolution}\n"
        "origin: [0.0, 0.0, 0.0]\n"
        "negate: 0\noccupied_thresh: 0.95\nfree_thresh: 0.90\n",
        encoding="utf-8",
    )
    return pgm, yaml


def _capture(suite: dict[str, object], scenario_id: str, capture_id: str, index: int) -> dict[str, object]:
    fields = {name: f"{index + offset:064x}" for offset, name in enumerate(("pair_features","candidate_features","candidate_slot_mask","candidate_valid_mask","map_features","scalars","robot_type","scan"))}
    scenario = next(item for item in suite["scenarios"] if item["scenario_id"] == scenario_id)
    return {
        "scenario_id": scenario_id, "capture_id": capture_id,
        "scenario_sha256": scenario["scenario_sha256"],
        "initial_decision_fingerprint": f"{index:064x}", "field_fingerprints": fields,
        "protocol": {"scenario_id":scenario_id,"spawns":scenario["spawns"],"seed":2026072010,"device_type":"cuda"},
        "map_provenance": {"pgm_sha256":"p","yaml_sha256":"y"},
        "protected_code_sha256": {"runtime_reset.py":"r"},
        "source_observation_schema": {"shape":"source"},
        "projected_snapshot_schema": {"shape":"projected"},
        "candidate_slot_count": 3, "candidate_valid_edge_count": 8,
        "valid_candidate_count_per_robot": [2,2,2,2],
        "reachable_cache": {"tensor_sha256":"a"*64,"cell_count":22268,"area_m2":222.68},
    }


class MapParsingTests(unittest.TestCase):
    def test_p2_pgm_parsing_with_comment(self):
        with tempfile.TemporaryDirectory() as directory:
            pgm, _ = _write_map(Path(directory), np.ones((4,6),dtype=bool))
            values, maximum = S._parse_p2(pgm)
            self.assertEqual(values.shape,(4,6)); self.assertEqual(maximum,255)

    def test_yaml_metadata_parsing(self):
        with tempfile.TemporaryDirectory() as directory:
            _, yaml = _write_map(Path(directory), np.ones((4,4),dtype=bool))
            meta=S._parse_yaml_metadata(yaml)
            self.assertEqual(meta["image"],"map_pohang_open.pgm"); self.assertEqual(meta["origin"],(0.0,0.0,0.0))

    def test_vertical_flip_convention(self):
        with tempfile.TemporaryDirectory() as directory:
            free=np.zeros((4,4),dtype=bool); free[:2,:2]=True
            pgm,yaml=_write_map(Path(directory),free); meta=S.load_fixed_vendor_map(pgm,yaml)
            self.assertTrue(meta.raw_free_mask[0,0]); self.assertFalse(meta.raw_free_mask[1,1])

    def test_conservative_downsampling_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            free=np.zeros((4,4),dtype=bool); free[0:2,0:2]=True; free[0,2:4]=True; free[1,2]=True
            pgm,yaml=_write_map(Path(directory),free); meta=S.load_fixed_vendor_map(pgm,yaml)
            self.assertTrue(meta.raw_free_mask[0,0]); self.assertTrue(meta.raw_free_mask[0,1])

    def test_less_than_three_quarters_is_occupied(self):
        with tempfile.TemporaryDirectory() as directory:
            free=np.zeros((4,4),dtype=bool); free[0,0:2]=True; free[2:4,2:4]=True
            pgm,yaml=_write_map(Path(directory),free); meta=S.load_fixed_vendor_map(pgm,yaml)
            self.assertFalse(meta.raw_free_mask[0,0])

    def test_boundary_treated_as_occupied(self):
        with tempfile.TemporaryDirectory() as directory:
            pgm,yaml=_write_map(Path(directory),np.ones((30,30),dtype=bool)); meta=S.load_fixed_vendor_map(pgm,yaml)
            self.assertFalse(meta.locobot_safe_center_mask[0].any()); self.assertFalse(meta.stretch_safe_center_mask[:,0].any())

    def test_locobot_clearance_mask(self):
        with tempfile.TemporaryDirectory() as directory:
            pgm,yaml=_write_map(Path(directory),np.ones((40,40),dtype=bool)); meta=S.load_fixed_vendor_map(pgm,yaml)
            self.assertTrue(meta.locobot_safe_center_mask[5,5]); self.assertFalse(meta.locobot_safe_center_mask[2,5])

    def test_stretch_clearance_mask(self):
        with tempfile.TemporaryDirectory() as directory:
            pgm,yaml=_write_map(Path(directory),np.ones((40,40),dtype=bool)); meta=S.load_fixed_vendor_map(pgm,yaml)
            self.assertTrue(meta.stretch_safe_center_mask[5,5]); self.assertFalse(meta.stretch_safe_center_mask[3,5])

    def test_raw_component_identification(self):
        mask=np.array([[1,0,1],[1,0,1],[0,0,1]],dtype=bool);labels,sizes=S._component_labels(mask)
        self.assertEqual(sorted(sizes),[2,3]); self.assertNotEqual(labels[0,0],labels[0,2])

    def test_eight_connectivity(self):
        mask=np.eye(3,dtype=bool);_,sizes=S._component_labels(mask); self.assertEqual(sizes,(3,))

    def test_only_fixed_filenames(self):
        with tempfile.TemporaryDirectory() as directory:
            pgm,yaml=_write_map(Path(directory),np.ones((8,8),dtype=bool)); other=pgm.with_name("other.pgm");pgm.rename(other)
            with self.assertRaises(S.SpawnSuiteConfigError):S.load_fixed_vendor_map(other,yaml)


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta=S.load_fixed_vendor_map(ROOT/"environment/rrt_marl/map_pohang_open.pgm",ROOT/"environment/rrt_marl/map_pohang_open.yaml")

    def test_baseline_scenario_acceptance(self):
        result=S.validate_spawn_scenario(self.meta,S.BASELINE_SPAWNS,scenario_id="S00_baseline",stratum="baseline")
        self.assertTrue(result.static_validation_passed); self.assertEqual(set(result.spawns[:3]),set(S.BASELINE_SPAWNS[:3]))

    def test_invalid_wall_spawn(self):
        sp=list(S.BASELINE_SPAWNS);sp[0]=(-12.95,-9.95)
        with self.assertRaises(S.SpawnSuiteValidationError):S.validate_spawn_scenario(self.meta,sp)

    def test_invalid_out_of_bounds(self):
        sp=list(S.BASELINE_SPAWNS);sp[0]=(1000.0,1000.0)
        with self.assertRaises(S.SpawnSuiteValidationError):S.validate_spawn_scenario(self.meta,sp)

    def test_invalid_pairwise_separation(self):
        sp=list(S.BASELINE_SPAWNS);sp[1]=(8.0,0.5)
        with self.assertRaises(S.SpawnSuiteValidationError):S.validate_spawn_scenario(self.meta,sp)

    def test_duplicate_coordinate(self):
        sp=list(S.BASELINE_SPAWNS);sp[1]=sp[0]
        with self.assertRaises(S.SpawnSuiteValidationError):S.validate_spawn_scenario(self.meta,sp)

    def test_largest_component_requirement(self):
        point=None
        for r,c in zip(*np.where(self.meta.raw_free_mask & (self.meta.component_labels!=self.meta.largest_component_id))):
            if self.meta.locobot_safe_center_mask[r,c]: point=S._cell_to_world(self.meta,int(r),int(c));break
        if point is None:self.skipTest("no safe point in a smaller component")
        sp=list(S.BASELINE_SPAWNS);sp[0]=point
        with self.assertRaises(S.SpawnSuiteValidationError):S.validate_spawn_scenario(self.meta,sp)

    def test_locobot_permutation_canonicalization(self):
        a=S.canonicalize_spawns(S.BASELINE_SPAWNS);b=S.canonicalize_spawns((S.BASELINE_SPAWNS[2],S.BASELINE_SPAWNS[0],S.BASELINE_SPAWNS[1],S.BASELINE_SPAWNS[3]))
        self.assertEqual(a,b)

    def test_equivalent_locobot_permutations_same_hash(self):
        args={"map_pgm_sha256":self.meta.pgm_sha256,"map_yaml_sha256":self.meta.yaml_sha256}
        self.assertEqual(S.scenario_fingerprint(S.BASELINE_SPAWNS,**args),S.scenario_fingerprint((S.BASELINE_SPAWNS[1],S.BASELINE_SPAWNS[2],S.BASELINE_SPAWNS[0],S.BASELINE_SPAWNS[3]),**args))

    def test_stretch_permutation_changes_identity(self):
        args={"map_pgm_sha256":self.meta.pgm_sha256,"map_yaml_sha256":self.meta.yaml_sha256}
        changed=(S.BASELINE_SPAWNS[3],S.BASELINE_SPAWNS[1],S.BASELINE_SPAWNS[2],S.BASELINE_SPAWNS[0])
        self.assertNotEqual(S.scenario_fingerprint(S.BASELINE_SPAWNS,**args),S.scenario_fingerprint(changed,**args))

    def test_pairwise_matrix_is_complete(self):
        result=S.validate_spawn_scenario(self.meta,S.BASELINE_SPAWNS)
        self.assertEqual(len(result.pairwise_distance_matrix),4); self.assertEqual(result.pairwise_distance_matrix[0][0],0.0)


class GenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta=S.load_fixed_vendor_map(ROOT/"environment/rrt_marl/map_pohang_open.pgm",ROOT/"environment/rrt_marl/map_pohang_open.yaml")
        cls.suite1=S.generate_fixed_map_spawn_suite(cls.meta);cls.artifact1=S.suite_to_artifact(cls.suite1)
        cls.suite2=S.generate_fixed_map_spawn_suite(cls.meta);cls.artifact2=S.suite_to_artifact(cls.suite2)

    def test_deterministic_generation(self): self.assertEqual(self.artifact1,self.artifact2)
    def test_exact_scenario_count(self): self.assertEqual(self.artifact1["scenario_count"],16)
    def test_exact_stratum_counts(self):
        self.assertEqual({x:sum(s["stratum"]==x for s in self.artifact1["scenarios"]) for x in ("baseline","compact","medium","dispersed")},{"baseline":1,"compact":5,"medium":5,"dispersed":5})
    def test_unique_scenario_hashes(self): self.assertEqual(len({x["scenario_sha256"] for x in self.artifact1["scenarios"]}),16)
    def test_stable_suite_sha(self): self.assertEqual(self.artifact1["suite_sha256"],self.artifact2["suite_sha256"])
    def test_no_unsafe_relaxation(self):
        contract=self.artifact1["static_validation_contract"];self.assertEqual(contract["minimum_pairwise_center_distance_m"],1.0);self.assertEqual(contract["locobot_clearance_radius_cells"],3);self.assertEqual(contract["stretch_clearance_radius_cells"],4)
    def test_generation_seed_and_stride(self):
        self.assertEqual(self.artifact1["generation"]["generator_seed"],2026072014);self.assertEqual(self.artifact1["generation"]["candidate_stride_m"],0.5)
    def test_scenario_ids(self): self.assertEqual([x["scenario_id"] for x in self.artifact1["scenarios"]],["S00_baseline"]+[f"S{i:02d}" for i in range(1,16)])


class CaptureValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        meta=S.load_fixed_vendor_map(ROOT/"environment/rrt_marl/map_pohang_open.pgm",ROOT/"environment/rrt_marl/map_pohang_open.yaml")
        cls.suite=S.suite_to_artifact(S.generate_fixed_map_spawn_suite(meta))

    def setUp(self):
        self.captures=[_capture(self.suite,item["scenario_id"],item["scenario_id"],i+1) for i,item in enumerate(self.suite["scenarios"])]
        for scenario_id,capture_id,index in (("S00_baseline","S00_baseline_repeat",1),("S08","S08_repeat",9)):
            original=next(x for x in self.captures if x["scenario_id"]==scenario_id);repeat=copy.deepcopy(original);repeat["capture_id"]=capture_id;self.captures.append(repeat)

    def test_reset_capture_strict_json(self): json.dumps(self.captures,allow_nan=False)
    def test_repeated_anchor_equality(self): self.assertTrue(S.compare_reset_captures(self.captures[0],self.captures[-2])["reproducible"])
    def test_repeated_nonbaseline_equality(self): self.assertTrue(S.compare_reset_captures(self.captures[8],self.captures[-1])["reproducible"])
    def test_complete_collection_acceptance(self): self.assertTrue(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_duplicate_initial_fingerprint_rejection(self):
        self.captures[1]["initial_decision_fingerprint"]=self.captures[0]["initial_decision_fingerprint"]
        self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_differing_scenario_fingerprint_acceptance(self): self.assertEqual(S.validate_capture_collection(self.suite,self.captures)[0].unique_primary_fingerprint_count,16)
    def test_reachable_hash_equality_enforced(self):
        self.captures[1]["reachable_cache"]["tensor_sha256"]="b"*64;self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_reachable_area_equality_enforced(self):
        self.captures[1]["reachable_cache"]["area_m2"]=1.0;self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_candidate_empty_rejection(self):
        self.captures[1]["candidate_slot_count"]=0;self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_zero_valid_candidate_robot_rejection(self):
        self.captures[1]["valid_candidate_count_per_robot"][2]=0;self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_protocol_mismatch_rejection(self):
        self.captures[1]["protocol"]["seed"]=9;self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_map_hash_mismatch_rejection(self):
        self.captures[1]["map_provenance"]["pgm_sha256"]="bad";self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)
    def test_code_hash_mismatch_rejection(self):
        self.captures[1]["protected_code_sha256"]["runtime_reset.py"]="bad";self.assertFalse(S.validate_capture_collection(self.suite,self.captures)[0].validation_passed)


class ArtifactAndStaticTests(unittest.TestCase):
    def test_no_tensor_persisted(self):
        meta=S.load_fixed_vendor_map(ROOT/"environment/rrt_marl/map_pohang_open.pgm",ROOT/"environment/rrt_marl/map_pohang_open.yaml");artifact=S.suite_to_artifact(S.generate_fixed_map_spawn_suite(meta));json.dumps(artifact,allow_nan=False)
    def test_atomic_write_no_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"suite.json";S.atomic_write_json(path,{"finite":1.0});self.assertTrue(path.exists());self.assertFalse(path.with_name("suite.json.tmp").exists())
    def test_allow_nan_false_rejects_nonfinite(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(S.SpawnSuiteArtifactError):S.atomic_write_json(Path(directory)/"x.json",{"x":float("nan")})
    def test_no_direct_vendor_import(self):
        tree=ast.parse(SOURCE.read_text(encoding="utf-8"));imports=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):imports.extend(alias.name for alias in node.names)
            elif isinstance(node,ast.ImportFrom):imports.append(node.module or "")
        self.assertFalse(any(name=="marl_explore" or name.startswith("marl_explore.") for name in imports))
    def test_capture_tool_has_no_external_step_call(self):
        tree=ast.parse(CAPTURE_TOOL.read_text(encoding="utf-8"));self.assertFalse(any(isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="step" for node in ast.walk(tree)))
    def test_no_subprocess(self):
        for path in (SOURCE,BUILD_TOOL,CAPTURE_TOOL,VALIDATE_TOOL):self.assertNotIn("subprocess",path.read_text(encoding="utf-8"))
    def test_no_learning_or_statistics_import(self):
        for path in (SOURCE,BUILD_TOOL,CAPTURE_TOOL,VALIDATE_TOOL):
            tree=ast.parse(path.read_text(encoding="utf-8"));names=[node.module or "" for node in ast.walk(tree) if isinstance(node,ast.ImportFrom)]
            self.assertFalse(any(any(token in name.lower() for token in ("trainer","optimizer","scipy","sklearn","model")) for name in names))


if __name__ == "__main__":
    unittest.main()
