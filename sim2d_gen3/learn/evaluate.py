"""학습된 gen3 정책의 평가. 결과 행은 ``scripts/gen3/eval_suite.py``와 같은 형식이고, 에피소드 실행은 eval_suite의
``run_episode``를 그대로 쓴다(학습된 정책과 비학습 기준선이 같은 평가 경로를 지난다).

* ``harness_setup(path)`` / ``harness_runtime(setup, env)``: ``eval_suite.py --policy gen2:<체크포인트>``가 부르는 연결부.
* ``evaluate_policy(...)``: 노트북·학습기에서 부르는 평가. 체크포인트 경로든 메모리의 (정책, 조립)이든 받는다.
  보류 집합은 eval_suite의 ``FROZEN`` 규칙(``require_unlock``)으로만 연다.
* 평가 경로는 critic 입력을 **만들지 않는다**(``include_critic=False``, ``policy.actor_logits``). 특권 정보는 평가에서 없다.

결과 행 메타데이터(I1): 모든 행에 ``eval_suite.ROW_META_KEYS``(``method_name``, ``spec_sha256``, ``info_class``,
``needs_teacher_at_inference``, ``decoder``, ``params``, ``per_decision_inference_ms``, ``training_seed``)를 넣는다
(:func:`row_metadata`). 비학습 기준선 행(eval_suite)과 같은 키 집합이다.

평가 조건 해시(F4): 모든 행에 ``eval_condition_sha256``(``eval_suite.eval_condition_of`` -> ``experiment.manifest.
eval_condition_sha256``)을 넣는다. 학습 링크 분포·학습 시드·모델 구조·방법 모듈 옵션을 넣지 않으므로 같은 평가 조건이면
기준선 행과 같은 값이다. ``run_manifest_sha256``(학습 링크 분포 포함)은 그대로 둔다.

디코더: ``argmax``(기본) 또는 ``sample``(고정 온도). 표집 난수는 에피소드 시작 시 ``info["gen2"]["link_seed"]``(에피소드
시드와 지도에서 파생)로 다시 정해 같은 (지도, 시드)에서 같은 표본이 나온다.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np
import torch

from . import state_io
from .assembly import assemble, batch_layout, build_policy
from .env_factory import EnvFactory, harness_setup_env, load_eval_suite
from .protocols import MethodBundle, StepContext
from .rollout import prepare_step
from .spec_adapter import LearnConfig, adapt

CHECKPOINT_FORMAT = "gen2_learn_v1"
#: (F2, X4a-07·01·04) 이 모듈이 만드는 학습 정책 행에만 더하는 키. eval_suite 기준선 행에는 아직 없다(X4b 뒤 요청:
#: 기준선 행은 trainable_params=0, actor_params=0, params_scope="none", train_budget=None, run_manifest_sha256=평가 manifest).
EXTRA_ROW_KEYS = ("trainable_params", "actor_params", "params_scope", "train_budget", "run_manifest_sha256")
#: [F4] 평가 조건 전용 해시의 행 키(``eval_suite.EVAL_CONDITION_KEY``와 같다). 기존 키 집합(``EXTRA_ROW_KEYS``)은 바꾸지 않는다.
EVAL_CONDITION_KEY = "eval_condition_sha256"
#: [F5] 평가 조건 해시 방식 키(X5-02)와 manifest 검증 상태 키(X5-01). ``experiment.manifest``와 같은 이름(시험으로 대조).
EVAL_CONDITION_SCHEME_KEY = "eval_condition_scheme"
MANIFEST_STATUS_KEY = "manifest_status"
ALLOW_MISMATCH_ENV = "MA_SLAM_GEN3_ALLOW_MANIFEST_MISMATCH"


class EvaluationSetError(ValueError):
    """평가 공급기(factory)가 요청한 집합·목적·지도 스위트와 맞지 않을 때(X4a-03)."""


# ---------------------------------------------------------------------------------------------------- checkpoints
def checkpoint_payload(*, policy, bundle: MethodBundle, cfg: LearnConfig, update: int, training_seed: int,
                       env_shape: Dict[str, Any], selection: Optional[Dict[str, Any]] = None,
                       capacity: Optional[Dict[str, Any]] = None, kind: str = "last",
                       extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """``extra``(I1): 기록용 추가 항목(``init``: 초기 가중치 출처, ``stages``: 단계 실행 기록). None 값은 넣지 않는다."""
    config = policy.config() if hasattr(policy, "config") else {}
    out = {"format": CHECKPOINT_FORMAT, "kind": kind, "model_state_dict": policy.state_dict(),
            "policy": {"class": type(policy).__name__, "name": bundle.policy_name, "config": state_io.serialize(config)},
            "spec_json": json.dumps(cfg.raw, sort_keys=True, ensure_ascii=False, default=str),
            "spec_sha256": cfg.spec_sha256(), "p_spec_sha256": cfg.p_spec_sha256(),
            "bundle": state_io.serialize(bundle.summary()),
            "module_states": state_io.serialize(bundle.module_states()), "update": int(update),
            "training_seed": int(training_seed), "env": state_io.serialize(env_shape),
            "selection": state_io.serialize(selection or {}), "capacity": state_io.serialize(capacity or {})}
    for key, value in (extra or {}).items():
        if value is not None:
            out[key] = state_io.serialize(value)
    return out


def load_policy_checkpoint(path, *, registry=None, device="cpu"):
    """체크포인트 -> (정책, 조립, LearnConfig, 원본 사전). 모듈 상태까지 되돌린다."""
    path = Path(path).resolve(strict=True)
    payload = state_io.load(path)
    if not isinstance(payload, dict) or payload.get("format") != CHECKPOINT_FORMAT:
        raise ValueError(f"{path} is not a gen3 learner checkpoint ({CHECKPOINT_FORMAT})")
    cfg = adapt(json.loads(payload["spec_json"]), device_probe=False)
    bundle = assemble(cfg.method, registry, context=context_of(cfg), info_structure=cfg.link["info_structure"])
    env = state_io.deserialize(payload["env"])
    policy = build_policy(bundle, map_width=env["map_width"], map_height=env["map_height"],
                          hidden_dim=int(cfg.ppo["hidden_dim"]), env_aux_dim=env["env_aux_dim"])
    policy.load_state_dict(payload["model_state_dict"])
    policy.to(device).eval()
    bundle.load_module_states(state_io.deserialize(payload["module_states"]))
    return policy, bundle, cfg, payload


def needs_teacher_at_inference(bundle: MethodBundle, policy=None) -> Dict[str, Any]:
    """실행(평가) 때 비학습 계획기 출력이 필요한가. 모듈·정책 객체의 메타데이터 ``needs_teacher_at_inference``
    (M2a ``HeuristicGuidanceChannels``와 M2b ``ResidualLogitPolicy``는 참, M2c ``BCAuxLoss``는 거짓: 손실은 실행 때 쓰지 않음)를
    읽는다. 표지가 없는 모듈은 거짓으로 본다. 정보 등급(``bundle.info_class``)과 따로 보고한다."""
    objs = [m for slot, m in bundle.all_modules() if slot != "losses" and slot != "training_distribution"]
    if bundle.critic is not None:
        objs = [m for m in objs if m is not bundle.critic]      # critic은 평가에서 부르지 않는다
    if policy is not None:
        objs.append(policy)
    needing = [getattr(o, "name", type(o).__name__) for o in objs if getattr(o, "needs_teacher_at_inference", False)]
    return {"needs_teacher_at_inference": bool(needing), "teacher_at_inference_modules": needing}


def arm_spec_sha256_of(payload: Optional[Dict[str, Any]], cfg: LearnConfig) -> Optional[str]:
    """결과 행의 ``spec_sha256``: 단계 실행이면 원래 arm 해시(``stages.arm_spec_sha256``), 아니면 설정층 해시."""
    if payload:
        stages = state_io.deserialize(payload.get("stages")) if payload.get("stages") is not None else {}
        m2c = state_io.deserialize(payload.get("m2c")) if payload.get("m2c") is not None else {}
        for src in (stages, m2c):
            if isinstance(src, dict) and src.get("arm_spec_sha256"):
                return str(src["arm_spec_sha256"])
        if payload.get("p_spec_sha256"):
            return str(payload["p_spec_sha256"])
    return cfg.p_spec_sha256()


def train_budget_of(cfg: LearnConfig, payload: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """결과 행의 학습 예산 요약(X4a-01: 결과표에서 예산 종류를 구분). E1 체크포인트(``kind="e1_bc"``)는 ``bc_only``."""
    plan = None
    if payload and payload.get("budget_plan") is not None:
        plan = state_io.deserialize(payload["budget_plan"])
    if plan is None:
        try:
            plan = cfg.budget_plan()
        except Exception:  # noqa: BLE001 - 예산이 없는 spec(스모크 밖)도 평가는 할 수 있다
            return None
    if payload and payload.get("kind") == "e1_bc":
        bc = int(plan.get("bc_env_decisions") or 0)
        return {"budget_kind": "bc_only", "budget_accounting": plan.get("budget_accounting"), "bc_env_decisions": bc,
                "ppo_env_decisions": 0, "total_env_decisions": bc, "checkpoint_update": 0}
    return {"budget_kind": plan.get("budget_kind"), "budget_accounting": plan.get("budget_accounting"),
            "bc_env_decisions": plan.get("bc_env_decisions"), "ppo_env_decisions": plan.get("ppo_env_decisions"),
            "total_env_decisions": plan.get("total_env_decisions"),
            "checkpoint_update": None if not payload else payload.get("update")}


def row_metadata(policy, bundle: MethodBundle, cfg: LearnConfig, *, payload: Optional[Dict[str, Any]] = None,
                 decoder: Optional[str] = None, temperature: Optional[float] = None,
                 training_seed: Optional[int] = None, run_manifest_sha256: Optional[str] = None) -> Dict[str, Any]:
    """결과 행의 arm 메타데이터(``eval_suite.ROW_META_KEYS``에서 ``per_decision_inference_ms``를 뺀 것; 그 값은 에피소드에서 잰다)
    와 ``EXTRA_ROW_KEYS``(X4a-07: ``params``는 ``trainable_params``와 같은 값, 학습 때 갱신되는 actor + 학습용 critic 전체.
    실행 정책 크기는 ``actor_params``, 범위 표지는 ``params_scope``)."""
    from .capacity import param_scopes
    from .policies import count_trainable
    decoder = decoder or cfg.eval["decoder"]
    temperature = temperature if temperature is not None else cfg.eval.get("temperature")
    scopes = param_scopes(policy)
    return {"method_name": cfg.method.get("name"), "spec_sha256": arm_spec_sha256_of(payload, cfg),
            "info_class": bundle.info_class,
            "needs_teacher_at_inference": needs_teacher_at_inference(bundle, policy)["needs_teacher_at_inference"],
            "decoder": decoder if decoder == "argmax" else f"{decoder} T={temperature}",
            "params": count_trainable(policy), "training_seed": training_seed,
            "trainable_params": scopes["trainable_params"], "actor_params": scopes["actor_params"],
            "params_scope": scopes["params_scope"], "train_budget": train_budget_of(cfg, payload),
            "run_manifest_sha256": run_manifest_sha256}


def isolated_bundle(bundle: MethodBundle) -> MethodBundle:
    """평가용 조립 사본: 모듈 객체(관측, critic, 코덱, 손실, 수정기, 분포)를 깊은 복사한다. 학습 롤아웃의 모듈 상태와
    통계 계수기는 평가의 영향을 받지 않는다. 정책 팩토리(클래스)와 이름표는 공유한다."""
    import copy
    memo = {id(bundle.policy_factory): bundle.policy_factory}
    return copy.deepcopy(bundle, memo)


def context_of(cfg: LearnConfig) -> Dict[str, Any]:
    return {"method": cfg.method, "link": cfg.link, "team": cfg.team, "train": cfg.train, "eval": cfg.eval,
            "learn": cfg.learn, "course": cfg.course}


# ---------------------------------------------------------------------------------------------------- acting
class PolicyActor:
    """평가용 행동기: ``(env, obs, info) -> 환경 평면 칸 [A]``. critic 입력을 만들지 않는다."""

    def __init__(self, policy, bundle: MethodBundle, *, decoder: str = "argmax", temperature: Optional[float] = None,
                 device="cpu", meter=None) -> None:
        if decoder not in ("argmax", "sample"):
            raise ValueError("decoder must be argmax or sample")
        if decoder == "sample" and not (temperature and temperature > 0):
            raise ValueError("decoder=sample needs a positive temperature")
        self.policy, self.bundle, self.layout = policy, bundle, batch_layout(bundle)
        self.decoder, self.temperature, self.device, self.meter = decoder, temperature, device, meter
        self.stats: Dict[str, float] = {}
        self.module_rng = np.random.default_rng(0)
        self.generator = torch.Generator(device="cpu")
        self._step = 0
        self.critic_builds = 0

    def _new_episode(self, env, obs, info) -> None:
        link_seed = int(info.get("gen2", {}).get("link_seed", 0))
        self.module_rng = np.random.default_rng([link_seed, 7])
        self.generator.manual_seed(link_seed % (2 ** 63 - 1))
        self._step = 0
        ctx = self._ctx(env, obs, info)
        for _slot, module in self.bundle.all_modules():
            reset = getattr(module, "reset", None)
            if callable(reset):
                reset(ctx)

    def _ctx(self, env, obs, info) -> StepContext:
        return StepContext(env=env, obs=obs, mask=np.asarray(info["action_mask"], dtype=bool), aux=info.get("aux"),
                           info=info, rng=self.module_rng, agent_active=np.asarray(info.get("agent_active"), dtype=bool)
                           if info.get("agent_active") is not None else None, step=self._step, training=False,
                           meter=self.meter)

    def __call__(self, env, obs, info) -> np.ndarray:
        if int(getattr(env, "step_count", 0)) == 0:
            self._new_episode(env, obs, info)
        ctx = self._ctx(env, obs, info)
        arrays = prepare_step(self.bundle, ctx, include_critic=False, stats=self.stats, meter=self.meter)
        if any(self.layout.is_critic_key(k) for k in arrays):
            raise RuntimeError("critic inputs leaked into the evaluation path")
        batch = self.layout.step_batch(arrays, self.device, model=self.policy, include_critic=False)
        with torch.no_grad():
            logits = self.policy.actor_logits(batch)
            if self.decoder == "argmax":
                actions = torch.argmax(logits, dim=-1)
            else:
                probs = torch.softmax(logits / float(self.temperature), dim=-1)
                actions = torch.multinomial(probs, 1, True, generator=self.generator).squeeze(-1)
        self._step += 1
        return np.asarray(self.bundle.codec.decode(actions.cpu().numpy().astype(np.int64), ctx), dtype=np.int64)


# ---------------------------------------------------------------------------------------------------- eval_suite hooks
def harness_setup(path: str, *, registry=None) -> Dict[str, Any]:
    """``eval_suite.policy_setup``의 ``gen2:<경로>`` 분기. 환경 인자는 학습 때와 같은 함수(``harness_setup_env``)에서 온다."""
    import os

    policy, bundle, cfg, payload = load_policy_checkpoint(path, registry=registry)
    p = Path(path).resolve(strict=True)
    # F2(X4a-04): 저장된 학습 manifest와 지금 해석한 지도 내용·링크 조건·소스를 대조한다. eval_suite가 인자를 넘길 수 없어
    # 거부를 끄는 손잡이는 환경변수 MA_SLAM_GEN3_ALLOW_MANIFEST_MISMATCH=1(eval_suite --allow-manifest-mismatch가 켠다).
    # F5(X5-01): manifest가 없거나 비었거나 필수 항목이 빠져도 기본 거부. 허용하면 manifest_status가 결과 행에 남는다.
    chk = checkpoint_manifest_status(payload, cfg, allow_mismatch=os.environ.get(ALLOW_MISMATCH_ENV) == "1",
                                     what="eval_suite gen3 checkpoint")
    saved = chk["saved"]
    mismatch = chk["mismatch"]
    setup_env = harness_setup_env(cfg)
    env = dict(setup_env["env"])
    shape = state_io.deserialize(payload["env"])
    env.update(local_window=int(shape["local_window"]), knn_k=int(shape.get("knn_k", 8)), aux_obs=True,
               neighbor_obs="knn")
    meta = {"kind": "gen2_checkpoint", "path": str(p), "sha256": load_eval_suite().sha256_file(p),
            "read": cfg.eval["decoder"] + ("" if cfg.eval["decoder"] == "argmax" else f" T={cfg.eval['temperature']}"),
            "training_seed": int(payload["training_seed"]), "update": int(payload["update"]),
            "checkpoint_kind": payload.get("kind"), "spec_sha256": payload["spec_sha256"],
            "method": cfg.method.get("name"), "info_class": bundle.info_class,
            "bundle": state_io.deserialize(payload["bundle"]), "trained_n_robots": int(cfg.n_robots),
            "trained_spawn_mode": cfg.team["spawn_mode"],
            "run_manifest_sha256": (saved or {}).get("manifest_sha256") if isinstance(saved, dict) else None,
            "run_manifest_mismatch": mismatch or None, MANIFEST_STATUS_KEY: chk["manifest_status"],
            "run_manifest_missing": chk["missing"] or None, "run_manifest_source_scheme": chk["source_scheme"]}
    rmeta = row_metadata(policy, bundle, cfg, payload=payload, training_seed=int(payload["training_seed"]))
    return {"name": "gen2", "meta": meta, "env": env, "metres": dict(setup_env["metres"]),
            "training_seed": int(payload["training_seed"]), "policy": policy, "bundle": bundle, "cfg": cfg,
            "row_meta": rmeta, MANIFEST_STATUS_KEY: chk["manifest_status"]}


def checkpoint_manifest_status(payload: Dict[str, Any], cfg: LearnConfig, *, allow_mismatch: bool,
                               what: str) -> Dict[str, Any]:
    """[F5 X5-01] 체크포인트에 저장된 학습 manifest를 지금 해석한 학습 manifest와 대조한다(``experiment.manifest.
    verify_manifest_status``). 부재·빈 사전·부분 누락·불일치는 기본 ``ManifestMismatchError``. 허용하면 ``manifest_status``
    (``missing``/``partial``/``mismatch_allowed``)와 차이를 돌려준다. ``load_policy_checkpoint``는 순수 적재기라 이 검사를
    하지 않는다: 평가 경로(``harness_setup``, ``evaluate_policy(checkpoint=...)``)가 이 함수를 부른다."""
    from sim2d_gen3.experiment.manifest import run_manifest as _run_manifest
    from sim2d_gen3.experiment.manifest import verify_manifest_status
    raw = payload.get("run_manifest")
    saved = state_io.deserialize(raw) if raw is not None else None
    out = verify_manifest_status(saved, _run_manifest(cfg, purpose="train"), allow_mismatch=allow_mismatch, what=what)
    if out["status"] == "missing":
        mismatch = ["no_saved_manifest"]
    elif out["status"] == "partial":
        mismatch = [f"partial_manifest:{m}" for m in out["missing"]]
    else:
        mismatch = list(out["diff"])
    return {"saved": saved, "mismatch": mismatch, "manifest_status": out["manifest_status"],
            "missing": list(out["missing"]), "source_scheme": out["source_scheme"]}


def harness_runtime(setup: Dict[str, Any], env) -> Callable:
    cfg: LearnConfig = setup["cfg"]
    env.reselect_fn = None
    return PolicyActor(setup["policy"], setup["bundle"], decoder=cfg.eval["decoder"],
                       temperature=cfg.eval.get("temperature"))


# ---------------------------------------------------------------------------------------------------- rows
def make_row(h, *, label: str, policy_name: str, rules: str, profile: str, protocol: str, split: str, env,
             map_id: str, metadata: Dict[str, Any], seed: int, horizon: int, training_seed: Optional[int],
             result: Dict[str, Any], policy_meta: Dict[str, Any], unlock, suite_kind: str,
             arm_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """eval_suite ``run``이 만드는 행과 같은 키(``ROW_KEYS``)와 arm 메타데이터(``ROW_META_KEYS``, I1)."""
    row = {"schema": h.SCHEMA, "condition": label, "policy": policy_name, "rules": rules, "link_profile": profile,
           "protocol": protocol, "information_structure": env.information_structure, "split": split,
           "role": {"split": split, "purpose": h.ROLE_PURPOSE[split]}, "map_id": map_id,
           "map_family": metadata.get("family"), "map_sha256": metadata.get("sha256") or metadata.get("prepared_sha256"),
           "seed": int(seed), "training_seed": training_seed, "num_agents": int(env.num_agents),
           "horizon": int(horizon), **result,
           "env": {"lidar_radius": int(env.lidar_radius), "max_travel_per_decision": int(env.max_travel_per_decision),
                   "local_window": int(env.local_window), "aux_obs": bool(env.aux_obs),
                   "target_coverage": float(env.target_coverage), "suite_kind": suite_kind,
                   "harness_sha256": h.sha256_file(Path(h.__file__)), "spawn_mode": str(env.spawn_mode)},
           "policy_meta": policy_meta, "unlock": unlock}
    if arm_meta is not None:
        row.update(h.row_meta({"row_meta": arm_meta, "training_seed": training_seed}, result))
        row.update({k: arm_meta.get(k) for k in EXTRA_ROW_KEYS})     # F2: 학습 정책 행에만(기준선 행은 X4b 뒤 요청)
    missing = [k for k in h.ROW_KEYS if k not in row]
    if missing:
        raise RuntimeError(f"row is missing eval_suite keys {missing}")
    return h._jsonable(row)


def check_eval_factory(factory, *, cfg: LearnConfig, split: str, horizon: int,
                       unlock_record: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """외부에서 받은 평가 공급기 검사(X4a-03). 돌려주는 값은 다시 검증한 동결 기록(보류 집합이 아니면 None).

    * ``factory.split``과 ``factory.suite.split``이 요청 ``split``과 같아야 한다.
    * ``factory.purpose``가 ``select``(요청 집합이 ``course.select_set``일 때만) 또는 ``eval``이어야 한다(학습 공급기 거부).
      보류 집합(``test_*``)은 ``eval``만.
    * 지도 스위트: 공급기 스위트 위치가 ``cfg.suite_dir``와 같거나, 다르면 두 위치의 카탈로그 내용 해시가 같아야 한다.
    * ``factory.ids``는 그 집합의 지도여야 한다. 지평은 평가 지평과 같아야 한다.
    * **동결 검사**: 공급기 유무와 무관하게 실제 ``split``에 ``eval_suite.require_unlock``을 적용한다. 공급기가 이미 연
      동결 기록이 있으면 그 기록 파일을 다시 검증하고, 호출자가 준 ``unlock_record``와 같은 파일인지 대조한다."""
    from sim2d_gen3.experiment.manifest import suite_identity
    from .spec_adapter import is_held_out
    h = load_eval_suite()
    missing = [a for a in ("split", "purpose", "suite", "ids", "horizon") if not hasattr(factory, a)]
    if missing:
        raise EvaluationSetError(f"평가 공급기에 {missing} 속성이 없다. learn.env_factory.EnvFactory를 넘긴다.")
    if str(factory.split) != str(split):
        raise EvaluationSetError(f"평가 공급기의 집합 {factory.split!r}이 요청 집합 {split!r}과 다르다. 요청 집합으로 만든 "
                                 f"EnvFactory(cfg, {split!r}, 'eval', ...)를 넘긴다.")
    suite_split = getattr(factory.suite, "split", None)
    if suite_split is not None and str(suite_split) != str(split):
        raise EvaluationSetError(f"평가 공급기의 지도 스위트가 집합 {suite_split!r}을 열었다(요청 {split!r}).")
    if factory.purpose not in ("select", "eval"):
        raise EvaluationSetError(f"목적이 {factory.purpose!r}인 공급기로는 평가하지 않는다(select 또는 eval).")
    if factory.purpose == "select" and split != cfg.course["select_set"]:
        raise EvaluationSetError(f"선택 공급기는 course.select_set({cfg.course['select_set']!r})에서만 쓴다(요청 {split!r}).")
    if is_held_out(split) and factory.purpose != "eval":
        raise EvaluationSetError(f"보류 집합 {split!r}은 목적 'eval' 공급기로만 평가한다.")
    if int(factory.horizon) != int(horizon):
        raise ValueError("factory horizon differs from the evaluation horizon")
    root = getattr(factory.suite, "root", None)
    if root is None:
        raise EvaluationSetError("평가 공급기의 지도 스위트 위치(suite.root)를 알 수 없다.")
    if Path(root).resolve() != Path(cfg.suite_dir).resolve():
        a = suite_identity(Path(root), [split])
        b = suite_identity(Path(cfg.suite_dir), [split])
        if a != b:
            raise EvaluationSetError(f"평가 공급기의 지도 스위트({root})가 설정의 스위트({cfg.suite_dir})와 내용이 다르다.")
    known = getattr(factory.suite, "ids", None)
    if known is not None:
        stray = sorted(set(factory.ids) - set(known))
        if stray:
            raise EvaluationSetError(f"평가 공급기의 지도 {stray[:3]}가 집합 {split!r}에 없다.")
    given = getattr(factory, "unlock", None)
    if given:
        record = given.get("record") if isinstance(given, dict) else None
        if unlock_record is not None and record is not None and \
                Path(unlock_record).resolve() != Path(record).resolve():
            raise EvaluationSetError(f"평가 공급기를 연 동결 기록({record})과 요청한 동결 기록({unlock_record})이 다르다.")
        unlock = h.require_unlock(split, record or unlock_record)
        if isinstance(given, dict) and unlock is not None and \
                given.get("record_sha256") not in (None, unlock["record_sha256"]):
            raise EvaluationSetError("평가 공급기를 연 뒤 동결 기록 파일 내용이 바뀌었다(record_sha256 불일치).")
        return unlock
    return h.require_unlock(split, unlock_record)


def evaluate_policy(policy=None, bundle: Optional[MethodBundle] = None, *, cfg: Optional[LearnConfig] = None,
                    checkpoint: Optional[str] = None, split: Optional[str] = None,
                    condition: Any = None, seeds: Optional[Sequence[int]] = None, max_maps: Optional[int] = None,
                    horizon: Optional[int] = None, decoder: Optional[str] = None, temperature: Optional[float] = None,
                    unlock_record: Optional[str] = None, out: Optional[str] = None, factory: Optional[EnvFactory] = None,
                    training_seed: Optional[int] = None, label: str = "gen2", registry=None,
                    meter=None, run_manifest: Optional[Dict[str, Any]] = None,
                    allow_manifest_mismatch: bool = False) -> List[Dict[str, Any]]:
    """정책을 (지도 x 시드) 에피소드로 평가하고 eval_suite 형식의 행 목록을 돌려준다.

    ``condition``: ``None``(학습 첫 프로필·규약), ``(프로필, 규약)`` 튜플, 또는 ``experiment.levels``의 조건 이름.
    ``split``: 기본 ``course.select_set``. 보류 집합은 ``unlock_record``(FROZEN)가 필요하다.
    ``out``: 주면 JSONL로 쓴다(이미 있으면 거부, eval_suite와 같은 규칙).
    ``factory``(F2, X4a-03): 주면 :func:`check_eval_factory`로 요청 집합·목적·스위트·동결 기록과 대조한다. 보류 집합 동결
    검사는 공급기 유무와 무관하게 한다.
    ``run_manifest``(X4a-04): 학습 중 선택 평가가 넘기는 학습 manifest(``policy_meta.train_run_manifest_sha256``). 체크포인트
    평가는 저장된 학습 manifest와 지금 해석한 manifest(지도 내용·링크 조건·소스)를 대조하고, 다르면 오류
    (``allow_manifest_mismatch``면 통과, ``policy_meta.run_manifest_mismatch``에 차이 기록). 행의 ``run_manifest_sha256``은
    이 평가의 manifest(평가 집합, 이름으로 준 평가 조건)다. [F5 X5-01] 저장된 manifest가 없거나 비었거나 필수 항목이 빠져도
    기본 거부하고, ``allow_manifest_mismatch``로 허용하면 모든 행의 ``manifest_status``가 ``missing``/``partial``/
    ``mismatch_allowed``다(정상 ``ok``, 메모리 안 정책은 ``not_applicable``). 행의 ``eval_condition_scheme``은 평가 조건 해시
    방식(X5-02)이다.
    """
    from sim2d_gen3.experiment.manifest import run_manifest as _run_manifest
    payload = None
    if checkpoint is not None:
        policy, bundle, cfg, payload = load_policy_checkpoint(checkpoint, registry=registry)
        training_seed = int(payload["training_seed"]) if training_seed is None else training_seed
        policy_meta = {"kind": "gen2_checkpoint", "path": str(Path(checkpoint).resolve()), "update": payload["update"]}
    else:
        if policy is None or bundle is None or cfg is None:
            raise ValueError("give checkpoint=... or policy, bundle and cfg")
        policy_meta = {"kind": "gen2_in_memory"}
        # (I1 수정) 학습 중 선택 평가가 학습 조립의 모듈 객체를 그대로 쓰면, 평가 에피소드의 reset·build가 학습 롤아웃의
        # 에피소드 상태(예: M7b의 전송 장부 위치)를 덮어 학습이 이어질 때 어긋난다(4대 3업데이트 스모크에서 확인). 평가는
        # 모듈의 사본으로 한다. 정책 가중치는 공유한다(평가는 바꾸지 않는다).
        bundle = isolated_bundle(bundle)
    h = load_eval_suite()
    split = split or cfg.course["select_set"]
    horizon = int(horizon or cfg.eval["horizon"])
    decoder = decoder or cfg.eval["decoder"]
    temperature = temperature if temperature is not None else cfg.eval.get("temperature")
    profile, protocol, encoding = _condition(cfg, condition)
    if seeds is None:
        base = int(cfg.eval["eval_seed_base"])
        seeds = list(range(base, base + int(cfg.eval["seeds_per_map"])))
    own_factory = factory is None
    if own_factory:
        factory = EnvFactory(cfg, split, "eval", max_maps=max_maps, unlock_record=unlock_record, horizon=horizon)
        unlock = factory.unlock
    else:
        unlock = check_eval_factory(factory, cfg=cfg, split=split, horizon=horizon, unlock_record=unlock_record)
    cond_names = [str(condition)] if isinstance(condition, str) else []
    eval_manifest = _run_manifest(cfg, purpose="eval", sets=[split], conditions=cond_names,
                                  include_held_out=unlock is not None)
    manifest_status = "not_applicable"                 # [F5] 메모리 안 정책(학습 중 선택 평가)은 대조할 저장본이 없다
    if payload is not None:
        try:
            chk = checkpoint_manifest_status(payload, cfg, allow_mismatch=allow_manifest_mismatch, what="evaluate")
        except BaseException:
            if own_factory:
                factory.close()
            raise
        manifest_status = chk["manifest_status"]
        if chk["mismatch"]:
            policy_meta["run_manifest_mismatch"] = chk["mismatch"]
        policy_meta[MANIFEST_STATUS_KEY] = manifest_status
    if run_manifest is not None:
        policy_meta["train_run_manifest_sha256"] = run_manifest.get("manifest_sha256")
    out_path = Path(out).resolve() if out else None
    if out_path is not None:
        if out_path.exists():
            raise FileExistsError(f"{out_path} exists; results are never appended to an earlier run")
        out_path.parent.mkdir(parents=True, exist_ok=True)
    from .env_factory import protocol_config
    proto_cfg = protocol_config(protocol, encoding, profile=profile)     # legacy 프로필이면 ACK 10초(F1 요청 1)
    policy_meta.update(decoder=decoder, temperature=temperature, info_class=bundle.info_class,
                       method=cfg.method.get("name"))
    arm_meta = row_metadata(policy, bundle, cfg, payload=payload, decoder=decoder, temperature=temperature,
                            training_seed=training_seed, run_manifest_sha256=eval_manifest["manifest_sha256"])
    was_training = policy.training
    policy.eval()
    actor = PolicyActor(policy, bundle, decoder=decoder, temperature=temperature,
                        device=next(policy.parameters()).device, meter=meter)
    rows: List[Dict[str, Any]] = []
    _records = getattr(factory.suite, "records", None) or {}
    eval_maps = {str(i): _records.get(i) or {} for i in factory.ids}     # [F4] 실제로 쓴 지도(평가 조건 해시)
    try:
        for map_id in factory.ids:
            env = factory.env(map_id)
            env.reselect_fn = None
            meta = getattr(env, "gen3_map_metadata", {})
            for seed in seeds:
                options = {"gen2": {"link_profile": profile, "protocol": proto_cfg, "map_drop_prob": 0.0}}
                result = _run_episode(h, env, actor, seed=int(seed), horizon=horizon, options=options)
                row = make_row(h, label=f"{label}|off|{profile}|{protocol}", policy_name=label, rules="off",
                               profile=profile, protocol=protocol, split=split, env=env, map_id=map_id, metadata=meta,
                               seed=int(seed), horizon=horizon, training_seed=training_seed, result=result,
                               policy_meta=dict(policy_meta), unlock=unlock, suite_kind=factory.suite.kind,
                               arm_meta=arm_meta)
                # [F4] 평가 조건 전용 해시: eval_suite 기준선 행과 같은 함수(eval_suite.eval_condition_of). 학습 링크 분포·
                # 모델 구조·학습 시드는 넣지 않으므로 같은 평가 조건이면 기준선 행과 같은 값이다(run_manifest_sha256과 다름).
                row[EVAL_CONDITION_KEY] = h.eval_condition_of(
                    split=split, maps=eval_maps, profile=profile, protocol=protocol, encoding=encoding,
                    info_structure=getattr(env, "information_structure", None), conditions=row.get("conditions"))
                if row[EVAL_CONDITION_KEY] is not None:               # [F5 X5-02] 해시 방식(없는 옛 행과 구별)
                    row[EVAL_CONDITION_SCHEME_KEY] = h.EVAL_CONDITION_SCHEME
                row[MANIFEST_STATUS_KEY] = manifest_status            # [F5 X5-01]
                rows.append(row)
                if out_path is not None:
                    with out_path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    finally:
        if was_training:
            policy.train()
        if own_factory:
            factory.close()
    return rows


def _run_episode(h, env, actor, *, seed: int, horizon: int, options: Dict[str, Any]) -> Dict[str, Any]:
    """eval_suite ``run_episode``에 에피소드 조건(링크 프로필·규약)을 얹는다: 첫 reset만 options로 감싼다."""
    original = env.reset

    def reset_with_options(seed=None, options_=None, **kw):
        return original(seed=seed, options=options)

    env.reset = reset_with_options
    try:
        return h.run_episode(env, actor, seed=seed, horizon=horizon)
    finally:
        del env.reset


def _condition(cfg: LearnConfig, condition: Any):
    if condition is None:
        return cfg.link["train_profiles"][0], cfg.link["train_protocols"][0], cfg.link["train_encoding"]
    if isinstance(condition, (tuple, list)):
        profile, protocol = condition[0], condition[1]
        encoding = condition[2] if len(condition) > 2 else cfg.link["train_encoding"]
        return profile, protocol, encoding
    from sim2d_gen3.experiment.levels import get_condition
    c = get_condition(str(condition), cfg.link.get("custom_conditions") or None)
    if c.info_structure != "I0":
        raise NotImplementedError("only I0 conditions can be evaluated")
    return c.profile, c.protocol, c.encoding


# ---------------------------------------------------------------------------------------------------- selection
def selection_score(rows: Sequence[Dict[str, Any]], rule: str, horizon: int) -> Dict[str, Any]:
    """선택 점수(낮을수록 좋음). ``best_val_d95_rmst``: D95의 RMST(지평 검열), 동률은 평균 최종 탐색률(높을수록).
    ``best_val_mean_d95``: 검열 행을 지평 값으로 둔 평균 D95(이 하네스에서는 RMST와 같은 값이 된다), 동률은 성공률.
    ``final_checkpoint``: 점수를 쓰지 않는다(마지막 체크포인트를 고른다)."""
    from sim2d_gen3.metrics import restricted_mean, success_rate
    d95 = [float(r["d95"]) for r in rows]
    cens = [bool(r["censored"]) for r in rows]
    cov = float(np.mean([float(r["coverage"]) for r in rows])) if rows else 0.0
    rmst = restricted_mean(d95, cens, horizon) if rows else float(horizon)
    succ = success_rate(cens) if rows else 0.0
    mean_d95 = float(np.mean(d95)) if rows else float(horizon)
    if rule == "best_val_d95_rmst":
        key = (rmst, -cov)
    elif rule == "best_val_mean_d95":
        key = (mean_d95, -succ)
    elif rule == "final_checkpoint":
        key = (0.0, 0.0)
    else:
        raise ValueError(f"unknown selection rule {rule!r}")
    return {"rule": rule, "key": list(key), "rmst_d95": rmst, "mean_d95": mean_d95, "success_rate": succ,
            "mean_coverage": cov, "episodes": len(rows), "censored_rate": float(np.mean(cens)) if cens else 0.0}


__all__ = ["evaluate_policy", "harness_setup", "harness_runtime", "load_policy_checkpoint", "checkpoint_payload",
           "PolicyActor", "selection_score", "make_row", "CHECKPOINT_FORMAT", "context_of", "row_metadata",
           "needs_teacher_at_inference", "arm_spec_sha256_of", "check_eval_factory", "EvaluationSetError",
           "train_budget_of", "EXTRA_ROW_KEYS", "EVAL_CONDITION_KEY", "EVAL_CONDITION_SCHEME_KEY", "MANIFEST_STATUS_KEY",
           "checkpoint_manifest_status"]
