"""F4 시험: 평가 조건 전용 해시(``eval_condition_sha256``).

(a) 같은 평가 조건이면 학습된 정책 행(``learn.evaluate.evaluate_policy``, eval_suite ``gen2:`` 경로)과 비학습 기준선 행(eval_suite)의
    값이 같고, 평가 조건(지평, 링크 조건, 지도 집합, 창 크기)을 바꾸면 달라진다.
(b) 학습 링크 분포나 모델 구조(은닉 크기)·학습 시드만 다른 두 모델의 값은 같다(``run_manifest_sha256``은 다르다).
(c) ``benchmark.integrity_check``는 (b) 상황에서 모델 사이 manifest 경고를 내지 않고(정보로만), 평가 조건 해시가 다르면 짝 불일치로
    비교를 막는다.

실제 에피소드는 같은 프로세스에서 지도 1장, 로봇 3대, 지평 3(5결정 이내)으로만 돌린다. 학습하지 않는다(무작위 초기화 정책).
자식 프로세스를 띄우지 않는다(시험 끝에 단언).
"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.append(str(ROOT / "scripts"))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.experiment import manifest as mf  # noqa: E402
from sim2d_gen3.experiment.levels import get_condition  # noqa: E402
from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402

from .test_nbtools_benchmark import LEARNED, MAPS, make_row, write_units  # noqa: E402

HORIZON = 3
N_ROBOTS = 3


def _children():
    import psutil
    return {p.pid for p in psutil.Process().children(recursive=True)}


@pytest.fixture(autouse=True)
def no_leftover_children():
    before = _children()
    yield
    assert _children() - before == set(), "시험이 자식 프로세스를 남겼다"


def _harness():
    from sim2d_gen3.learn.env_factory import load_eval_suite
    return load_eval_suite()


# ---------------------------------------------------------------------------------------------- 합성 체크포인트
def _make_checkpoint(out: Path, seed: int, **overrides) -> Path:
    """무작위 초기화 정책(학습 없음)을 학습기 체크포인트 형식으로 저장한다(``test_nbtools_simulate``와 같은 방식)."""
    import torch

    import train as sealed_train
    from sim2d_gen3.learn import state_io
    from sim2d_gen3.learn.assembly import assemble, build_policy
    from sim2d_gen3.learn.env_factory import EnvFactory
    from sim2d_gen3.learn.evaluate import checkpoint_payload, context_of
    from sim2d_gen3.learn.spec_adapter import adapt
    from sim2d_gen3.learn.testing import small_spec
    torch.set_num_threads(1)
    cfg = adapt(small_spec(**overrides), device_probe=False)
    factory = EnvFactory(cfg, cfg.course["train_set"], "train")
    try:
        probe = factory.env(factory.ids[0])
        width, height = sealed_train.policy_input_size(probe)
        bundle = assemble(cfg.method, None, context=context_of(cfg), info_structure="I0")
        sealed_train.set_seed(seed)
        policy = build_policy(bundle, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                              env_aux_dim=probe.aux_dim)
        env_shape = {"map_width": int(width), "map_height": int(height), "env_aux_dim": int(probe.aux_dim),
                     "local_window": int(probe.local_window), "knn_k": int(probe.knn_k),
                     "action_width": int(probe.action_width), "n_robots": int(probe.num_agents)}
    finally:
        factory.close()
    out.mkdir(parents=True, exist_ok=True)
    path = out / "best.pt"
    from sim2d_gen3.experiment.manifest import run_manifest     # [F5 X5-01] 학습기처럼 실행 manifest를 담는다(없으면 기본 거부)
    state_io.atomic_save(checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=0, training_seed=seed,
                                            env_shape=env_shape, kind="best",
                                            extra={"run_manifest": run_manifest(cfg, purpose="train")}), path)
    return path


@pytest.fixture(scope="module")
def ckpts(tmp_path_factory):
    d = tmp_path_factory.mktemp("f4ckpt")
    a = _make_checkpoint(d / "a", 7)
    # 학습 링크 분포, 학습 규약, 모델 구조(은닉 크기), 학습 시드가 다른 모델
    b = _make_checkpoint(d / "b", 13, **{"link.train_profiles": ["wifi24_office"],
                                         "link.train_protocols": ["e2e_message_arq"],
                                         "train.ppo.hidden_dim": 24})
    return a, b


def _suite_args(h, out: Path, policies: str, *, horizon: int = HORIZON, condition: str = "nominal",
                max_maps: int = 1):
    from sim2d_gen3.learn.spec_adapter import adapt
    from sim2d_gen3.learn.testing import small_spec
    cfg = adapt(small_spec(), device_probe=False)
    c = get_condition(condition)
    return h.make_parser().parse_args(
        ["--split", "val_v2", "--policy", policies, "--seeds", "0", "--max-maps", str(max_maps),
         "--agents", str(N_ROBOTS), "--horizon", str(horizon), "--link-profile", c.profile, "--protocol", c.protocol,
         "--encoding", c.encoding, "--spawn-mode", cfg.team["spawn_mode"],
         "--target-coverage", str(cfg.eval["coverage_target"]), "--out", str(out)])


def _learned_rows(ckpt: Path, *, horizon: int = HORIZON, condition: str = "nominal"):
    from sim2d_gen3.learn.evaluate import evaluate_policy
    return evaluate_policy(checkpoint=str(ckpt), split="val_v2", condition=condition, seeds=[0], max_maps=1,
                           horizon=horizon)


# ---------------------------------------------------------------------------------------------- 키와 소스 범위
def test_key_names_match_and_existing_keys_unchanged():
    from sim2d_gen3.learn import evaluate as ev
    h = _harness()
    assert mf.EVAL_CONDITION_KEY == h.EVAL_CONDITION_KEY == ev.EVAL_CONDITION_KEY == nbb.EVAL_CONDITION_KEY \
        == "eval_condition_sha256"
    assert tuple(ev.EXTRA_ROW_KEYS) == tuple(h.EXTRA_ROW_KEYS) == tuple(nbb.EXTRA_KEYS) == (
        "trainable_params", "actor_params", "params_scope", "train_budget", "run_manifest_sha256")
    assert mf.EVAL_CONDITION_KEY not in h.EXTRA_ROW_KEYS


def test_eval_condition_sources_exclude_learner_and_policies():
    files = mf.EVAL_CONDITION_SOURCE_FILES
    assert all((mf.PROJECT_ROOT / f).is_file() for f in files), [f for f in files if not (mf.PROJECT_ROOT / f).is_file()]
    assert not [f for f in files if f.startswith("sim2d_gen3/learn/")]
    for f in ("train.py", "model.py", "episode_runtime.py", "sim2d_gen3/baselines.py", "scripts/posttraining_frontier.py"):
        assert f not in files
    for f in ("sim2d_gen3/env.py", "sim2d_gen3/link_model.py", "sim2d_gen3/transport.py", "sim2d_gen3/metrics.py"):
        assert f in files


# ---------------------------------------------------------------------------------------------- (a) 함수 단위
def _base_kwargs():
    c = get_condition("nominal")
    cond = {"schema": "gen2_conditions_v1", "map_sha256": "s", "map_content_sha256": "grid-1", "local_window": 33,
            "lidar_radius_cells": 6, "lidar_rays": 64, "obs_mode": "local", "max_travel_per_decision": 4,
            "micro_step_s": 0.5, "horizon": 100, "target_coverage": 0.95, "num_agents": 4, "spawn_mode": "random",
            "reward_config_sha256": "r", "neighbor_obs": "knn", "knn_k": 8, "knn_radius": 12.0, "aux_obs": True,
            "rules_config": {"goal_yield": False, "passage_priority": False}, "protocol_config_sha256": "pc",
            "link_profile_hash": "ph", "information_structure": "I0", "fault_config_sha256": "f"}
    return {"split": "val_v2", "maps": {"m00": {"prepared_sha256": "a"}, "m01": {"prepared_sha256": "b"}},
            "profile": c.profile, "protocol": c.protocol, "encoding": c.encoding, "info_structure": "I0",
            "conditions": cond}


def _with_cond(kw, **changes):
    out = dict(kw)
    out["conditions"] = dict(kw["conditions"], **changes)
    return out


def test_function_changes_with_evaluation_condition_only():
    kw = _base_kwargs()
    base = mf.eval_condition_sha256(**kw)
    assert len(base) == 64 and base == mf.eval_condition_sha256(**kw)
    office = get_condition("office24")
    changed = {
        "지평": _with_cond(kw, horizon=200),
        "링크 조건": dict(kw, profile=office.profile),
        "규약": dict(kw, protocol="unreliable"),
        "지도 집합": dict(kw, maps={"m00": {"prepared_sha256": "a"}}),
        "지도 내용": dict(kw, maps={"m00": {"prepared_sha256": "a"}, "m01": {"prepared_sha256": "CHANGED"}}),
        "창 크기": _with_cond(kw, local_window=21),
        "센서": _with_cond(kw, lidar_radius_cells=5),
        "이동량": _with_cond(kw, max_travel_per_decision=5),
        "규칙": _with_cond(kw, rules_config={"goal_yield": True, "passage_priority": True, "yield_radius": 5.0}),
        "팀": _with_cond(kw, num_agents=8),
        "배치": _with_cond(kw, spawn_mode="clustered"),
        "목표 탐색률": _with_cond(kw, target_coverage=0.9),
        "보상": _with_cond(kw, reward_config_sha256="r2"),
        "집합": dict(kw, split="train_v2"),
    }
    for name, k in changed.items():
        assert mf.eval_condition_sha256(**k) != base, name
    # 지도별 값, 에피소드별 링크 실현값, 정책 입력 형식(모델 구조)은 넣지 않는다
    same = {"지도 격자(행별)": _with_cond(kw, map_content_sha256="grid-2", map_sha256="t"),
            "실현 프로필 해시": _with_cond(kw, link_profile_hash="other"),
            "이웃 관측": _with_cond(kw, knn_k=4, neighbor_obs="none", aux_obs=False, obs_mode="x")}
    for name, k in same.items():
        assert mf.eval_condition_sha256(**k) == base, name
    assert mf.eval_condition_sha256(**dict(kw, conditions=None)) is None


def test_source_files_enter_the_hash(monkeypatch):
    kw = _base_kwargs()
    base = mf.eval_condition_sha256(**kw)
    # [F5 X5-02] 평가 조건 해시는 줄바꿈 정규화 소스 해시를 쓴다.
    monkeypatch.setattr(mf, "source_identity_normalized", lambda files=mf.SOURCE_FILES: ("other-source", {}))
    assert mf.eval_condition_sha256(**kw) != base
    assert mf.eval_condition_sha256(**kw, include_source=False) == mf.eval_condition_sha256(**kw, include_source=False)


# ---------------------------------------------------------------------------------------------- (a)(b) 실제 에피소드
def test_learned_and_baseline_rows_share_hash_and_condition_changes_differ(ckpts, tmp_path):
    a, _b = ckpts
    h = _harness()
    learned = _learned_rows(a)                                                   # learn.evaluate 경로
    suite_rows = h.run(_suite_args(h, tmp_path / "s.jsonl", f"r0_nearest,r1_local_window,gen2:{a}"))
    assert len(learned) == 1 and len(suite_rows) == 3 and max(r["steps"] for r in learned + suite_rows) <= 5
    vals = {r["policy"]: r[mf.EVAL_CONDITION_KEY] for r in suite_rows}
    vals["learn.evaluate"] = learned[0][mf.EVAL_CONDITION_KEY]
    assert len(set(vals.values())) == 1 and len(next(iter(vals.values()))) == 64, vals
    # run_manifest_sha256은 그대로 두며 두 경로에서 다르다(learn.evaluate는 학습 링크 분포를 담는다): F4가 푸는 문제
    assert learned[0]["run_manifest_sha256"] != suite_rows[0]["run_manifest_sha256"]
    # 평가 조건을 바꾸면 달라진다: 지평(실제 에피소드)과 지도 집합(실제 에피소드)
    shorter = h.run(_suite_args(h, tmp_path / "h2.jsonl", "r0_nearest", horizon=2))
    assert shorter[0][mf.EVAL_CONDITION_KEY] != vals["r0_nearest"]
    learned_h2 = _learned_rows(a, horizon=2)
    assert learned_h2[0][mf.EVAL_CONDITION_KEY] == shorter[0][mf.EVAL_CONDITION_KEY]
    two_maps = h.run(_suite_args(h, tmp_path / "m2.jsonl", "r0_nearest", horizon=1, max_maps=2))
    one_map = h.run(_suite_args(h, tmp_path / "m1.jsonl", "r0_nearest", horizon=1, max_maps=1))
    same_map_first = [r for r in two_maps if r["map_id"] == one_map[0]["map_id"]][0]
    assert same_map_first[mf.EVAL_CONDITION_KEY] != one_map[0][mf.EVAL_CONDITION_KEY]


def test_training_distribution_or_structure_does_not_change_hash(ckpts):
    a, b = ckpts
    ra, rb = _learned_rows(a)[0], _learned_rows(b)[0]
    assert ra["params"] != rb["params"] and ra["training_seed"] != rb["training_seed"]       # 모델 구조·시드가 다르다
    assert ra["run_manifest_sha256"] != rb["run_manifest_sha256"]                            # 학습 정체성은 다르다
    assert ra[mf.EVAL_CONDITION_KEY] == rb[mf.EVAL_CONDITION_KEY]                            # 평가 조건은 같다
    # 링크 조건을 바꾸면 같은 모델이라도 달라진다
    assert _learned_rows(a, condition="office24")[0][mf.EVAL_CONDITION_KEY] != ra[mf.EVAL_CONDITION_KEY]


# ---------------------------------------------------------------------------------------------- (c) 무결성 표
def _rows(policy, d95, ec, manifest, ts=None, rules="off", **kw):
    out = []
    for m in MAPS:
        r = make_row(policy, "nominal", m, 0, ts, d95, rules=rules, **kw)
        r[mf.EVAL_CONDITION_KEY] = ec
        r["run_manifest_sha256"] = manifest
        out.append(r)
    return out


def test_integrity_no_manifest_warning_between_models_with_same_eval_condition(tmp_path):
    rows = (_rows("r1_local_window", 50, "ecA", "man_eval") + _rows("r0_nearest", 45, "ecA", "man_eval")
            + _rows(LEARNED.format(7), 40, "ecA", "man_B0", ts=7, method="B0")              # 같은 arm, 학습 시드 2개
            + _rows(LEARNED.format(13), 42, "ecA", "man_B0", ts=13, method="B0")
            + _rows("gen2:C:/fake/model/run_m7/best.pt", 41, "ecA", "man_M7", ts=7, method="M7")   # 다른 학습 분포
            + _rows("r1_local_window", 44, "ecAB", "man_eval", rules="ab"))                 # 규칙 대조: 해시가 다름
    s = nbb.slim_row(rows[0], "x", nbb.condition_key_map())
    assert s[mf.EVAL_CONDITION_KEY] == "ecA"
    res = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, pairs = nbb.integrity_check(res, reference="R1")
    assert not [c for c in checks if c["등급"] in ("경고", "오류") and ("manifest" in c["점검"] or "평가 조건" in c["점검"])], checks
    info = [c for c in checks if c["등급"] == "정보"]
    assert any("모델 사이" in c["점검"] for c in info)
    assert not [c for c in checks if c["등급"] == "오류"] and not flagged
    assert {p["arm"]: p["평가 조건 해시"] for p in pairs}["B0"] == "ecA"
    manis = {p["arm"]: p["학습·평가 manifest(정보)"] for p in pairs}
    assert manis["B0"] == "man_B0" and manis["M7"] == "man_M7"
    comps = {c["arm"]: c for c in nbb.compare_all(res, reference="R1", n_boot=20)}
    assert not comps["B0"].get("error") and not comps["M7"].get("error") and not comps["R1+AB"].get("error")


def test_integrity_blocks_pairs_when_eval_condition_differs(tmp_path):
    rows = (_rows("r1_local_window", 50, "ecA", "man_eval")
            + _rows(LEARNED.format(7), 40, "ecB", "man_learned_7", ts=7, method="B0"))     # 예: 다른 지평·지도 집합
    res = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, _ = nbb.integrity_check(res, reference="R1")
    errs = {c["점검"] for c in checks if c["등급"] == "오류"}
    assert {"조건 불일치(평가 조건 해시)", "조건 불일치(짝)"} <= errs, checks
    assert ("*", "nominal") in flagged
    c = nbb.compare_all(res, reference="R1", n_boot=20)[0]
    assert c["blocked"] == "condition_mismatch" and mf.EVAL_CONDITION_KEY in c["error"]


def test_old_rows_without_key_are_unverifiable_not_blocked(tmp_path):
    rows = _rows("r1_local_window", 50, "ecA", "m") + _rows("r0_nearest", 45, None, "m")
    for r in rows[len(MAPS):]:
        r.pop(mf.EVAL_CONDITION_KEY)
    res = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, pairs = nbb.integrity_check(res, reference="R1")
    miss = [c for c in checks if c["점검"] == "평가 조건 해시 없음(검증 불가)"]
    assert miss and miss[0]["등급"] == "경고" and "R0" in miss[0]["내용"]
    assert not flagged
    assert {p["arm"]: p["평가 조건 해시"] for p in pairs}["R0"] == "없음(검증 불가)"


def test_degradation_pairs_across_link_conditions_ignore_hash():
    a = nbb.slim_row(dict(make_row("r1_local_window", "nominal", "m00", 0, None, 50), eval_condition_sha256="ecN"),
                     "x", nbb.condition_key_map())
    b = nbb.slim_row(dict(make_row("r1_local_window", "office24", "m00", 0, None, 55), eval_condition_sha256="ecO"),
                     "x", nbb.condition_key_map())
    diffs, _ = nbb.pair_condition_diff(a, b, ignore=nbb.LINK_FIELDS, rules_contrast=False)
    assert not [d for d in diffs if d[0] == mf.EVAL_CONDITION_KEY]
    diffs2, _ = nbb.pair_condition_diff(a, b)
    assert any(d[0] == mf.EVAL_CONDITION_KEY for d in diffs2)


# ---------------------------------------------------------------------------------------------- 노트북 12 스위치
def test_playback_passes_allow_switch_only_when_on(tmp_path, monkeypatch):
    from sim2d_gen3.nbtools import simulate as nbs
    calls = []

    def fake_run_playback(root, model, episode, **kw):
        calls.append(kw)
        return {"meta": {"wall_seconds": 0.0}, "arrays": {}}

    monkeypatch.setattr(nbs, "run_playback", fake_run_playback)
    monkeypatch.setattr(nbs, "save_record", lambda base, r: None)
    ep = nbs.episode_config(map_id="m00", split="val_v2", seed=0, n_robots=3, condition="nominal", max_decisions=3)
    model = {"label": "R0", "policy": "r0_nearest", "rules": "off", "kind": "baseline"}
    from sim2d_gen3.nbtools.train import Preflight
    ok = Preflight(ok=True, rows=[], reasons=[], n_to_start=1, purpose="playback")     # [F6] 재생은 점검 통과가 필요
    nbs.get_or_run(ROOT, tmp_path / "pb", model, ep, run=True, rerun=True, preflight_report=ok)
    nbs.get_or_run(ROOT, tmp_path / "pb", model, ep, run=True, rerun=True, allow_manifest_mismatch=True,
                   preflight_report=ok)
    assert "allow_manifest_mismatch" not in calls[0] and calls[1]["allow_manifest_mismatch"] is True
    job = nbs.write_job(tmp_path / "pb", ROOT, ep, [model], allow_manifest_mismatch=True)
    assert json.loads(job.read_text(encoding="utf-8"))["allow_manifest_mismatch"] is True
    _job = json.loads(job.read_text(encoding="utf-8"))
    _job["preflight"] = {"ok": True}                       # [F6] start_job이 남기는 점검 통과 기록(직접 run_job 시험)
    job.write_text(json.dumps(_job), encoding="utf-8")
    nbs.run_job(job)
    assert calls[-1]["allow_manifest_mismatch"] is True
    job0 = nbs.write_job(tmp_path / "pb2", ROOT, ep, [model])
    assert json.loads(job0.read_text(encoding="utf-8"))["allow_manifest_mismatch"] is False


def nbt_preflight_ok():
    from sim2d_gen3.nbtools.train import Preflight
    return Preflight(ok=True, rows=[], reasons=[], n_to_start=1, purpose="playback")


def test_run_playback_hands_switch_to_policy_setup(monkeypatch, tmp_path):
    from sim2d_gen3.nbtools import simulate as nbs
    h = nbs.load_harness(ROOT)
    seen = []

    class Stop(Exception):
        pass

    def fake_setup(spec, allow_manifest_mismatch=False):
        seen.append(allow_manifest_mismatch)
        raise Stop()

    monkeypatch.setattr(h, "policy_setup", fake_setup)
    ids = nbs.suite_ids(ROOT, "val_v2")
    ep = nbs.episode_config(map_id=ids[0], split="val_v2", seed=0, n_robots=3, condition="nominal", max_decisions=3)
    model = {"label": "x", "policy": "gen2:none", "rules": "off", "kind": "gen2"}
    for flag in (False, True):
        with pytest.raises(Stop):
            nbs.run_playback(ROOT, model, ep, allow_manifest_mismatch=flag,
                             preflight_report=nbt_preflight_ok())
    assert seen == [False, True]


def test_generated_notebook12_has_switch_wired():
    path = next((ROOT / "notebooks" / "backup").glob("12_*.ipynb"))
    nb = json.loads(path.read_text(encoding="utf-8"))
    cells = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    assert "ALLOW_MANIFEST_MISMATCH = False" in cells["nb12-vars"]
    assert cells["nb12-playback-run"].count("allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH") == 2
    assert "ALLOW_MANIFEST_MISMATCH" in "\n".join(v for k, v in cells.items() if k.startswith("nb12-") and "md" not in k)
    src13 = "\n".join("".join(c["source"]) for c in json.loads(
        next((ROOT / "notebooks" / "backup").glob("13_*.ipynb")).read_text(encoding="utf-8"))["cells"])
    assert "eval_condition_sha256" in src13
