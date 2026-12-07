"""Gen.3.8 목업 기록 생성기(`docs/research/proposal/20261207_gen38_prereg.md` 10.1절). **시연용이며 판정에 쓰지 않는다.**

* 합성 신호 목업: ``sim2d_gen3.rah_modules``의 세 클래스를 시뮬레이터 없이 합성 입력으로 돌려 표를 만든다
  (:func:`mock_loss`, :func:`mock_reach`, :func:`mock_budget`, :func:`synthetic_demo`).
* 재생 목업: train_v2 첫 지도, 시드 0, R1에서 요인 여덟 팔 x 네 조건 = 32 에피소드. 평가 하니스(``eval_suite``)의 함수를
  그대로 불러 돌리고, 로봇별 모드 타임라인은 실행 동안 정책의 ``enqueue``를 감싸 읽는다(하니스와 정책 파일은 바꾸지 않는다).

    python scripts/gen3/simulate_gen38.py run --out DIR [--shard i/n]
    python scripts/gen3/simulate_gen38.py summarize --out DIR

에피소드마다 ``DIR/episodes/<조건>__<팔>.json``을 쓰고, 있으면 다시 돌리지 않는다(설정이 다르면 거부). ``summarize``는 32개가
모두 있을 때 ``DIR/mockup_summary.json``을 쓴다. ``--out``을 주지 않으면 ``MA_SLAM_GEN3_OUT``, 그것도 없으면
``outputs/gen3/s4_mockup_<YYYYMMDD>/``다.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
S4_PREREG = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"

NOTICE = "시연용, 판정 아님"
CONDITIONS = ("loss30", "sub_ghz_lowrate", "wifi5_office", "rate1e4")
ARMS = ("H38", "H37", "H-L", "H-G", "H-B", "H-GB", "H-LB", "H-LG")
#: 모듈별 (하나 더하기 팔 : H37), (H38 : 하나 뺀 팔).
ADD_ONE = {"L": ("H-L", "H37"), "G": ("H-G", "H37"), "B": ("H-B", "H37")}
LEAVE_ONE_OUT = {"L": ("H38", "H-GB"), "G": ("H38", "H-LB"), "B": ("H38", "H-LG")}
HORIZON = 1200
SEED = 0
SPLIT = "train_v2"


class MockupError(RuntimeError):
    pass


def load_spec() -> Dict[str, Any]:
    return json.loads(S4_PREREG.read_text(encoding="utf-8"))


def module_defaults(spec: Mapping[str, Any]) -> Dict[str, Any]:
    return {o["key"]: o["default"] for o in spec["modules"]["options"]}


def arm_options(spec: Mapping[str, Any], arm: str) -> Dict[str, Any]:
    """H10 옵션에 켠 모듈의 ``mod_*``와 7.3절 첫 설정의 조정 매개변수만 더한다(3.1절: off 모듈 키는 넘기지 않음)."""
    first = spec["tuning"]["H38"]["first"]
    added = spec["arms"]["factorial"][arm]["added_share_options"]
    return {**spec["arms"]["proposal_common"]["share_options"],
            **{k: (first[k] if k in first else v) for k, v in added.items()}}


# ------------------------------------------------------------------------------------------------ 합성 신호 목업
def mock_loss(steps: Sequence[Mapping[str, Any]], **params: Any) -> Dict[str, Any]:
    """로봇 하나의 L 걸쇠. ``steps``의 각 항목: ``t``, ``failed``(그 단계에서 정산된 D 메시지의 실패 여부 목록),
    ``timeouts``·``samples``(1홉 연결의 누계), 선택 ``rho``(0.01), ``kappa``(0.5). 단계의 결과는 다음 단계의 판단에 쓰인다."""
    from sim2d_gen3.rah_modules import LossSwitch
    d = module_defaults(load_spec())
    cfg = {"phi_hi": d["loss_phi_hi"], "window": d["loss_window"], "min_n": d["loss_min_n"],
           "rho_max": d["loss_rho_max"], "psi_lo": d["loss_psi_lo"], "unlatch": d["loss_unlatch"],
           "q_window_s": d["loss_q_window_s"], "q_min_n": d["loss_q_min_n"], **params}
    switch = LossSwitch(2, "on", **cfg)
    rows, last, seq, was = [], None, 0, False
    for s in steps:
        t = float(s["t"])
        dt = 0.0 if last is None else t - last
        last = t
        switch.observe_snapshot(0, t, np.array([0, s["timeouts"]]), np.array([0, s["samples"]]))
        q1 = switch.loss_ratio(0, t, np.array([1]))
        f = switch.fail_rate(0)
        mode, reason = switch.filter_mode(0, "D", s.get("rho", 0.01), s.get("kappa", 0.5), q1, dt)
        latched = reason == "loss"
        rows.append({"t": t, "f_D": f, "q_1": q1, "mode": mode, "latched": latched,
                     "event": "latch" if latched and not was else "unlatch" if was and not latched else None})
        was = latched
        for failed in s.get("failed", ()):
            switch.observe_outcome(0, 1, seq, bool(failed))
            seq += 1
        switch.flush()
    summary = switch.summary()
    return {"notice": NOTICE, "params": cfg, "rows": rows, "latch_count": summary["latch_count"],
            "unlatch_count": summary["unlatch_count"]}


def mock_reach(scenarios: Sequence[Mapping[str, Any]], *, kappa_min: float = 1.0) -> Dict[str, Any]:
    """인접 행렬마다 로봇별 κ와, 기존 규칙이 R을 제안할 때의 G 결정. 시나리오: ``name``, ``adjacency``, ``comp``,
    선택 ``endpoint``(모두 참)."""
    from sim2d_gen3.rah_modules import ReachAdmit
    gate = ReachAdmit("on", kappa_min=kappa_min, design_a=True)
    rows = []
    for sc in scenarios:
        adj = np.asarray(sc["adjacency"], dtype=bool)
        comp = np.asarray(sc["comp"])
        endpoint = np.asarray(sc.get("endpoint", [True] * len(comp)), dtype=bool)
        for i in range(len(comp)):
            kappa = ReachAdmit.ratio(adj[i], comp, endpoint, i)
            mode, reason = gate.filter_mode("R", kappa, 1.0)
            rows.append({"scenario": sc["name"], "robot": i, "kappa": kappa, "mode": mode, "reason": reason})
    return {"notice": NOTICE, "kappa_min": float(kappa_min), "rows": rows}


def mock_budget(steps: Sequence[Mapping[str, Any]], *, beta: Optional[float] = None,
                burst_bytes: Optional[int] = None) -> Dict[str, Any]:
    """로봇 하나의 허용량 A, 사용량 S, 미룸 시점. 단계: ``t``, ``allowance``(그 단계의 전대전 등가 바이트), ``sends``
    ((구성, 바이트) 목록, 구성은 ``protected``, ``summary``, ``with_relay``, ``resend_only``). 미룬 송신은 다음 단계에 다시
    본다. 메시지 축소(첫 송신 칸만 다시 싣기)는 이 목업에서 재현하지 않는다."""
    from sim2d_gen3.rah_modules import ByteBudget
    d = module_defaults(load_spec())
    beta = d["budget_beta"] if beta is None else float(beta)
    burst = d["budget_burst_bytes"] if burst_bytes is None else int(burst_bytes)
    budget = ByteBudget(2, "on", beta=beta, burst_bytes=burst)
    rows, waiting, cursor = [], [], 0
    for s in steps:
        cursor += 1
        budget.observe_allowance(0, 1, s.get("allowance", 0), cursor)
        sent, deferred = [], []
        for kind, nbytes in waiting + [tuple(x) for x in s.get("sends", ())]:
            if kind == "protected" or budget.allows(0, nbytes):
                budget.observe_submit(0, 1, nbytes, kind, ())
                sent.append([kind, nbytes])
            else:
                deferred.append((kind, nbytes))
        waiting = deferred
        now = budget.summary()
        rows.append({"t": float(s["t"]), "A": now["sum_A"], "S": now["sum_S"], "limit": beta * now["sum_A"] + burst,
                     "sent": sent, "deferred": [list(x) for x in deferred]})
    return {"notice": NOTICE, "beta": beta, "burst_bytes": burst, "rows": rows}


def synthetic_demo() -> Dict[str, Any]:
    """고정값(3절)으로 만든 합성 입력 세 가지. 30초 실패 구간 뒤 링크가 나아지는 L, 인접 행렬 셋의 G, 요약이 밀리는 B."""
    loss_steps, timeouts, samples = [], 0, 0
    for k in range(60):
        bad = k < 30
        timeouts += 3 if bad else 0
        samples += 7 if bad else 10
        loss_steps.append({"t": float(5 * k), "failed": [bad and m < 1 for m in range(4)],
                           "timeouts": timeouts, "samples": samples})
    full = [[i != j for j in range(5)] for i in range(5)]
    line = [[abs(i - j) == 1 for j in range(5)] for i in range(5)]
    hub = [[(i == 0) != (j == 0) for j in range(5)] for i in range(5)]
    scenarios = [{"name": n, "adjacency": a, "comp": [0] * 5} for n, a in (("full", full), ("line", line), ("hub", hub))]
    budget_steps = [{"t": float(k), "allowance": 1000,
                     "sends": [["protected", 800], ["summary", 104]] + ([["with_relay", 900]] if k % 3 == 0 else [])}
                    for k in range(30)]
    return {"notice": NOTICE, "loss": mock_loss(loss_steps), "reach": mock_reach(scenarios),
            "budget": mock_budget(budget_steps)}


# ------------------------------------------------------------------------------------------------ 모드 타임라인
class Timeline:
    """``enqueue`` 뒤마다 읽은 로봇별 (모드, 사유)의 변화 구간과 사유별 로봇-초(dt는 직전 상태에 더한다).

    정책이 ``reason``을 갖지 않으면(모듈이 모두 off) 기존 규칙에서 첫 결정은 ``start``, 전환 뒤는 ``rho``이고
    ``mode_lock``이면 ``lock``이다."""

    def __init__(self) -> None:
        self.segments: List[List[List[Any]]] = []
        self.reason_s: Dict[str, float] = {}
        self._last_t: Optional[float] = None

    def observe(self, mode: Sequence[str], reason: Optional[Sequence[str]], t: float, locked: bool = False) -> None:
        if not mode:
            return
        if not self.segments:
            self.segments = [[] for _ in mode]
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        for i, m in enumerate(mode):
            seg = self.segments[i]
            if seg and dt:
                self.reason_s[seg[-1][2]] = self.reason_s.get(seg[-1][2], 0.0) + dt
            if reason:
                r = str(reason[i])
            elif locked:
                r = "lock"
            elif not seg:
                r = "start"
            else:
                r = "rho" if seg[-1][1] != m else seg[-1][2]
            if not seg or seg[-1][1:] != [m, r]:
                seg.append([float(t), str(m), r])

    def record(self) -> Dict[str, Any]:
        return {"segments": self.segments, "end_t": self._last_t, "reason_robot_s": self.reason_s,
                "segment_format": "[start_t_s, mode, reason] per robot"}


@contextlib.contextmanager
def watch_modes(policy_cls, timelines: Dict[Any, Timeline]):
    original = policy_cls.enqueue

    def enqueue(self, env, comm_state, t_s):
        original(self, env, comm_state, t_s)
        timelines.setdefault(self, Timeline()).observe(self.mode, getattr(self, "reason", None), float(t_s),
                                                       locked=getattr(self, "mode_lock", "auto") != "auto")

    policy_cls.enqueue = enqueue
    try:
        yield
    finally:
        policy_cls.enqueue = original


# ------------------------------------------------------------------------------------------------ 재생
def cases() -> List[Tuple[str, str]]:
    return [(cond, arm) for cond in CONDITIONS for arm in ARMS]


def parse_shard(shard: str, n_cases: int) -> List[int]:
    if not shard:
        return list(range(n_cases))
    parts = shard.split("/")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValueError(f"shard must be i/n: {shard!r}")
    i, n = int(parts[0]), int(parts[1])
    if not 1 <= n <= n_cases or not 0 <= i < n:
        raise ValueError(f"shard {shard!r} out of range: need 0 <= i < n <= {n_cases}")
    return [k for k in range(n_cases) if k % n == i]


def case_config(spec: Mapping[str, Any], cond: str, arm: str, horizon: int) -> Dict[str, Any]:
    common = spec["arms"]["proposal_common"]
    return {"condition": cond, "arm": arm, "profile": spec["conditions"][cond]["profile"], "split": SPLIT,
            "map_id": spec["tuning"]["maps"]["ids"][0], "seed": SEED, "policy": "r1_local_window", "rules": "off",
            "horizon": int(horizon), "share": common["share"], "share_options": arm_options(spec, arm),
            "protocol": common["protocol"], "protocol_params": dict(common["protocol_params"]),
            "encoding": common["encoding"], "n_robots": spec["common"]["n_robots"],
            "map_profile": spec["common"]["map_profile"]}


def _harness():
    if "simulate_gen38_eval_suite" not in sys.modules:
        s = importlib.util.spec_from_file_location("simulate_gen38_eval_suite",
                                                   ROOT / "scripts" / "gen3" / "eval_suite.py")
        mod = importlib.util.module_from_spec(s)
        sys.modules[s.name] = mod
        s.loader.exec_module(mod)
    return sys.modules["simulate_gen38_eval_suite"]


def run_case(cfg: Mapping[str, Any], suite_dir: Optional[str] = None) -> Dict[str, Any]:
    """한 에피소드를 하니스와 같은 경로(``build_plan``, ``env_kwargs``, ``make_protocol``, ``run_episode``)로 돌린다."""
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.share import HybridRahPolicy
    h = _harness()
    argv = ["--split", cfg["split"], "--policy", cfg["policy"], "--rules", cfg["rules"],
            "--link-profile", cfg["profile"], "--protocol", cfg["protocol"], "--encoding", cfg["encoding"],
            "--share", cfg["share"], "--share-opts", h.format_share_opts(cfg["share_options"]),
            "--protocol-params", json.dumps(cfg["protocol_params"]), "--seeds", str(cfg["seed"]), "--max-maps", "1",
            "--agents", str(cfg["n_robots"]), "--map-profile", str(cfg["map_profile"]),
            "--horizon", str(cfg["horizon"])] + (["--suite-dir", suite_dir] if suite_dir else [])
    args = h.make_parser().parse_args(argv)
    plan = h.build_plan(args)
    suite = plan["_suite"]
    if list(suite.ids) != [cfg["map_id"]]:
        raise MockupError(f"first {cfg['split']} map is {suite.ids}, the spec says {cfg['map_id']}")
    args.spawn_mode = plan["spawn_mode"]
    share, options = plan["_share"]
    setup = h.policy_setup(cfg["policy"])
    loaded = suite.load(cfg["map_id"])
    kw = h.env_kwargs(args, setup, loaded.metadata)
    if h.raw_obs_needed(share, options):
        kw = dict(kw, raw_obs=True)
    timelines: Dict[Any, Timeline] = {}
    with watch_modes(HybridRahPolicy, timelines):
        env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES[cfg["rules"]]),
                      link_profile=cfg["profile"], protocol=h.make_protocol(args, cfg["protocol"], cfg["profile"]),
                      link_seed_salt=h.map_salt(cfg["map_id"]), share_policy=share, share_options=options, **kw)
        try:
            result = h.run_episode(env, h.policy_runtime(setup, env), seed=cfg["seed"], horizon=cfg["horizon"])
            timeline = timelines.get(env._gen3_share)
        finally:
            env.close()
    return episode_record(result, timeline, cfg["horizon"])


def episode_record(result: Mapping[str, Any], timeline: Optional[Timeline], horizon: int) -> Dict[str, Any]:
    """하니스 결과에서 목업이 보이는 항목만 뽑는다."""
    result = _harness()._jsonable(result)
    share, tr = result["gen2"]["share"], result["gen2"]["transport"]
    modules = share.get("modules")
    line = timeline.record() if timeline is not None else None
    reason_s = (modules or {}).get("reason_robot_s") or (line or {}).get("reason_robot_s")
    total = sum(reason_s.values()) if reason_s else 0.0
    generated, delivered = tr["app_bytes_generated"], tr["app_bytes_delivered"]
    return {"d95": int(result["d95"]), "d95r": min(int(result["d95"]), int(horizon)),
            "censored": bool(result["censored"]), "app_bytes_generated": generated,
            "app_bytes_delivered": delivered,
            "delivery_fraction": delivered / generated if generated else None,
            "reason_fraction": {k: v / total for k, v in sorted(reason_s.items())} if total else None,
            "reason_source": "gen2.share.modules" if (modules or {}).get("reason_robot_s") else "timeline",
            "relay_fraction": share.get("relay_fraction"), "mode_switches": share.get("mode_switches"),
            "gate_deferrals": share.get("gate_deferrals"), "modules": modules, "timeline": line}


def _commit() -> Optional[str]:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def episode_path(out: Path, cond: str, arm: str) -> Path:
    return out / "episodes" / f"{cond}__{arm}.json"


def cached(path: Path, cfg: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """저장된 에피소드. 설정이 다르면 거부한다(다른 설정의 결과를 섞지 않는다)."""
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("config") != json.loads(json.dumps(cfg)):
        raise MockupError(f"{path} was made with another configuration; use another --out or remove it")
    return data


def run(out: Path, shard: str = "", *, horizon: int = HORIZON, suite_dir: Optional[str] = None,
        only: Optional[Sequence[str]] = None, runner: Callable[..., Dict[str, Any]] = run_case) -> int:
    """샤드의 에피소드를 돌린다. 새로 돌린 수를 돌려준다."""
    spec = load_spec()
    todo = cases()
    ran = 0
    for k in parse_shard(shard, len(todo)):
        cond, arm = todo[k]
        if only and f"{cond}__{arm}" not in only:
            continue
        cfg = case_config(spec, cond, arm, horizon)
        path = episode_path(out, cond, arm)
        if cached(path, cfg) is not None:
            print(f"{cond}__{arm}: cached", flush=True)
            continue
        t0 = time.time()
        record = runner(cfg, suite_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.part")
        tmp.write_text(json.dumps({"notice": NOTICE, "config": cfg, "commit": _commit(), "record": record}),
                       encoding="utf-8")
        tmp.replace(path)
        ran += 1
        print(f"{cond}__{arm}: done ({time.time() - t0:.0f}s)", flush=True)
    return ran


# ------------------------------------------------------------------------------------------------ 요약
def factor_ratios(values: Mapping[str, Mapping[str, float]]) -> Dict[str, Any]:
    """``values[조건][팔]``에서 하나 더하기와 하나 빼기 비. ``pooled``는 네 조건 합의 비다. 분모가 0이면 ``None``."""
    def ratio(num: str, den: str) -> Dict[str, Optional[float]]:
        out = {c: (values[c][num] / values[c][den] if values[c][den] else None) for c in values}
        total = sum(values[c][den] for c in values)
        out["pooled"] = sum(values[c][num] for c in values) / total if total else None
        return out

    return {kind: {m: dict(ratio(*pair), arms=f"{pair[0]} : {pair[1]}") for m, pair in table.items()}
            for kind, table in (("add_one", ADD_ONE), ("leave_one_out", LEAVE_ONE_OUT))}


def summarize(out: Path, *, horizon: int = HORIZON) -> Dict[str, Any]:
    spec = load_spec()
    episodes: Dict[str, Dict[str, Any]] = {}
    commits, missing = set(), []
    for cond, arm in cases():
        data = cached(episode_path(out, cond, arm), case_config(spec, cond, arm, horizon))
        if data is None:
            missing.append(f"{cond}__{arm}")
            continue
        commits.add(data.get("commit"))
        episodes.setdefault(cond, {})[arm] = data["record"]
    if missing:
        raise MockupError(f"{len(missing)} of {len(cases())} episodes missing (first {missing[0]})")
    keys = ("d95", "d95r", "censored", "app_bytes_generated", "delivery_fraction", "reason_fraction", "reason_source",
            "relay_fraction", "mode_switches", "gate_deferrals")
    table = []
    for cond, arm in cases():
        rec = episodes[cond][arm]
        mods = rec.get("modules") or {}
        firing = {name: {k: v for k, v in mods[name].items() if not k.startswith("hist") and k != "virtual"}
                  for name in ("L", "G", "B") if name in mods}
        table.append({"condition": cond, "arm": arm, **{k: rec[k] for k in keys}, "module_counts": firing,
                      "episode_file": f"episodes/{cond}__{arm}.json"})
    return {"notice": NOTICE, "conditions": list(CONDITIONS), "arms": list(ARMS), "horizon": int(horizon),
            "map_id": spec["tuning"]["maps"]["ids"][0], "seed": SEED, "split": SPLIT,
            "module_values": spec["tuning"]["H38"]["first"], "commits": sorted(str(c) for c in commits),
            "episodes": table,
            "ratios": {metric: factor_ratios({c: {a: episodes[c][a][metric] for a in ARMS} for c in CONDITIONS})
                       for metric in ("d95r", "app_bytes_generated")},
            "synthetic": synthetic_demo()}


def out_dir(arg: Optional[str]) -> Path:
    v = arg or os.environ.get("MA_SLAM_GEN3_OUT")
    path = Path(v).expanduser() if v else ROOT / "outputs" / "gen3" / f"s4_mockup_{time.strftime('%Y%m%d')}"
    return path.resolve()


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.8 mockup records (prereg 10.1, demonstration only)")
    ap.add_argument("cmd", choices=("run", "summarize"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--shard", default="", help="run: i/n over the 32 episodes")
    ap.add_argument("--suite-dir", default=None)
    ap.add_argument("--horizon", type=int, default=HORIZON, help="smoke test only")
    ap.add_argument("--only", default=None, help="run: comma list of <condition>__<arm>")
    a = ap.parse_args(argv)
    out = out_dir(a.out)
    try:
        if a.cmd == "run":
            run(out, a.shard, horizon=a.horizon, suite_dir=a.suite_dir,
                only=a.only.split(",") if a.only else None)
            return 0
        summary = summarize(out, horizon=a.horizon)
        out.mkdir(parents=True, exist_ok=True)
        (out / "mockup_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n",
                                                 encoding="utf-8")
        print(f"wrote {out / 'mockup_summary.json'} ({NOTICE})")
        return 0
    except (MockupError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
