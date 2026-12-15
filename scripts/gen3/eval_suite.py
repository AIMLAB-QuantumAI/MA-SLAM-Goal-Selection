"""gen3 평가 하네스: 정책 x 규칙 x 링크 프로필 x 규약 x 지도 x 시드 -> 결과 JSONL(계획 5절).

이번 작업에서는 실제 평가를 돌리지 않는다. ``--dry-run``은 설정을 검증하고 실행 계획을 출력한 뒤 끝난다.

보류 평가 잠금
--------------
``test_id``, ``test_family``, ``test_external``, ``test_arena``(F5, Arena 산업 OOD 보조 집합)는 ``--unlock-record <JSON>``이
있고, 그 파일이
``{"status": "FROZEN", "protocol_sha256": "<64자리 16진수>"}``를 담고 있을 때만 연다(``--dry-run``도 같다).
기록에 ``protocol_path``가 있으면 그 파일의 SHA-256이 ``protocol_sha256``과 같아야 하고, ``allowed_splits``가 있으면
요청한 분할이 그 안에 있어야 한다. ``scripts/task178_heldout_eval.py``의 ``require_heldout_unlock``(동결 기록의 해시와
잠금 해제 표시를 확인하고 없으면 거부)과 같은 정신이다. ``train_v2``, ``val_v2``는 잠금 없이 돌며, 결과 행의
``role``에 분할 이름과 용도를 기록한다.

지도
----
``--suite-dir``에 ``catalog_external.json``이 있으면 gen3 스위트(``sim2d_gen3.map_suite``)로 읽는다. 없으면 v1 스위트로
보고 ``catalog.json``을 직접 읽는다(분할 이름 대응: train_v2->train, val_v2->validation, test_id, test_family;
test_external은 v1에 없다, test_arena는 v1의 test_industrial_sim). gen3 스위트의 ``test_arena``는 ``catalog_arena.json``
(F5)이 v1 스위트의 Arena 준비 파일을 가리킨다(``sim2d_gen3.map_suite``). 지도 크기는 지도마다 다르다. 지도 순서는 id 정렬이고 ``--max-maps``는 앞에서부터 자른다. 지도와 시드의 모든 조합이
에피소드다(같은 지도·같은 시드 = 같은 스폰이므로 정책 사이의 짝이 된다).

결과 행
-------
기존 평가기(``task178``)와 호환되는 키(``condition``, ``seed``, ``training_seed``, ``map_id``, ``map_family``,
``map_sha256``, ``steps``, ``d95``, ``censored``, ``coverage``, ``reward``, ``invalid_goals``, ``collisions``,
``collisions_per_decision``, ``terminated``, ``truncated``, ``coord_stats``, ``information``, ``wall_seconds``)에
``gen2``(이동 거리, 시계, 링크·전송 지표, 프로필, 규약, 정보 구조, 겹침 비율)와 ``coverage_trace``, ``t50``, ``t90``을 더한다.
``link_record``(F1, X309)는 링크 프로필 이름, 프로필 파라미터 해시, ``provenance.measured``, 규약 이름, 인코딩, 정보
구조를 담는다(``sim2d_gen3.metrics.link_record``, ``RECORD_KEYS``).
D95는 탐색률 궤적에서 :func:`sim2d_gen3.metrics.d95_with_censoring`으로 다시 계산한다.

[I1 추가] 모든 결과 행(학습 정책·비학습 기준선·옛 체크포인트)은 ``ROW_META_KEYS``도 담는다: ``method_name``,
``spec_sha256``(설정층 ``ExperimentSpec`` 해시, 없으면 None), ``info_class``(``self``/``heuristic_guided``/``train_privileged``와
그 조합, 기준선은 ``self``), ``needs_teacher_at_inference``(실행 때 비학습 계획기 출력이 필요한가: M2a·M2b 참, M2c 거짓,
기준선 거짓), ``decoder``, ``params``(학습 가능 파라미터 수, 기준선 0, 옛 체크포인트 None), ``per_decision_inference_ms``
(정책 호출 평균 시간, 이 에피소드에서 잰 값), ``training_seed``. 노트북 13은 이 키로 arm을 묶고 정보 등급별로 나눈다.
[F3 추가] 모든 결과 행은 ``conditions``(:func:`episode_conditions`, 스키마 ``gen2_conditions_v1``)도 담는다: 지도 내용 해시,
창, 센서 반경, 결정당 최대 이동량, 마이크로스텝 초, 지평, 목표 탐색률, 팀 크기, 배치, 보상 설정 해시, 이웃 KNN 설정, 규칙 A·B
설정, 규약 설정 해시, 링크 프로필 해시, 정보 구조. 노트북 13은 짝 안에서 이 값이 다르면 비교를 막는다. 비학습 기준선 행은
``CAPACITY_META_KEYS``(``trainable_params=0``, ``actor_params=0``, ``params_scope="none"``)도 담는다.
[F4 추가] 모든 결과 행은 ``eval_condition_sha256``(:func:`eval_condition_of`, 평가 조건 전용 해시)도 담는다. 같은 평가 조건이면
학습 정책 행과 기준선 행이 같은 값이다. ``run_manifest_sha256``은 그대로 둔다(학습 정체성: ``learn.evaluate`` 행은 학습 링크
분포를 포함하므로 모델마다 다를 수 있다).
배치(``--spawn-mode``): 주지 않으면 gen3 체크포인트는 학습 spec의 ``team.spawn_mode``, 그 밖은 ``random``(예전 값). 한 실행 안에서
정책마다 배치가 달라지면 짝 비교(F3)가 깨지므로 오류로 멈추고 ``--spawn-mode``를 요구한다. 팀 크기: gen3 체크포인트의 학습
팀 크기(``team.n_robots``)와 ``--agents``가 다르면 경고하고 행 ``policy_meta.trained_n_robots``에 남긴다.
규약: legacy 프로필(``levels.LEGACY_PROFILES``)이면 ``levels.protocol_overrides``(ACK 10초)를 붙인다(F1 요청 1).

[S5 추가] ``--faults {none,f1}``(기본 none)과 ``--fault-s-f``: F1은 에피소드마다 지도 id, 시드, 팀 크기, ``s_f``로 정해지는 일정
(구동부 고장 2대 + 셧다운 1대, :func:`f1_schedule`)을 ``reset(options={"gen2": {"fault_schedule": ...}})``로 그 에피소드에만 켠다.
F1 행만 ``faults``, ``fault_spec``, ``fault_spec_sha256``, ``fault_schedule``, ``fault_events``를 더하고, ``conditions``의
``fault_config_sha256``은 ``_digest({"f1": fault_spec})``(조건 안에서 상수), 평가 manifest 이름에는 ``|faults=f1|spec=<12자>``가 붙고,
시점 기록 결정에 ``s_f`` + 10(K_f10)이 더해진다. F0(``--faults none``)은 계획, 행 키, 조건 해시, manifest 이름이 예전과 같다.

경로는 모두 인자로 받는다. 기본 스위트 위치만 ``sim2d_gen3.map_suite.default_suite_root``(환경변수
``MA_SLAM_SUITE_V2_ROOT`` 또는 프로젝트의 ``assets/map``)를 따른다.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import sys
import time
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:         # posttraining_frontier (R1); appended so it never shadows ROOT
    sys.path.append(str(ROOT / "scripts"))

SPLITS = ("train_v2", "val_v2", "test_id", "test_family", "test_external", "test_arena")
HELD_OUT = ("test_id", "test_family", "test_external", "test_arena")
ROLE_PURPOSE = {"train_v2": "training maps (development use only)", "val_v2": "selection: checkpoints and baselines",
                "test_id": "held-out, in-distribution", "test_family": "held-out, new generator families",
                "test_external": "held-out, external sources (auxiliary)",
                # [F5] Arena NUS 3장(v1 test_industrial_sim과 같은 파일). 지도 크기가 학습 분포(160x240)와 달라 직접 비교되지 않는다.
                "test_arena": "held-out, industrial OOD Arena simulator buildings (auxiliary; different map sizes)"}
V1_SPLIT = {"train_v2": "train", "val_v2": "validation", "test_id": "test_id", "test_family": "test_family",
            "test_arena": "test_industrial_sim"}      # [F5] v1 스위트에서는 같은 Arena 파일이 test_industrial_sim이다
BASELINES = ("r0_nearest", "r0_cost_utility", "r2_distance_advantage", "r3_voronoi")
#: [I1] 선언 변형(F1, ``sim2d_gen3.baselines.VARIANT_KINDS``). ``BASELINES``는 그대로 두고 따로 둔다.
BASELINE_VARIANTS = ("r0_cost_utility_norm",)
POLICIES = BASELINES + ("r1_local_window",) + BASELINE_VARIANTS
SPAWN_MODES = ("random", "clustered")
#: [I1] 모든 결과 행이 담는 arm 메타데이터(ROW_KEYS와 별도: 학습기 행 검사와의 호환을 위해 ROW_KEYS는 그대로 둔다).
ROW_META_KEYS = ("method_name", "spec_sha256", "info_class", "needs_teacher_at_inference", "decoder", "params",
                 "per_decision_inference_ms", "training_seed")
#: [F3 11번] 정보 등급·용량 행 키. 비학습 기준선은 0, 0, "none". 학습 정책 행은 ``learn/evaluate.py``(F2)가 같은 키를 채운다
#: (아직 없으면 None). ``ROW_META_KEYS``와 별도로 두어 기존 키 집합을 바꾸지 않는다.
CAPACITY_META_KEYS = ("trainable_params", "actor_params", "params_scope")
#: [F3, F2 연계] 학습 정책 행(``learn.evaluate.EXTRA_ROW_KEYS``)과 같은 추가 키. 기준선은 ``train_budget=None``, 행의
#: ``run_manifest_sha256``은 이 평가 실행의 평가 manifest(:func:`eval_manifest_sha256`).
EXTRA_ROW_KEYS = CAPACITY_META_KEYS + ("train_budget", "run_manifest_sha256")
ALLOW_MISMATCH_ENV = "MA_SLAM_GEN3_ALLOW_MANIFEST_MISMATCH"     # learn.evaluate.ALLOW_MISMATCH_ENV와 같다(시험으로 대조)
#: [F4] 평가 조건 전용 해시의 행 키(``experiment.manifest.EVAL_CONDITION_KEY``). 학습 정책 행(``learn.evaluate``)과 기준선 행이
#: 같은 함수(:func:`eval_condition_of`, 안에서 ``manifest.eval_condition_sha256``)로 채운다. ``EXTRA_ROW_KEYS``와 별도.
EVAL_CONDITION_KEY = "eval_condition_sha256"
#: [F5 X5-02] 평가 조건 해시 방식(``experiment.manifest.EVAL_CONDITION_SCHEME``와 같다, 시험으로 대조). 이 키가 없는 행은 옛 방식.
EVAL_CONDITION_SCHEME_KEY = "eval_condition_scheme"
EVAL_CONDITION_SCHEME = "lf-normalized-v1"
#: [F5 X5-01] 정책 체크포인트의 manifest 검증 상태(``ok``/``missing``/``partial``/``mismatch_allowed``, 기준선 ``not_applicable``).
MANIFEST_STATUS_KEY = "manifest_status"
#: [F3 X4B-01] 결과 행의 실현 조건 기록(``run_episode``가 ``conditions`` 키로 넣는다). 짝 비교는 이 기록이 같은 행끼리만 한다.
CONDITIONS_SCHEMA = "gen2_conditions_v1"
RULES = {"off": dict(goal_yield=False, passage_priority=False),
         "ab": dict(goal_yield=True, passage_priority=True, yield_radius=5.0)}
PROTOCOLS = ("e2e_message_arq", "fragment_selective_repeat", "hop_arq_only", "unreliable", "tcp_like",
             "dds_reliable_like")
# official producer configuration (runs/active_exploration/iotj_training/*/training_config.json, 2026-11-17 run)
DEFAULT_METRES = dict(comm_range_m=20.0, sensor_range_m=6.0, travel_distance_m=2.0)
#: [S5 F1] 고장 조건(``--faults``). ``none``(F0)이 기본이며 이때 계획, 행, 해시, manifest 이름은 예전과 같다.
FAULT_MODES = ("none", "f1")
#: [S5 F1] 일정 생성 규칙의 버전 문자열(해시 입력 ``s5-f1|v1|{map_id}|{seed}|{N}``), 대수와 종류(명세 4.1, 4.2절).
F1_VERSION = "s5-f1|v1"
F1_KINDS = ("actuator_failed", "actuator_failed", "shutdown")
F1_RULE = ("sha256('s5-f1|v1|{map_id}|{seed}|{N}') -> numpy.random.default_rng(int.from_bytes(digest[:8], 'big')) -> "
           "rng.choice(N, size=3, replace=False) = r; schedule = [(s_f, r[0], 'actuator_failed'), "
           "(s_f, r[1], 'actuator_failed'), (s_f, r[2], 'shutdown')]")
#: [S5 F1] 고장 뒤 시점 기록(K_f10): 시점 기록 결정에 ``s_f`` + 이 간격을 더한다(명세 4.4절).
F1_POST_FAULT_GAP = 10
#: [S5 F1] F1 행만 더하는 키(F0 행의 키 집합은 그대로).
FAULT_ROW_KEYS = ("faults", "fault_spec", "fault_spec_sha256", "fault_schedule", "fault_events")
ROW_KEYS = ("schema", "condition", "policy", "rules", "link_profile", "protocol", "information_structure", "split",
            "role", "map_id", "map_family", "map_sha256", "seed", "training_seed", "num_agents", "horizon",
            "steps", "d95", "censored", "t50", "t90", "coverage", "coverage_trace", "reward", "invalid_goals",
            "collisions", "collisions_per_decision", "terminated", "truncated", "coord_stats", "information",
            "gen2", "env", "policy_meta", "unlock", "wall_seconds")
SCHEMA = "gen2_eval_v1"


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------- held-out lock
def require_unlock(split: str, unlock_record: Optional[str]) -> Optional[Dict[str, Any]]:
    """None for train_v2/val_v2; for a held-out split, the validated frozen record or RuntimeError (BLOCKED)."""
    if split not in SPLITS:
        raise ValueError(f"split must be one of {SPLITS}")
    if split not in HELD_OUT:
        return None
    if not unlock_record:
        raise RuntimeError(f"BLOCKED: split {split!r} is held out; pass --unlock-record with a FROZEN protocol record")
    path = Path(unlock_record).resolve(strict=True)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("status") != "FROZEN":
        raise RuntimeError("BLOCKED: unlock record must have status FROZEN")
    digest = data.get("protocol_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RuntimeError("BLOCKED: unlock record must carry a 64-hex protocol_sha256")
    if data.get("protocol_path"):
        proto = Path(data["protocol_path"])
        proto = proto if proto.is_absolute() else (path.parent / proto)
        if sha256_file(proto) != digest:
            raise RuntimeError("BLOCKED: protocol_path does not match protocol_sha256")
    allowed = data.get("allowed_splits")
    if allowed is not None and split not in allowed:
        raise RuntimeError(f"BLOCKED: unlock record does not allow split {split!r}")
    return {"record": str(path), "record_sha256": sha256_file(path), "protocol_sha256": digest}


# ---------------------------------------------------------------------------------------------- maps
class Suite:
    def __init__(self, root: Path, split: str, map_profile: int, max_maps: Optional[int]):
        self.root, self.split = Path(root).resolve(), split
        self.kind = "v2" if (self.root / "catalog_external.json").is_file() else "v1"
        if self.kind == "v2":
            from sim2d_gen3.map_suite import ARENA_SETS, load_suite_catalog
            self.catalog = load_suite_catalog(self.root, include_arena=split in ARENA_SETS)   # [F5] test_arena
            recs = {i: self.catalog.records[i] for i in self.catalog.ids(split)}
        else:
            if split not in V1_SPLIT:
                raise ValueError(f"v1 suite has no counterpart of {split!r}")
            data = json.loads((self.root / "catalog.json").read_text(encoding="utf-8"))
            recs = {str(r["id"]): r for r in data["records"] if r.get("split") == V1_SPLIT[split]}
        recs = {k: v for k, v in recs.items() if v.get("agents_profile") in (None, map_profile)}
        ids = sorted(recs)
        if max_maps is not None:
            ids = ids[:int(max_maps)]
        if not ids:
            raise ValueError(f"no maps for split {split!r} with agents_profile {map_profile} in {self.root}")
        self.ids, self.records = ids, recs

    def load(self, map_id: str):
        if self.kind == "v2":
            from sim2d_gen3.map_suite import load_map
            return load_map(map_id, catalog=self.catalog, allowed_sets=(self.split,))
        from sim2d.external_maps import load_external_map
        r = self.records[map_id]
        return load_external_map(self.root / r["prepared_file"], expected_sha256=r.get("prepared_sha256"), metadata=dict(r))


def map_salt(map_id: str) -> int:
    return int(hashlib.sha256(str(map_id).encode("utf-8")).hexdigest()[:8], 16)


# ---------------------------------------------------------------------------------------------- policies
def _load_checkpoint(path: str):
    import torch
    import train
    p = Path(path).resolve(strict=True)
    bundle = torch.load(p, map_location="cpu", weights_only=True)
    if not isinstance(bundle, dict) or "model_state_dict" not in bundle or "config" not in bundle:
        raise ValueError("checkpoint must be a bundle with config and model_state_dict")
    names = {f.name for f in fields(train.PPOConfig)}
    cfg = train.PPOConfig(**{k: v for k, v in bundle["config"].items() if k in names})
    return p, bundle, cfg


def policy_setup(spec: str, allow_manifest_mismatch: bool = False) -> Dict[str, Any]:
    """Static part of a policy: name, env overrides (checkpoint config), metadata. No env needed.

    [F3, F2 연계] ``gen2:<체크포인트>``는 ``learn.evaluate.harness_setup``이 저장된 학습 manifest(지도 내용·링크 조건·소스)와 지금
    값을 대조하고 다르면 거부한다. ``allow_manifest_mismatch=True``(CLI ``--allow-manifest-mismatch``)는 F2 규약의 환경변수
    ``MA_SLAM_GEN3_ALLOW_MANIFEST_MISMATCH=1``을 그 호출 동안만 켜서 넘긴다(기본 거부)."""
    if spec in POLICIES:
        meta = {"kind": "baseline", "name": spec, "deterministic": True}
        if spec == "r1_local_window":
            meta["source"] = "scripts/posttraining_frontier.py (local-window proxy, distance_weight 0.1, untuned)"
        else:
            from sim2d_gen3.baselines import FrontierBaseline
            meta["describe"] = FrontierBaseline.describe(spec)
        row_meta = {"method_name": spec, "spec_sha256": None, "info_class": "self", "needs_teacher_at_inference": False,
                    "decoder": "deterministic", "params": 0,
                    "trainable_params": 0, "actor_params": 0, "params_scope": "none",     # [F3 11번]
                    "train_budget": None, "run_manifest_sha256": None}
        return {"name": spec, "meta": meta, "env": {}, "metres": {}, "training_seed": None, "row_meta": row_meta,
                MANIFEST_STATUS_KEY: "not_applicable"}
    if spec.startswith("gen2:"):                 # [gen3 학습기 추가] sim2d_gen3.learn 체크포인트
        import os
        from sim2d_gen3.learn.evaluate import harness_setup
        if not allow_manifest_mismatch:
            return harness_setup(spec.split(":", 1)[1])
        old = os.environ.get(ALLOW_MISMATCH_ENV)
        os.environ[ALLOW_MISMATCH_ENV] = "1"
        try:
            return harness_setup(spec.split(":", 1)[1])
        finally:
            if old is None:
                os.environ.pop(ALLOW_MISMATCH_ENV, None)
            else:
                os.environ[ALLOW_MISMATCH_ENV] = old
    if not spec.startswith("checkpoint:"):
        raise ValueError(f"policy must be one of {POLICIES}, checkpoint:<path> or gen2:<path>")
    import train
    path, bundle, cfg = _load_checkpoint(spec.split(":", 1)[1])
    reward, fault, _ = train._env_configs(cfg, warn=False)
    env = dict(local_window=cfg.local_window, knn_k=cfg.knn_k, aux_obs=cfg.aux_obs, neighbor_obs=cfg.neighbor_obs,
               reward_config=reward, fault_config=fault, frontier_min_gain=getattr(cfg, "frontier_min_gain", 1))
    if env["frontier_min_gain"] is None:
        env.pop("frontier_min_gain")
    metres = {k: getattr(cfg, k) for k in ("sensor_range_m", "travel_distance_m") if getattr(cfg, k, None) is not None}
    meta = {"kind": "checkpoint", "path": str(path), "sha256": sha256_file(path), "read": "greedy argmax",
            "exploration_mechanism": getattr(cfg, "exploration_mechanism", None), "training_seed": cfg.seed,
            "reselect": "same policy, greedy argmax over the rule-A restricted mask"}
    row_meta = {"method_name": "checkpoint", "spec_sha256": None, "info_class": "self",
                "needs_teacher_at_inference": False, "decoder": "argmax", "params": None,   # 옛 체크포인트: 수 미기록
                "trainable_params": None, "actor_params": None, "params_scope": None, "train_budget": None,
                "run_manifest_sha256": None}
    # [F5] 루트 학습기의 옛 체크포인트는 실행 manifest가 없다(설계상 거부하지 않고 검증 불가로만 남긴다).
    return {"name": "checkpoint", "meta": meta, "env": env, "metres": metres, "training_seed": int(cfg.seed),
            "bundle": bundle, "cfg": cfg, "row_meta": row_meta, MANIFEST_STATUS_KEY: "missing"}


def policy_runtime(setup: Dict[str, Any], env) -> Callable[[Any, np.ndarray, Dict[str, Any]], np.ndarray]:
    name = setup["name"]
    if name in BASELINES or name in BASELINE_VARIANTS:
        from sim2d_gen3.baselines import FrontierBaseline
        pol = FrontierBaseline(name)
        return lambda e, obs, info: np.asarray(pol.act(e), dtype=np.int64)
    if name == "r1_local_window":
        from posttraining_frontier import select_actions
        return lambda e, obs, info: np.asarray(select_actions(obs, info), dtype=np.int64)
    if name == "gen2":                           # [gen3 학습기 추가] 같은 run_episode 경로, critic 입력 없음
        from sim2d_gen3.learn.evaluate import harness_runtime
        return harness_runtime(setup, env)
    import torch
    import episode_runtime as er
    device = torch.device("cpu")
    model = er.build_trained_model(env, setup["cfg"], setup["bundle"], device)
    use_aux = bool(getattr(model, "aux_dim", 0))

    def reselect(obs, mask, aux):
        return er.trained_actions(model, np.asarray(obs), np.asarray(mask, dtype=bool), device, stochastic=False,
                                  aux=np.asarray(aux) if (aux is not None and use_aux) else None)

    env.reselect_fn = reselect
    return lambda e, obs, info: er.trained_actions(model, obs, np.asarray(info["action_mask"], dtype=bool), device,
                                                   stochastic=False, aux=info.get("aux") if use_aux else None)


# ---------------------------------------------------------------------------------------------- environment
def env_kwargs(args, setup: Dict[str, Any], metadata: Dict[str, Any]) -> Dict[str, Any]:
    from env import RewardConfig
    from sim2d import comm as _comm
    from sim2d.research_environments import map_environment_kwargs
    kw = dict(num_agents=args.agents, max_episode_steps=args.horizon, target_coverage=args.target_coverage,
              spawn_mode="random", reward_config=RewardConfig.legacy(), obs_mode="local", local_window=33,
              neighbor_obs="knn", knn_k=8, aux_obs=True, comm_config=_comm.CommConfig(enabled=True, comm_range=50.0))
    kw.update(setup["env"])
    kw["max_episode_steps"], kw["target_coverage"], kw["num_agents"] = args.horizon, args.target_coverage, args.agents
    if getattr(args, "spawn_mode", None):              # [I1] 명시하면 모든 정책에 같은 배치(F3 짝)
        kw["spawn_mode"] = args.spawn_mode
    metres = dict(DEFAULT_METRES, **setup["metres"])
    # comm_range_m only keeps comm_config consistent with the producer; Gen3Env takes connectivity from the link model
    return map_environment_kwargs(kw, metadata, metres["comm_range_m"], sensor_range_m=metres["sensor_range_m"],
                                  travel_distance_m=metres["travel_distance_m"])


def make_protocol(args, name: str, profile: Optional[str] = None):
    """[I1] legacy 프로필이면 ``levels.protocol_overrides``(ACK 10초)를 붙인다(F1 요청 1). 프로필을 주지 않으면 예전과 같다."""
    from sim2d_gen3.transport import ProtocolConfig
    kw: Dict[str, Any] = {}
    if profile is not None:
        from sim2d_gen3.experiment.levels import protocol_overrides
        kw.update(protocol_overrides(str(profile), name))
    extra = getattr(args, "protocol_params", None)
    if extra:                                          # [Gen.3.6] 조건 매개변수가 legacy 덮어쓰기보다 우선한다
        from sim2d_gen3.experiment.levels import normalize_protocol_params
        kw.update(dict(normalize_protocol_params(json.loads(extra) if isinstance(extra, str) else extra)))
    return ProtocolConfig(name, encoding=args.encoding, routing=args.routing, **kw)


def row_meta(setup: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """[I1] 결과 행의 arm 메타데이터(``ROW_META_KEYS``). 정책 설정(``setup["row_meta"]``)과 에피소드 측정값을 합친다."""
    meta = dict(setup.get("row_meta") or {})
    out = {k: meta.get(k) for k in ROW_META_KEYS + EXTRA_ROW_KEYS}
    out["training_seed"] = setup.get("training_seed")
    out["per_decision_inference_ms"] = result.get("policy_ms_per_decision")
    return out


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    return value


def run_episode(env, policy, *, seed: int, horizon: int, reset_options: Optional[Dict[str, Any]] = None,
                fault_spec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """한 에피소드를 돌려 결과 사전을 돌려준다.

    [S5 F1] ``reset_options``(기본 None)는 ``env.reset(seed=..., options=...)``로 넘어간다. ``fault_spec``(F1일 때만 주고,
    ``reset_options["gen2"]["fault_schedule"]``를 담아야 한다)이면 결정마다 ``info["fault_events"]``를 모아 결과에
    ``faults``, ``fault_spec``, ``fault_spec_sha256``, ``fault_schedule``, ``fault_events``를 더하고, ``conditions``의
    ``fault_config_sha256``을 상수 ``_digest({"f1": fault_spec})``로 쓴다. 둘 다 None이면 예전과 같다(키, 값, 해시)."""
    from sim2d_gen3.metrics import d95_with_censoring, time_to_fraction
    fault_schedule = None
    if fault_spec is not None:
        fault_schedule = ((reset_options or {}).get("gen2") or {}).get("fault_schedule")
        if fault_schedule is None:
            raise ValueError("fault_spec needs reset_options['gen2']['fault_schedule']")
    fault_events: List[Dict[str, Any]] = []
    t_start = time.time()
    if reset_options is None:
        obs, info = env.reset(seed=int(seed))
    else:
        obs, info = env.reset(seed=int(seed), options=reset_options)
    rewards = np.zeros(env.num_agents, dtype=float)
    invalid = collisions = 0
    trace: List[float] = []
    terminated = truncated = False
    step = 0
    policy_seconds = 0.0
    for step in range(horizon):
        mask = np.asarray(info["action_mask"], dtype=bool)
        t_pol = time.perf_counter()
        flat = np.asarray(policy(env, obs, info), dtype=np.int64)
        policy_seconds += time.perf_counter() - t_pol
        if flat.shape != (env.num_agents,) or np.any(flat < 0) or np.any(flat >= mask.shape[1]):
            raise ValueError("policy returned an action outside the action space")
        rows = mask.any(axis=1)
        if not np.all(mask[np.arange(env.num_agents), flat][rows]):
            raise ValueError("policy selected an action its mask forbids")
        w = env.action_width
        obs, reward, terminated, truncated, info = env.step([(int(v) % w, int(v) // w) for v in flat])
        rewards += np.asarray(reward, dtype=float)
        invalid += int(info.get("invalid_goals", 0))
        collisions += int(info.get("collisions", 0))
        trace.append(round(float(info["coverage"]), 6))
        if fault_spec is not None:                                   # [S5 F1] 읽기만 한다(궤적에 영향 없음)
            fault_events.extend(dict(e) for e in (info.get("fault_events") or ()))
        if terminated or truncated:
            break
    steps = step + 1
    summary = info.get("gen2_episode") or env.gen3_summary()
    d95, censored = d95_with_censoring(trace, horizon, threshold=0.95)
    out = {"steps": steps, "d95": d95, "censored": censored, "t50": time_to_fraction(trace, 0.5),
           "t90": time_to_fraction(trace, 0.9), "coverage": trace[-1] if trace else float(info["coverage"]),
           "coverage_trace": trace, "reward": float(rewards.mean()), "invalid_goals": invalid,
           "collisions": collisions, "collisions_per_decision": collisions / steps,
           "terminated": bool(terminated), "truncated": bool(truncated or not terminated),
           "coord_stats": dict(info.get("coord_stats", {})),
           "information": {k: info[k] for k in ("coverage_largest", "coverage_best", "num_components") if k in info},
           "gen2": summary, "link_record": link_record_for(env),
           "conditions": episode_conditions(env, horizon, fault_spec=fault_spec),
           "wall_seconds": time.time() - t_start, "policy_ms_per_decision": 1000.0 * policy_seconds / steps}
    if fault_spec is not None:                                       # [S5 F1] F1 행만 키를 더한다(명세 4.4절)
        out.update({"faults": "f1", "fault_spec": dict(fault_spec), "fault_spec_sha256": _digest(fault_spec),
                    "fault_schedule": [list(e) for e in fault_schedule], "fault_events": fault_events})
    return out


def _digest(obj: Any) -> str:
    text = json.dumps(_jsonable(obj), sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _config_dict(cfg: Any) -> Any:
    if cfg is None:
        return None
    try:
        from sim2d_gen3.transport import ProtocolConfig, protocol_record
        return protocol_record(cfg) if isinstance(cfg, ProtocolConfig) else asdict(cfg)
    except TypeError:
        return {k: v for k, v in sorted(vars(cfg).items()) if not k.startswith("_")} if hasattr(cfg, "__dict__") else repr(cfg)


def map_content_sha256(env) -> Optional[str]:
    """에피소드 지도 내용(``external_map.gt_map``의 모양, 자료형, 바이트)의 SHA-256. 지도 원본이 없으면 None.
    같은 지도 객체면 다시 계산하지 않는다."""
    ext = getattr(env, "external_map", None)
    gt = getattr(ext, "gt_map", None) if ext is not None else None
    if gt is None:
        return None
    cached = env.__dict__.get("_f3_map_content")
    if cached is not None and cached[0] is gt:
        return cached[1]
    arr = np.ascontiguousarray(gt)
    digest = hashlib.sha256(f"{arr.shape}|{arr.dtype.str}|".encode("ascii") + arr.tobytes()).hexdigest()
    env.__dict__["_f3_map_content"] = (gt, digest)
    return digest


def episode_conditions(env, horizon: int, *, fault_spec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """[F3 X4B-01] 이 에피소드의 **실현된** 평가 조건. 결과 행 ``conditions``에 들어가며 짝 비교의 조건 일치 검사가 쓴다.

    키: ``schema``, 지도(``map_sha256``: 원본 메타데이터 해시, ``map_content_sha256``: 실제 격자 내용 해시), 관측·센서
    (``local_window``, ``lidar_radius_cells``, ``lidar_rays``, ``obs_mode``), 이동(``max_travel_per_decision``,
    ``micro_step_s``), 에피소드(``horizon``, ``target_coverage``, ``num_agents``, ``spawn_mode``), 보상(``reward_config_sha256``),
    이웃(``neighbor_obs``, ``knn_k``, ``knn_radius``, ``aux_obs``), 규칙(``rules_config``: 규칙 A·B 설정 전체), 규약
    (``protocol_config_sha256``), 링크(``link_profile_hash``), 정보 구조, 고장 설정 해시. 학습 정책 행(``learn/evaluate.py``)도
    같은 ``run_episode``를 쓰므로 같은 키를 담는다.

    [S5 F1] ``fault_spec``을 주면(F1) ``fault_config_sha256``은 ``_digest({"f1": fault_spec})``로, 에피소드의 실현 일정이
    아니라 조건 안에서 상수다. 주지 않으면(F0) ``_digest(None)``이던 예전 값 그대로다."""
    meta = getattr(env, "gen3_map_metadata", None) or {}
    ext = getattr(env, "external_map", None)
    if not meta and ext is not None:
        meta = getattr(ext, "metadata", None) or {}
    coord = getattr(env, "coord", None)
    profile = getattr(env, "link_profile", None)
    try:
        from sim2d_gen3.link_profiles import profile_hash
        link_hash = profile_hash(profile) if profile is not None else None
    except Exception:  # noqa: BLE001
        link_hash = None
    out = {"schema": CONDITIONS_SCHEMA,
            "map_sha256": meta.get("sha256") or meta.get("prepared_sha256"),
            "map_content_sha256": map_content_sha256(env),
            "local_window": int(env.local_window), "lidar_radius_cells": int(env.lidar_radius),
            "lidar_rays": int(getattr(env, "lidar_rays", 0) or 0), "obs_mode": str(getattr(env, "obs_mode", "")),
            "max_travel_per_decision": int(env.max_travel_per_decision),
            "micro_step_s": float(getattr(env, "micro_step_s", float("nan"))),
            "horizon": int(horizon), "target_coverage": float(env.target_coverage), "num_agents": int(env.num_agents),
            "spawn_mode": str(env.spawn_mode),
            "reward_config_sha256": _digest(_config_dict(getattr(env, "reward_config", None))),
            "neighbor_obs": str(getattr(env, "neighbor_obs", "")), "knn_k": int(getattr(env, "knn_k", 0) or 0),
            "knn_radius": float(getattr(env, "knn_radius", float("nan"))), "aux_obs": bool(getattr(env, "aux_obs", False)),
            "rules_config": _jsonable(_config_dict(coord)) if coord is not None else None,
            "protocol_config_sha256": _digest(_config_dict(getattr(env, "protocol", None))),
            "link_profile_hash": link_hash, "information_structure": str(getattr(env, "information_structure", "")),
            "fault_config_sha256": (_digest(_config_dict(getattr(env, "fault_config", None))) if fault_spec is None
                                    else _digest({"f1": fault_spec}))}
    if getattr(env, "share_policy", "all_pairs") != "all_pairs":     # [Gen.3.6] 기본 공유 정책이면 키를 넣지 않는다
        out["share_policy"] = str(env.share_policy)
    return out


#: [F1, X309] 결과 행이 항상 담는 기록 항목(ROW_KEYS와 별도: 학습기 행 검사와의 호환을 위해 ROW_KEYS는 그대로 둔다).
RECORD_KEYS = ("link_record",)


def link_record_for(env) -> Dict[str, Any]:
    """이 에피소드의 링크 조건 기록(프로필 이름·파라미터 해시·measured·규약·인코딩·정보 구조).
    ``sim2d_gen3.metrics.link_record`` 참고. 프로필 샘플러를 쓰면 에피소드별 실제 프로필을 기록한다."""
    from sim2d_gen3.metrics import link_record
    return link_record(env.link_profile, env.protocol, env.information_structure)


# ---------------------------------------------------------------------------------------------- [S5] F1 fault schedule
def f1_schedule(map_id: str, seed: int, n_agents: int, s_f: int) -> List[Tuple[int, int, str]]:
    """F1 일정(명세 4.2절): 서로 다른 로봇 셋 중 앞의 둘은 구동부 고장, 마지막은 셧다운, 모두 결정 번호 ``s_f``(0부터)에서.
    ``sha256("s5-f1|v1|{map_id}|{seed}|{N}")``의 앞 8바이트(빅 엔디언)로 ``numpy.random.default_rng``을 만들어
    ``rng.choice(N, size=3, replace=False)``를 뽑는다. 지도 id, 에피소드 시드, 팀 크기, ``s_f``로만 정해지고 팔, 정책,
    전송에는 의존하지 않는다."""
    n, s = int(n_agents), int(s_f)
    if n < 3:
        raise ValueError("F1 needs at least 3 robots (2 actuator failures + 1 shutdown)")
    if s < 0:
        raise ValueError("s_f must be a non-negative decision number")
    digest = hashlib.sha256(f"{F1_VERSION}|{map_id}|{int(seed)}|{n}".encode("utf-8")).digest()
    rng = np.random.default_rng(int.from_bytes(digest[:8], "big"))
    r = rng.choice(n, size=3, replace=False)
    return [(s, int(r[i]), F1_KINDS[i]) for i in range(3)]


def parse_fault_s_f(text: Any) -> Tuple[Optional[int], Dict[str, int]]:
    """``--fault-s-f``: 단일 정수(``"20"``) 또는 조건(링크 프로필 이름)별 표(``"rate1e4=20,sub_ghz_lowrate=18,loss30=22"``).
    돌려주는 값은 ``(단일 값 또는 None, 표)``이고 둘 다 비면 값이 없는 것이다. 값은 0 이상의 정수여야 한다."""
    if text is None or str(text).strip() == "":
        return None, {}
    raw = str(text).strip()
    try:
        if "=" not in raw:
            single = int(raw)
            if single < 0:
                raise ValueError
            return single, {}
        table: Dict[str, int] = {}
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            name, _, value = part.partition("=")
            name = name.strip()
            if not name or name in table or int(value) < 0:
                raise ValueError
            table[name] = int(value)
        if not table:
            raise ValueError
        return None, table
    except ValueError:
        raise ValueError(f"--fault-s-f takes a non-negative integer or name=int,name=int pairs without repeats: {text!r}") from None


def f1_s_f_for(profile: str, single: Optional[int], table: Dict[str, int]) -> int:
    """조건(링크 프로필)의 ``s_f``: 표가 있으면 표에서(없는 조건은 오류), 아니면 단일 값."""
    if table:
        if profile not in table:
            raise ValueError(f"--fault-s-f has no s_f for condition {profile!r} (has {sorted(table)})")
        return int(table[profile])
    if single is None:
        raise ValueError("--faults f1 needs --fault-s-f")
    return int(single)


def f1_spec(s_f: int, table: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """행의 ``fault_spec``(명세 4.4절): 대수와 종류, ``s_f``(조건별 표를 쓰면 표도), 생성 규칙 문자열. 조건 안에서 상수다."""
    return {"version": F1_VERSION, "n_actuator_failed": 2, "n_shutdown": 1, "kinds": list(F1_KINDS), "s_f": int(s_f),
            "s_f_scope": "per_condition" if table else "single",
            "s_f_table": {str(k): int(v) for k, v in sorted(table.items())} if table else None, "rule": F1_RULE}


def fault_spec_for(args, profile: str) -> Optional[Dict[str, Any]]:
    """이 실행 설정에서 링크 프로필 ``profile``의 F1 ``fault_spec``(F0이면 None). ``args``에 ``faults``가 없어도 F0이다."""
    mode = getattr(args, "faults", None) or "none"
    if mode == "none":
        return None
    single, table = parse_fault_s_f(getattr(args, "fault_s_f", None))
    return f1_spec(f1_s_f_for(profile, single, table), table)


def plan_faults(args, profiles: Sequence[str]) -> Optional[Dict[str, Any]]:
    """[S5 F1] ``--faults``와 ``--fault-s-f``를 실행 전(``--dry-run`` 포함)에 검증한다. F0이면 None(계획은 예전과 같다).
    F1이면 조건별 ``fault_spec``과, 시점 기록에 더할 결정 번호(``s_f`` + :data:`F1_POST_FAULT_GAP`, 표를 쓰면 표의 모든
    값에서, 단일이면 값 하나)를 돌려준다."""
    mode = getattr(args, "faults", None) or "none"
    if mode not in FAULT_MODES:
        raise ValueError(f"--faults must be one of {FAULT_MODES}")
    text = getattr(args, "fault_s_f", None)
    if mode == "none":
        if text not in (None, ""):
            raise ValueError("--fault-s-f is only used with --faults f1")
        return None
    if int(args.agents) < 3:
        raise ValueError("--faults f1 needs --agents >= 3")
    single, table = parse_fault_s_f(text)
    if single is None and not table:
        raise ValueError("--faults f1 needs --fault-s-f (a single s_f or name=int pairs per condition)")
    specs = {p: f1_spec(f1_s_f_for(p, single, table), table) for p in profiles}
    values = sorted(set(table.values()) if table else {single})
    return {"mode": "f1", "single": single, "table": dict(table), "specs": specs,
            "post_fault_checkpoints": tuple(v + F1_POST_FAULT_GAP for v in values)}


# ---------------------------------------------------------------------------------------------- plan and run
def parse_seeds(text: str) -> List[int]:
    out: List[int] = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    if not out or len(set(out)) != len(out) or any(s < 0 for s in out):
        raise ValueError("seeds must be unique, nonnegative and nonempty")
    return out


def _split_list(text: str) -> List[str]:
    items = [x.strip() for x in str(text).split(",") if x.strip()]
    if not items or len(set(items)) != len(items):
        raise ValueError(f"empty or duplicated list: {text!r}")
    return items


def build_plan(args) -> Dict[str, Any]:
    """Validate everything that can be validated without running an episode."""
    from sim2d_gen3.link_profiles import get_profile
    unlock = require_unlock(args.split, args.unlock_record)
    policies = _split_list(args.policy)
    for p in policies:
        if p not in POLICIES and not p.startswith("checkpoint:") and not p.startswith("gen2:"):
            raise ValueError(f"unknown policy {p!r}")
        if p.startswith("checkpoint:") or p.startswith("gen2:"):
            Path(p.split(":", 1)[1]).resolve(strict=True)
    rules = _split_list(args.rules)
    if any(r not in RULES for r in rules):
        raise ValueError(f"rules must be among {sorted(RULES)}")
    profiles = _split_list(args.link_profile)
    for name in profiles:
        get_profile(name)
    protocols = _split_list(args.protocol)
    for name in protocols:
        for prof in profiles:
            make_protocol(args, name, prof)
    share, share_options = validate_share(args, protocols)       # [Gen.3.7] C2: 옵션과 가드는 실행 전(--dry-run 포함)
    arms = plan_arms(args, share, share_options, profiles, protocols)   # [Gen.3.7] C9: 계획의 팔(기본 공유 정책이면 빈 사전)
    checkpoints = parse_checkpoints(getattr(args, "checkpoints", None))  # [Gen.3.7] C11: --dry-run 전에 검증(감사 A-I2 N3)
    if not 1 <= args.agents <= 64:
        raise ValueError("agents must be in 1..64")
    faults = plan_faults(args, profiles)         # [S5 F1] 옵션 검증(--dry-run 포함). F0이면 None이고 아래 계획은 예전과 같다
    if faults is not None:                       # F1: 고장 뒤 시점(s_f + 10)을 시점 기록 결정에 더한다(명세 4.4절, v0.4.2)
        checkpoints = tuple(sorted(set(checkpoints) | set(faults["post_fault_checkpoints"])))
    if args.horizon < 1:
        raise ValueError("horizon must be >= 1")
    seeds = parse_seeds(args.seeds)
    suite = Suite(Path(args.suite_dir) if args.suite_dir else _default_suite(), args.split, args.map_profile, args.max_maps)
    conditions = list(itertools.product(policies, rules, profiles, protocols))
    episodes = len(conditions) * len(suite.ids) * len(seeds)
    spawn, warnings = _spawn_and_team(args, policies)
    return {"split": args.split, "role": ROLE_PURPOSE[args.split], "unlock": unlock, "suite_root": str(suite.root),
            "spawn_mode": spawn, "warnings": warnings,
            "suite_kind": suite.kind, "maps": suite.ids, "seeds": seeds, "conditions": conditions,
            "num_conditions": len(conditions), "episodes": episodes, "horizon": args.horizon,
            "max_decisions": episodes * args.horizon, "max_policy_calls": episodes * args.horizon,
            "max_robot_decisions": episodes * args.horizon * args.agents, "agents": args.agents,
            "out": str(Path(args.out).resolve()) if args.out else None, "_suite": suite,
            "_share": (share, share_options), "_checkpoints": checkpoints,
            **({"checkpoints": list(checkpoints)} if checkpoints else {}),      # [Gen.3.7] 지정할 때만 키를 넣는다
            # [Gen.3.7] 기본 공유 정책이 아니면 정규화한 실제 적용 설정과 (프로필|규약)별 팔을 계획에 싣는다(기본은 키 없음)
            **({"share": share, "share_options": dict(share_options), "arms": arms,
                "raw_obs": raw_obs_needed(share, share_options)} if share != "all_pairs" else {}),
            # [S5 F1] 고장 조건(F1일 때만 키를 넣는다: F0 계획은 예전과 같다). 조건(링크 프로필)별 fault_spec 포함
            **({"faults": "f1", "fault_s_f": {"single": faults["single"], "table": dict(faults["table"])},
                "fault_specs": dict(faults["specs"]),
                "post_fault_checkpoints": list(faults["post_fault_checkpoints"])} if faults is not None else {})}


def _gen3_spec(policy: str) -> Dict[str, Any]:
    """gen3 체크포인트에 저장된 spec 사전(가볍게 읽기: 정책을 만들지 않는다)."""
    import torch
    payload = torch.load(Path(policy.split(":", 1)[1]).resolve(strict=True), map_location="cpu", weights_only=True)
    return json.loads(payload["spec_json"])


def _spawn_and_team(args, policies: Sequence[str]) -> Tuple[str, List[str]]:
    """[I1] 이 실행의 배치 방식과 경고. gen3 체크포인트는 학습 spec의 ``team.spawn_mode``를 쓰고, 정책마다 다르면
    ``--spawn-mode`` 없이는 오류(짝 비교 F3). 학습 팀 크기와 ``--agents``가 다르면 경고."""
    warnings: List[str] = []
    if getattr(args, "spawn_mode", None) and args.spawn_mode not in SPAWN_MODES:
        raise ValueError(f"spawn_mode must be one of {SPAWN_MODES}")
    implied = {}
    for p in policies:
        if not p.startswith("gen2:"):
            implied[p] = "random"
            continue
        team = _gen3_spec(p).get("team") or {}
        implied[p] = str(team.get("spawn_mode", "random"))
        trained_n = team.get("n_robots")
        if trained_n is not None and int(trained_n) != int(args.agents):
            warnings.append(f"{p}: trained with team.n_robots={trained_n}, evaluated with --agents {args.agents}")
    if getattr(args, "spawn_mode", None):
        differ = sorted({p for p, m in implied.items() if p.startswith("gen2:") and m != args.spawn_mode})
        if differ:
            warnings.append(f"--spawn-mode {args.spawn_mode} overrides the training spawn mode of {differ}")
        return args.spawn_mode, warnings
    modes = set(implied.values())
    if len(modes) > 1:
        raise ValueError(f"policies imply different spawn modes {implied}; pass --spawn-mode so every policy is "
                         "evaluated on the same spawns (F3 pairing)")
    return (modes.pop() if modes else "random"), warnings


def _default_suite() -> Path:
    from sim2d_gen3.map_suite import default_suite_root
    return default_suite_root()


def run(args) -> List[Dict[str, Any]]:
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    plan = build_plan(args)
    for w in plan["warnings"]:
        print(f"[warning] {w}", flush=True)
    if args.dry_run:
        printable = {k: v for k, v in plan.items() if not k.startswith("_")}
        printable["maps"] = {"count": len(plan["maps"]), "first": plan["maps"][:5]}
        print(json.dumps(_jsonable(printable), ensure_ascii=True, indent=1))
        return []
    if not args.out:
        raise ValueError("--out is required unless --dry-run")
    out = Path(args.out).resolve()
    if out.exists():
        raise FileExistsError(f"{out} exists; results are never appended to an earlier run")
    out.parent.mkdir(parents=True, exist_ok=True)
    suite: Suite = plan["_suite"]
    harness_sha = sha256_file(Path(__file__))
    rows: List[Dict[str, Any]] = []
    allow_mm = bool(getattr(args, "allow_manifest_mismatch", False))
    share_policy, share_options = plan["_share"]                   # [Gen.3.7] build_plan에서 검증·정규화한 값
    raw_obs = raw_obs_needed(share_policy, share_options)          # [Gen.3.7] S-OBS 설정이면 원시 관측 기록을 켠다(4.2절)
    arm_source = next(iter((plan.get("arms") or {}).values()), {}).get("identity", {}).get("source")   # 계획 시점 소스 해시
    checkpoints = plan["_checkpoints"]                              # [Gen.3.7] build_plan에서 검증한 값
    fault_specs = plan.get("fault_specs")                           # [S5 F1] F1이면 조건(프로필)별 fault_spec, F0이면 None
    setups = {p: policy_setup(p, allow_manifest_mismatch=allow_mm) for p in {c[0] for c in plan["conditions"]}}
    manifests: Dict[Tuple[str, str], Optional[str]] = {}
    eval_maps = {i: suite.records[i] for i in suite.ids}      # [F4] 이 실행이 쓰는 지도(평가 조건 해시의 지도 집합)
    if not getattr(args, "spawn_mode", None):
        args.spawn_mode = plan["spawn_mode"]          # [I1] 실행 전체에 한 배치(gen3 spec 또는 random)
    args._gen37_arms = plan.get("arms") or {}         # [Gen.3.7] 평가 manifest가 팔을 담게 한다
    for policy_name, rules_name, profile_name, protocol_name in plan["conditions"]:
        setup = setups[policy_name]
        coord = CoordinationConfig(**RULES[rules_name])
        protocol = make_protocol(args, protocol_name, profile_name)
        shown = policy_name if not policy_name.startswith('checkpoint:') else 'checkpoint'
        shown = 'gen2' if policy_name.startswith('gen2:') else shown     # [gen3 학습기 추가]
        label = f"{shown}|{rules_name}|{profile_name}|{protocol_name}"
        if (profile_name, protocol_name) not in manifests:
            manifests[(profile_name, protocol_name)] = eval_manifest_sha256(args, suite, profile_name, protocol_name)
        for map_id in suite.ids:
            loaded = suite.load(map_id)
            kw = env_kwargs(args, setup, loaded.metadata)
            if checkpoints:                                   # [Gen.3.7] C11 시점 기록(지정할 때만). F1이면 s_f + 10이 더해져 있다
                kw = dict(kw, checkpoint_decisions=checkpoints)
            if raw_obs:
                kw = dict(kw, raw_obs=True)
            env = Gen3Env(map_source=loaded, coordination=coord, link_profile=profile_name, protocol=protocol,
                          link_seed_salt=map_salt(map_id), share_policy=share_policy,
                          share_options=share_options, **kw)
            policy = policy_runtime(setup, env)
            arm = None
            if share_policy != "all_pairs":                  # [Gen.3.7] C9: 실제 환경의 팔이 계획의 팔과 같아야 실행한다
                arm = env_arm(env, share_policy, share_options, profile_name, source=arm_source)
                planned = plan["arms"][arm_key(profile_name, protocol_name)]
                if arm["arm_id"] != planned["arm_id"] or dict(env.share_options) != dict(share_options):
                    env.close()
                    diff = sorted(k for k in arm["identity"] if arm["identity"][k] != planned["identity"][k])
                    raise RuntimeError(f"arm of {label} on {map_id} is {arm['arm_id']} but the plan has "
                                       f"{planned['arm_id']} (spec C9); differing fields: {diff}")
            try:
                for seed in plan["seeds"]:
                    if fault_specs is None:
                        result = run_episode(env, policy, seed=seed, horizon=args.horizon)
                    else:                                            # [S5 F1] 시드마다 4.2절 일정을 만들어 이 에피소드에만 켠다
                        fspec = fault_specs[profile_name]
                        sched = f1_schedule(map_id, seed, int(env.num_agents), fspec["s_f"])
                        result = run_episode(env, policy, seed=seed, horizon=args.horizon,
                                             reset_options={"gen2": {"fault_schedule": sched}}, fault_spec=fspec)
                    if arm is not None:                              # [Gen.3.7] 선언(direct)과 실제 송신 대조
                        from sim2d_gen3.share_baselines.arm import check_arm_runtime
                        check_arm_runtime(env, arm["identity"])
                    meta = loaded.metadata
                    row = {"schema": SCHEMA, "condition": label, "policy": policy_name, "rules": rules_name,
                           "link_profile": profile_name, "protocol": protocol_name,
                           "information_structure": env.information_structure, "split": args.split,
                           "role": {"split": args.split, "purpose": ROLE_PURPOSE[args.split]},
                           "map_id": map_id, "map_family": meta.get("family"),
                           "map_sha256": meta.get("sha256") or meta.get("prepared_sha256"), "seed": int(seed),
                           "training_seed": setup["training_seed"], "num_agents": int(env.num_agents),
                           "horizon": int(args.horizon), **result,
                           "env": {"lidar_radius": int(env.lidar_radius),
                                   "max_travel_per_decision": int(env.max_travel_per_decision),
                                   "local_window": int(env.local_window), "aux_obs": bool(env.aux_obs),
                                   "target_coverage": float(env.target_coverage), "suite_kind": suite.kind,
                                   "harness_sha256": harness_sha, "spawn_mode": str(env.spawn_mode)},
                           "policy_meta": setup["meta"], "unlock": plan["unlock"]}
                    if arm is not None:                              # [Gen.3.6] 기본값이면 행에 키를 넣지 않는다
                        row["share_policy"] = share_policy
                        row["share_options"] = dict(share_options)   # [Gen.3.7] 빈 옵션도 기록(B3)
                        row["arm_id"] = arm["arm_id"]                # [Gen.3.7] C9, 계획의 팔과 대조됨
                        row["arm_identity"] = arm["identity"]        # [Gen.3.7] 재계산용(arm.arm_id_of_identity)
                    if getattr(args, "protocol_params", None):       # [Gen.3.6] 기본이면 행에 키를 넣지 않는다
                        row["protocol_params"] = dict(json.loads(args.protocol_params))
                    row.update(row_meta(setup, result))     # [I1] arm 메타데이터
                    row["run_manifest_sha256"] = manifests[(profile_name, protocol_name)]   # [F3, F2 연계] 평가 manifest
                    row[EVAL_CONDITION_KEY] = eval_condition_of(        # [F4] 평가 조건 전용 해시(학습 정체성 제외)
                        split=args.split, maps=eval_maps, profile=profile_name, protocol=protocol_name,
                        encoding=args.encoding, info_structure=env.information_structure,
                        conditions=result.get("conditions"))
                    if row[EVAL_CONDITION_KEY] is not None:              # [F5 X5-02] 해시 방식
                        row[EVAL_CONDITION_SCHEME_KEY] = EVAL_CONDITION_SCHEME
                    row[MANIFEST_STATUS_KEY] = setup.get(MANIFEST_STATUS_KEY, "not_applicable")   # [F5 X5-01]
                    row = _jsonable(row)
                    rows.append(row)
                    with out.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    print(f"[{label}] {args.split} map {map_id} seed {seed} d95 {row['d95']} censored "
                          f"{row['censored']} coverage {row['coverage']:.4f} ({row['wall_seconds']:.1f}s)", flush=True)
            finally:
                env.close()
    return rows


def eval_manifest_sha256(args, suite: "Suite", profile: str, protocol: str) -> Optional[str]:
    """[F3, F2 연계] 이 평가 실행의 평가 manifest 해시(``experiment.manifest.run_manifest(purpose="eval")``): 평가 집합의 지도
    스위트 내용(카탈로그·번들 해시, 집합의 (지도 id, 파일 해시) 목록), 평가 링크 조건(프로필 파라미터 해시, 규약, 인코딩, 규약
    덮어쓰기), 소스 파일 해시. eval_suite는 학습 spec이 없으므로 링크 구획은 평가 조건 하나만 담는다(학습 분포 없음). 같은 eval_suite
    실행의 모든 정책 행이 조건마다 같은 값을 갖는다. 계산하지 못하면 None(행에는 None, 오류를 내지 않는다)."""
    try:
        from sim2d_gen3.experiment.manifest import run_manifest
        name = f"eval_suite:{profile}|{protocol}|{args.encoding}"
        arm = (getattr(args, "_gen37_arms", None) or {}).get(arm_key(profile, protocol))
        if arm is not None:                             # [Gen.3.7] 기본 공유 정책이 아니면 팔(옵션, 방법 소스 해시)을 이름에 넣는다
            name += f"|share={arm['identity']['share']}|arm={arm['arm_id']}|source={arm['identity']['source']}"
        fspec = fault_spec_for(args, profile)           # [S5 F1] F1일 때만 이름에 붙인다(F0 이름은 예전과 같다, 명세 4.4절)
        if fspec is not None:
            name += f"|faults=f1|spec={_digest(fspec)[:12]}"
        spec = {"course": {"suite_dir": str(suite.root), "eval_sets": [args.split]},
                "team": {"suite_team_profile": int(args.map_profile)},
                "link": {"custom_conditions": {name: {"profile": profile, "protocol": protocol, "encoding": args.encoding,
                                                      "info_structure": "I0"}},
                         "train_profiles": [], "train_protocols": [], "train_encoding": None}}
        m = run_manifest(spec, purpose="eval", sets=[args.split], conditions=[name],
                         include_held_out=args.split in HELD_OUT)
        return str(m["manifest_sha256"])
    except Exception as exc:  # noqa: BLE001
        print(f"[warning] evaluation manifest not computed: {type(exc).__name__}: {exc}", flush=True)
        return None


def eval_condition_of(*, split: str, maps: Dict[str, Any], profile: str, protocol: str, encoding: Optional[str],
                      info_structure: Optional[str], conditions: Optional[Dict[str, Any]]) -> Optional[str]:
    """[F4] 결과 행의 ``eval_condition_sha256``(``experiment.manifest.eval_condition_sha256``). 학습된 정책 행(``learn.evaluate``)도
    이 함수를 부른다. 담는 것: 실제로 쓴 지도 (id, 파일 해시) 목록, 이름으로 해석한 링크 조건(프로필 파라미터 해시, 규약,
    인코딩, 정보 구조), 실현 조건 중 평가에 영향을 주는 것(지평, 목표 탐색률, 규칙 A·B, 팀 크기, 배치, 창, 센서, 이동량,
    마이크로스텝, 보상·규약·고장 설정 해시), 환경·링크·전송·지표 소스 해시. 학습 링크 분포, 학습 시드, 모델 구조, 방법 모듈
    옵션은 넣지 않는다. 계산하지 못하면 None(오류를 내지 않는다)."""
    try:
        from sim2d_gen3.experiment.manifest import eval_condition_sha256
        return eval_condition_sha256(split=split, maps=maps, profile=profile, protocol=protocol, encoding=encoding,
                                     info_structure=info_structure, conditions=conditions)
    except Exception as exc:  # noqa: BLE001
        print(f"[warning] evaluation condition hash not computed: {type(exc).__name__}: {exc}", flush=True)
        return None


def parse_share_opts(share: str, text: str) -> Dict[str, Any]:
    """[Gen.3.7] ``--share-opts k=v,k=v``. 모든 정책이 정책 옵션 스키마 하나(``share.validate_options``)로 형을 바꾸고 검사한다:
    불은 bool(true/false/1/0), 정수는 int, 실수는 유한 float, 열거는 정해진 문자열, 기존 정책의 None 허용 옵션은 none.
    같은 키가 두 번 나오면 오류. 기본 ``all_pairs``는 옵션을 받지 않는다."""
    from sim2d_gen3.share import validate_options
    pairs = []
    for kv in str(text or "").split(","):
        if not kv:
            continue
        if "=" not in kv:
            raise ValueError(f"--share-opts entries must be k=v: {kv!r}")
        k, v = kv.split("=", 1)
        pairs.append((k.strip(), v.strip()))
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError(f"--share-opts repeats a key: {keys}")
    return validate_options(share, dict(pairs))


def format_share_opts(options: Dict[str, Any]) -> str:
    """[Gen.3.7] 정규화한 옵션을 ``--share-opts`` 문자열로(``parse_share_opts``가 같은 값으로 되읽는다)."""
    parts = []
    for k in sorted(options):
        v = options[k]
        if isinstance(v, bool):
            text = "true" if v else "false"
        elif v is None:
            text = "none"
        elif isinstance(v, float):
            text = repr(v)
        else:
            text = str(v)
        if any(c in text or c in str(k) for c in ",="):
            raise ValueError(f"share option {k}={v!r} cannot be written as --share-opts")
        parts.append(f"{k}={text}")
    return ",".join(parts)


def validate_share(args, protocols) -> Tuple[str, Dict[str, Any]]:
    """[Gen.3.7] 공유 정책, 옵션, 규약·인코딩 가드를 실행 전에 검사하고 **정규화한 옵션**을 돌려준다(C2). 정책을 한 번 만들어
    보아 등록만 된 정책(구현 전 기준선)이나 잘못된 옵션은 여기서 실패한다."""
    from sim2d_gen3.experiment.levels import check_share_protocol
    from sim2d_gen3.share import check_share, make_policy, validate_options
    share = check_share(getattr(args, "share", "all_pairs"))
    options = parse_share_opts(share, getattr(args, "share_opts", ""))
    for name in protocols:
        check_share_protocol(share, name, args.encoding)
    if share != "all_pairs":
        options = validate_options(share, options)
        make_policy(share, int(args.agents), **options)
    elif options:
        raise ValueError("the default share policy all_pairs takes no options")
    return share, options


def raw_obs_needed(share: str, share_options: Dict[str, Any]) -> bool:
    """[Gen.3.7] 공유 설정이 원시 관측 기록(``raw_log``)을 자료원으로 읽어 ``Gen3Env(raw_obs=True)``가 필요한가(S-OBS, 4.2절)."""
    from sim2d_gen3.share import requires_raw_obs
    return requires_raw_obs(share, share_options)


def arm_key(profile: str, protocol: str) -> str:
    return f"{profile}|{protocol}"


def plan_arms(args, share: str, share_options: Dict[str, Any], profiles, protocols) -> Dict[str, Any]:
    """[Gen.3.7] 계획의 팔: (프로필|규약)마다 유효 설정(정규화 옵션, 실제 규약 기록, 프로필 해시, 선언 소스 해시)에서 구한 팔
    정체와 ``arm_id``(``share_baselines.arm``). 기본 공유 정책이면 빈 사전."""
    if share == "all_pairs":
        return {}
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.share_baselines.arm import arm_identity, arm_source_sha256
    from sim2d_gen3.transport import protocol_record
    source = arm_source_sha256()
    return {arm_key(prof, proto): arm_identity(share=share, share_options=share_options,
                                               protocol_record=protocol_record(make_protocol(args, proto, prof)),
                                               profile=prof, profile_hash=profile_hash(get_profile(prof)), info="I0",
                                               source=source)
            for prof in profiles for proto in protocols}


def env_arm(env, share: str, share_options: Dict[str, Any], profile: str, source: Optional[str] = None) -> Dict[str, Any]:
    """[Gen.3.7] 실제 환경의 팔(규약, 프로필, 정보 구조는 환경에서 읽는다)."""
    from sim2d_gen3.link_profiles import profile_hash
    from sim2d_gen3.share_baselines.arm import arm_identity
    from sim2d_gen3.transport import protocol_record
    return arm_identity(share=share, share_options=share_options, protocol_record=protocol_record(env.protocol),
                        profile=profile, profile_hash=profile_hash(env.link_profile),
                        info=str(env.information_structure), source=source)


def parse_checkpoints(text) -> Tuple[int, ...]:
    """[Gen.3.7] ``--checkpoints 25`` 같은 결정 번호 목록(비우면 기록 끔). ``build_plan``이 부르므로 ``--dry-run``도 검증한다.
    양의 정수가 아니면 ``ValueError``."""
    if not text:
        return ()
    try:
        values = tuple(sorted({int(v) for v in str(text).split(",") if v.strip()}))
    except ValueError:
        raise ValueError(f"--checkpoints takes positive decision numbers: {text!r}") from None
    if any(v < 1 for v in values):
        raise ValueError("--checkpoints takes positive decision numbers")
    return values


def arm_id_of(env, share: str, share_options: Dict[str, Any], profile: str) -> str:
    """[Gen.3.7] 실제 환경의 팔 식별자(명세 C9, 지금 소스 해시). 실행 행은 계획 시점 소스로 :func:`env_arm`을 쓴다."""
    return env_arm(env, share, share_options, profile)["arm_id"]


def make_parser() -> argparse.ArgumentParser:
    from sim2d_gen3.share import SHARE_POLICIES
    ap = argparse.ArgumentParser(description="gen3 evaluation harness (plan section 5)")
    ap.add_argument("--suite-dir", default=None, help="map suite directory (default: sim2d_gen3.map_suite root)")
    ap.add_argument("--split", required=True, choices=SPLITS)
    ap.add_argument("--policy", required=True, help=f"comma list of {POLICIES}, checkpoint:<path> or gen2:<path>")
    ap.add_argument("--rules", default="off", help="comma list of off, ab")
    ap.add_argument("--link-profile", default="legacy_equivalent", help="comma list of link profile names")
    ap.add_argument("--protocol", default="e2e_message_arq", help=f"comma list of {PROTOCOLS}")
    ap.add_argument("--encoding", default="json", choices=("json", "compact"))
    ap.add_argument("--routing", default="etx", choices=("etx", "hops"))
    ap.add_argument("--share", default="all_pairs", choices=SHARE_POLICIES,
                    help="map-delta sharing policy (sim2d_gen3.share); the default leaves rows and hashes unchanged")
    ap.add_argument("--protocol-params", default=None,
                    help="JSON object of ProtocolConfig constants (levels.PROTOCOL_PARAM_KEYS); the default leaves rows unchanged")
    ap.add_argument("--share-opts", default="", help="policy options as k=v,k=v (cap, near_cells, hold_s, or the baseline "
                                                     "policy schema); empty = defaults")
    ap.add_argument("--checkpoints", default=None,
                    help="[Gen.3.7] comma list of decision numbers to record knowledge and bytes at (e.g. 25); "
                         "the default records nothing and leaves rows unchanged")
    ap.add_argument("--faults", default="none", choices=FAULT_MODES,
                    help="[S5] fault condition: none (F0, the default; plan, rows, hashes unchanged) or f1 (2 actuator "
                         "failures + 1 shutdown at decision s_f, schedule from map id, seed and team size)")
    ap.add_argument("--fault-s-f", default=None,
                    help="[S5] with --faults f1: the fault decision s_f, one integer or per-condition pairs "
                         "rate1e4=20,sub_ghz_lowrate=18,loss30=22 (condition = link profile name)")
    ap.add_argument("--seeds", required=True, help="comma list and/or a-b ranges of episode seeds")
    ap.add_argument("--max-maps", type=int, default=None)
    ap.add_argument("--agents", type=int, default=16, help="robots per episode")
    ap.add_argument("--map-profile", type=int, default=16, help="agents_profile of the maps to use")
    ap.add_argument("--horizon", type=int, default=1200)
    ap.add_argument("--target-coverage", type=float, default=0.95)
    ap.add_argument("--spawn-mode", default=None, choices=SPAWN_MODES,
                    help="spawn mode for every policy (default: the gen3 training spec, else random)")
    ap.add_argument("--out", default=None, help="results JSONL path (new file)")
    ap.add_argument("--unlock-record", default=None, help="FROZEN protocol record; required for test_* splits")
    ap.add_argument("--allow-manifest-mismatch", action="store_true",
                    help="gen3 checkpoints: evaluate even if the saved run manifest (map content, link conditions, "
                         "sources) differs from now (default: refuse)")
    ap.add_argument("--dry-run", action="store_true")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = make_parser().parse_args(argv)
    run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
