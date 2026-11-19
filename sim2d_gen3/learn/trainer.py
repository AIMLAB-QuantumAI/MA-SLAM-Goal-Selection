"""gen3 학습기 본체 ``train_gen3(spec, ...)``(계획서 6.2절). 실행기는 ``run.py``(``python -m sim2d_gen3.learn.run``).

출력 위치(기존 규약 ``run_naming.py``: logs/·model/·outputs/가 같은 이름을 쓴다)::

    <out_root>/logs/<이름>/train.log        봉인 train.py와 같은 형식의 줄(Train | Upd ..., Eval  | Upd ...)
    <out_root>/logs/<이름>/metrics.jsonl    구조화 기록(업데이트·선택 평가·모듈 통계)
    <out_root>/logs/<이름>/capacity.json    파라미터 수, 결정당 시간, 처리량, 계획기 비용(F6)
    <out_root>/logs/<이름>/status.json      RUNNING / STOPPED / COMPLETED / FAILED
    <out_root>/logs/<이름>/run.lock         같은 이름의 중복 시작 방지
    <out_root>/logs/<이름>/select/upd_*.jsonl  선택 평가 결과 행(eval_suite 형식)
    <out_root>/model/<이름>/spec.json        받은 spec 사전
    <out_root>/model/<이름>/state.pt         재개 상태(업데이트 경계마다)
    <out_root>/model/<이름>/last.pt, best.pt 정책 체크포인트(eval_suite --policy gen2:<경로>로 평가)

``out_root`` 기본값: 환경변수 ``MA_SLAM_GEN3_OUT_ROOT``, 없으면 프로젝트 루트(``__file__`` 기준).

초기 가중치(I1): ``train.init_checkpoint``가 있으면 새로 시작할 때(재개가 아닐 때) 그 gen3 체크포인트의 정책
``state_dict``를 불러 시작한다. 정책 종류와 구성(``policy.config()``)이 같아야 한다. 학습기·재개·잠금·선택 규칙은 그대로이며,
불러온 파일의 경로·SHA-256·종류(예: ``e1_bc``)는 ``train.log``, ``metrics.jsonl``(``mode="init"`` 행), ``status.json``,
체크포인트 ``init`` 항목에 남는다. 모듈 통계(I1): 업데이트마다 PPO 뒤 ``rollout.collect_module_stats``로 모듈의
``stats()``를 읽어 train 행에 ``module.<이름>.<키>``로 넣는다.
봉인 train.py와의 차이: ``runs/<run_name>_<ts>/``와 ``checkpoints/``를 쓰지 않는다(여러 학습이 같은 파일을 덮어쓰는 문제를
피한다). 이름은 ``run_naming.run_name_for``가 만든다.

잠금 규칙: ``run.lock``에 pid·호스트를 쓴다. 같은 호스트에서 그 pid가 살아 있으면 거부. pid가 죽었으면 "낡은 잠금"이며
``break_stale_lock=True``(CLI ``--break-stale-lock``)일 때만 ``run.lock.stale_<시각>``으로 옮기고 시작한다. 다른 호스트의
잠금은 자동 복구하지 않는다(사람이 확인 후 지운다).
"""
from __future__ import annotations

import json
import logging
import os
import socket
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch
import torch.optim as optim

from . import state_io
from .assembly import assemble, batch_layout, build_policy
from .capacity import CapacityMeter, parameter_record, write_capacity
from .env_factory import EnvFactory
from .evaluate import checkpoint_payload, context_of, evaluate_policy, selection_score
from .ppo import compute_gae_buffer, ppo_update
from .rollout import SALT_PPO, Collector, DefaultTrainingDistribution, collect_module_stats, torch_generator
from .spec_adapter import PROJECT_ROOT, LearnConfig, SpecAdapterError, adapt, ppo_hyper

STATE_FORMAT = "gen2_learn_state_v1"
OUT_ROOT_ENV = "MA_SLAM_GEN3_OUT_ROOT"
_LOGGER_PREFIX = "gen2_learn."


class RunLockedError(RuntimeError):
    pass


def default_out_root() -> Path:
    value = os.environ.get(OUT_ROOT_ENV)
    return Path(value).expanduser().resolve() if value else PROJECT_ROOT


def _pid_alive(pid: int) -> bool:
    try:
        import psutil
        return bool(psutil.pid_exists(int(pid)))
    except ImportError:  # pragma: no cover - psutil is installed in env_2dsimul
        try:
            os.kill(int(pid), 0)
            return True
        except OSError:
            return False


class RunLock:
    def __init__(self, path: Path, run_name: str) -> None:
        self.path, self.run_name, self.held = Path(path), run_name, False

    def acquire(self, break_stale: bool = False) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            try:
                info = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                info = {}
            pid, host = info.get("pid"), info.get("host")
            if host != socket.gethostname():
                raise RunLockedError(f"{self.path}: 다른 호스트({host})의 잠금이다. 그 학습이 끝났는지 확인한 뒤 손으로 지운다.")
            if pid is not None and _pid_alive(int(pid)):
                raise RunLockedError(f"{self.path}: 같은 이름의 학습이 실행 중이다(pid {pid}). 두 번째 시작을 거부한다.")
            if not break_stale:
                raise RunLockedError(f"{self.path}: 낡은 잠금(pid {pid}는 끝났다). 재개하려면 --break-stale-lock을 준다.")
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            os.replace(self.path, self.path.with_name(f"{self.path.name}.stale_{stamp}"))
        with self.path.open("x", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "host": socket.gethostname(), "run_name": self.run_name,
                       "started_at": datetime.now().isoformat(timespec="seconds")}, f)
        self.held = True

    def release(self) -> None:
        if not self.held:
            return
        try:
            info = json.loads(self.path.read_text(encoding="utf-8"))
            if info.get("pid") == os.getpid():
                self.path.unlink()
        except FileNotFoundError:
            pass
        self.held = False


def _logger(name: str, log_path: Path, console: bool) -> logging.Logger:
    logger = logging.getLogger(_LOGGER_PREFIX + name)
    logger.setLevel(logging.INFO)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    handlers: List[logging.Handler] = [logging.FileHandler(log_path, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.propagate = False
    return logger


def _close_logger(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, path)


def _append_jsonl(path: Path, row: Dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def train_gen3(spec: Any, *, out_root: Optional[str] = None, run_name: Optional[str] = None,
               seed: Optional[int] = None, resume: bool = False, break_stale_lock: bool = False,
               device: Optional[str] = None, stop_after_updates: Optional[int] = None, registry: Any = None,
               console: bool = True, stage_info: Optional[Dict[str, Any]] = None,
               allow_manifest_mismatch: bool = False) -> Dict[str, Any]:
    """spec 사전으로 한 시드를 학습한다. 돌려주는 값: ``{"run_name", "logs_dir", "model_dir", "status"}``.

    ``stage_info``(선택, ``run.run_stages``가 넘김): 단계 실행 기록(원래 arm spec 해시, E1 실행 이름 등). ``status.json``과
    체크포인트 ``stages`` 항목에 그대로 남는다.

    ``allow_manifest_mismatch``(F2, X4a-04): 재개할 때 저장된 실행 manifest(지도 내용·해석된 링크 조건·소스 해시)와 지금 값이
    다르면 기본은 거부한다. 참이면 경고만 남기고 이어 간다(차이는 ``status.json``과 ``train.log``에 남는다)."""
    cfg = adapt(spec)
    seeds = [int(s) for s in cfg.train["seeds"]]
    seed = seeds[0] if seed is None else int(seed)
    if seed not in seeds:
        raise SpecAdapterError(f"학습 시드 {seed}가 train.seeds {seeds}에 없다(F1: 모든 arm이 같은 시드 목록).")
    root = Path(out_root).expanduser().resolve() if out_root else default_out_root()
    if resume and not run_name:
        raise SpecAdapterError("재개(--resume)에는 기존 run_name이 필요하다.")
    name = run_name or cfg.run_name(datetime.now().strftime("%Y%m%d_%H%M%S"), seed)
    logs_dir, model_dir = root / "logs" / name, root / "model" / name
    logs_dir.mkdir(parents=True, exist_ok=True)
    lock = RunLock(logs_dir / "run.lock", name)
    lock.acquire(break_stale=break_stale_lock)
    status_path = logs_dir / "status.json"
    status: Dict[str, Any] = {"run_name": name, "state": "STARTING", "pid": os.getpid(), "seed": seed,
                              "started_at": datetime.now().isoformat(timespec="seconds"), "resume": bool(resume)}
    if stage_info:
        status["stages"] = dict(stage_info)
    logger = None
    try:
        state_path = model_dir / "state.pt"
        if resume:
            if not state_path.is_file():
                raise FileNotFoundError(f"재개 상태가 없다: {state_path}")
        elif (logs_dir / "metrics.jsonl").exists() or state_path.exists():
            raise FileExistsError(f"{name}은 이미 학습 기록이 있다. 이어서 하려면 --resume, 새로 하려면 새 이름을 쓴다.")
        model_dir.mkdir(parents=True, exist_ok=True)
        logger = _logger(name, logs_dir / "train.log", console)
        status["state"] = "RUNNING"
        _write_json(status_path, status)
        result = _train(cfg, seed=seed, name=name, logs_dir=logs_dir, model_dir=model_dir, resume=resume,
                        device=device, stop_after_updates=stop_after_updates, registry=registry, logger=logger,
                        status=status, status_path=status_path, stage_info=stage_info,
                        allow_manifest_mismatch=allow_manifest_mismatch)
        status.update(result)
        status["finished_at"] = datetime.now().isoformat(timespec="seconds")
        _write_json(status_path, status)
        return {"run_name": name, "logs_dir": logs_dir, "model_dir": model_dir, "status": status}
    except BaseException as exc:
        status.update(state="FAILED" if not isinstance(exc, KeyboardInterrupt) else "STOPPED",
                      error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc(),
                      finished_at=datetime.now().isoformat(timespec="seconds"))
        _write_json(status_path, status)
        if logger is not None:
            logger.error("training failed: %s", status["error"])
        raise
    finally:
        if logger is not None:
            _close_logger(logger)
        lock.release()


def load_init_checkpoint(path: str, policy, *, base_dir: Optional[Path] = None) -> Dict[str, Any]:
    """``train.init_checkpoint``의 정책 가중치를 ``policy``에 불러온다. 돌려주는 값은 기록용 요약.

    상대 경로는 ``base_dir``(기본: 출력 뿌리) 기준이다. gen3 체크포인트(``evaluate.CHECKPOINT_FORMAT``)만 받으며, 정책 클래스와
    ``policy.config()``가 같아야 한다(다르면 오류: 다른 구조의 가중치를 조용히 섞지 않는다)."""
    from .evaluate import CHECKPOINT_FORMAT
    from .env_factory import load_eval_suite
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = (base_dir or default_out_root()) / p
    p = p.resolve(strict=True)
    payload = state_io.load(p)
    if not isinstance(payload, dict) or payload.get("format") != CHECKPOINT_FORMAT:
        raise SpecAdapterError(f"train.init_checkpoint {p}는 gen3 학습기 체크포인트({CHECKPOINT_FORMAT})가 아니다.")
    pol = payload.get("policy") or {}
    if pol.get("class") != type(policy).__name__:
        raise SpecAdapterError(f"train.init_checkpoint의 정책 {pol.get('class')}이 지금 정책 {type(policy).__name__}과 다르다.")
    own = state_io.serialize(policy.config()) if hasattr(policy, "config") else {}
    if pol.get("config") is not None and own and state_io.deserialize(pol["config"]) != state_io.deserialize(own):
        raise SpecAdapterError("train.init_checkpoint의 정책 구성(config)이 지금 정책과 다르다: "
                               f"{state_io.deserialize(pol['config'])} vs {state_io.deserialize(own)}")
    policy.load_state_dict(payload["model_state_dict"])
    return {"path": str(p), "sha256": load_eval_suite().sha256_file(p), "kind": payload.get("kind"),
            "update": payload.get("update"), "training_seed": payload.get("training_seed"),
            "spec_sha256": payload.get("spec_sha256"),
            "m2c": state_io.deserialize(payload["m2c"]) if payload.get("m2c") is not None else None}


def _train(cfg: LearnConfig, *, seed: int, name: str, logs_dir: Path, model_dir: Path, resume: bool,
           device: Optional[str], stop_after_updates: Optional[int], registry: Any, logger: logging.Logger,
           status: Dict[str, Any], status_path: Path, stage_info: Optional[Dict[str, Any]] = None,
           allow_manifest_mismatch: bool = False) -> Dict[str, Any]:
    import train as sealed_train
    from sim2d_gen3.experiment.manifest import run_manifest, verify_manifest_status

    if cfg.learn.get("torch_threads"):
        torch.set_num_threads(int(cfg.learn["torch_threads"]))
    dev = torch.device(device or cfg.device)
    total_updates = cfg.total_updates()
    hp = ppo_hyper(cfg, total_updates)
    logger.info("=== gen3 learner (sim2d_gen3.learn) ===")
    logger.info("run_name=%s seed=%d device=%s", name, seed, dev)
    logger.info("spec=%s", json.dumps(cfg.raw, sort_keys=True, ensure_ascii=False, default=str))
    logger.info("budget=%s", json.dumps(cfg.budget()))
    for w in cfg.warnings:
        logger.warning("spec: %s", w)
    # F2(X4a-04): 실행 정체성 manifest(지도 내용, 해석된 링크 조건, 소스 해시). 재개 때 아래에서 저장 값과 대조한다.
    manifest = run_manifest(cfg, purpose="train")
    logger.info("run_manifest=%s (suite %s from %s)", manifest["manifest_sha256"][:16], manifest["record"]["suite_dir"],
                manifest["record"]["suite_dir_source"])
    status["run_manifest_sha256"] = manifest["manifest_sha256"]
    if not resume:
        _write_json(logs_dir / "run_manifest.json", manifest)
    if not resume:
        (model_dir / "spec.json").write_text(json.dumps(cfg.raw, indent=2, sort_keys=True, ensure_ascii=False,
                                                        default=str), encoding="utf-8")

    bundle = assemble(cfg.method, registry, context=context_of(cfg), info_structure=cfg.link["info_structure"])
    layout = batch_layout(bundle)
    if cfg.link.get("train_randomize_spread", 0) and not bundle.training_distribution:
        logger.warning("link.train_randomize_spread>0 but no training_distribution module: the core default ignores it")
    if cfg.link.get("train_map_drop_prob", 0) and not bundle.training_distribution:
        logger.warning("link.train_map_drop_prob>0 but no training_distribution module: the core default ignores it")
    train_factory = EnvFactory(cfg, cfg.course["train_set"], "train")
    select_horizon = int(cfg.learn["select_horizon"] or cfg.eval["horizon"])
    select_max = cfg.learn["select_max_maps"] if cfg.learn["select_max_maps"] is not None else cfg.course.get("max_maps")
    select_factory = EnvFactory(cfg, cfg.course["select_set"], "select", max_maps=select_max, horizon=select_horizon)
    select_seeds = cfg.learn["select_seeds"]
    if select_seeds is None:
        base = int(cfg.eval["eval_seed_base"])
        select_seeds = list(range(base, base + int(cfg.eval["seeds_per_map"])))
    probe = train_factory.env(train_factory.ids[0])
    for w in train_factory.team_mismatch(train_factory.ids[0]):
        logger.warning("team: %s", w)
    width, height = sealed_train.policy_input_size(probe)
    env_shape = {"map_width": int(width), "map_height": int(height), "env_aux_dim": int(probe.aux_dim),
                 "local_window": int(probe.local_window), "knn_k": int(probe.knn_k),
                 "action_width": int(probe.action_width), "n_robots": int(probe.num_agents),
                 **train_factory.realized[train_factory.ids[0]]}
    sealed_train.set_seed(seed)
    policy = build_policy(bundle, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                          env_aux_dim=probe.aux_dim).to(dev)
    init_record: Optional[Dict[str, Any]] = None
    if cfg.train.get("init_checkpoint") and not resume:
        init_record = load_init_checkpoint(cfg.train["init_checkpoint"], policy, base_dir=logs_dir.parents[1])
        logger.info("init weights from %s (kind %s, sha256 %s)", init_record["path"], init_record["kind"],
                    init_record["sha256"][:12])
        status["init_checkpoint"] = {k: init_record[k] for k in ("path", "sha256", "kind")}
    optimizer = optim.Adam(policy.parameters(), lr=hp.lr, eps=1e-5)
    meter = CapacityMeter()
    collector = Collector(bundle=bundle, policy=policy, layout=layout, factory=train_factory, device=dev, seed=seed,
                          rollout_steps=cfg.rollout_steps, meter=meter,
                          base_distribution=DefaultTrainingDistribution(train_factory.ids, cfg.link["train_profiles"],
                                                                        cfg.link["train_protocols"],
                                                                        cfg.link["train_encoding"]))
    ppo_gen = torch_generator(seed, SALT_PPO, device=dev.type)
    params = parameter_record(policy, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                              env_aux_dim=probe.aux_dim)
    if params["f6_warning"]:
        logger.warning("F6: trainable parameters %d vs B0 %d (ratio %.2f)", params["trainable_params"],
                       params["b0_trainable_params"], params["param_ratio_vs_b0"])
    logger.info("bundle=%s", json.dumps(bundle.summary(), ensure_ascii=False))
    logger.info("policy=%s params=%d maps(train)=%d maps(select)=%d select_seeds=%s",
                type(policy).__name__, params["trainable_params"], len(train_factory.ids), len(select_factory.ids),
                select_seeds)

    start_update = 1
    best: Dict[str, Any] = {"key": None, "update": None, "path": None, "score": None}
    if resume:
        st = state_io.load(model_dir / "state.pt")
        if st.get("format") != STATE_FORMAT:
            raise ValueError("state.pt has an unknown format")
        if st["spec_sha256"] != cfg.spec_sha256():
            raise SpecAdapterError("재개 spec이 처음 spec과 다르다(spec_sha256 불일치). 바뀐 설정은 새 이름으로 학습한다.")
        if int(st["seed"]) != seed:
            raise SpecAdapterError("재개 시드가 처음 시드와 다르다.")
        saved_manifest = state_io.deserialize(st["run_manifest"]) if st.get("run_manifest") is not None else None
        # F5(X5-01): 저장 manifest 부재·빈 사전·부분 누락도 기본 거부(allow_manifest_mismatch로만 통과, 상태를 기록한다).
        # F5(X5-02): 소스는 줄바꿈 정규화 해시로 비교한다(옛 방식 manifest는 파일별로 원시·LF·CRLF 판과 대조).
        chk = verify_manifest_status(saved_manifest, manifest, allow_mismatch=allow_manifest_mismatch, what="resume")
        status["run_manifest_status"] = chk["manifest_status"]
        diff = (["no_saved_manifest"] if chk["status"] == "missing" else
                [f"partial_manifest:{m}" for m in chk["missing"]] if chk["status"] == "partial" else list(chk["diff"]))
        if diff:
            logger.warning("run_manifest differs from the saved one: %s (allowed: %s, status %s)", diff,
                           allow_manifest_mismatch, chk["manifest_status"])
            status["run_manifest_mismatch"] = diff
            _write_json(logs_dir / f"run_manifest.resume_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json", manifest)
        policy.load_state_dict(st["model_state_dict"])
        optimizer.load_state_dict(st["optimizer"])
        ppo_gen.set_state(st["ppo_generator"])
        torch.set_rng_state(st["torch_rng"])
        collector.load_state_dict(state_io.deserialize(st["collector"]))
        best = state_io.deserialize(st["best"])
        start_update = int(st["update"]) + 1
        logger.info("resumed at update %d (replayed %d actions of episode %d)", start_update,
                    len(collector.history), collector.episode_index)

    metrics_path = logs_dir / "metrics.jsonl"
    capacity_path = logs_dir / "capacity.json"
    if init_record is not None:
        _append_jsonl(metrics_path, {"mode": "init", **{k: v for k, v in init_record.items() if k != "m2c"},
                                     "stages": stage_info})
    extra_payload = {"init": {k: v for k, v in (init_record or {}).items() if k != "m2c"} or None,
                     "stages": dict(stage_info) if stage_info else None, "run_manifest": manifest,
                     "budget_plan": cfg.budget_plan()}
    rule = cfg.train["selection_rule"]
    budget_plan = cfg.budget_plan()
    t_start = time.time()
    stopped = False
    update = start_update - 1
    for update in range(start_update, total_updates + 1):
        t0 = time.perf_counter()
        buffer, last_values, last_active, roll = collector.collect()
        for module in bundle.losses:
            hook = getattr(module, "on_rollout", None)
            if callable(hook):
                hook(buffer, update)
        advantages, returns = compute_gae_buffer(buffer, last_values, hp, dev, last_active=last_active)
        with meter.time("ppo_update"):
            stats = ppo_update(policy, optimizer, buffer, advantages, returns, hp, dev, update, layout=layout,
                               losses=bundle.losses, generator=ppo_gen)
        module_stats = collect_module_stats(bundle, policy)
        recent_reward, recent_cov = collector.recent()
        elapsed = time.perf_counter() - t0
        row = {"mode": "train", "update": update, "total_updates": total_updates,
               "episode_count": collector.episodes_done, "reward": recent_reward, "coverage": recent_cov,
               "new_free": roll["new_free"], "invalid_goals": roll["invalid_goals"], "collisions": roll["collisions"],
               "env_decisions": update * cfg.rollout_steps,
               "env_decisions_total": budget_plan["bc_env_decisions"] + update * cfg.rollout_steps,
               "update_seconds": elapsed,
               "decisions_per_s": cfg.rollout_steps / elapsed if elapsed > 0 else None,
               "mask_reverts": collector.stats.get("mask_reverts", 0), "conditions": dict(collector.condition_counts),
               **stats, **module_stats}
        _append_jsonl(metrics_path, row)
        if update % int(cfg.learn["log_every"]) == 0 or update == total_updates:
            logger.info(
                "Train | Upd %4d/%4d | epR %.2f | cov %.3f | newFree %3d | invalid %2d | coll %2d | pi %.4f | vf %.4f | "
                "ent %.3f | kl %.4f | clip %.3f | lr %.2e | act %.2f",
                update, total_updates, recent_reward, recent_cov, roll["new_free"], roll["invalid_goals"],
                roll["collisions"], stats["policy_loss"], stats["value_loss"], stats["entropy"], stats["approx_kl"],
                stats["clip_frac"], stats["lr"], stats["active_frac"])
        if update % int(cfg.train["eval_interval"]) == 0 or update == total_updates:
            rows = evaluate_policy(policy, bundle, cfg=cfg, split=cfg.course["select_set"], seeds=select_seeds,
                                   horizon=select_horizon, factory=select_factory, training_seed=seed,
                                   label="gen3_select", run_manifest=manifest)
            select_dir = logs_dir / "select"
            select_dir.mkdir(exist_ok=True)
            tmp = select_dir / f"upd_{update:05d}.jsonl.tmp"
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            os.replace(tmp, select_dir / f"upd_{update:05d}.jsonl")
            score = selection_score(rows, rule, select_horizon)
            means = {k: float(np.mean([r[k] for r in rows])) for k in ("reward", "coverage", "steps", "invalid_goals",
                                                                       "collisions", "d95")}
            logger.info("Eval  | Upd %4d | reward %.2f | coverage %.3f | steps %.1f | invalid %.1f | coll %.1f | "
                        "d95 %.1f | censored %.2f", update, means["reward"], means["coverage"], means["steps"],
                        means["invalid_goals"], means["collisions"], means["d95"], score["censored_rate"])
            _append_jsonl(metrics_path, {"mode": "eval", "update": update, "split": cfg.course["select_set"], **means,
                                         "selection": score})
            if rule != "final_checkpoint" and (best["key"] is None or tuple(score["key"]) < tuple(best["key"])):
                path = model_dir / "best.pt"
                state_io.atomic_save(checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=update,
                                                        training_seed=seed, env_shape=env_shape, selection=score,
                                                        capacity=params, kind="best", extra=extra_payload), path)
                best = {"key": list(score["key"]), "update": update, "path": str(path), "score": score}
                logger.info("*** Best model saved: %s | coverage %.3f reward %.2f ***", path, means["coverage"],
                            means["reward"])
        record = {"run_name": name, **params, **meter.summary(), "device": str(dev),
                  "torch_threads": torch.get_num_threads(), "budget": cfg.budget(), "updates_done": update,
                  "wall_seconds": time.time() - t_start, "run_manifest_sha256": manifest["manifest_sha256"]}
        write_capacity(capacity_path, record)
        if update % int(cfg.learn["checkpoint_every"]) == 0 or update == total_updates or \
                (stop_after_updates is not None and update >= stop_after_updates):
            state_io.atomic_save({
                "format": STATE_FORMAT, "update": update, "seed": seed, "run_name": name,
                "spec_sha256": cfg.spec_sha256(), "total_updates": total_updates,
                "model_state_dict": policy.state_dict(), "optimizer": optimizer.state_dict(),
                "ppo_generator": ppo_gen.get_state(), "torch_rng": torch.get_rng_state(),
                "collector": state_io.serialize(collector.state_dict()), "best": state_io.serialize(best),
                "run_manifest": state_io.serialize(manifest)},
                model_dir / "state.pt")
        status.update(update=update, total_updates=total_updates, updated_at=datetime.now().isoformat(timespec="seconds"))
        _write_json(status_path, status)
        if stop_after_updates is not None and update >= stop_after_updates and update < total_updates:
            stopped = True
            logger.info("stopped after update %d (state saved; resume with --resume)", update)
            break
    if stopped:
        train_factory.close()
        select_factory.close()
        return {"state": "STOPPED", "update": update}
    last_path = model_dir / "last.pt"
    state_io.atomic_save(checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=total_updates,
                                            training_seed=seed, env_shape=env_shape, capacity=params, kind="last",
                                            extra=extra_payload), last_path)
    selected = str(last_path) if rule == "final_checkpoint" or best["path"] is None else best["path"]
    logger.info("done: last=%s selected=%s (rule %s, select_set %s)", last_path, selected, rule,
                cfg.course["select_set"])
    train_factory.close()
    select_factory.close()
    return {"state": "COMPLETED", "update": total_updates, "last_checkpoint": str(last_path),
            "selected_checkpoint": selected, "selection_rule": rule, "best": best}


__all__ = ["train_gen3", "RunLock", "RunLockedError", "default_out_root", "OUT_ROOT_ENV", "load_init_checkpoint"]


# Gen.3.1: the function was called train_gen2 before the rename. Kept as an alias for the compatibility package.
train_gen2 = train_gen3
