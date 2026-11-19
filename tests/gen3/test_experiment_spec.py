"""sim2d_gen3.experiment: ExperimentSpec, 점 표기, 직렬화, 해시, run_name, 레지스트리, 열화 사다리, 가벼운 임포트."""
import ast
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from sim2d_gen3.experiment import levels, registry, spec as spec_mod
from sim2d_gen3.experiment import ExperimentSpec, SpecError, SpecTypeError, get_preset, preset_names

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------------------------- 직렬화·해시
@pytest.mark.parametrize("name", preset_names())
def test_every_preset_round_trips(name):
    s = get_preset(name)
    back = ExperimentSpec.from_json(s.to_json())
    assert back == s
    assert back.to_json() == s.to_json()
    assert back.spec_sha256() == s.spec_sha256()
    assert ExperimentSpec.from_dict(s.to_dict()) == s


def test_defaults_follow_contract_section1():
    s = ExperimentSpec()
    assert s.team.n_robots == 16
    assert s.course.suite_name == "scale_suite_v2_20261118"
    assert s.course.train_set == "train_v2" and s.course.select_set == "val_v2"
    assert s.train.seeds == (7, 13, 29, 41, 53)
    assert s.eval.horizon == 1200 and s.eval.decoder == "argmax"
    assert s.train.selection_split == "val_v2"
    assert s.course.suite_dir is None
    assert s.train.total_decisions is None


def test_hash_ignores_time_but_not_fields():
    s = get_preset("b0_nominal")
    h = s.spec_sha256()
    assert len(h) == 64
    assert s.with_(**{"provenance.created_at": "2026-11-18T10:00:00"}).spec_sha256() == h
    assert s.with_(**{"provenance.created_at": "2030-01-01T00:00:00"}).spec_sha256() == h
    assert s.with_(**{"course.suite_dir": "D:/somewhere/else"}).spec_sha256() == h
    assert s.with_(**{"team.n_robots": 32}).spec_sha256() != h
    assert s.with_(**{"train.ppo.lr": 1e-4}).spec_sha256() != h
    assert s.with_(**{"provenance.project_commit": "abc"}).spec_sha256() != h
    # 같은 내용을 다시 만들어도 같은 해시
    assert get_preset("b0_nominal").spec_sha256() == h


def test_hash_payload_has_no_absolute_path():
    s = get_preset("b0_nominal").with_(**{"course.suite_dir": str(ROOT / "assets")})
    payload = s.hash_payload()
    assert "suite_dir" not in payload["course"]
    assert str(ROOT) not in str(payload)


def test_with_returns_new_object_and_keeps_original():
    s = get_preset("b0_nominal")
    before = s.to_json()
    t = s.with_(**{"team.n_robots": 32, "link.train_profiles": ["wifi5_office"], "train.seeds": [1, 2, 3]})
    assert s.to_json() == before
    assert t is not s
    assert t.team.n_robots == 32 and t.link.train_profiles == ("wifi5_office",) and t.train.seeds == (1, 2, 3)
    with pytest.raises(dataclasses_frozen_error()):
        s.team.n_robots = 3  # type: ignore[misc]
    with pytest.raises(TypeError):
        s.train.ppo["lr"] = 1.0  # 읽기 전용 사전


def dataclasses_frozen_error():
    import dataclasses
    return dataclasses.FrozenInstanceError


def test_unknown_path_suggests_close_candidates():
    s = ExperimentSpec()
    with pytest.raises(SpecError) as e:
        s.with_(**{"team.n_robot": 3})
    assert "team.n_robots" in str(e.value) and "가까운 후보" in str(e.value)
    with pytest.raises(SpecError) as e:
        s.with_(**{"train.ppo.lrr": 1e-4})
    assert "lr" in str(e.value)
    with pytest.raises(SpecError):
        s.with_(**{"nosuch.field": 1})
    with pytest.raises(SpecError) as e:
        ExperimentSpec.from_dict({"team": {"n_robot": 3}})
    assert "team.n_robot" in str(e.value)


def test_type_errors_are_reported_in_korean_with_path():
    s = ExperimentSpec()
    with pytest.raises(SpecTypeError) as e:
        s.with_(**{"team.n_robots": "32"})
    assert "team.n_robots" in str(e.value) and "정수" in str(e.value)
    with pytest.raises(SpecTypeError):
        s.with_(**{"team.n_robots": True})          # bool은 정수로 받지 않는다
    with pytest.raises(SpecTypeError) as e:
        s.with_(**{"link.train_profiles": "wifi5_office"})   # 목록이어야 함
    assert "목록" in str(e.value)
    with pytest.raises(SpecTypeError):
        s.with_(**{"train.seeds": [7, "13"]})
    with pytest.raises(SpecError):
        s.with_(**{"team.spawn_mode": "clusterd"})
    with pytest.raises(SpecError):
        s.with_(**{"course.eval_sets": ["val_v3"]})
    # 정수는 실수 필드에 들어갈 수 있다
    assert s.with_(**{"link.train_randomize_spread": 0}).link.train_randomize_spread == 0.0


def test_save_and_load(tmp_path):
    s = get_preset("m7a_degradation_training")
    p = s.save(tmp_path / "sub" / "spec.json")
    assert p.is_file() and ExperimentSpec.load(p) == s


def test_ppo_defaults_match_sealed_train_config():
    """봉인된 train.PPOConfig 기본값과 같은지 ast로 대조(torch를 임포트하지 않는다)."""
    tree = ast.parse((ROOT / "train.py").read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "PPOConfig")
    defaults = {n.target.id: ast.literal_eval(n.value) for n in cls.body
                if isinstance(n, ast.AnnAssign) and n.value is not None and isinstance(n.target, ast.Name)}
    for k, v in spec_mod.PPO_DEFAULTS.items():
        assert defaults[k] == v, k
    assert defaults["eval_interval"] == ExperimentSpec().train.eval_interval


def test_known_suite_sets_match_map_suite():
    from sim2d_gen3 import map_suite
    # [F5] test_arena(catalog_arena.json)를 더한 전체 목록. map_suite.SETS(생성한 다섯 집합)는 그대로다.
    assert tuple(spec_mod.KNOWN_SUITE_SETS) == tuple(map_suite.ALL_SETS)
    assert tuple(map_suite.SETS) == ("train_v2", "val_v2", "test_id", "test_family", "test_external")


# ---------------------------------------------------------------------------------------------- run_name
def test_run_name_uses_run_naming_rule():
    import run_naming
    s = get_preset("b0_nominal")
    name = s.run_name("20261118_221500")
    assert re.fullmatch(r"\d{8}_\d{6}_\d+x\d+_\d+agents(_.+)?", name)
    assert name.startswith("20261118_221500_240x160_16agents_")
    expected = run_naming.run_name_for("20261118_221500", {"map_width": 240, "map_height": 160, "num_agents": 16,
                                                           "run_name": f"gen3_b0_nominal_{s.spec_sha256()[:8]}"})
    assert name == expected
    assert s.with_(**{"team.n_robots": 32}).run_name("20261118_221500").startswith("20261118_221500_240x160_32agents_")
    with pytest.raises(ValueError):
        s.run_name("2026-11-18")   # run_naming의 시각 형식 검사


def test_run_name_delegates_to_run_naming(monkeypatch):
    import run_naming
    monkeypatch.setattr(run_naming, "run_name_for", lambda ts, cfg, run_name=None: f"DELEGATED-{ts}-{cfg['num_agents']}")
    assert get_preset("b0_nominal").run_name("20261118_000000") == "DELEGATED-20261118_000000-16"


def test_run_name_errors_without_run_naming(monkeypatch, tmp_path):
    def boom(name, *a, **k):
        raise ImportError(name)
    monkeypatch.setattr(spec_mod.importlib, "import_module", boom)
    monkeypatch.setattr(spec_mod, "PROJECT_ROOT", tmp_path)
    with pytest.raises(RuntimeError):
        get_preset("b0_nominal").run_name("20261118_000000")


# ---------------------------------------------------------------------------------------------- 지도 위치
def test_resolve_suite_dir_order(monkeypatch, tmp_path):
    for var in spec_mod.SUITE_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    s = ExperimentSpec()
    path, src = spec_mod.resolve_suite_dir(s)
    assert src == "project_default" and path == (ROOT / "assets" / "map" / "scale_suite_v2_20261118").resolve()
    monkeypatch.setenv("MA_SLAM_LARGE_MAP_ROOT", str(tmp_path / "large"))
    assert spec_mod.resolve_suite_dir(s)[1] == "MA_SLAM_LARGE_MAP_ROOT"
    monkeypatch.setenv("MA_SLAM_GEN3_SUITE_DIR", str(tmp_path / "gen2"))
    assert spec_mod.resolve_suite_dir(s) == ((tmp_path / "gen2").resolve(), "MA_SLAM_GEN3_SUITE_DIR")
    t = s.with_(**{"course.suite_dir": str(tmp_path / "explicit")})
    assert spec_mod.resolve_suite_dir(t)[1] == "course.suite_dir"


# ---------------------------------------------------------------------------------------------- 레지스트리
def test_every_plan_id_is_registered():
    ids = set(registry.plan_ids())
    for pid in registry.PLAN_TABLE_IDS:
        assert pid in ids, pid
    for e in registry.modules():
        assert e.status in registry.STATUSES and e.slot in registry.SLOTS
        if e.learned:
            # 구현 작업자가 status를 planned에서 implemented로 바꾸므로 둘 다 허용한다(경로 규칙만 점검).
            assert e.status in ("planned", "implemented") and e.factory_path.startswith("sim2d_gen3.learn.modules.")


def test_registry_card_paths_exist_or_none():
    for e in registry.modules():
        for ref, path in e.card_paths().items():
            if path is not None:
                assert (ROOT / path).is_file(), path
    assert registry.card_path("ARiADNE").endswith("cao_2023_ariadne.md")
    assert registry.card_path("No Such Card") is None


def test_registry_self_check_without_imports():
    assert [f for f in registry.check_registry(import_modules=False) if f.severity == "error"] == []


def test_registry_self_check_with_imports_matches_status():
    findings = registry.check_registry(import_modules=True)
    assert [f.message for f in findings if f.severity == "error"] == []


def _ids(spec):
    return {f.check_id for f in registry.check_method(spec) if f.severity == "error"}


def test_registry_contract_violations_are_detected():
    b0 = ExperimentSpec()
    assert _ids(b0) == set()
    # 필수 모듈 누락: node_attention은 frontier_nodes와 node_codec이 필요
    assert "R3" in _ids(b0.with_(**{"method.policy": "node_attention", "method.info_class": "self"}))
    # 교사 누락
    assert "R3" in _ids(b0.with_(**{"method.losses": ["bc_aux"]}))
    # 충돌: residual_logits와 node_codec
    bad = b0.with_(**{"method.policy": "residual_logits", "method.decoder": "node_codec", "method.teacher": "r1_local_window",
                      "method.observation": ["frontier_nodes"]})
    assert "R4" in _ids(bad)
    # 미등록, 슬롯 오류, 종류 오류, 교사 오류
    assert "R1" in _ids(b0.with_(**{"method.observation": ["no_such_module"]}))
    assert "R2" in _ids(b0.with_(**{"method.observation": ["bc_aux"]}))
    assert "R6" in _ids(b0.with_(**{"method.kind": "heuristic"}))
    assert "R6" in _ids(b0.with_(**{"method.policy": "r0_nearest"}))
    assert "R7" in _ids(b0.with_(**{"method.teacher": "b0_masked_cnn"}))
    # requires: link_state_features는 link_randomizer 필요
    assert "R3" in _ids(b0.with_(**{"method.observation": ["link_state_features"]}))
    # info_structure 요구: priority_transport는 I2
    assert "R3" in _ids(b0.with_(**{"method.comms": ["priority_transport"]}))
    assert "R3" not in _ids(b0.with_(**{"method.comms": ["priority_transport"], "link.info_structure": "I2"}))


def test_register_module_rejects_bad_entries():
    with pytest.raises(ValueError):
        registry.register_module("nosuchslot", "x", "a.b:C", "self", "")
    with pytest.raises(ValueError):
        registry.register_module("policy", "b0_masked_cnn", "a.b:C", "self", "")   # 중복
    with pytest.raises(ValueError):
        registry.register_module("policy", "tmp_x", "a.b.C", "self", "")            # 경로 형식
    with pytest.raises(ValueError):
        registry.register_module("policy", "tmp_x", "a.b:C", "nosuchclass", "")


def test_derive_info_class():
    assert registry.derive_info_class(get_preset("b0_nominal").method) == "self"
    assert registry.derive_info_class(get_preset("m2b_residual_logits").method) == "heuristic_guided"
    assert registry.derive_info_class(get_preset("m3_privileged_critic").method) == "train_privileged"
    assert registry.derive_info_class(get_preset("combo_m1_m2a_m3").method) == "heuristic_guided+train_privileged"


# ---------------------------------------------------------------------------------------------- 열화 사다리
def test_every_ladder_condition_exists_in_link_sources():
    names = levels.verify_levels(deep=True)
    for required in ("nominal", "legacy_rate100", "legacy_loss30", "office24", "cluttered", "subghz",
                     "proto_e2e_message_arq", "proto_fragment_selective_repeat", "proto_hop_arq_only", "proto_unreliable"):
        assert required in names
    from sim2d_gen3 import link_profiles
    from sim2d_gen3.transport import ProtocolConfig
    for c in levels.LEVELS.values():
        link_profiles.get_profile(c.profile)
        ProtocolConfig(name=c.protocol, encoding=c.encoding)
    assert levels.LEVELS["legacy_rate100"].profile == "rate1e4"
    assert levels.LEVELS["legacy_loss30"].profile == "loss30"


def test_unknown_profile_or_protocol_is_an_error():
    with pytest.raises(ValueError):
        levels.register_condition("tmp_bad_profile", "wifi7_space", "e2e_message_arq")
    with pytest.raises(ValueError):
        levels.register_condition("tmp_bad_proto", "wifi5_office", "tcp_reno")
    with pytest.raises(ValueError):
        levels.register_condition("tmp_bad_enc", "wifi5_office", "unreliable", encoding="protobuf")
    with pytest.raises(KeyError):
        levels.get_condition("no_such_condition")
    assert "tmp_bad_profile" not in levels.LEVELS


def test_register_condition_from_notebook():
    c = levels.register_condition("tmp_subghz_fsr", "sub_ghz_lowrate", "fragment_selective_repeat", notes="test")
    try:
        assert levels.get_condition("tmp_subghz_fsr") == c
        levels.register_condition("tmp_subghz_fsr", "sub_ghz_lowrate", "fragment_selective_repeat")   # 같은 내용은 허용
        with pytest.raises(ValueError):
            levels.register_condition("tmp_subghz_fsr", "wifi5_office", "unreliable")                # 다른 내용은 거부
    finally:
        levels.LEVELS.pop("tmp_subghz_fsr", None)


def test_classify_condition_hand_made_examples():
    link = ExperimentSpec().link.__class__(train_profiles=("wifi5_office",), train_protocols=("e2e_message_arq",))
    C = levels.LinkCondition
    assert levels.classify_condition(link, C("a", "wifi5_office", "e2e_message_arq")) == "seen_seen"
    assert levels.classify_condition(link, C("b", "wifi5_office", "unreliable")) == "seen_unseen_protocol"
    assert levels.classify_condition(link, C("c", "sub_ghz_lowrate", "e2e_message_arq")) == "unseen_profile_seen_protocol"
    assert levels.classify_condition(link, C("d", "cluttered_degraded", "hop_arq_only")) == "unseen_both"
    # 이름으로도
    assert levels.classify_condition(link, "subghz_unreliable") == "unseen_both"


def test_default_grid_covers_all_four_cells():
    grid = levels.generalization_grid(ExperimentSpec().link)
    assert all(grid[k] for k in levels.GENERALIZATION_GRID), grid
    assert "proto_hop_arq_only" in grid["seen_unseen_protocol"]
    assert "cluttered" in grid["unseen_profile_seen_protocol"]


def test_custom_conditions_inside_spec():
    s = ExperimentSpec().with_(**{"link.custom_conditions": {"my_cond": {"profile": "wifi24_office",
                                                                          "protocol": "unreliable"}},
                                  "link.eval_conditions": ["nominal", "my_cond"]})
    assert [c.name for c in levels.resolve_conditions(s.link)] == ["nominal", "my_cond"]
    assert ExperimentSpec.from_json(s.to_json()) == s
    bad = s.with_(**{"link.custom_conditions.my_cond": {"profile": "nope", "protocol": "unreliable"}})
    assert "L2" in bad.validate().ids("error")


# ---------------------------------------------------------------------------------------------- 가벼운 임포트
_LIGHT_SCRIPT = textwrap.dedent(r"""
    import sys
    BLOCK = ("torch", "sim2d_gen3.env", "sim2d_gen3.learn", "sim2d_gen3.metrics", "sim2d_gen3.baselines",
             "scripts.posttraining_frontier")
    class Block:
        def find_spec(self, name, path=None, target=None):
            if any(name == b or name.startswith(b + ".") for b in BLOCK):
                raise ImportError("blocked import: " + name)
            return None
    sys.meta_path.insert(0, Block())
    from sim2d_gen3.experiment import (ExperimentSpec, preset_names, get_preset, build_matrix, stage1_matrix,
                                       check_registry, describe)
    for n in preset_names():
        s = get_preset(n); s.validate(); describe(s)
    m = stage1_matrix(); r = m.validate(); m.to_table(as_pandas=False); m.describe()
    assert r.ok, str(r)
    build_matrix(get_preset("b0_nominal"), {"method.preset": ["m2a_guidance_channels"], "team.n_robots": [8, 32]})
    assert not [f for f in check_registry(import_modules=False) if f.severity == "error"]
    bad = [m for m in sys.modules if any(m == b or m.startswith(b + ".") for b in BLOCK)]
    assert not bad, bad
    print("LIGHT_OK")
""")


def test_experiment_layer_is_light():
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-c", _LIGHT_SCRIPT], cwd=str(ROOT), env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    assert "LIGHT_OK" in r.stdout
