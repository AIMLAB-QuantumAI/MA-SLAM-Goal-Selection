"""M2c 실행기: ``python -m sim2d_gen3.learn.modules.bc_runner --spec <spec.json> [--seed S] [--out-root DIR]``.

단계(``train.stages``로 고른다):

* ``["bc_pretrain"]``(프리셋 ``m2c_bc_only``, E1): 교사 롤아웃 -> 행동 복제 -> DAgger 반복(β 일정) -> ``e1_bc_last.pt``.
* ``["bc_pretrain", "ppo"]``(프리셋 ``m2c_bc_warmstart``, E2): 위 E1을 한 뒤 E1 가중치에서 PPO(+ ``bc_aux`` 감쇠 보조 손실)를
  이어 하고 ``e2_ppo_last.pt``(항상)와 ``e2_ppo_best.pt``(선택 규칙)를 남긴다. E1 체크포인트도 그대로 남는다.

**코어 경로 권장(I1, 2026-11-18).** 이제 코어 실행기 ``python -m sim2d_gen3.learn.run``이 ``train.stages``를 읽어
``bc_pretrain``이면 이 모듈로 E1만 만들고(``stages=["bc_pretrain"]``), ``ppo``가 있으면 그 E1 체크포인트를
``train.init_checkpoint``로 코어 학습기(재개, 잠금, 선택 규칙 모두 지원)에서 E2를 돈다. 이 파일 안의 E2 반복(재개 미지원)은
호환을 위해 남겨 두지만 새 실험은 코어 경로를 쓴다.

왜 따로 있나(역사): 코어 학습기(``trainer.py``)는 ``train.stages == ["ppo"]``만 받고 초기 가중치를 받는 손잡이가 없었다
(``spec_adapter.adapt``가 ``bc_pretrain``을 거부). 그래서 이 실행기가 코어 부품(``assemble``, ``EnvFactory``, ``Collector``,
``ppo_update``, ``evaluate_policy``, ``checkpoint_payload``)을 그대로 불러 두 단계를 잇는다. 체크포인트의 spec 사본은
``train.stages``만 ``["ppo"]``로 바꾼 것이며(평가기가 읽을 수 있게), 원래 단계와 E1/E2 표지는 ``payload["m2c"]``에 남는다.
그래서 ``eval_suite.py --policy gen2:<체크포인트>``로 평가되고, E1 체크포인트는 PPO 미세조정의 초기값 형식(같은
``model_state_dict``)이다.

출력(``trainer.py``와 같은 뿌리, 같은 이름 규칙)::

    <out_root>/logs/<이름>/train.log, bc_metrics.jsonl, capacity.json, status.json, run.lock, select/*.jsonl
    <out_root>/model/<이름>/spec.json(받은 원본), e1_bc_last.pt, [e2_ppo_last.pt, e2_ppo_best.pt]

예산(2026-11-19 F2, X4a-01): E1이 쓰는 환경 결정 수는 ``dagger_iterations x decisions_per_iteration``이며
``experiment.budget.effective_decisions``가 같은 값을 계산한다. 기본 ``train.budget_accounting="total_including_bc"``에서는 이 값이
총 예산(``train.total_decisions``)에 포함되어 E2의 PPO 몫이 그만큼 줄고(``run.run_stages``가 E2 파생 spec에
``learn.prior_stage_decisions``로 넘긴다), F2는 arm 사이 총 결정 수를 비교한다. ``capacity.json``의 ``budget``은 그 계획이다.

손잡이: ``method.module_args.bc_runner``(아래 ``RUNNER_DEFAULTS``, 모르는 키는 오류). 재개는 지원하지 않는다(중간에 멈추면
새 이름으로 다시 한다). HEADER 절제에서 행동 복제만으로는 개선이 없었다는 보고(card: HEADER 표 I, BC 661 대 ARiADNE 606)가
있어 E1과 E2의 D95를 따로 기록하는 것이 이 실행기의 설계 목적이다.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import torch  # noqa: E402

from sim2d_gen3.experiment.budget import BC_BUDGET_DEFAULTS, effective_decisions  # noqa: E402

#: 값, 근거. 모두 임의 선택(민감도 대상)이며 β 일정 형태만 card:Ross 2011.
RUNNER_DEFAULTS: Dict[str, Any] = {
    "dagger_iterations": BC_BUDGET_DEFAULTS["dagger_iterations"],              # 임의 선택(정본: experiment.budget)
    "decisions_per_iteration": BC_BUDGET_DEFAULTS["decisions_per_iteration"],  # 임의 선택(환경 결정 수)
    "beta_schedule": "indicator",    # card:Ross 2011 단순형 β_i = I(i=1)
    "beta_decay": 0.5,               # exponential/constant일 때. card:Ross 2011의 0.5^(i-1) 예
    "bc_epochs": 4,                  # 임의 선택(반복마다 누적 데이터 바퀴 수)
    "bc_minibatch": 512,             # 임의 선택(PPO 미니배치와 같은 값)
    "bc_lr": 3e-4,                   # 임의 선택(PPO 학습률 기본값과 같은 값)
    "max_grad_norm": 0.5,            # PPO 기본값과 같은 값
    "dataset_capacity": 30000,       # 임의 선택(로봇 행, obs float16 기준 33x33 창에서 약 330 MB)
    "policy_decoder": "argmax",      # DAgger에서 학습 정책이 행동하는 방식(평가 기본 디코더와 같게)
    "select_eval": True,             # E1 끝에 선택 집합에서 한 번 평가해 기록(선택에 쓰지 않음, E1은 마지막 체크포인트)
}
ALLOWED_STAGES = (["bc_pretrain"], ["bc_pretrain", "ppo"])
SALT_BC = 707


def runner_args(method: Mapping[str, Any]) -> Dict[str, Any]:
    """``method.module_options.bc_runner``(정식, I1) 위에 옛 이름 ``module_args.bc_runner``를 깐 값 + 기본값."""
    given: Dict[str, Any] = {}
    for key in ("module_args", "module_options"):
        given.update(dict(((method.get(key) or {}).get("bc_runner") or {})))
    unknown = sorted(set(given) - set(RUNNER_DEFAULTS))
    if unknown:
        raise ValueError(f"method.module_options.bc_runner has unknown keys {unknown}; allowed {sorted(RUNNER_DEFAULTS)}")
    out = dict(RUNNER_DEFAULTS)
    out.update(given)
    return out


def split_stages(spec: Mapping[str, Any]):
    """(원래 단계 목록, 코어용 spec 사본(``train.stages=["ppo"]``))."""
    raw = json.loads(json.dumps(spec, default=str))
    stages = list((raw.get("train") or {}).get("stages") or ["bc_pretrain"])
    if stages not in ALLOWED_STAGES:
        raise ValueError(f"bc_runner runs train.stages {ALLOWED_STAGES}, got {stages}")
    core = copy.deepcopy(raw)
    core.setdefault("train", {})["stages"] = ["ppo"]
    return stages, raw, core


def _jsonl(path: Path, row: Dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def _select_eval(policy, bundle, cfg, *, select_factory, seeds, horizon, seed, logs_dir, tag, manifest=None):
    from ..evaluate import evaluate_policy, selection_score
    rows = evaluate_policy(policy, bundle, cfg=cfg, split=cfg.course["select_set"], seeds=seeds, horizon=horizon,
                           factory=select_factory, training_seed=seed, label=f"gen3_select_{tag}",
                           run_manifest=manifest)
    select_dir = logs_dir / "select"
    select_dir.mkdir(exist_ok=True)
    (select_dir / f"{tag}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                             encoding="utf-8")
    score = selection_score(rows, cfg.train["selection_rule"], horizon)
    means = {k: float(np.mean([r[k] for r in rows])) for k in ("reward", "coverage", "steps", "d95")}
    return score, means


def run_bc(spec: Mapping[str, Any], *, seed: Optional[int] = None, out_root: Optional[str] = None,
           run_name: Optional[str] = None, device: Optional[str] = None, registry: Any = None,
           console: bool = True, stage_info: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """``stage_info``(I1, ``run.run_stages``가 넘김): 원래 arm의 단계·해시. E1 체크포인트 ``m2c``와 ``stages`` 항목에 남는다.
    주지 않으면 받은 spec 자체를 arm으로 본다(``arm_spec_sha256``은 설정층 해시, 계산할 수 없으면 None)."""
    from ..assembly import assemble, batch_layout, build_policy
    from ..capacity import CapacityMeter, parameter_record, write_capacity
    from ..env_factory import EnvFactory
    from ..evaluate import checkpoint_payload, context_of
    from ..ppo import compute_gae_buffer, ppo_update
    from ..rollout import SALT_PPO, Collector, DefaultTrainingDistribution, collect_module_stats, torch_generator
    from ..spec_adapter import SpecAdapterError, adapt, ppo_hyper
    from ..state_io import atomic_save
    from ..trainer import RunLock, _close_logger, _logger, _write_json, default_out_root
    from .m2_guidance import (BCAuxLoss, DAggerCollector, DAggerDataset, behavior_cloning_epoch, beta_schedule,
                              teacher_requirements)
    from .r1_teacher import TEACHER_NAME, R1Teacher

    stages, raw, core = split_stages(spec)
    cfg = adapt(core)
    # F2(X4a-01): 원래 단계로 계산한 실제 예산(BC 포함 총 결정 수, PPO 몫). BC가 총 예산을 다 쓰면 여기서 오류.
    plan = effective_decisions(cfg.budget_inputs(), stages=stages)
    from sim2d_gen3.experiment.manifest import run_manifest
    manifest = run_manifest(cfg, purpose="train")      # F2(X4a-04): 실행 정체성(지도 내용·링크 조건·소스 해시)
    if cfg.method.get("teacher") != TEACHER_NAME:
        raise SpecAdapterError(f"bc_runner supports method.teacher={TEACHER_NAME!r}, got {cfg.method.get('teacher')!r}")
    args = runner_args(cfg.method)
    seeds = [int(s) for s in cfg.train["seeds"]]
    seed = seeds[0] if seed is None else int(seed)
    if seed not in seeds:
        raise SpecAdapterError(f"seed {seed} is not in train.seeds {seeds} (F1)")
    root = Path(out_root).expanduser().resolve() if out_root else default_out_root()
    name = run_name or cfg.run_name(datetime.now().strftime("%Y%m%d_%H%M%S"), seed)
    logs_dir, model_dir = root / "logs" / name, root / "model" / name
    logs_dir.mkdir(parents=True, exist_ok=True)
    if (logs_dir / "bc_metrics.jsonl").exists():
        raise FileExistsError(f"{name} already has a bc run; bc_runner does not resume, use a new name")
    lock = RunLock(logs_dir / "run.lock", name)
    lock.acquire()
    status_path = logs_dir / "status.json"
    status: Dict[str, Any] = {"run_name": name, "state": "RUNNING", "pid": os.getpid(), "seed": seed,
                              "runner": "bc_runner", "stages": stages,
                              "started_at": datetime.now().isoformat(timespec="seconds")}
    _write_json(status_path, status)
    logger = _logger("bc." + name, logs_dir / "train.log", console)
    metrics = logs_dir / "bc_metrics.jsonl"
    try:
        import train as sealed_train
        model_dir.mkdir(parents=True, exist_ok=True)
        (model_dir / "spec.json").write_text(json.dumps(raw, indent=2, sort_keys=True, ensure_ascii=False),
                                             encoding="utf-8")
        _write_json(logs_dir / "run_manifest.json", manifest)
        if cfg.learn.get("torch_threads"):
            torch.set_num_threads(int(cfg.learn["torch_threads"]))
        dev = torch.device(device or cfg.device)
        bundle = assemble(cfg.method, registry, context=context_of(cfg), info_structure=cfg.link["info_structure"])
        layout = batch_layout(bundle)
        train_factory = EnvFactory(cfg, cfg.course["train_set"], "train")
        select_horizon = int(cfg.learn["select_horizon"] or cfg.eval["horizon"])
        select_max = cfg.learn["select_max_maps"] if cfg.learn["select_max_maps"] is not None else cfg.course.get("max_maps")
        select_factory = EnvFactory(cfg, cfg.course["select_set"], "select", max_maps=select_max, horizon=select_horizon)
        select_seeds = cfg.learn["select_seeds"]
        if select_seeds is None:
            base = int(cfg.eval["eval_seed_base"])
            select_seeds = list(range(base, base + int(cfg.eval["seeds_per_map"])))
        probe = train_factory.env(train_factory.ids[0])
        width, height = sealed_train.policy_input_size(probe)
        env_shape = {"map_width": int(width), "map_height": int(height), "env_aux_dim": int(probe.aux_dim),
                     "local_window": int(probe.local_window), "knn_k": int(probe.knn_k),
                     "action_width": int(probe.action_width), "n_robots": int(probe.num_agents),
                     **train_factory.realized[train_factory.ids[0]]}
        sealed_train.set_seed(seed)
        policy = build_policy(bundle, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                              env_aux_dim=probe.aux_dim).to(dev)
        params = parameter_record(policy, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                                  env_aux_dim=probe.aux_dim)
        requirements = teacher_requirements(bundle, policy)
        meter = CapacityMeter()
        base_dist = DefaultTrainingDistribution(train_factory.ids, cfg.link["train_profiles"],
                                                cfg.link["train_protocols"], cfg.link["train_encoding"])
        logger.info("=== bc_runner (M2c) stages=%s seed=%d device=%s ===", stages, seed, dev)
        logger.info("bundle=%s requirements=%s", json.dumps(bundle.summary(), ensure_ascii=False), requirements)
        logger.info("runner_args=%s", json.dumps(args))

        # ---------------------------------------------------------------- E1: teacher rollouts + BC + DAgger
        teacher = R1Teacher(next((m.distance_weight for m in bundle.losses if isinstance(m, BCAuxLoss)), 0.1))
        dataset = DAggerDataset(int(args["dataset_capacity"]))
        dagger = DAggerCollector(bundle=bundle, policy=policy, layout=layout, factory=train_factory,
                                 base_distribution=base_dist, seed=seed, device=dev, teacher=teacher,
                                 policy_decoder=str(args["policy_decoder"]), meter=meter)
        bc_opt = torch.optim.Adam(policy.parameters(), lr=float(args["bc_lr"]), eps=1e-5)
        bc_gen = torch_generator(seed, SALT_BC, device="cpu")
        env_decisions_bc = 0
        t_e1 = time.time()
        for it in range(int(args["dagger_iterations"])):
            beta = beta_schedule(str(args["beta_schedule"]), it, float(args["beta_decay"]))
            with meter.time("bc_collect"):
                col = dagger.collect(int(args["decisions_per_iteration"]), beta, dataset)
            env_decisions_bc += int(args["decisions_per_iteration"])
            if len(dataset) == 0:
                raise RuntimeError("DAgger collected no labelled rows (teacher labels outside the policy mask?)")
            arrays, labels = dataset.materialize()
            fit: Dict[str, float] = {}
            with meter.time("bc_fit"):
                for _ep in range(int(args["bc_epochs"])):
                    fit = behavior_cloning_epoch(policy, layout, arrays, labels, bc_opt, minibatch=int(args["bc_minibatch"]),
                                                 generator=bc_gen, device=dev, max_grad_norm=float(args["max_grad_norm"]))
            row = {"mode": "bc", "stage": "E1", "iteration": it, **col, **fit, "env_decisions_bc": env_decisions_bc,
                   "dataset_dropped": dataset.dropped, "info_class": bundle.info_class}
            _jsonl(metrics, row)
            logger.info("BC    | It %3d | beta %.2f | rows %6d | onpolicy_agree %.3f | bc_loss %.4f | bc_agree %.3f | "
                        "teacher_exec %.2f", it, beta, len(dataset), col["onpolicy_agree"], fit.get("bc_loss", 0.0),
                        fit.get("bc_agree", 0.0), col["teacher_exec_frac"])
        if stage_info is None:
            from ..run import arm_spec_sha256
            stage_info = {"arm_stages": stages, "arm_spec_sha256": arm_spec_sha256(raw), "stage": "E1"}
        if env_decisions_bc != plan["bc_env_decisions"]:
            raise RuntimeError(f"BC used {env_decisions_bc} decisions but the budget plan says {plan['bc_env_decisions']}")
        e1_info = {"stage": "E1", "stages_requested": stages, "budget_plan": plan, "runner": "sim2d_gen3.learn.modules.bc_runner",
                   "arm_spec_sha256": stage_info.get("arm_spec_sha256"), "arm_stages": stage_info.get("arm_stages"),
                   "runner_args": args, "env_decisions_bc": env_decisions_bc, "dataset_rows": len(dataset),
                   "dataset_added": dataset.added, "dataset_dropped": dataset.dropped,
                   "teacher": TEACHER_NAME, "teacher_requirements": requirements, "wall_seconds": time.time() - t_e1,
                   "selection": "final_checkpoint (E1 is not selected on the validation set)"}
        e1_path = model_dir / "e1_bc_last.pt"
        payload = checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=0, training_seed=seed,
                                     env_shape=env_shape, capacity=params, kind="e1_bc",
                                     extra={"stages": dict(stage_info), "run_manifest": manifest, "budget_plan": plan})
        payload["m2c"] = e1_info
        atomic_save(payload, e1_path)
        logger.info("E1 checkpoint: %s", e1_path)
        out: Dict[str, Any] = {"e1_checkpoint": str(e1_path), "env_decisions_bc": env_decisions_bc, "budget_plan": plan}
        if args["select_eval"]:
            score, means = _select_eval(policy, bundle, cfg, select_factory=select_factory, seeds=select_seeds,
                                        horizon=select_horizon, seed=seed, logs_dir=logs_dir, tag="e1_final",
                                        manifest=manifest)
            _jsonl(metrics, {"mode": "eval", "stage": "E1", "split": cfg.course["select_set"], **means,
                             "selection": score, "info_class": bundle.info_class})
            logger.info("Eval  | E1 | coverage %.3f | d95 %.1f | censored %.2f", means["coverage"], means["d95"],
                        score["censored_rate"])

        # ---------------------------------------------------------------- E2: PPO fine-tune from the E1 weights
        env_decisions_ppo = 0
        if "ppo" in stages:
            if plan["ppo_updates"] is None:
                raise SpecAdapterError("train.total_decisions가 비어 있다(처리량 측정 뒤 기록). 스모크라면 learn.total_updates를 준다.")
            total = int(plan["ppo_updates"])     # F2: BC 몫을 뺀 PPO 업데이트 수(코어 경로와 같은 함수)
            hp = ppo_hyper(cfg, total)
            for m in bundle.losses:
                if isinstance(m, BCAuxLoss):
                    m.total_updates = total      # 조립 때 context는 단계 정보가 없어 BC 몫을 빼지 못한다
            optimizer = torch.optim.Adam(policy.parameters(), lr=hp.lr, eps=1e-5)
            collector = Collector(bundle=bundle, policy=policy, layout=layout, factory=train_factory, device=dev,
                                  seed=seed, rollout_steps=cfg.rollout_steps, meter=meter, base_distribution=base_dist)
            ppo_gen = torch_generator(seed, SALT_PPO, device=dev.type)
            best: Dict[str, Any] = {"key": None, "update": None, "path": None}
            rule = cfg.train["selection_rule"]
            for update in range(1, total + 1):
                policy.train()
                buffer, last_values, last_active, roll = collector.collect()
                for m in bundle.losses:
                    hook = getattr(m, "on_rollout", None)
                    if callable(hook):
                        hook(buffer, update)
                    if isinstance(m, BCAuxLoss) and m.rollout_stats.get("teacher_seconds"):
                        meter.planner(f"{TEACHER_NAME}@{m.name}", m.rollout_stats["teacher_seconds"])
                advantages, returns = compute_gae_buffer(buffer, last_values, hp, dev, last_active=last_active)
                with meter.time("ppo_update"):
                    stats = ppo_update(policy, optimizer, buffer, advantages, returns, hp, dev, update, layout=layout,
                                       losses=bundle.losses, generator=ppo_gen)
                stats.update(collect_module_stats(bundle, policy))
                env_decisions_ppo += cfg.rollout_steps
                reward, cov = collector.recent()
                _jsonl(metrics, {"mode": "train", "stage": "E2", "update": update, "total_updates": total,
                                 "reward": reward, "coverage": cov, "env_decisions_ppo": env_decisions_ppo, **stats})
                logger.info("Train | E2 Upd %4d/%4d | epR %.2f | cov %.3f | pi %.4f | vf %.4f | ent %.3f | bc_w %s",
                            update, total, reward, cov, stats["policy_loss"], stats["value_loss"], stats["entropy"],
                            stats.get("loss.bc_aux.weight"))
                if update % int(cfg.train["eval_interval"]) == 0 or update == total:
                    score, means = _select_eval(policy, bundle, cfg, select_factory=select_factory, seeds=select_seeds,
                                                horizon=select_horizon, seed=seed, logs_dir=logs_dir,
                                                tag=f"e2_upd_{update:05d}", manifest=manifest)
                    _jsonl(metrics, {"mode": "eval", "stage": "E2", "update": update, **means, "selection": score})
                    if rule != "final_checkpoint" and (best["key"] is None or tuple(score["key"]) < tuple(best["key"])):
                        path = model_dir / "e2_ppo_best.pt"
                        p = checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=update, training_seed=seed,
                                               env_shape=env_shape, selection=score, capacity=params, kind="e2_ppo_best",
                                               extra={"run_manifest": manifest, "budget_plan": plan})
                        p["m2c"] = dict(e1_info, stage="E2", init_checkpoint=str(e1_path), updates=update)
                        atomic_save(p, path)
                        best = {"key": list(score["key"]), "update": update, "path": str(path)}
            e2_path = model_dir / "e2_ppo_last.pt"
            p = checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=total, training_seed=seed,
                                   env_shape=env_shape, capacity=params, kind="e2_ppo_last",
                                   extra={"run_manifest": manifest, "budget_plan": plan})
            p["m2c"] = dict(e1_info, stage="E2", init_checkpoint=str(e1_path), updates=total)
            atomic_save(p, e2_path)
            out.update(e2_checkpoint=str(e2_path), e2_best=best["path"],
                       selected_checkpoint=str(e2_path) if rule == "final_checkpoint" or best["path"] is None
                       else best["path"])
        else:
            out["selected_checkpoint"] = str(e1_path)
        write_capacity(logs_dir / "capacity.json",
                       {"run_name": name, **params, **meter.summary(), "device": str(dev),
                        "torch_threads": torch.get_num_threads(), "budget": plan,
                        "env_decisions_bc": env_decisions_bc, "env_decisions_ppo": env_decisions_ppo,
                        "env_decisions_total": env_decisions_bc + env_decisions_ppo,
                        "teacher_requirements": requirements, "run_manifest_sha256": manifest["manifest_sha256"],
                        "f2_note": ("budget_accounting=" + plan["budget_accounting"] + ": E1 teacher/DAgger decisions "
                                    + ("are counted in the total budget" if plan["budget_accounting"] == "total_including_bc"
                                       else "are NOT counted (ppo_only)"))})
        train_factory.close()
        select_factory.close()
        status.update(state="COMPLETED", finished_at=datetime.now().isoformat(timespec="seconds"), **out)
        _write_json(status_path, status)
        return {"run_name": name, "logs_dir": logs_dir, "model_dir": model_dir, "status": status}
    except BaseException as exc:
        status.update(state="FAILED" if not isinstance(exc, KeyboardInterrupt) else "STOPPED",
                      error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc(),
                      finished_at=datetime.now().isoformat(timespec="seconds"))
        _write_json(status_path, status)
        logger.error("bc_runner failed: %s", status["error"])
        raise
    finally:
        _close_logger(logger)
        lock.release()


def make_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="M2c behaviour cloning (E1) and optional PPO fine-tune (E2)")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--out-root", default=None)
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--device", default=None, choices=("cpu", "cuda"))
    ap.add_argument("--quiet", action="store_true")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = make_parser().parse_args(argv)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    out = run_bc(spec, seed=args.seed, out_root=args.out_root, run_name=args.run_name, device=args.device,
                 console=not args.quiet)
    st = out["status"]
    print("RESULT " + json.dumps({"run_name": out["run_name"], "state": st.get("state"),
                                  "e1_checkpoint": st.get("e1_checkpoint"), "e2_checkpoint": st.get("e2_checkpoint"),
                                  "selected_checkpoint": st.get("selected_checkpoint"),
                                  "logs_dir": str(out["logs_dir"])}, ensure_ascii=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
