"""S5 평가 대기열 도구(``scripts/gen3/benchmark_s5_queue.py``, 명세 6.4절). 합성 행과 임시 폴더만 쓴다(실제 ``outputs/gen3``와 WSL 출력
루트의 결과 행을 열지 않는다)."""
import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "scripts" / "gen3" / "benchmark_s5_queue.py"
PREREG = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"

ARMS8 = ["P5", "H37", "CUR", "MB", "MO", "KF", "KT", "IK"]


@pytest.fixture(scope="module")
def q():
    spec = importlib.util.spec_from_file_location("s5_queue_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


#: 0단계 기록(회귀, 파일럿 보고, S4 시각)이 들어가기 직전 커밋. 이 판의 사양 JSON은 규칙 커밋 값에 ``phase2_freeze.rules_commit``
#: 기록만 더한 위상 0 상태다.
PRE_RECORD_COMMIT = "5d02d02f38c15b66a23a3cf78a5a643610e2ac45"


@pytest.fixture(scope="module")
def prereg(q):
    """기록 전 사양 JSON(:data:`PRE_RECORD_COMMIT`, ``git show``로 읽기만 한다). 작업 사본의 사양 JSON에는 회귀·파일럿 기록과 동결 값이
    차례로 쌓이므로 시험의 출발점으로 쓰지 않는다(2026-12-16: 기록이 들어간 뒤 이 파일의 아홉 시험이 깨졌다)."""
    return _rules_json(PRE_RECORD_COMMIT)


def write_rows(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_s5_queue_refuses_sealed_and_used_seeds(q, prereg, tmp_path, monkeypatch):
    """봉인 분할이 계획에 있으면 거부하고 평가 시드 10~14가 출력 루트에서 이미 쓰였으면 거부한다. 행에서는 (분할, 시드)만 읽는다."""
    q.check_prereg(prereg)                                                       # 실제 사전등록은 통과(val_v2, 시드 10~14)
    assert prereg["evaluation"]["split"] == "val_v2" and tuple(prereg["evaluation"]["seeds"]) == q.EVAL_SEEDS
    for sealed in ("test_id", "test_family", "test_external", "test_arena"):
        bad = copy.deepcopy(prereg)
        bad["evaluation"]["split"] = sealed
        with pytest.raises(q.QueueError, match=f"sealed split '{sealed}'"):
            q.check_prereg(bad)
        bad = copy.deepcopy(prereg)
        bad["tuning"]["split"] = sealed
        with pytest.raises(q.QueueError, match="sealed split"):
            q.check_prereg(bad)
        with pytest.raises(q.QueueError, match="sealed split"):
            q.refuse_sealed(f"outputs/gen3/{sealed}/plans/p.json")
    bad = copy.deepcopy(prereg)
    bad["evaluation"]["maps"]["ids"] = ["factory_01", "test_family_office_07"]   # 지도 목록에 봉인 분할 이름
    with pytest.raises(q.QueueError, match="sealed split 'test_family'"):
        q.check_prereg(bad)
    bad = copy.deepcopy(prereg)
    bad["evaluation"]["seeds"] = [5, 6, 7, 8, 9]                                 # S4가 쓴 시드는 평가 시드가 아니다
    with pytest.raises(q.QueueError, match="differ from the frozen"):
        q.check_prereg(bad)
    with pytest.raises(q.QueueError, match="sealed split"):                      # 조각 이름에서도 거부한다
        q.eval_layout(dict(prereg, evaluation=dict(prereg["evaluation"], conditions=["test_id_rate"],
                                                   faults={"F1": []})), ["P5"])

    # 사용한 시드: 평가 계획 JSON과 결과 행의 (분할, 시드) 키
    clean = tmp_path / "clean"
    write_rows(clean / "run1" / "rows.jsonl", [{"split": "val_v2", "seed": s, "d95": 100 + s} for s in (5, 6, 7, 8, 9)]
               + [{"split": "train_v2", "seed": 10, "d95": 1}, {"split": "test_id", "seed": 11, "d95": 2}])   # 다른 분할은 충돌이 아니다
    (clean / "run1" / "plans").mkdir()
    (clean / "run1" / "plans" / "p.json").write_text(json.dumps({"split": "val_v2", "seeds": [5, 6]}), encoding="utf-8")
    ok = q.check_seeds(prereg, [clean])
    assert ok["used_seeds"] == [5, 6, 7, 8, 9] and ok["row_files"] == 1 and ok["plans"] == 1 and ok["split"] == "val_v2"

    used = tmp_path / "used"                                                     # 시드 12가 val_v2 행에 있다
    write_rows(used / "rows.jsonl", [{"split": "val_v2", "seed": 12, "d95": 5, "gen2": {"x": [1, 2, 3]}, "policy": "r1"}])
    with pytest.raises(q.QueueError, match=r"FAIL-FREEZE: evaluation seeds \[12\] of val_v2 were used before"):
        q.check_seeds(prereg, [clean, used])
    # 키 밖 필드를 바꾼 행을 넣어도 결과가 같다(키만 읽는다): 필드 값, 필드 수, 깨진 값
    for variant in ({"split": "val_v2", "seed": 12},
                    {"split": "val_v2", "seed": 12, "d95": -1, "censored": True, "weird": {"deep": [None, float("inf")]}},
                    {"seed": 12, "split": "val_v2", "map_id": "x" * 500, "gen2": "not a dict"}):
        write_rows(used / "rows.jsonl", [variant])
        with pytest.raises(q.QueueError, match=r"evaluation seeds \[12\]"):
            q.check_seeds(prereg, [clean, used])
    (used / "rows.jsonl").unlink()
    (used / "plan_dir" / "plans").mkdir(parents=True)
    (used / "plan_dir" / "plans" / "p.json").write_text(json.dumps({"split": "val_v2", "units": [{"seed": 14}]}), encoding="utf-8")
    with pytest.raises(q.QueueError, match=r"evaluation seeds \[14\]"):
        q.check_seeds(prereg, [used])
    with pytest.raises(q.QueueError, match="does not exist"):
        q.check_seeds(prereg, [tmp_path / "missing"])
    # 지금 실행의 출력(exclude)은 세지 않는다
    cur = tmp_path / "current"
    write_rows(cur / "rows.jsonl", [{"split": "val_v2", "seed": 10}])
    assert q.check_seeds(prereg, [clean, cur], exclude=[cur])["used_seeds"] == [5, 6, 7, 8, 9]

    # 출력 루트: outputs/gen3 + MA_SLAM_SEED_ROOTS(경로만 돌려주고 읽지 않는다)
    wsl = tmp_path / "wsl_out"
    wsl2 = tmp_path / "wsl_s4"
    monkeypatch.setenv("MA_SLAM_SEED_ROOTS", os.pathsep.join([str(wsl), str(wsl2)]))
    roots = q.seed_roots(["extra_root"])
    assert roots[0] == ROOT / "outputs" / "gen3" and roots[1:] == [Path("extra_root"), wsl, wsl2]
    write_rows(wsl2 / "rows.jsonl", [{"split": "val_v2", "seed": 13}])
    write_rows(wsl / "rows.jsonl", [{"split": "val_v2", "seed": 9}])
    with pytest.raises(q.QueueError, match=r"evaluation seeds \[13\]"):
        q.check_seeds(prereg, roots[2:])                                         # 실제 outputs/gen3는 열지 않는다


def test_s5_queue_auto_downscale_and_estimate_T(q, prereg):
    """T = max(P / 10, H)와 6.4절 자동 축소: 표의 값, IK 128초 값, 하한이 정하는 경우, 경계, 축소 뒤에도 넘는 경우."""
    t = q.times_from(prereg)
    assert {k: int(v) for k, v in t.items()} == q.DEFAULT_TIMES == {"default_s": 64, "dc_rate1e4_s": 233, "parallel_factor": 10,
                                                                    "max_heavy": 4, "limit_h": 60}
    assert q.required_arms(prereg) == ARMS8

    def est(extra=(), **kw):
        return q.estimate(prereg, ARMS8 + list(extra), **kw)

    # 6.4절 표(IK와 IK-B는 64초)
    table = {(): (24000, 426.7, 42.7), ("IK-B",): (27000, 480.0, 48.0), ("DC",): (27000, 508.2, 50.8), ("SH",): (27000, 480.0, 48.0),
             ("DC", "SH"): (30000, 561.5, 56.2), ("DC", "IK-B"): (30000, 561.5, 56.2), ("SH", "IK-B"): (30000, 533.3, 53.3),
             ("DC", "SH", "IK-B"): (33000, 614.8, 61.5)}
    for extra, (episodes, serial_h, t_h) in table.items():
        r = est(extra)
        assert (r["episodes"], round(r["serial_h"], 1), r["T_h_rounded"]) == (episodes, serial_h, t_h), extra
    r = est(("DC", "SH"))
    assert r["T_h"] == pytest.approx(56.15) and r["T_h_rounded"] == 56.2          # 56.15는 올림(부동소수 반올림으로 56.1이 되지 않는다)
    assert r["heavy_episodes"] == 600 and r["heavy_h"] == pytest.approx(600 * 233 / 4 / 3600) and r["bound"] == "parallel"
    assert round(r["heavy_h"], 1) == 9.7 and est()["heavy_h"] == 0 and est(("SH",))["heavy_h"] == 0 and est()["heavy_episodes"] == 0
    # 3,000 에피소드(팔 하나)는 직렬 53.3시간, 병렬 5.3시간
    one = q.estimate(prereg, ["P5"])
    assert one["episodes"] == 3000 and round(one["serial_h"], 1) == 53.3 and round(one["parallel_h"], 1) == 5.3
    # IK 128초 가정(표 아래 문단): DC와 SH 모두 61.5시간, IK-B 포함 72.2시간
    assert q.estimate(prereg, ARMS8 + ["DC", "SH"], ik_s=128)["T_h_rounded"] == 61.5
    assert q.estimate(prereg, ARMS8 + ["DC", "SH", "IK-B"], ik_s=128)["T_h_rounded"] == 72.2
    assert q.estimate(prereg, ARMS8 + ["DC", "SH", "IK-B"], ik_s=128)["T_h"] == pytest.approx(72.15)
    # 정책 하나면 에피소드와 시간이 절반
    half = q.estimate(prereg, ARMS8 + ["DC", "SH"], policies=("R1+AB",))
    assert half["episodes"] == 15000 and half["T_h"] == pytest.approx(56.15 / 2)
    # 하한 H가 직렬 합 / 10보다 크면 T는 하한이다(합성 입력: 기본 에피소드 시간 1초)
    low = q.estimate(prereg, ARMS8 + ["DC"], times={"default_s": 1})
    assert low["bound"] == "heavy" and low["T_h"] == pytest.approx(600 * 233 / 4 / 3600) and low["parallel_h"] < low["heavy_h"]
    assert q.estimate(prereg, ARMS8, times={"default_s": 1})["bound"] == "parallel"   # DC가 없으면 하한 0
    assert q.estimate(prereg, ARMS8 + ["DC"], times={"max_heavy": 1})["heavy_h"] == pytest.approx(600 * 233 / 3600)

    # 자동 축소
    d = q.downscale(prereg, [])
    assert (d["reduced"], d["ik_b_included"], d["policies"], d["episodes"], d["T_h_rounded"]) == (False, True, ["R1", "R1+AB"], 27000, 48.0)
    assert d["arms"] == ARMS8 + ["IK-B"]
    for inc, ikb, eps, th in ((["DC"], True, 30000, 56.2), (["SH"], True, 30000, 53.3), (["DC", "SH"], False, 30000, 56.2)):
        d = q.downscale(prereg, inc)
        assert (d["reduced"], d["ik_b_included"], d["episodes"], d["T_h_rounded"]) == (False, ikb, eps, th), inc
    assert q.downscale(prereg, ["DC", "SH"])["T_h_with_ik_b"] == pytest.approx(61.5, abs=0.05)
    assert q.downscale(prereg, ["DC", "SH"])["arms"] == ARMS8[:5] + ["DC", "SH"] + ARMS8[5:]   # IK-B는 줄이지 않고 빠질 뿐이다
    # IK-B는 정책 축소를 일으키지 않는다: 위 구성은 IK-B 포함 61.5시간이어도 정책은 그대로다
    # IK 128초: IK-B를 뺀 DC와 SH 구성이 61.5시간 > 60이라 R1+AB 하나로 줄고, 줄인 뒤 IK-B가 36.1시간으로 들어온다
    d = q.downscale(prereg, ["DC", "SH"], ik_s=128)
    assert d["reduced"] and d["policies"] == ["R1+AB"] and d["ik_b_included"] and d["episodes"] == 16500
    assert d["T_h_without_ik_b_before"] == pytest.approx(61.5, abs=0.05) and d["T_h_without_ik_b_after"] == pytest.approx(30.75, abs=0.03)
    assert d["T_h"] == pytest.approx(36.075) and d["T_h_rounded"] == 36.1 and not d["over_limit_after"]
    # DC와 SH의 조합과 관계없이 줄어든다(v0.1의 "둘 다 들어올 때만" 조건은 없다): 기본 시간 100초라 8팔도 66.7시간
    for inc in ([], ["DC"], ["SH"], ["DC", "SH"]):
        d = q.downscale(prereg, inc, times={"default_s": 100})
        assert d["reduced"] and d["policies"] == ["R1+AB"], inc
    d = q.downscale(prereg, [], times={"default_s": 100})
    assert d["ik_b_included"] and d["T_h"] == pytest.approx(13500 * 100 / 10 / 3600) and d["episodes"] == 13500
    # 경계: 정확히 60시간이면 줄이지 않는다(초과일 때만). 기본 90초의 8팔 = 60.0시간, IK-B는 67.5시간이라 빠진다
    d = q.downscale(prereg, [], times={"default_s": 90})
    assert not d["reduced"] and not d["ik_b_included"] and d["T_h_without_ik_b_before"] == pytest.approx(60.0)
    # 줄인 뒤에도 넘으면 그대로 평가하고 T를 기록한다(다른 분기 없음)
    d = q.downscale(prereg, ["DC", "SH"], times={"default_s": 300})
    assert d["reduced"] and d["policies"] == ["R1+AB"] and not d["ik_b_included"] and d["over_limit_after"]
    assert d["T_h"] > 60 and d["arms"][-1] == "IK" and d["T_h_rounded"] == pytest.approx(d["T_h"], abs=0.05)
    # 선택 가능한 방법은 DC와 SH뿐이다
    with pytest.raises(q.QueueError, match="optional literature arms"):
        q.downscale(prereg, ["MB"])
    # 사전등록 값이 바뀌면 같은 코드로 다시 계산한다(분수 계산, 부동소수 누적 없음)
    assert q.half_up(q.Fraction(5615, 100)) == 56.2 and q.half_up(q.Fraction(7215, 100)) == 72.2 and q.half_up(q.Fraction(5614, 100)) == 56.1

    # 조각 배치: 팔 x 10칸 x 시드 5개, 조각 하나 = 지도 30장 x 정책
    layout = q.eval_layout(prereg, ARMS8 + ["DC"], ("R1", "R1+AB"))
    c = q.counts(layout)
    assert c["shards"] == 9 * 10 * 5 and c["episodes"] == 27000 and c["heavy_shards"] == 10 and c["split"] == "val_v2"
    assert c["serial_hours"] == pytest.approx(round(est(("DC",))["serial_h"], 3), abs=2e-3)
    heavy = [s for s in layout["shards"] if s["heavy"]]
    assert {s["cell"] for s in heavy} == {"rate1e4", "rate1e4+f1"} and sum(s["episodes"] for s in heavy) == 600
    assert {s["cell"] for s in layout["shards"]} == {"rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded",
                                                      "wifi24_office", "wifi5_office", "rate1e4+f1", "sub_ghz_lowrate+f1", "loss30+f1"}
    assert q.counts(q.eval_layout(prereg, ARMS8, ("R1+AB",)))["episodes"] == 12000
    assert {s["fault"] for s in layout["shards"] if s["cell"].endswith("+f1")} == {"F1"}


# ================================================================================================ 실행 계층(m5)
# 합성 계획(지도 1~2장), 합성 에피소드, 가짜 Popen만 쓴다. 실제 조정, 파일럿, 평가를 돌리지 않고 outputs/gen3도 열지 않는다.
def _args(**kw):
    return SimpleNamespace(**kw)


def _plan(q):
    return q.plan_for()


def synth_ep(q, plan, factor=1.0, bapp=1000):
    """합성 조정 에피소드(키 84개): d95 = (100 + 10 x 조건 번호) x factor. 지도와 시드와 무관해 지도별 차이의 표준오차가 0이다."""
    out = {}
    for k in q.tune_mod().expected_keys(plan):
        base = 100 + 10 * plan["conditions"].index(k[0])
        out[k] = {"map_id": k[1], "seed": k[2], "d95": max(1, int(round(base * factor))), "censored": False,
                  "bapp25": bapp, "bctrl25": 100, "bapp": bapp}
    return out


def synth_all(q, plan):
    """CUR, H37, P5 셋(0.80, 0.70이지만 생성 바이트 2배, 0.75), 새 기준선 세 종(KF는 T1, KT는 TCP08이 낫고 IK는 T1이 실패)."""
    names = {m: [c["name"] for c in plan["methods"][m]["candidates"]] for m in ("P5", "KF", "KT", "IK")}

    def E(f, b=1000):
        return synth_ep(q, plan, f, b)
    eps = {"CUR": E(1.0), "H37": E(0.9), names["P5"][0]: E(0.80), names["P5"][1]: E(0.70, 2000), names["P5"][2]: E(0.75)}
    by_t = {"KF": {"T1": 0.95, "TCP08": 1.0}, "KT": {"T1": 1.05, "TCP08": 0.97}, "IK": {"T1": 1.0, "TCP08": 1.0}}
    chosen = {"KF": "T1", "KT": "TCP08", "IK": "TCP08"}
    for m, table in by_t.items():
        for t, f in table.items():
            eps[f"{names[m][0]}_{t}"] = E(f)
        for k, n in enumerate(names[m][1:], start=1):
            eps[f"{n}_{chosen[m]}"] = E(0.85 if k == 3 else 1.0)
    return eps, {f"{names['IK'][0]}_T1"}, names, chosen


def test_s5_queue_child_command_rewrite_and_f1_arguments(q, monkeypatch, tmp_path):
    """S3 대기열 루프의 ``run_benchmark.py --plan P``가 이 도구의 ``child --plan P``로 바뀌고 파일럿 (b)만 측정 폴더 인자가 붙는다."""
    seen = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, *a, **kw: seen.append(list(cmd)) or SimpleNamespace(pid=1))
    proxy = q.Q3.subprocess
    assert isinstance(proxy, q._SubprocessProxy) and proxy.DEVNULL is subprocess.DEVNULL
    py = "python"
    rb = str(ROOT / "scripts" / "gen3" / "run_benchmark.py")
    proxy.Popen([py, rb, "--plan", "P.json"], cwd=ROOT)
    assert seen[-1] == [py, str(Path(TOOL).resolve()), "child", "--plan", "P.json"]
    monkeypatch.setitem(q.CHILD, "extra", ["--measure", "M"])
    proxy.Popen([py, rb, "--plan", "P.json"])
    assert seen[-1][-4:] == ["--plan", "P.json", "--measure", "M"]
    proxy.Popen(["git", "status"])                                               # 다른 명령은 그대로 넘긴다
    assert seen[-1] == ["git", "status"]
    assert q.child_extra("pilot_b", tmp_path) == ["--measure", str(tmp_path / "measure")]
    assert all(q.child_extra(s, tmp_path) == [] for s in ("pilot_a", "pilot_c", "pilot_d", "tune_a", "tune_b", "tune_c", "eval"))
    # CLI: child 부명령은 계획 경로와 측정 폴더를 child_main에 넘긴다
    got = []
    monkeypatch.setattr(q, "child_main", lambda plan, measure=None: got.append((plan, measure)) or 0)
    assert q.main(["child", "--plan", "P.json", "--measure", "M"]) == 0 and got == [("P.json", "M")]

    # F1 계획: 본문에 faults와 fault_s_f가 들어가고 계획 이름이 F0 계획과 다르다(시각, 기준 기록은 이름에 들어가지 않는다)
    base = {"plan_id": "0" * 12, "created_at": "t0", "split": "train_v2", "units": [{"unit_id": "u1"}], "checkpoints": [25]}
    f1 = q.add_f1(base, 20)
    assert f1["faults"] == "f1" and f1["fault_s_f"] == "20" and f1["plan_id"] != base["plan_id"] and "faults" not in base
    assert q.add_f1(dict(base, created_at="t1"), "20")["plan_id"] == f1["plan_id"]
    assert q.add_f1(base, "21")["plan_id"] != f1["plan_id"]
    # --fault-s-f 문자열: 단일 값과 조건별 표(하네스가 읽는 모양)
    single = {"rule": "single", "s_f": 22}
    per = {"rule": "per_condition", "s_f": None, "s_f_per_condition": {"rate1e4": 18, "sub_ghz_lowrate": 40, "loss30": 25}}
    assert q.fault_text(single) == "22"
    assert q.fault_text(per) == "rate1e4=18,sub_ghz_lowrate=40,loss30=25"
    with pytest.raises(ValueError):
        q.fault_text({"rule": "other"})
    parse = q.Q3.harness().parse_fault_s_f
    assert parse(q.fault_text(single)) == (22, {})
    assert parse(q.fault_text(per)) == (None, {"rate1e4": 18, "sub_ghz_lowrate": 40, "loss30": 25})
    # 단위 인자 래퍼는 F1 계획에만 --faults f1 --fault-s-f를 더한다
    wrapped = q.f1_unit_args(lambda h, plan, unit, out: SimpleNamespace(faults="none", fault_s_f=None))
    a0, a1 = wrapped(None, {"plan_id": "x"}, {}, None), wrapped(None, {"faults": "f1", "fault_s_f": 20}, {}, None)
    assert a0.faults == "none" and a0.fault_s_f is None and a1.faults == "f1" and a1.fault_s_f == "20"


def test_s5_queue_stage_layouts_and_counts(q, prereg):
    """단계별 조각과 에피소드 수(조정 63 실행 = 11 + 51 + 1, 5,292 에피소드)와 C3 stall 값이 조정 조건에 들어간다."""
    plan = _plan(q)
    ta = q.settings_layout(prereg, plan, q.tune_settings(plan, ("tune_a",)))
    tb = q.settings_layout(prereg, plan, q.tune_settings(plan, ("tune_b",)))
    assert [(c["shards"], c["episodes"], c["maps"]) for c in (q.stage_counts(ta), q.stage_counts(tb))] == [(11, 924, 6), (102, 8568, 6)]
    assert 11 + 102 // 2 + 1 == 63 and 63 * 84 == 5292
    assert len({s["shard"] for s in ta["shards"] + tb["shards"]}) == 113 and len(ta["custom"]) == 11 * 7
    assert {(s["arm"], s["transport"]) for s in ta["shards"] if s["arm"] in ("KF", "KT", "IK")} == {
        (m, t) for m in ("KF", "KT", "IK") for t in ("T1", "TCP08")}
    assert all(s["fault"] == "F0" for s in ta["shards"]) and "fault_s_f" not in ta
    for lay in (ta, tb):                                                         # M1: C3 stall 값이 모든 새 기준선 조건에 있다
        for name, v in lay["custom"].items():
            if v.get("share") in ("kang_fallback", "kang_timer", "iknap_dist"):
                o = v["share_options"]
                assert (o["window"], o["stall_floor_s"], o["stall_kappa"]) == (3, 10.0, 2.0), name
    pa = q.settings_layout(prereg, plan, q.pilot_a_settings(plan), prefix="s5pa", conditions=q.TARGETS)
    assert (q.stage_counts(pa)["shards"], q.stage_counts(pa)["episodes"]) == (38, 1368)
    # 파일럿 (b) 첫 측정은 CLI 기본값처럼 주기 {5, 1} 계획으로 만든다(동결 계획은 그 결과로 {5, 2}가 되었다)
    plan51 = q.plan_for([5, 1], 4096)
    pb = q.settings_layout(prereg, plan51, q.pilot_b_settings(plan51), prefix="s5pb", n_maps=2, seeds=[0])
    pb2 = q.settings_layout(prereg, plan51, q.pilot_b_settings(plan51, "after_cap"), prefix="s5pb", n_maps=2, seeds=[0])
    assert [(q.stage_counts(x)["shards"], q.stage_counts(x)["episodes"]) for x in (pb, pb2)] == [(5, 70), (2, 28)]
    assert [s["label"] for s in pb["shards"]] == ["c0.5_p5", "c0.5_p1", "c1.0_p5", "c1.0_p1", "KF00"]
    cur = {"method": "CUR", "candidate": "CUR", "transport": None, "stage": "pilot_c"}
    pc = q.settings_layout(prereg, plan, [cur], prefix="s5t")
    pd = q.settings_layout(prereg, plan, [cur], prefix="s5pd", conditions=q.TARGETS, fault="20")
    assert (q.stage_counts(pc)["shards"], q.stage_counts(pc)["episodes"]) == (1, 84)
    assert (q.stage_counts(pd)["shards"], q.stage_counts(pd)["episodes"]) == (1, 36)
    assert pd["fault_s_f"] == "20" and pd["shards"][0]["fault"] == "F1" and pc["shards"][0]["shard"] == "s5t_CUR"
    # tune_c: IK-B 한 실행(전송과 옵션은 기록에서)
    T = q.tune_mod()
    ik = plan["methods"]["IK"]["candidates"][3]["options"]
    beta = plan["methods"]["P5"]["candidates"][0]["options"]["budget_beta"]
    rec = {"transport": "TCP08", "ikb_options": T.ikb_options(ik, beta, plan["ik_dp_max_units"])}
    tc = q.derived_layout(prereg, "tune_c", rec)
    assert (q.stage_counts(tc)["shards"], q.stage_counts(tc)["episodes"]) == (1, 84)
    assert all(v["share"] == "iknap_dist" and v["share_options"]["ik_cap"] == "budget" for v in tc["custom"].values())
    assert 11 + 51 + 1 == 63
    with pytest.raises(q.QueueError, match="sealed split"):
        q.settings_layout(prereg, plan, [cur], prefix="test_id_x")
    with pytest.raises(q.QueueError, match="sealed split"):
        q.settings_layout(prereg, dict(plan, split="test_family"), [cur])


def test_s5_queue_tiny_plan_carries_f1_into_the_harness(q, prereg):
    """합성 계획(지도 1장, 조건 1개): 25결정 기록, F1 계획의 키와 새 계획 이름, 래퍼를 거친 하네스 계획의 faults, 환경 기대값 경로."""
    plan = _plan(q)
    cur = {"method": "CUR", "candidate": "CUR", "transport": None, "stage": "pilot_c"}
    kw = dict(prefix="s5x", conditions=["rate1e4"], n_maps=1, seeds=[0])
    lay0 = q.settings_layout(prereg, plan, [cur], **kw)
    lay1 = q.settings_layout(prereg, plan, [cur], fault="20", **kw)
    (sh0, p0), = q.plans_for(prereg, lay0)
    (sh1, p1), = q.plans_for(prereg, lay1)
    assert p0["checkpoints"] == [25] and "faults" not in p0 and sh0["fault"] == "F0" and len(p0["maps"]) == 1
    assert p1["faults"] == "f1" and p1["fault_s_f"] == "20" and sh1["fault"] == "F1" and p1["plan_id"] != p0["plan_id"]
    assert p1["maps"] == p0["maps"] and p1["units"] == p0["units"]
    h, rb = q.Q3.harness(), q.Q3.runner()
    unit = p1["units"][0]
    assert "faults" not in h.build_plan(rb.unit_args(h, p1, unit, None))        # 래퍼 없이는 F1이 하네스에 닿지 않는다
    hp = h.build_plan(q.f1_unit_args(rb.unit_args)(h, p1, unit, None))
    assert hp["faults"] == "f1" and hp["fault_s_f"]["single"] == 20
    orig = (rb.unit_args, h.build_plan, h.episode_conditions)
    src = q.Q3.code_hashes()["arm_source_sha256"]
    exp = q.expectations(prereg, lay1, [(sh1, p1)], src)
    assert (rb.unit_args, h.build_plan, h.episode_conditions) == orig           # 기대값 계산 뒤 하네스 함수를 되돌린다
    assert list(exp["by_condition"]) == list(lay1["custom"]) and "episodes were not run" in exp["note"]
    # 검토 B1: F1 기대값의 fault_config_sha256은 하네스가 F1 행에 적는 값(_digest({"f1": fault_spec}))이어야 한다
    exp0 = q.expectations(prereg, lay0, [(sh0, p0)], src)
    rb.unit_args = q.f1_unit_args(orig[0])                                       # 고치기 전 래퍼(F1 인자만 더함)
    try:
        assert q.Q3.expectations(prereg, lay0, [(sh0, p0)], src) == exp0         # F0 기대값은 예전과 같다
    finally:
        rb.unit_args = orig[0]
    T3 = q._T3                                                                  # S3 조정 도구(판정기 expected_unit과 같은 함수)
    (cname,) = list(lay1["custom"])
    want1 = T3.expected_unit(dict(exp, harness_sha256="h"), cname, unit["model"])["conditions"]   # 동결 때 붙는 하네스 해시
    want0 = T3.expected_unit(dict(exp0, harness_sha256="h"), list(lay0["custom"])[0], unit["model"])["conditions"]
    fspec = hp["fault_specs"][unit["profile"]]
    assert want1["fault_config_sha256"] == h._digest({"f1": fspec}) != want0["fault_config_sha256"]
    assert {k: v for k, v in want1.items() if k != "fault_config_sha256"} == {
        k: v for k, v in want0.items() if k != "fault_config_sha256"}                # F1이 바꾸는 조건 칸은 고장 해시 하나
    # 하네스 행과 같은 경로: 4.2절 일정으로 reset한 뒤 run_episode처럼 episode_conditions(fault_spec=...)를 부른다
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    args = q.f1_unit_args(rb.unit_args)(h, p1, unit, None)
    suite = hp["_suite"]
    map_id = suite.ids[0]
    share, opts = hp["_share"]
    setup = h.policy_setup(unit["policy"])
    loaded = suite.load(map_id)
    kw = h.env_kwargs(args, setup, loaded.metadata)
    if hp["_checkpoints"]:
        kw = dict(kw, checkpoint_decisions=hp["_checkpoints"])
    env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES[unit["rules"]]),
                  link_profile=unit["profile"], protocol=h.make_protocol(args, unit["protocol"], unit["profile"]),
                  link_seed_salt=h.map_salt(map_id), share_policy=share, share_options=opts, **kw)
    try:
        sched = h.f1_schedule(map_id, int(unit["seed"]), int(env.num_agents), fspec["s_f"])
        env.reset(seed=int(unit["seed"]), options={"gen2": {"fault_schedule": sched}})
        row_cond = {k: v for k, v in h._jsonable(h.episode_conditions(env, int(args.horizon), fault_spec=fspec)).items()
                    if k not in ("map_sha256", "map_content_sha256")}
    finally:
        env.close()
    assert row_cond == want1
    assert want0 != row_cond                                                     # 고치기 전 기대값(F0 해시)은 F1 행과 어긋났다


def _harness_unit_conditions(q, plan, unit):
    """하네스 경로 한 단위: F1 인자를 더한 실행 인자, 하네스 계획, 환경, (F1이면 4.2절 일정으로) reset, ``episode_conditions``."""
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    h, rb = q.Q3.harness(), q.Q3.runner()
    args = q.f1_unit_args(rb.unit_args)(h, plan, unit, None)
    hp = h.build_plan(args)
    fspec = (hp.get("fault_specs") or {}).get(unit["profile"])
    suite = hp["_suite"]
    map_id = suite.ids[0]
    share, opts = hp["_share"]
    loaded = suite.load(map_id)
    kw = h.env_kwargs(args, h.policy_setup(unit["policy"]), loaded.metadata)
    if hp["_checkpoints"]:
        kw = dict(kw, checkpoint_decisions=hp["_checkpoints"])
    if h.raw_obs_needed(share, opts):
        kw = dict(kw, raw_obs=True)
    env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES[unit["rules"]]), link_profile=unit["profile"],
                  protocol=h.make_protocol(args, unit["protocol"], unit["profile"]), link_seed_salt=h.map_salt(map_id),
                  share_policy=share, share_options=opts, **kw)
    try:
        opt = None if fspec is None else {"gen2": {"fault_schedule": h.f1_schedule(map_id, int(unit["seed"]),
                                                                                    int(env.num_agents), fspec["s_f"])}}
        env.reset(seed=int(unit["seed"]), options=opt)
        cond = {k: v for k, v in h._jsonable(h.episode_conditions(env, int(args.horizon), fault_spec=fspec)).items()
                if k not in ("map_sha256", "map_content_sha256")}
    finally:
        env.close()
    return cond, fspec


def test_s5_queue_mixed_f0_f1_layout_expectations_follow_the_harness(q, prereg):
    """재검토 m1: 평가처럼 F0과 F1 조건이 한 배치에 섞이고 ``s_f``가 조건별 표일 때도 단위마다 기대값이 하네스 경로와 같다.
    고장 해시는 공통 칸에서 조건별 칸으로 옮겨 가고, 기대값 계산 중 예외가 나도 하네스 함수 셋을 되돌린다."""
    plan, T3 = _plan(q), q._T3
    h, rb = q.Q3.harness(), q.Q3.runner()
    cur = {"method": "CUR", "candidate": "CUR", "transport": None, "stage": "pilot_c"}
    base = q.settings_layout(prereg, plan, [cur], prefix="s5x", conditions=["rate1e4", "loss30"], n_maps=1, seeds=[0])
    cval = {c: base["custom"][f"s5x_CUR_{prereg['conditions'][c]['prefix']}"] for c in ("rate1e4", "loss30")}
    custom, arm_of, shards = {}, {}, []
    for c, f1 in (("rate1e4", False), ("rate1e4", True), ("loss30", True)):
        name = f"s5e_CUR_{prereg['conditions'][c]['prefix']}" + ("_f1" if f1 else "")
        custom[name] = copy.deepcopy(cval[c])
        arm_of[name] = ["CUR", c + ("+f1" if f1 else "")]
        shards.append({"shard": f"{name}_s0", "arm": "CUR", "cell": arm_of[name][1], "cond": c, "fault": "F1" if f1 else "F0",
                       "seed": 0, "conditions": [name], "seeds": [0], "baselines": ["R1"], "priority": 1, "required": True,
                       "est_hours": 0.0, "stage": "eval", "heavy": False, "episodes": 1})
    lay = {"split": base["split"], "max_maps": 1, "maps": base["maps"], "custom": custom, "condition_arm": arm_of,
           "shards": shards, "fault_s_f": "rate1e4=16,sub_ghz_lowrate=18,loss30=21"}
    plans = q.plans_for(prereg, lay)
    src = q.Q3.code_hashes()["arm_source_sha256"]
    orig = (rb.unit_args, h.build_plan, h.episode_conditions)
    exp = dict(q.expectations(prereg, lay, plans, src), harness_sha256="h")
    assert (rb.unit_args, h.build_plan, h.episode_conditions) == orig
    assert "fault_config_sha256" not in exp["conditions_common"]
    seen = {}
    for _sh, p in plans:
        for u in p["units"]:
            cond, fspec = _harness_unit_conditions(q, p, u)
            assert T3.expected_unit(exp, u["condition"], u["model"])["conditions"] == cond
            seen[u["condition"]] = None if fspec is None else fspec["s_f"]
    assert seen == {"s5e_CUR_r4": None, "s5e_CUR_r4_f1": 16, "s5e_CUR_l30_f1": 21}  # 조건별 표의 s_f가 프로필마다 쓰였다
    broken = dict(lay, custom={k: v for k, v in custom.items() if not k.endswith("_f1")})
    with pytest.raises(KeyError):
        q.expectations(prereg, broken, plans, src)
    assert (rb.unit_args, h.build_plan, h.episode_conditions) == orig            # 예외가 나도 되돌린다


def test_s5_queue_preselect_and_selection_on_synthetic_episodes(q):
    """전송 사전 선택, 5.3절 선택(P5는 생성 바이트 한도 포함), 선택 기록(IK-B 파생), FAIL-INFEAS, CUR 실패."""
    plan, T = _plan(q), q.tune_mod()
    eps, failed, names, chosen = synth_all(q, plan)
    pre = q.preselect(plan, eps, failed)
    assert pre["transports"] == chosen
    assert pre["methods"]["IK"]["table"]["T1"]["state"] == "infeasible" and pre["methods"]["IK"]["any_feasible"]
    both = q.preselect(plan, eps, failed | {f"{names['KF'][0]}_T1", f"{names['KF'][0]}_TCP08"})
    assert both["transports"]["KF"] == "T1" and both["methods"]["KF"]["any_feasible"] is False   # 둘 다 불가면 T1
    res = q.select_tuning(plan, eps, failed)
    assert res["status"] == "SELECTED" and res["transports"] == chosen
    sel = res["selected"]
    assert sel["P5"]["chosen"] == names["P5"][2] and sel["P5"]["table"][names["P5"][1]]["state"] == "bytes"
    assert all(sel[m]["chosen"] == names[m][3] for m in ("KF", "KT", "IK"))
    rec = q.selected_record(plan, res, "a" * 64)
    assert rec["status"] == "SELECTED" and rec["arm_source_sha256"] == "a" * 64
    assert rec["P5"]["candidate"] == names["P5"][2] and rec["P5"]["beta"] == rec["P5"]["options"]["budget_beta"]
    assert all(rec[m]["candidate"] == names[m][3] and rec[m]["transport"] == chosen[m] for m in ("KF", "KT", "IK"))
    want = T.ikb_options(rec["IK"]["options"], rec["P5"]["beta"], plan["ik_dp_max_units"])
    assert rec["IKB"] == {"transport": "TCP08", "options": want}
    assert (want["window"], want["stall_floor_s"], want["stall_kappa"], want["ik_cap"]) == (3, 10.0, 2.0, "budget")
    assert rec["ik_periods"] == list(plan["ik_periods"]) and rec["ik_dp_max_units"] == plan["ik_dp_max_units"]
    assert q.Q3.refuse_nulls({"selected": rec}) is None
    # 한 방법이라도 실행 가능한 설정이 없으면 FAIL-INFEAS, 기록은 사유만
    bad = q.select_tuning(plan, eps, failed | set(names["P5"]))
    assert bad["status"] == "FAIL-INFEAS" and "P5" in bad["reason"]
    assert q.selected_record(plan, bad, "a" * 64) == {"status": "FAIL-INFEAS", "arm_source_sha256": "a" * 64, "reason": bad["reason"]}
    with pytest.raises(ValueError, match="CUR"):
        q.preselect(plan, eps, failed | {"CUR"})
    with pytest.raises(ValueError, match="CUR"):
        q.preselect(plan, {k: v for k, v in eps.items() if k != "CUR"}, failed)
    # 선택 설정의 에피소드가 무익 검사 입력으로 간다(P5, H37, KF, KT, IK와 S5 CUR)
    mine, cur = q.futility_inputs(plan, eps, rec)
    assert set(mine) == {"P5", "H37", "KF", "KT", "IK"} and cur is eps["CUR"]
    assert mine["P5"] is eps[names["P5"][2]] and mine["KT"] is eps[f"{names['KT'][3]}_TCP08"] and mine["H37"] is eps["H37"]


def test_s5_queue_futility_inputs_reach_the_judge(q):
    """S5 조정 에피소드와 S4 쪽 에피소드가 판정기 ``futility_check``에 맞는 모양으로 간다(통과, 무익, 자료 불량, 포함 팔 빠짐)."""
    plan, g = _plan(q), q.g5_mod()
    eps, failed, names, _chosen = synth_all(q, plan)
    rec = q.selected_record(plan, q.select_tuning(plan, eps, failed), "a" * 64)
    mine, cur = q.futility_inputs(plan, eps, rec)
    s4_eps = {"MB": synth_ep(q, plan, 1.05), "MO": synth_ep(q, plan, 1.0), "DC": synth_ep(q, plan, 1.1)}      # SH는 SELECTED가 아니다
    episodes, included, expected = q.futility_sets(g, mine, s4_eps)
    assert included == ["MB", "MO", "DC", "KF", "KT", "IK"] and expected == included and "SH" not in episodes
    ok = g.futility_check(episodes, cur, dict(cur), included, expected_included=expected)
    assert ok["status"] == "PASS" and ok["futility_deltas"] and all(v < 0 for v in ok["futility_deltas"].values())
    assert set(ok["futility_deltas"]) == {f"{x}|{c}" for x in included for c in ("rate1e4", "sub_ghz_lowrate")}
    worse = g.futility_check(dict(episodes, P5=synth_ep(q, plan, 1.3)), cur, dict(cur), included, expected_included=expected)
    assert worse["status"] == "FAIL-FUTILE"
    short = dict(episodes, KF={k: v for k, v in list(episodes["KF"].items())[:-1]})
    data = g.futility_check(short, cur, dict(cur), included, expected_included=expected)
    assert data["status"] == "FAIL-DATA" and data["futility_deltas"] is None
    no_mo = {k: v for k, v in s4_eps.items() if k != "MO"}                      # 필수 MO가 빠진 S4 쪽 입력은 포함 목록이 기대와 달라 거부
    eps2, inc2, exp2 = q.futility_sets(g, mine, no_mo)
    assert "MO" in exp2 and "MO" not in inc2
    assert g.futility_check(eps2, cur, dict(cur), inc2, expected_included=exp2)["status"] == "FAIL-DATA"


def _tune_row(q, plan, custom, cname, cond, map_id, seed, source, cache, bapp=1000, d95=500):
    """합성 조정 행(S3 행 검사, 팔 식별, 에피소드 읽기를 통과하는 최소 모양). ``condition``은 실제 실행기처럼 표시 이름
    (``정책|규칙|링크|전송``)이고 계획의 조건 이름이 아니다(2026-12-18: 계획 이름으로 만든 합성 행 때문에 읽기 결함을 놓쳤다)."""
    from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
    T3 = q.tune_mod().s3()
    if cname not in cache:
        cache[cname] = arm_identity_from_setting(T3.setting_of(custom), custom["profile"], source=source)
    ident = cache[cname]
    opts, policy = ident["identity"]["share_options"], custom["share"]
    return {"split": plan["split"], "map_id": map_id, "map_sha256": plan["maps"]["sha256"][map_id], "seed": seed,
            "policy": "r1_local_window", "rules": "off", "horizon": 1200, "num_agents": 16, "link_profile": custom["profile"],
            "condition": f"r1_local_window|off|{custom['profile']}|e2e_message_arq", "d95": d95, "censored": False,
            "coverage_trace": [0.5] * (d95 - 1) + [0.96],
            "share_policy": policy, "share_options": opts, "arm_identity": ident["identity"], "arm_id": ident["arm_id"],
            "gen2": {"encoding": "compact", "share": {"policy": policy, "options": T3.recorded_options(policy, opts)},
                     "checkpoints": {"25": {"decision": 25, "carried": False, "app_bytes_generated": 40, "control_app_bytes": 5}},
                     "transport": {"app_bytes_generated": bapp}}}


def test_s5_queue_tuning_episodes_reads_rows_against_the_freeze(q, prereg, tmp_path, monkeypatch):
    """조정 행 읽기: 설정 키별 에피소드, 전송 필터, 최종 실패, 멈춘 대기열, 조건과 팔이 다른 행, 중복, 빠진 에피소드."""
    plan, T = _plan(q), q.tune_mod()
    source = "b" * 64
    sets = [s for s in q.tune_settings(plan) if s["method"] == "KF" and s["candidate"] in ("KF00", "KF01")]
    layout = q.settings_layout(prereg, plan, sets)
    assert [s["setting"] for s in layout["shards"]] == ["KF00_T1", "KF00_TCP08", "KF01_T1", "KF01_TCP08"]
    shards = [dict(sh, plan_id="0" * 12, plan_sha256="0" * 64, units={}) for sh in layout["shards"]]
    frozen = {"split": layout["split"], "maps": layout["maps"], "map_families": {}, "custom_conditions": layout["custom"],
              "condition_arm": layout["condition_arm"], "shards": shards}
    pre = copy.deepcopy(prereg)
    pre["phase2_freeze"].update(plans={"tune": frozen}, expect={"tune": {"x": 1}}, harness_sha256="h" * 64, arm_source_sha256=source)
    cache = {}
    rows = {sh["shard"]: [_tune_row(q, plan, layout["custom"][cn], cn, cond, m, s, source, cache)
                          for cn, cond in zip(sh["conditions"], plan["conditions"]) for m in plan["maps"]["ids"] for s in plan["seeds"]]
            for sh in layout["shards"]}
    monkeypatch.setattr(T.s3(), "read_stage_rows",
                        lambda out, view, kind: (list(rows.get(view["phase2_freeze"]["plans"]["tune"]["shards"][0]["shard"], [])), set(), []))

    def state(folder, **kw):
        folder.mkdir(exist_ok=True)
        (folder / "queue_state.json").write_text(json.dumps(dict({"stage": "tune_a", "ended": True}, **kw)), encoding="utf-8")
        return folder
    ta = state(tmp_path / "ta")
    eps, fail, problems = q.tuning_episodes(pre, plan, ta, "tune_a")
    assert problems == [] and fail == set() and sorted(eps) == ["KF00_T1", "KF00_TCP08"]
    assert all(len(v) == 84 for v in eps.values()) and eps["KF00_T1"][("rate1e4", plan["maps"]["ids"][0], 0)] == {
        "map_id": plan["maps"]["ids"][0], "seed": 0, "d95": 500, "censored": False, "bapp25": 40, "bctrl25": 5, "bapp": 1000}
    tb = state(tmp_path / "tb", stage="tune_b")                                   # tune_b: 고른 전송의 조각만
    eps, fail, problems = q.tuning_episodes(pre, plan, tb, "tune_b", {"KF": "T1"})
    assert problems == [] and sorted(eps) == ["KF01_T1"]
    # 대기열이 다른 단계의 출력이거나 멈췄거나 건너뛴 조각이 있으면 문제
    assert any("not a tune_a" in p for p in q.tuning_episodes(pre, plan, tb, "tune_a")[2])
    for extra in ({"stopped": True}, {"skipped": ["s5t_KF00_T1"]}):
        assert any("stopped or skipped" in p for p in q.tuning_episodes(pre, plan, state(tmp_path / "ts", **extra), "tune_a")[2])
    # 최종 실패 조각은 행이 없어도 문제가 아니고 실패 설정으로 돌아온다. 행이 모자란 설정은 문제
    saved = rows["s5t_KF00_TCP08"]
    rows["s5t_KF00_TCP08"] = []
    eps, fail, problems = q.tuning_episodes(pre, plan, state(tmp_path / "tf", failed_final=["s5t_KF00_TCP08"]), "tune_a")
    assert problems == [] and fail == {"KF00_TCP08"} and sorted(eps) == ["KF00_T1"]
    assert any("KF00_TCP08 has 0 of 84" in p for p in q.tuning_episodes(pre, plan, ta, "tune_a")[2])
    # 다른 조각의 행이 섞이거나(같은 링크라도 팔이 다르다) 같은 에피소드가 두 번 있으면 문제
    rows["s5t_KF00_TCP08"] = saved[:-1] + [rows["s5t_KF00_T1"][-1]]
    assert any("row arm id differs from the shard's expected arm" in p for p in q.tuning_episodes(pre, plan, ta, "tune_a")[2])
    # 행의 표시 이름(condition)은 읽지 않는다: 어떤 값이어도 링크와 팔로 조각 조건을 정한다
    rows["s5t_KF00_TCP08"] = [dict(r, condition="anything") for r in saved]
    assert q.tuning_episodes(pre, plan, ta, "tune_a")[2] == []
    # 검토 M1: 행의 링크 프로필이 조각 조건과 정확히 하나로 맞지 않으면(0개 또는 2개) 그 행을 버리고 문제로 남긴다
    rows["s5t_KF00_TCP08"] = saved
    pre2 = copy.deepcopy(pre)
    sh2 = next(s for s in pre2["phase2_freeze"]["plans"]["tune"]["shards"] if s["shard"] == "s5t_KF00_TCP08")
    c0, c1 = sh2["conditions"][:2]
    cc = pre2["phase2_freeze"]["plans"]["tune"]["custom_conditions"]
    p0 = cc[c0]["profile"]
    cc[c0] = dict(cc[c0], profile=cc[c1]["profile"])                              # c0 프로필 행은 0개, c1 프로필 행은 2개와 맞는다
    got = q.tuning_episodes(pre2, plan, ta, "tune_a")[2]
    assert any(f"link profile {p0!r} matches 0 of the shard's conditions" in p for p in got)
    assert any(f"link profile {cc[c1]['profile']!r} matches 2 of the shard's conditions" in p for p in got)
    rows["s5t_KF00_TCP08"] = saved[:-1] + [saved[0]]
    assert any("duplicate episode" in p for p in q.tuning_episodes(pre, plan, ta, "tune_a")[2])
    bad_arm = dict(saved[0], arm_id="0" * 12)
    rows["s5t_KF00_TCP08"] = [bad_arm] + saved[1:]
    assert any("arm_identity does not hash" in p for p in q.tuning_episodes(pre, plan, ta, "tune_a")[2])
    # 동결 값이 없으면(위상 0 사전등록) 읽지 않는다. 봉인 출력 폴더는 거부
    assert q.tuning_episodes(prereg, plan, ta, "tune_a")[2] == ["phase2_freeze.plans.tune or expect.tune is not frozen"]
    with pytest.raises(q.QueueError, match="sealed split"):
        q.tuning_episodes(pre, plan, tmp_path / "test_arena_out", "tune_a")


def _frozen_eval(layout):
    return {"shards": [{"shard": s["shard"], "plan_id": f"{i:012x}", "plan_sha256": f"{i:064x}"}
                       for i, s in enumerate(layout["shards"])]}


def test_s5_queue_eval_values_run_spec_layout_and_plan_hash(q, prereg, monkeypatch):
    """평가 값: 선택 기록에서 팔 x 조건 사전, 실행 값(포함 팔, IK 시간, ``--fault-s-f``), 조각 배치, 평가 계획 해시와 동결 대조."""
    plan, T = _plan(q), q.tune_mod()
    eps, failed, _names, _chosen = synth_all(q, plan)
    rec = q.selected_record(plan, q.select_tuning(plan, eps, failed), "a" * 64)
    s4p = q.s4_prereg()
    arms = ["P5", "H37", "CUR", "MB", "MO", "DC", "SH", "KF", "KT", "IK", "IK-B"]
    vals = q.eval_arm_values(prereg, plan, s4p, rec, arms)
    assert list(vals) == arms and q.Q3.refuse_nulls({"values": vals}) is None
    assert all(set(v) == set(prereg["evaluation"]["conditions"]) for v in vals.values())
    ik, ikb, kf = vals["IK"]["rate1e4"], vals["IK-B"]["rate1e4"], vals["KF"]["rate1e4"]
    assert ik["share"] == ikb["share"] == "iknap_dist" and ikb["share_options"]["ik_cap"] == "budget" and ik != ikb
    assert kf["share"] == "kang_fallback" and kf["protocol"] == plan["transports"][rec["KF"]["transport"]]["protocol"]
    assert vals["P5"]["rate1e4"]["share_options"]["budget_beta"] == rec["P5"]["beta"]
    # 실행 값: 선택 기록과 파일럿 보고가 없으면 거부
    pre = copy.deepcopy(prereg)
    with pytest.raises(q.QueueError, match="not SELECTED"):
        q.eval_run_spec(pre)
    pre["phase2_freeze"]["selected"] = rec
    with pytest.raises(q.QueueError, match=r"pilot_reports\.c"):
        q.eval_run_spec(pre)
    period = str(int(rec["IK"]["options"]["period_s"]))
    pre["phase2_freeze"]["pilot_reports"] = {"c": {"rule": "single", "s_f": 22, "rows_sha256": "0" * 64},
                                             "b": {"ik_s_by_period": {"5": 71.0, "2": 83.0}}}
    run = q.eval_run_spec(pre)
    assert run["include"] == ["DC", "SH"] and run["fault_s_f"] == "22" and run["ik_s"] == {"5": 71.0, "2": 83.0}[period]
    assert run["arms"] == run["downscale"]["arms"] and run["policies"] == run["downscale"]["policies"]
    assert ("IK-B" in run["arms"]) == run["downscale"]["ik_b_included"] and {"MB", "MO", "DC", "SH", "KF", "KT", "IK"} <= set(run["arms"])
    infeasible = copy.deepcopy(s4p)
    infeasible["phase2_freeze"]["selected"]["literature"]["MB"]["status"] = "FAIL-INFEAS"
    monkeypatch.setattr(q, "s4_prereg", lambda: infeasible)
    with pytest.raises(q.QueueError, match="FAIL-INFEAS"):
        q.eval_run_spec(pre)
    monkeypatch.undo()
    # 조각 배치
    lay = q.eval_stage_layout(pre, run)
    n_arms, shards = len(run["arms"]), lay["shards"]
    assert lay["split"] == "val_v2" and lay["maps"] == s4p["evaluation"]["maps"]["ids"] and len(lay["maps"]) == 30
    assert len(shards) == n_arms * 10 * 5 and len({s["shard"] for s in shards}) == len(shards)
    assert all(s["shard"].startswith("s5e_") and s["stage"] == "eval" and len(s["conditions"]) == 1 for s in shards)
    assert lay["fault_s_f"] == "22" and {s["shard"] for s in shards if s["fault"] == "F1"} == {
        s["shard"] for s in shards if s["conditions"][0].endswith("_f1")}
    assert all(lay["condition_arm"][s["conditions"][0]] == [s["arm"], s["cell"]] for s in shards)
    assert {(s["priority"], s["required"]) for s in shards if s["arm"] == "IK-B"} <= {(2, False)}
    assert {(s["priority"], s["required"]) for s in shards if s["arm"] != "IK-B"} == {(1, True)}
    assert q.Q3.refuse_nulls({"custom": lay["custom"], "condition_arm": lay["condition_arm"]}) is None
    # 평가 계획 해시: 조각 순서와 무관하고 조각 계획, 결함 시점 값, 팔, 정책이 바뀌면 달라진다
    frozen = _frozen_eval(lay)
    h = q.eval_plan_hash(frozen, run)
    assert len(h) == 64 and q.eval_plan_hash({"shards": frozen["shards"][::-1]}, run) == h
    tampered = {"shards": [dict(frozen["shards"][0], plan_sha256="f" * 64)] + frozen["shards"][1:]}
    assert q.eval_plan_hash(tampered, run) != h
    assert len({q.eval_plan_hash(frozen, dict(run, fault_s_f="23")), q.eval_plan_hash(frozen, dict(run, arms=run["arms"][:-1])),
                q.eval_plan_hash(frozen, dict(run, policies=["R1"])), h}) == 4
    # 판정기(g5_decide)가 따로 구현한 계산이 이 도구의 계산과 같은 값을 낸다(재감사 N4). 조각 순서, 변형 모두 같다
    g = q.g5_mod()
    assert g.evaluation_plan_hash(frozen, run) == h and g.evaluation_plan_hash({"shards": frozen["shards"][::-1]}, run) == h
    for variant in (dict(run, fault_s_f="23"), dict(run, arms=run["arms"][:-1]), dict(run, policies=["R1"]), dict(run, ik_s=None)):
        assert g.evaluation_plan_hash(frozen, variant) == q.eval_plan_hash(frozen, variant)
    assert g.evaluation_plan_hash(tampered, run) == q.eval_plan_hash(tampered, run) != h
    assert g.plan_hash_problems({"phase2_freeze": {"plans": {"eval": frozen}, "eval_run": run, "evaluation_plan_sha256": h}}) == []
    # 동결 대조: 해시가 같으면 통과, 다르면 FAIL-FREEZE
    monkeypatch.setattr(q.Q3, "source_problems", lambda p: [])
    p2 = {"harness_sha256": "h", "source_sha256": "s", "arm_source_sha256": "a", "eval_run": run, "evaluation_plan_sha256": h,
          "plans": {"tune": {"shards": []}, "eval": frozen}, "expect": {"tune": {"x": 1}, "eval": {"x": 1}}}
    ok = {"phase": 2, "phase2_freeze": p2}
    q.check_stage(ok, "eval")
    q.check_stage(dict(ok, phase=2), "tune_a")                                   # 위상 2에서도 조정 단계 대조는 통과
    for change in ({"evaluation_plan_sha256": "0" * 64}, {"eval_run": dict(run, fault_s_f="23")},
                   {"plans": {"tune": {"shards": []}, "eval": tampered}}):
        with pytest.raises(q.QueueError, match="FAIL-FREEZE: the evaluation plan hash"):
            q.check_stage({"phase": 2, "phase2_freeze": dict(p2, **change)}, "eval")
    with pytest.raises(q.QueueError, match="needs the phase-2 prereg"):
        q.check_stage(dict(ok, phase=1), "eval")
    with pytest.raises(q.QueueError, match="phase1|prereg phase 1"):
        q.check_stage(dict(ok, phase=0), "tune_a")
    with pytest.raises(q.QueueError, match=r"missing \['eval_run'\]"):
        q.check_stage({"phase": 2, "phase2_freeze": {k: v for k, v in p2.items() if k != "eval_run"}}, "eval")
    with pytest.raises(q.QueueError, match="null at"):
        q.check_stage({"phase": 2, "phase2_freeze": dict(p2, expect={"tune": {"x": 1}, "eval": {"x": None}})}, "eval")
    monkeypatch.setattr(q.Q3, "source_problems", lambda p: ["arm_source_sha256 now aaaa differs from the frozen bbbb"])
    with pytest.raises(q.QueueError, match="arm_source_sha256 now"):             # 코드가 동결 뒤에 바뀌면 거부
        q.check_stage(ok, "eval")


def test_s5_queue_pilot_reports_need_the_raw_row_hash_and_pilot_gate(q, prereg, tmp_path, monkeypatch):
    """파일럿 (a)~(d) 보고: 단위 행 파일 해시(``rows_sha256``)가 들어가고 허용 열만 쓰며, 조정 동결 전에는 네 보고와 (b)의 최종 결정이 필요하다."""
    plan, T = _plan(q), q.tune_mod()
    out = tmp_path / "pilot"
    frozen = {}
    monkeypatch.setattr(q, "read_stage_record", lambda o, stage: dict(stage_rec[stage]))
    monkeypatch.setattr(q, "derived_context", lambda p, stage, rec: (None, None, frozen[rec.get("_ctx", stage)]))
    stage_rec = {}

    def units(shard, per_unit, root=out):
        d = root / shard / "results" / "units"
        d.mkdir(parents=True, exist_ok=True)
        blob = b""
        for u in sorted(per_unit):
            data = ("\n".join(json.dumps(r) for r in per_unit[u]) + "\n").encode("utf-8")
            (d / f"{u}.jsonl").write_bytes(data)
            blob += data
        return {u: {"condition": "c", "model": "m", "seed": 0} for u in per_unit}, blob
    # (c): CUR 84 에피소드를 단위 두 개로. 목표 조건의 d95가 모두 400이면 s_f = floor(0.25 x 400 + 0.5) = 100(단일 값)
    rows = [{"link_profile": c, "d95": 400} for c in plan["conditions"] for _ in range(12)]
    uc, blob_c = units("s5t_CUR", {"u0": rows[:42], "u1": rows[42:]})
    frozen["pilot_c"], stage_rec["pilot_c"] = {"shards": [{"shard": "s5t_CUR", "units": uc}]}, {"stage": "pilot_c"}
    rep_c = q.pilot_report(prereg, "c", out)
    assert rep_c["rows_sha256"] == hashlib.sha256(blob_c).hexdigest() and rep_c["cur_units"] == ["u0", "u1"]
    assert (rep_c["rule"], rep_c["s_f"]) == ("single", 100) and q.fault_text(rep_c) == "100"
    (out / "s5t_CUR" / "results" / "units" / "u1.jsonl").unlink()                # 끝나지 않은 단위가 있으면 보고하지 않는다
    with pytest.raises(q.QueueError, match="u1 has no finished rows"):
        q.pilot_report(prereg, "c", out)
    # (d): F1 CUR. s_f + 10 = 110 시점의 carried와 검열 수를 센다
    stage_rec["pilot_d"] = {"stage": "pilot_d", "report_c": rep_c}
    rows_d = [{"link_profile": c, "censored": bool(i % 4 == 0), "gen2": {"checkpoints": {"110": {"carried": bool(i % 2 == 0)}}}}
              for c in q.TARGETS for i in range(12)]
    ud, blob_d = units("s5pd_CUR", {"u0": rows_d})
    frozen["pilot_d"] = {"shards": [{"shard": "s5pd_CUR", "units": ud}]}
    rep_d = q.pilot_report(prereg, "d", out)
    assert rep_d["rows_sha256"] == hashlib.sha256(blob_d).hexdigest() and rep_d["s_f_by_condition"] == {c: 100 for c in q.TARGETS}
    assert rep_d["conditions"]["rate1e4"] == {"episodes": 12, "censored": 3, "carried_true": 6}
    # (a): KF00(T1)가 목표 조건 에피소드 전부에서 R 진입이 0이면 표에 적고 격자는 바꾸지 않는다
    rows_a = [{"link_profile": c, "gen2": {"share": {"kf_r_entries": 0, "relay_robot_s": 0.0, "direct_robot_s": 9.0}}}
              for c in q.TARGETS for _ in range(12)]
    ua, blob_a = units("s5pa_KF00_T1", {"u0": rows_a})
    frozen["pilot_a"] = {"shards": [{"shard": "s5pa_KF00_T1", "candidate": "KF00", "transport": "T1", "units": ua}]}
    stage_rec["pilot_a"] = {"stage": "pilot_a"}
    rep_a = q.pilot_report(prereg, "a", out)
    assert rep_a["rows_sha256"] == hashlib.sha256(blob_a).hexdigest() and rep_a["table"]["cells"]["KF00|T1|loss30"]["episodes"] == 12
    assert {f["condition"] for f in rep_a["rule"]["flags"]} == set(q.TARGETS) and rep_a["rule"]["grid_changed"] is False

    # (b): 풀이 시간 측정과 조건별 비 규칙. 행의 T_ep는 wall_seconds, 풀이 시간과 W는 자식이 쓴 측정 폴더에서 온다
    def round_b(folder, labels, t_ep, w, measure="initial", cap=4096, ctx="b1"):
        shards, rec = [], {"stage": "pilot_b", "measure": measure, "ik_periods": [5, 1], "ik_dp_max_units": cap, "_ctx": ctx}
        for lab in labels:
            u = f"{lab.replace('.', '')}_u"
            kf = lab == "KF00"                                                   # 실제 KF00 행: ik_solves 열이 없고 풀이 기록도 비어 있다
            share = {} if kf else {"ik_solves": len(w)}
            rws = [{"link_profile": "rate1e4", "wall_seconds": t_ep[lab], "gen2": {"share": share}} for _ in range(2)]
            un, _b = units(f"s5pb_{lab}", {u: rws}, folder)
            shards.append({"shard": f"s5pb_{lab}", "label": lab, "units": un})
            (folder / "measure").mkdir(parents=True, exist_ok=True)
            ep = {"T_solve": 0.0, "W": []} if kf else {"T_solve": 5.0, "W": w}
            (folder / "measure" / f"{u}.json").write_text(json.dumps({"unit_id": u, "episodes": [ep] * 2}), encoding="utf-8")
        frozen[ctx] = {"shards": shards}
        (folder).mkdir(exist_ok=True)
        (folder / "stage_pilot_b.json").write_text(json.dumps(rec), encoding="utf-8")
        return rec
    monkeypatch.undo()
    monkeypatch.setattr(q, "derived_context", lambda p, stage, rec: (None, None, frozen[rec.get("_ctx", stage)]))
    labels = ["c0.5_p5", "c0.5_p1", "c1.0_p5", "c1.0_p1", "KF00"]
    f1 = tmp_path / "b1"
    rec1 = round_b(f1, labels, {"c0.5_p5": 70.0, "c0.5_p1": 100.0, "c1.0_p5": 70.0, "c1.0_p1": 100.0, "KF00": 60.0}, [10, 20])
    rep_b = q.pilot_report(prereg, "b", f1)
    assert rep_b["decision"]["action"] == "keep" and rep_b["effective"] == {"ik_periods": [5, 1], "ik_dp_max_units": 4096}
    assert rep_b["ik_s_by_period"] == {"5": 70.0, "1": 100.0} and len(rep_b["rows_sha256"]) == 64
    f2 = tmp_path / "b2"                                                         # r > 2이고 W가 1,024를 넘으면 상한을 낮춰 재측정
    round_b(f2, labels, {"c0.5_p5": 70.0, "c0.5_p1": 150.0, "c1.0_p5": 70.0, "c1.0_p1": 150.0, "KF00": 60.0}, [5000], ctx="b2")
    over = q.pilot_report(prereg, "b", f2)
    assert over["decision"]["action"] == "lower_cap_and_remeasure" and over["effective"] is None
    f3 = tmp_path / "b3"                                                         # W가 작으면 단계를 건너뛰고 period 2 대체
    round_b(f3, labels, {"c0.5_p5": 70.0, "c0.5_p1": 150.0, "c1.0_p5": 70.0, "c1.0_p1": 150.0, "KF00": 60.0}, [100], ctx="b3")
    fallback = q.pilot_report(prereg, "b", f3)
    assert fallback["decision"]["action"] == "period_fallback" and fallback["effective"] is None
    f4 = tmp_path / "b4"                                                         # 재측정(상한 1024)은 이전 폴더와 합쳐 최종 결정이 된다
    round_b(f4, ["c0.5_p1", "c1.0_p1"], {"c0.5_p1": 100.0, "c1.0_p1": 100.0}, [100], measure="after_cap", cap=1024, ctx="b4")
    merged = q.pilot_report(prereg, "b", f4, merge=[f2])
    assert merged["decision"]["action"] == "keep_lowered_cap" and merged["effective"] == {"ik_periods": [5, 1], "ik_dp_max_units": 1024}
    # 측정 길이가 행 수와 다르면 FAIL-DATA
    (f1 / "measure" / "c05_p5_u.json").write_text(json.dumps({"unit_id": "x", "episodes": [{"T_solve": 1.0, "W": [1]}]}), encoding="utf-8")
    with pytest.raises(q.QueueError, match="FAIL-DATA"):
        q.pilot_report(prereg, "b", f1)
    # 길이가 같아도 에피소드의 풀이 기록 수가 행의 ik_solves(여기서 2)와 다르면 FAIL-DATA(다른 정책을 짝지은 경우)
    (f1 / "measure" / "c05_p5_u.json").write_text(json.dumps({"unit_id": "x", "episodes": [{"T_solve": 1.0, "W": [1, 2, 3]}] * 2}),
                                                  encoding="utf-8")
    with pytest.raises(q.QueueError, match=r"3 logged solves but the row reports ik_solves=2 \(FAIL-DATA\)"):
        q.pilot_report(prereg, "b", f1)
    # ik_solves 열이 없는 행(KF00)에 풀이 기록이 붙어도 FAIL-DATA
    (f1 / "measure" / "c05_p5_u.json").write_text(json.dumps({"unit_id": "x", "episodes": [{"T_solve": 5.0, "W": [10, 20]}] * 2}),
                                                  encoding="utf-8")
    (f1 / "measure" / "KF00_u.json").write_text(json.dumps({"unit_id": "x", "episodes": [{"T_solve": 1.0, "W": [7]}] * 2}),
                                                encoding="utf-8")
    with pytest.raises(q.QueueError, match=r"1 logged solves but the row reports ik_solves=None \(FAIL-DATA\)"):
        q.pilot_report(prereg, "b", f1)

    # 조정 동결 전 조건
    good_b = {"effective": {"ik_periods": list(plan["ik_periods"]), "ik_dp_max_units": plan["ik_dp_max_units"]}}
    reps = {"a": {"x": 1}, "b": good_b, "c": {"y": 1}}
    with pytest.raises(q.QueueError, match=r"missing \['d'\]"):
        q.check_pilots({"phase2_freeze": {"pilot_reports": reps}}, plan)
    reps["d"] = {"z": 1}
    q.check_pilots({"phase2_freeze": {"pilot_reports": reps}}, plan)
    with pytest.raises(q.QueueError, match="no final decision"):
        q.check_pilots({"phase2_freeze": {"pilot_reports": dict(reps, b={"effective": None})}}, plan)
    other = {"effective": {"ik_periods": [5, 1], "ik_dp_max_units": plan["ik_dp_max_units"]}}   # 동결 계획은 {5, 2}
    with pytest.raises(q.QueueError, match="differs from the pilot"):
        q.check_pilots({"phase2_freeze": {"pilot_reports": dict(reps, b=other)}}, plan)


def test_s5_queue_measure_records_the_policy_each_reset_uses(q, monkeypatch, tmp_path):
    """파일럿 (b) 측정: ``Gen3Env`` 생성자가 정책을 두 번 더 만들어도 측정 파일에는 reset마다 그 에피소드가 쓰는 정책 하나만 들어간다
    (첫 판은 생성된 정책을 모두 세어 에피소드당 셋이 기록됐다)."""
    import sim2d_gen3.env as genv
    monkeypatch.setattr(genv, "make_policy", genv.make_policy)                 # install_measure가 바꾸는 전역을 시험 뒤 되돌린다
    monkeypatch.setattr(genv.Gen3Env, "reset", genv.Gen3Env.reset)
    small = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
    made = []
    orig_make = genv.make_policy
    monkeypatch.setattr(genv, "make_policy", lambda *a, **k: made.append(orig_make(*a, **k)) or made[-1])
    used = []

    def fake_run(_args):
        env = genv.Gen3Env(num_agents=2, link_profile="wifi24_office", **small)
        for s in (0, 1):
            env.reset(seed=s)
            env._gen3_share.solve_log = [(0.25 * (s + 1), 7 + s)]              # 이 에피소드의 정책에만 풀이 기록을 단다
            used.append(env._gen3_share)
        return 0
    h = SimpleNamespace(run=fake_run)
    rb = SimpleNamespace(load_harness=lambda: h, unit_args=lambda h_, plan, unit, out: SimpleNamespace())
    q.install_measure(rb, tmp_path / "measure")
    rb.unit_args(h, {}, {"unit_id": "u7"}, None)
    assert h.run(None) == 0
    eps = json.loads((tmp_path / "measure" / "u7.json").read_text(encoding="utf-8"))["episodes"]
    assert len(made) == 4 and len(used) == 2                                    # 생성 4번(생성자 2 + reset 2), 에피소드 2개
    assert eps == [{"T_solve": 0.25, "W": [7]}, {"T_solve": 0.5, "W": [8]}]


def test_s5_queue_write_phase2_keeps_other_lines_and_line_endings(q, prereg, tmp_path):
    """``phase2_freeze``와 ``phase``만 바뀌고 다른 줄은 글자 그대로이며, CRLF는 보존하고 표준 배치가 아니면 쓰지 않는다.
    출발점은 기록 전 사양 JSON의 표준 배치 글이다(작업 사본은 2026-12-18 조정 동결로 위상 1이 되었다)."""
    old = json.dumps(prereg, ensure_ascii=False, indent=1) + "\n"
    assert '\n "phase": 0,' in old
    assert "\r\n" not in old
    p = tmp_path / "prereg.json"
    p.write_text(old, encoding="utf-8", newline="")
    q.write_phase2(p, {"pilot_reports": {"c": {"s_f": 20}}, "selected": {"status": "X"}}, phase=1)
    new = p.read_text(encoding="utf-8")
    head = old[: old.index('\n "phase2_freeze"')]
    assert new.startswith(head.replace('\n "phase": 0,', '\n "phase": 1,', 1)) and new != old
    data, orig = json.loads(new), json.loads(old)
    assert data["phase"] == 1 and data["phase2_freeze"]["pilot_reports"] == {"c": {"s_f": 20}}
    assert data["phase2_freeze"]["selected"] == {"status": "X"}
    keep = lambda d: {k: v for k, v in d["phase2_freeze"].items() if k not in ("pilot_reports", "selected")}    # noqa: E731
    assert keep(data) == keep(orig)
    crlf = tmp_path / "crlf.json"
    crlf.write_bytes(old.replace("\n", "\r\n").encode("utf-8"))
    q.write_phase2(crlf, {"futility_deltas": {"a|b": 0.1}})
    raw = crlf.read_bytes()
    assert b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n") and json.loads(raw.decode("utf-8"))["phase"] == 0
    wide = tmp_path / "indent2.json"
    wide.write_text(json.dumps(orig, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    before = wide.read_bytes()
    with pytest.raises(q.QueueError, match="canonical layout"):
        q.write_phase2(wide, {"selected": {}})
    assert wide.read_bytes() == before


def test_s5_queue_select_command_writes_selection_once(q, prereg, tmp_path, monkeypatch):
    """``select``: 합성 에피소드에서 선택 기록과 보고를 쓰고 ``phase2_freeze.selected``는 한 번만 쓴다. 입력 문제는 INVALID."""
    plan = _plan(q)
    eps, failed, names, chosen = synth_all(q, plan)
    pre = copy.deepcopy(prereg)
    pre.update(phase=1)
    pre["phase2_freeze"]["arm_source_sha256"] = "a" * 64
    path = tmp_path / "prereg.json"
    path.write_text(json.dumps(pre, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    monkeypatch.setattr(q.Q3, "source_problems", lambda p: [])
    state = {"problems": []}
    monkeypatch.setattr(q, "tuning_episodes", lambda p, pl, o, stage, transports=None: (
        (eps, failed, list(state["problems"])) if stage == "tune_a" else ({}, set(), [])))
    out = tmp_path / "analysis_out"
    args = _args(prereg=str(path), tune_a="A", tune_b="B", tune_c=None, out_dir=str(out), write=False)
    assert q.cmd_select(args) == 0 and (out / "analysis" / "s5_selection.md").is_file()
    res = json.loads((out / "analysis" / "s5_selection.json").read_text(encoding="utf-8"))
    assert res["status"] == "SELECTED" and res["transports"] == chosen and res["record"]["P5"]["candidate"] == names["P5"][2]
    assert json.loads(path.read_text(encoding="utf-8"))["phase2_freeze"]["selected"] is None
    assert q.cmd_select(_args(**dict(vars(args), write=True))) == 0
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["phase2_freeze"]["selected"] == res["record"] and after["phase"] == 1
    assert {k: v for k, v in after.items() if k != "phase2_freeze"} == {k: v for k, v in pre.items() if k != "phase2_freeze"}
    with pytest.raises(q.QueueError, match="already written"):
        q.cmd_select(_args(**dict(vars(args), write=True)))
    state["problems"] = ["setting KF00_T1 has 3 of 84 episodes and no failure record"]
    assert q.cmd_select(args) == 1
    assert json.loads((out / "analysis" / "s5_selection.json").read_text(encoding="utf-8"))["status"] == "INVALID"
    with pytest.raises(q.QueueError, match="INVALID"):
        q.cmd_select(_args(**dict(vars(args), write=True)))
    monkeypatch.undo()                                                           # 동결 전 사전등록(위상 0)은 코드 해시 대조에서 거부
    rules_path = str(_canonical(tmp_path, prereg, "rules_prereg.json"))
    with pytest.raises(q.QueueError, match="FAIL-FREEZE"):
        q.cmd_select(_args(prereg=rules_path, tune_a="A", tune_b="B", tune_c=None, out_dir=str(out), write=False))
    with pytest.raises(q.QueueError, match="must be SELECTED"):
        q.cmd_futility(_args(prereg=rules_path, tune_a="A", tune_b="B", s4_tune_b="C", s4_tune_a=None, out_dir=None, write=False))


def _fake_run(q, monkeypatch, tmp_path, fail=()):
    """가짜 Popen: 두 번째 poll에서 끝나고(실패 조각은 코드 1) 성공하면 단위 행 파일을 만든다. 동시에 도는 무거운 조각 수를 기록한다."""
    out = tmp_path / "out"
    out.mkdir(parents=True)
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out))
    queue = [{"shard": n, "priority": p, "required": r, "est_hours": h, "plan": str(out / n / "plans" / "p.json"),
              "out_dir": str(out / n), "plan_id": "p", "plan_sha256": "s", "units": ["u1"], "heavy": hv}
             for n, p, r, h, hv in (("sA", 1, True, 3.0, True), ("sB", 1, True, 2.0, True), ("sC", 1, True, 1.0, False),
                                    ("sD", 2, False, 0.5, False))]
    by_plan = {e["plan"]: e for e in queue}
    log = {"cmds": [], "live": [], "max_heavy": 0, "max_live": 0}

    class Proc:
        pid = 4242

        def __init__(self, e):
            self.e, self.n = e, 0
            log["live"].append(e)
            log["max_heavy"] = max(log["max_heavy"], sum(1 for x in log["live"] if x["heavy"]))
            log["max_live"] = max(log["max_live"], len(log["live"]))

        def poll(self):
            self.n += 1
            if self.n < 2:
                return None
            log["live"].remove(self.e)
            if self.e["shard"] in fail:
                return 1
            units = Path(self.e["out_dir"]) / "results" / "units"
            units.mkdir(parents=True, exist_ok=True)
            (units / "u1.jsonl").write_text("{}\n", encoding="utf-8")
            return 0

    def popen(cmd, *a, **kw):
        log["cmds"].append(list(cmd))
        return Proc(by_plan[cmd[cmd.index("--plan") + 1]])
    fake_vq = lambda prereg, stage, o: [dict(e) for e in queue]                  # noqa: E731
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(q, "verify_queue", fake_vq)
    monkeypatch.setattr(q.Q3, "verify_queue", fake_vq)
    monkeypatch.setattr(q.Q3, "plan_file_problems", lambda qq, path: [])         # 계획 파일 내용 대조는 별도 시험이 본다
    monkeypatch.setattr(q.Q3, "time", SimpleNamespace(time=time.time, strftime=time.strftime, sleep=lambda s: None))
    return out, queue, log


def _events(out):
    return [json.loads(ln) for ln in (out / "queue_events.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]


def test_s5_queue_run_writes_the_ended_record_and_limits_heavy_shards(q, monkeypatch, tmp_path):
    """대기열 실행(가짜 Popen): 종료 기록, 무거운 조각 동시 실행 상한, 우선순위 2는 필수가 끝난 뒤, 자식 명령, 실패 재시도, 중지."""
    out, queue, log = _fake_run(q, monkeypatch, tmp_path / "ok")
    rc = q.cmd_run(_args(stage="pilot_b", prereg=None, max_procs=3, min_avail_gb=0.0, max_heavy=1))
    st = json.loads((out / "queue_state.json").read_text(encoding="utf-8"))
    assert rc == 0 and st["ended"] is True and st["stage"] == "pilot_b" and st["required_complete"] is True
    assert st["stopped"] is False and st["failed_final"] == [] and st["skipped"] == [] and sorted(st["done"]) == ["sA", "sB", "sC", "sD"]
    assert log["max_heavy"] == 1 and log["max_live"] >= 2                         # 무거운 조각은 하나씩, 다른 조각은 겹쳐 돈다
    ev = _events(out)
    launches = [e["shard"] for e in ev if e["event"] == "launch"]
    assert launches[-1] == "sD" and sorted(launches) == ["sA", "sB", "sC", "sD"]
    last_required_end = max(i for i, e in enumerate(ev) if e["event"] == "finish" and e["shard"] in ("sA", "sB", "sC"))
    assert next(i for i, e in enumerate(ev) if e["event"] == "launch" and e["shard"] == "sD") > last_required_end
    assert ev[-1]["event"] == "end" and any(e["event"] == "heavy_limit" and e["max_heavy"] == 1 for e in ev)
    assert all(c[1] == str(Path(TOOL).resolve()) and c[2:4] == ["child", "--plan"] and c[-2:] == ["--measure", str(out / "measure")]
               for c in log["cmds"])                                              # 파일럿 (b)만 측정 폴더 인자
    lim = json.loads((out / "queue_pilot_b_limits.json").read_text(encoding="utf-8"))
    assert lim["run_max_heavy"] == 1 and lim["heavy_shards"] == ["sA", "sB"] and lim["total_shards"] == 4
    assert q.HEAVY["limit"] is None and q.CHILD["extra"] == []                    # 실행이 끝나면 되돌린다
    # 실패한 필수 조각은 두 번 시도하고(MAX_ATTEMPTS) 최종 실패로 기록한다. 종료 기록이 있어야 판정기가 기다림을 멈춘다
    out2, _q2, log2 = _fake_run(q, monkeypatch, tmp_path / "fail", fail=("sC",))
    rc = q.cmd_run(_args(stage="tune_a", prereg=None, max_procs=3, min_avail_gb=0.0, max_heavy=None))
    st = json.loads((out2 / "queue_state.json").read_text(encoding="utf-8"))
    assert rc == 1 and st["ended"] is True and st["required_complete"] is False and st["failed_final"] == ["sC"]
    assert "sC" not in st["done"] and [c for c in log2["cmds"] if c[4].endswith("sC" + os.sep + "plans" + os.sep + "p.json")] and len(
        [e for e in _events(out2) if e["event"] == "launch" and e["shard"] == "sC"]) == 2
    assert all("--measure" not in c for c in log2["cmds"]) and any(e["event"] == "failed_final" for e in _events(out2))
    # STOP_QUEUE: 아무것도 띄우지 않고 건너뛴 조각을 기록한다
    out3, _q3, log3 = _fake_run(q, monkeypatch, tmp_path / "stop")
    (out3 / "STOP_QUEUE").write_text("", encoding="utf-8")
    assert q.cmd_run(_args(stage="tune_b", prereg=None, max_procs=3, min_avail_gb=0.0, max_heavy=2)) == 1
    st = json.loads((out3 / "queue_state.json").read_text(encoding="utf-8"))
    assert st["ended"] is True and st["stopped"] is True and sorted(st["skipped"]) == ["sA", "sB", "sC", "sD"] and log3["cmds"] == []
    with pytest.raises(q.QueueError, match="--max-heavy must be an integer >= 1"):
        q.cmd_run(_args(stage="tune_b", prereg=None, max_procs=3, min_avail_gb=0.0, max_heavy=0))


def test_s5_queue_eval_checks_used_seeds_and_sealed_outputs_by_default(q, prereg, tmp_path, monkeypatch):
    """평가 계획과 실행 직전 검증은 사용한 시드 검사가 기본이다(플래그 없이). 봉인 출력 폴더는 거부, 조정 단계는 시드 검사를 하지 않는다."""
    out, out_t = tmp_path / "out", tmp_path / "out_tune"
    entry = {"shard": "s5e_P5_rate1e4_s10", "priority": 1, "required": True, "est_hours": 1.0,
             "plan": str(out / "s5e" / "plans" / "p.json"), "out_dir": str(out / "s5e"), "plan_id": "p", "plan_sha256": "s",
             "units": ["u1"], "heavy": False}
    monkeypatch.setattr(q, "expected_queue", lambda p, stage, o=None, transports=None: [dict(entry)])
    monkeypatch.setattr(q.Q3, "plan_file_problems", lambda qq, path: [])
    for folder, stage in ((out, "eval"), (out_t, "tune_a")):
        folder.mkdir()
        (folder / f"queue_{stage}.json").write_text(json.dumps([entry]), encoding="utf-8")
    clean, used = tmp_path / "clean", tmp_path / "used"
    write_rows(clean / "r.jsonl", [{"split": "val_v2", "seed": 5}, {"split": "train_v2", "seed": 11}])   # S4 시드와 다른 분할은 충돌이 아니다
    write_rows(used / "r.jsonl", [{"split": "val_v2", "seed": 11}])
    monkeypatch.setattr(q, "seed_roots", lambda extra=None: [clean])
    assert q.verify_queue(prereg, "eval", out) == [entry]
    monkeypatch.setattr(q, "seed_roots", lambda extra=None: [clean, used])
    with pytest.raises(q.QueueError, match=r"evaluation seeds \[11\]"):
        q.verify_queue(prereg, "eval", out)
    with pytest.raises(q.QueueError, match=r"evaluation seeds \[11\]"):
        q.plan_shards(prereg, "eval", out, _args(max_heavy=None, seed_root=None, tune_a=None))
    assert q.verify_queue(prereg, "tune_a", out_t) == [entry]                    # 조정은 평가 시드를 쓰지 않으므로 검사하지 않는다
    (out / "queue_pilot_a.json").write_text("[]", encoding="utf-8")                # 다른 단계의 대기열이 같은 출력 폴더에 있으면 거부
    with pytest.raises(q.QueueError, match="already holds queue_pilot_a.json"):
        q.verify_queue(prereg, "eval", out)
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path / "test_arena_out"))
    with pytest.raises(q.QueueError, match="sealed split"):
        q._out()
    for bad in (str(tmp_path / "x" / "test_id"), "outputs/gen3/test_external/plans/p.json"):
        with pytest.raises(q.QueueError, match="sealed split"):
            q.refuse_sealed(bad)


def test_s5_queue_import_cur_and_freeze_guards(q, prereg, tmp_path, monkeypatch):
    """CUR 재사용은 파일럿 (c) 보고가 없으면 거부, 동결 쓰기는 위상과 파일럿 보고를 요구한다."""
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path / "out"))
    rules_path = str(_canonical(tmp_path, prereg, "rules_prereg.json"))
    with pytest.raises(q.QueueError, match=r"pilot_reports\.c is missing"):
        q.cmd_import_cur(_args(prereg=rules_path, from_dir=str(tmp_path / "pilot_c")))
    with pytest.raises(q.QueueError, match="sealed split"):
        q.cmd_import_cur(_args(prereg=rules_path, from_dir=str(tmp_path / "test_family_out")))
    with pytest.raises(q.QueueError, match=r"pilot_reports is missing \['a', 'b', 'c', 'd'\]"):
        q.freeze_values(prereg, "tune")                                          # 파일럿 네 보고 없이는 조정 동결 값을 만들지 않는다
    with pytest.raises(q.QueueError, match="takes --stage tune or eval"):
        q.cmd_freeze_values(_args(prereg=rules_path, stage="x", write=False, out=None, seed_root=None))
    monkeypatch.setattr(q.Q3, "source_problems", lambda p: [])                   # 코드 해시가 같을 때 평가 동결은 무익 검사 PASS가 먼저
    with pytest.raises(q.QueueError, match="FAIL-FUTILE or missing"):
        q.freeze_values(copy.deepcopy(prereg), "eval")


# ================================================================================================ 동결 쓰기: 규칙 칸(F1, 팔, 축소)
# 조정 동결(위상 0 -> 1)은 F1 네 칸, 평가 동결(1 -> 2)은 팔 포함 여부와 설정, 축소 결과를 사전등록 규칙 칸에 쓴다. 쓸 수 있는 칸은
# freeze_mask.masked_paths 안의 11칸뿐이고, 판정기(g5_decide)가 같은 JSON을 받아들이는지까지 합성 값으로 확인한다.
RULES_COMMIT = "dc7559a75dcef7e2e8c8439be66ac5f0262f7835"
RULES_RELPATH = "docs/research/proposal/20261215_s5_prereg.json"
GOOD_C = {"pilot": "c", "rule": "single", "s_f": 22, "s_f_per_condition": None, "pooled_s_f": 22, "rows_sha256": "0" * 64}
PER_C = {"pilot": "c", "rule": "per_condition", "s_f": None, "pooled_s_f": 21, "rows_sha256": "0" * 64,
         "s_f_per_condition": {"rate1e4": 20, "sub_ghz_lowrate": 18, "loss30": 22}}


def _rules_json(commit=RULES_COMMIT):
    """규칙 커밋(또는 ``commit``)의 사양 JSON(``git show``, 읽기만 한다). 이 저장소에 그 커밋이 없으면 시험을 건너뛴다."""
    try:
        res = subprocess.run(["git", "show", f"{commit}:{RULES_RELPATH}"], cwd=str(ROOT), capture_output=True, check=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        pytest.skip(f"the commit {commit[:7]} is not readable here ({exc})")
    return json.loads(res.stdout.decode("utf-8"))


def _canonical(tmp_path, obj, name="prereg.json"):
    p = tmp_path / name
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="")
    return p


def _apply(q, obj, values):
    out = copy.deepcopy(obj)
    for path, v in values.items():
        q._set_path(out, path, copy.deepcopy(v))
    return out


def _with_c(prereg, report_c):
    pre = copy.deepcopy(prereg)
    pre["phase2_freeze"]["pilot_reports"] = {"c": report_c}
    return pre


def test_s5_queue_tune_freeze_values_fill_the_f1_paths(q, prereg):
    """쓸 수 있는 칸은 모두 마스크 목록 안에 있고, 조정 동결 값은 보고의 ``s_f``(단일 또는 조건별)와 규칙대로 만든 일정표 150개다."""
    import numpy
    assert set(q.FREEZE_PATHS) <= set(prereg["freeze_mask"]["masked_paths"]) and len(q.FREEZE_PATHS) == 11
    g = q.g5_mod()
    maps, _sha = g.eval_maps(q.s4_prereg())
    seeds = prereg["evaluation"]["seeds"]
    h = q.Q3.harness()
    # 단일 s_f: 일정표의 단계 열은 그 값
    vals = q.freeze_rule_values(_with_c(prereg, GOOD_C), "tune")
    assert list(vals) == list(q.F1_PATHS)
    assert vals["f1.s_f_rule.s_f"] == 22 and vals["f1.s_f_rule.s_f_per_condition"] is None
    assert vals["f1.schedule_table.numpy_version"] == numpy.__version__
    entries = vals["f1.schedule_table.entries"]
    assert len(entries) == 150 and set(entries) == {f"{m}|{s}" for m in maps for s in seeds}
    for key in (f"{maps[0]}|{seeds[0]}", f"{maps[13]}|{seeds[2]}", f"{maps[-1]}|{seeds[-1]}"):
        m, _, s = key.rpartition("|")
        assert entries[key] == [[22, r, k] for _s, r, k in h.f1_schedule(m, int(s), 16, 22)]
        assert [(e[1], e[2]) for e in entries[key]] == g.f1_robots(m, int(s), 16)
    pre = _apply(q, _with_c(prereg, GOOD_C), vals)
    assert g.schedule_table_problems(pre, maps) == [] and g.f1_frozen(pre, "loss30")["s_f"] == 22
    assert q.f1_fault_text(pre) == "22" == q.fault_text(GOOD_C)
    # 조건별 표: 단계 열은 null, ``s_f``는 합친 정수, 판정기는 조건별 값을 읽는다
    per = q.freeze_rule_values(_with_c(prereg, PER_C), "tune")
    assert per["f1.s_f_rule.s_f"] == 21 and per["f1.s_f_rule.s_f_per_condition"] == PER_C["s_f_per_condition"]
    assert all(e[0] is None for v in per["f1.schedule_table.entries"].values() for e in v)
    assert {k: [(e[1], e[2]) for e in v] for k, v in per["f1.schedule_table.entries"].items()} == {
        k: [(e[1], e[2]) for e in v] for k, v in entries.items()}                # 로봇과 종류는 s_f와 무관하다
    pre = _apply(q, _with_c(prereg, PER_C), per)
    assert g.schedule_table_problems(pre, maps) == [] and g.f1_frozen(pre, "sub_ghz_lowrate")["s_f"] == 18
    assert q.f1_fault_text(pre) == "rate1e4=20,sub_ghz_lowrate=18,loss30=22" == q.fault_text(PER_C)
    # 보고가 없거나 쓸 수 없거나 앞뒤가 맞지 않으면 쓰지 않는다
    with pytest.raises(q.QueueError, match=r"pilot_reports\.c"):
        q.freeze_rule_values(copy.deepcopy(prereg), "tune")
    for bad in ({"rule": "other"}, {"rule": "single", "s_f": None}, {"rule": "single", "s_f": -1},
                {"rule": "single", "s_f": 22, "pooled_s_f": 23}, {"rule": "per_condition", "s_f_per_condition": {"rate1e4": 5}}):
        with pytest.raises(q.QueueError, match="FAIL-FREEZE: pilot"):
            q.freeze_rule_values(_with_c(prereg, bad), "tune")


def test_s5_queue_write_phase2_refuses_changes_outside_the_masked_freeze_paths(q, prereg, tmp_path):
    """규칙 칸 쓰기는 11칸이고 그 파일의 마스크 목록에도 있어야 하며, 그 밖의 칸을 바꾸는 쓰기는 파일을 건드리지 않고 거부한다."""
    path = _canonical(tmp_path, prereg)
    before = path.read_bytes()
    values = q.f1_rule_values(prereg, GOOD_C)
    for bad in ({"f1.s_f_rule.pilot": "x"}, {"arms.P5.required": False}, {"phase2_freeze.status": "x"}, {"phase": 2},
                {"freeze_mask.masked_paths": []}, {"evaluation.seeds": [1]}, dict(values, **{"f1.definition": "x"})):
        with pytest.raises(q.QueueError, match="refusing to change"):
            q.write_phase2(path, {}, rule_values=bad)
        assert path.read_bytes() == before
    unmasked = copy.deepcopy(prereg)                                            # 그 파일의 마스크 목록에 없는 칸은 규칙 변경
    unmasked["freeze_mask"]["masked_paths"].remove("downscale.result")
    p2 = _canonical(tmp_path, unmasked, "unmasked.json")
    with pytest.raises(q.QueueError, match=r"not in freeze_mask\.masked_paths"):
        q.write_phase2(p2, {}, rule_values={"downscale.result": {"reduced": False}})
    missing = copy.deepcopy(prereg)                                             # 없는 칸을 새로 만들지 않는다
    del missing["f1"]["schedule_table"]["numpy_version"]
    p3 = _canonical(tmp_path, missing, "missing.json")
    with pytest.raises(q.QueueError, match="is not in the prereg JSON"):
        q.write_phase2(p3, {}, rule_values={"f1.schedule_table.numpy_version": "2.0"})
    # 허용 쓰기: 11칸 + phase + status만 바뀌고 줄바꿈 CRLF는 보존한다
    rules = dict(values)
    rules.update({"arms.MB.setting": {"transport": "T1", "share_options": {"a": 1}}, "arms.MO.setting": {"transport": "T1", "share_options": None},
                  "arms.DC.include": False, "arms.DC.setting": "excluded", "arms.SH.include": True,
                  "arms.SH.setting": {"transport": "T1", "share_options": None}, "downscale.result": {"reduced": False, "arms": ["P5"]}})
    assert set(rules) == set(q.FREEZE_PATHS)
    crlf = tmp_path / "crlf.json"
    crlf.write_bytes(before.replace(b"\n", b"\r\n"))
    q.write_phase2(crlf, {"status": "tuning frozen"}, phase=1, rule_values=rules)
    raw = crlf.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") > 0
    expect = _apply(q, prereg, rules)
    expect.update(phase=1)
    expect["phase2_freeze"]["status"] = "tuning frozen"
    assert json.loads(raw.decode("utf-8")) == expect


def test_s5_queue_eval_freeze_refuses_tampered_f1_values(q, prereg):
    """평가 동결은 ``f1.*`` 네 칸을 파일럿 (c) 보고와 코드로 다시 만들어 대조한다: 조정 동결 뒤 바뀐 값, 비어 있는 값, ``fault_s_f``가
    다른 값은 FAIL-FREEZE."""
    pre = _apply(q, _with_c(prereg, GOOD_C), q.f1_rule_values(prereg, GOOD_C))
    q.check_f1_frozen(pre)
    q.check_f1_frozen(pre, {"fault_s_f": "22"})
    keys = sorted(pre["f1"]["schedule_table"]["entries"])
    dropped = copy.deepcopy(pre)
    del dropped["f1"]["schedule_table"]["entries"][keys[0]]
    robot = copy.deepcopy(pre)
    robot["f1"]["schedule_table"]["entries"][keys[7]][1][1] = (robot["f1"]["schedule_table"]["entries"][keys[7]][1][1] + 1) % 16
    step = copy.deepcopy(pre)
    step["f1"]["schedule_table"]["entries"][keys[3]][0][0] = 23
    kind = copy.deepcopy(pre)
    kind["f1"]["schedule_table"]["entries"][keys[9]][2][2] = "actuator_failed"
    version = copy.deepcopy(pre)
    version["f1"]["schedule_table"]["numpy_version"] = "0.0.0"
    s_f = _apply(q, pre, {"f1.s_f_rule.s_f": 23})
    per = _apply(q, pre, {"f1.s_f_rule.s_f_per_condition": {"rate1e4": 22, "sub_ghz_lowrate": 22, "loss30": 22}})
    for name, bad in (("dropped", dropped), ("robot", robot), ("step", step), ("kind", kind), ("version", version), ("s_f", s_f),
                      ("per_condition", per), ("unfilled", _with_c(prereg, GOOD_C))):
        with pytest.raises(q.QueueError, match="differ from the values regenerated"):
            q.check_f1_frozen(bad)
    with pytest.raises(q.QueueError, match=r"eval_run\.fault_s_f '23'"):
        q.check_f1_frozen(pre, {"fault_s_f": "23"})
    with pytest.raises(q.QueueError, match=r"pilot_reports\.c"):
        q.check_f1_frozen(_with_c(prereg, None) | {"f1": pre["f1"]})
    per_pre = _apply(q, _with_c(prereg, PER_C), q.f1_rule_values(prereg, PER_C))
    q.check_f1_frozen(per_pre, {"fault_s_f": "rate1e4=20,sub_ghz_lowrate=18,loss30=22"})
    with pytest.raises(q.QueueError, match=r"eval_run\.fault_s_f '21'"):
        q.check_f1_frozen(per_pre, {"fault_s_f": "21"})


def _eval_ready(q, prereg, report_c=GOOD_C):
    """선택 기록과 파일럿 보고가 있고 조정 동결 값(F1 네 칸)이 채워진 사양(평가 동결 직전)."""
    plan = _plan(q)
    eps, failed, _names, _chosen = synth_all(q, plan)
    rec = q.selected_record(plan, q.select_tuning(plan, eps, failed), "a" * 64)
    pre = _apply(q, _with_c(prereg, report_c), q.f1_rule_values(prereg, report_c))
    pre["phase2_freeze"]["selected"] = rec
    pre["phase2_freeze"]["pilot_reports"]["b"] = {"ik_s_by_period": {"5": 71.0, "2": 83.0}}
    return pre


def test_s5_queue_eval_freeze_writes_include_setting_and_downscale(q, prereg, monkeypatch):
    """평가 동결 값: ``arms.DC/SH.include``는 bool이고 S4 선택 상태와 같으며, 설정은 ``{transport, share_options}``(제외는 ``excluded``),
    ``downscale.result``는 자동 축소 결정이다. S4 기록과 어긋난 포함 여부는 거부한다."""
    pre = _eval_ready(q, prereg)
    run = q.eval_run_spec(pre)
    s4p = q.s4_prereg()
    lit = q.s4_literature(s4p)
    vals = q.eval_rule_values(pre, run)
    assert list(vals) == list(q.ARM_PATHS) + [q.DOWNSCALE_PATH] and q.freeze_rule_values(pre, "eval", run) == vals
    assert vals["arms.DC.include"] is True and vals["arms.SH.include"] is True
    for a in ("MB", "MO", "DC", "SH"):
        assert vals[f"arms.{a}.setting"] == {"transport": lit[a]["transport"], "share_options": lit[a]["share_options"]}
    assert vals["downscale.result"] == run["downscale"] and vals["downscale.result"] is not run["downscale"]
    g = q.g5_mod()
    after = _apply(q, pre, vals)
    assert g.comparison_set(after, s4p)["problems"] == [] and g.comparison_set(after, s4p)["S"] == ["MB", "MO", "DC", "SH", "KF", "KT", "IK"]
    # DC가 S4 조정에서 SELECTED가 아니면 제외: include false, 설정은 문자열
    s4_ex = copy.deepcopy(s4p)
    s4_ex["phase2_freeze"]["selected"]["literature"]["DC"]["status"] = "FAIL-INFEAS"
    monkeypatch.setattr(q, "s4_prereg", lambda: s4_ex)
    run2 = q.eval_run_spec(pre)
    assert run2["include"] == ["SH"]
    v2 = q.eval_rule_values(pre, run2)
    assert v2["arms.DC.include"] is False and v2["arms.DC.setting"] == "excluded" and v2["arms.SH.include"] is True
    assert v2["arms.SH.setting"] == vals["arms.SH.setting"] and v2["arms.MB.setting"] == vals["arms.MB.setting"]
    after2 = _apply(q, pre, v2)
    got = g.comparison_set(after2, s4_ex)
    assert got["problems"] == [] and got["S"] == ["MB", "MO", "SH", "KF", "KT", "IK"] and got["excluded"] == ["DC"]
    assert any("arms.DC.include" in p for p in g.comparison_set(after, s4_ex)["problems"])   # 포함해 둔 값은 S4 기록과 어긋난다
    with pytest.raises(q.QueueError, match="differs from the S4 tuning status of DC"):
        q.eval_rule_values(pre, dict(run2, include=["DC", "SH"]))
    with pytest.raises(q.QueueError, match="differs from the S4 tuning status of SH"):
        q.eval_rule_values(pre, dict(run2, include=[]))


REF_COMMIT = "9367e9dd6b4f4837cde2b293ead8f086d6ae0a30"


#: 회귀 새 코드 쪽이 불러온 파일의 합성 목록: 저장소의 실제 파일 하나와 그 줄바꿈 정규화 해시(조정 동결이 지금 파일과 대조한다).
SRC_REL = "sim2d_gen3/share_baselines/kang.py"


def _new_sources():
    return {SRC_REL: hashlib.sha256((ROOT / SRC_REL).read_bytes().replace(b"\r\n", b"\n")).hexdigest()}


def _compare_json(tmp_path, name="regress_summary.json", **over):
    """``regress_gen39.py --compare``가 쓰는 요약 JSON의 합성 사본(PASS 모양). 필드 이름은 ``compare_records``의 반환값과 같다."""
    doc = {"state": "PASS", "reference_commit": REF_COMMIT, "new_commit": "b" * 40, "shadow_base": True, "new_uncommitted": False,
           "has_uncommitted_changes": False, "episodes": {"reference_code": 300, "new_code": 300, "compared": 300, "total": 600},
           "bundles": {}, "mismatches": [], "problems": [], "incomplete": [], "differing_sources": ["x.py"],
           "source_sha256": {"base": "1" * 64, "new": "2" * 64}, "sources": {"base": {}, "new": _new_sources()},
           "environment": {"python": "3.11"}}
    doc.update(over)
    path = tmp_path / name
    path.write_text(json.dumps(doc, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    return path


def _light_tools(q, monkeypatch):
    """무거운 계산(조각 계획, 실효 설정 기대값)만 가벼운 대역으로 바꾼다. 동결 쓰기 경로(해시, 마스크, 위상, 필드)는 그대로 돈다."""
    monkeypatch.setattr(q, "plans_for", lambda p, layout: [(sh, {"plan_id": f"{i:012x}"}) for i, sh in enumerate(layout["shards"])])
    monkeypatch.setattr(q, "expectations", lambda p, layout, plans, source: {
        "by_condition": {c: {"episodes": 1} for c in layout["custom"]}, "by_model": {"R1": {"episodes": 1}}})

    def frozen_stage(layout, plans):                                            # 실제 동결 모양(null을 걸러내는 쪽은 그대로)
        shards = []
        for i, (sh, pl) in enumerate(plans):
            rec = {k: sh[k] for k in sh if k != "conditions"}
            rec.update(conditions=list(sh["conditions"]), plan_id=pl["plan_id"], plan_sha256=f"{i:064x}", units={})
            shards.append(rec)
        return {"split": layout["split"], "maps": layout["maps"], "map_families": {}, "custom_conditions": layout["custom"],
                "condition_arm": layout["condition_arm"], "shards": shards}
    monkeypatch.setattr(q.Q3, "frozen_stage", frozen_stage)
    monkeypatch.setattr(q.Q3, "source_problems", lambda p: [])


def _good_pilots(q):
    plan = _plan(q)
    good_b = {"effective": {"ik_periods": list(plan["ik_periods"]), "ik_dp_max_units": plan["ik_dp_max_units"]},
              "ik_s_by_period": {"5": 71.0, "2": 83.0}}
    return {"a": {"x": 1}, "b": good_b, "c": GOOD_C, "d": {"z": 1}}


def test_s5_queue_regress_command_records_the_comparison_once(q, prereg, tmp_path):
    """``regress``: ``regress_gen39.py --compare`` 요약에서 ``phase2_freeze.regress``를 만든다(null 없음). 위상 0에서 한 번만 쓰고, PARTIAL은
    쓰지 않으며, 커밋이 없는 실패 요약도 FAIL-REGRESS로 기록한다."""
    path = _canonical(tmp_path, prereg)
    src = _compare_json(tmp_path)
    rec = q.regress_record(json.loads(src.read_text(encoding="utf-8")), hashlib.sha256(src.read_bytes()).hexdigest())
    assert rec == {"state": "PASS", "ref_commit": REF_COMMIT, "new_commit": "b" * 40, "shadow_base": True,
                   "episodes": {"base": 300, "new": 300}, "compare_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
                   "source_sha256": {"base": "1" * 64, "new": "2" * 64}, "new_sources": _new_sources()}
    assert q.Q3.refuse_nulls({"regress": rec}) is None
    assert q.cmd_regress(_args(prereg=str(path), compare=str(src), write=False)) == 0                      # 쓰지 않으면 파일이 그대로다
    assert json.loads(path.read_text(encoding="utf-8"))["phase2_freeze"].get("regress") is None
    assert q.cmd_regress(_args(prereg=str(path), compare=str(tmp_path), write=True)) == 0                  # 폴더를 주면 그 안의 요약을 읽는다
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["phase2_freeze"]["regress"] == rec and after["phase"] == 0
    assert {k: v for k, v in after.items() if k != "phase2_freeze"} == {k: v for k, v in prereg.items() if k != "phase2_freeze"}
    assert {k: v for k, v in after["phase2_freeze"].items() if k != "regress"} == prereg["phase2_freeze"]
    with pytest.raises(q.QueueError, match="only at phase 0 and only once"):
        q.cmd_regress(_args(prereg=str(path), compare=str(src), write=True))
    at1 = _canonical(tmp_path, dict(prereg, phase=1), "phase1.json")
    with pytest.raises(q.QueueError, match="only at phase 0 and only once"):
        q.cmd_regress(_args(prereg=str(at1), compare=str(src), write=True))
    # 재감사 F-m2: 기록이 없거나 빈 대조, 조각 결측만 있는 실패 요약은 FAIL-REGRESS로 쓰지 않는다(표본의 차이가 아니다)
    empty = _compare_json(tmp_path, "fail.json", state="FAIL-REGRESS", reference_commit=None, new_commit=None, shadow_base=False,
                          episodes={"reference_code": 0, "new_code": 0, "compared": 0, "total": 0},
                          problems=["no base record", "no new record", "empty comparison"], incomplete=[], source_sha256={})
    for bad in (empty, _compare_json(tmp_path, "part.json", state="FAIL-REGRESS", mismatches=["k"], problems=["k: d95 differs"],
                                     episodes={"reference_code": 300, "new_code": 275, "compared": 275, "total": 575},
                                     incomplete=["new: 25 of 300 episodes missing (first k2)"]),
                _compare_json(tmp_path, "setup.json", state="FAIL-REGRESS", problems=["environments differ"])):
        with pytest.raises(q.QueueError, match="not a complete 300 \\+ 300 comparison with differing episodes"):
            q.regress_record(json.loads(bad.read_text(encoding="utf-8")), "0" * 64)
    # 완전한 대조에서 차이가 있으면 FAIL-REGRESS로 적는다(커밋 칸이 없어도 null 없이 "none")
    fail = _compare_json(tmp_path, "fail_full.json", state="FAIL-REGRESS", reference_commit=None, new_commit=None,
                         mismatches=["P5|rate1e4|f|1"], problems=["P5|rate1e4|f|1: trace differs"])
    frec = q.regress_record(json.loads(fail.read_text(encoding="utf-8")), "0" * 64)
    assert frec["state"] == "FAIL-REGRESS" and frec["ref_commit"] == frec["new_commit"] == "none" and frec["shadow_base"] is True
    assert frec["problems"] == ["P5|rate1e4|f|1: trace differs"] and q.Q3.refuse_nulls({"regress": frec}) is None
    # 재감사 F-m1: PASS는 커밋된 새 코드의 완전한 대조이고 새 코드 쪽 파일 해시가 있어야 한다
    for bad, text in (({"has_uncommitted_changes": True, "new_uncommitted": True}, "uncommitted new code"),
                      ({"has_uncommitted_changes": None}, "uncommitted new code"),
                      ({"new_commit": "b" * 7}, "not a full 40-character hash"),
                      ({"episodes": {"reference_code": 300, "new_code": 300, "compared": 299, "total": 600}}, "not a complete"),
                      ({"incomplete": ["horizon 600 is not 1200"]}, "not a complete"),
                      ({"sources": {"base": {}, "new": {}}}, "has no sources.new")):
        with pytest.raises(q.QueueError, match=text):
            q.regress_record(dict(json.loads(src.read_text(encoding="utf-8")), **bad), "0" * 64)
    # 기록 파일 해시가 요약에 있으면 함께 적는다
    assert q.regress_record(dict(json.loads(src.read_text(encoding="utf-8")), record_sha256={"base": ["a"]}), "0" * 64)["record_sha256"] == {"base": ["a"]}
    for bad in ({"state": "PARTIAL"}, {"state": None}, {"episodes": None}, {"episodes": {"reference_code": "x", "new_code": 3}}):
        with pytest.raises(q.QueueError):
            q.regress_record(dict(json.loads(src.read_text(encoding="utf-8")), **bad), "0" * 64)
    # CLI 연결: 하위 명령 ``regress``가 있다
    assert q.build_parser().parse_args(["regress", "--write", str(src)]).compare == str(src)


def test_s5_queue_tuning_freeze_refuses_without_a_passing_regression(q, prereg):
    """재감사 R-m1: 조정 동결은 회귀 기록이 없거나 PASS가 아니거나 ``shadow_base``가 거짓이거나 에피소드가 300 + 300이 아니거나 기준 커밋이
    S4 평가 동결 커밋(전체 40자)과 다르면 거부한다(FAIL-REGRESS)."""
    good = {"state": "PASS", "ref_commit": REF_COMMIT, "new_commit": "b" * 40, "shadow_base": True, "episodes": {"base": 300, "new": 300},
            "compare_sha256": "0" * 64, "source_sha256": {}, "new_sources": _new_sources()}
    pre = copy.deepcopy(prereg)
    with pytest.raises(q.QueueError, match="phase2_freeze.regress is not recorded"):
        q.check_regress(pre)
    pre["phase2_freeze"]["regress"] = good
    q.check_regress(pre)
    assert q.REGRESS_REF_COMMIT == REF_COMMIT and q.REGRESS_EPISODES == {"base": 300, "new": 300}
    for change, text in (({"state": "FAIL-REGRESS"}, "state is 'FAIL-REGRESS'"), ({"state": "PARTIAL"}, "state is 'PARTIAL'"),
                         ({"shadow_base": False}, "shadow_base is False"), ({"episodes": {"base": 258, "new": 300}}, "episodes are"),
                         ({"episodes": {"base": 300, "new": 299}}, "episodes are"), ({"episodes": None}, "episodes are"),
                         ({"ref_commit": REF_COMMIT[:7]}, "ref_commit is"), ({"ref_commit": "0" * 40}, "ref_commit is"),
                         ({"ref_commit": "none"}, "ref_commit is")):
        bad = copy.deepcopy(pre)
        bad["phase2_freeze"]["regress"].update(change)
        with pytest.raises(q.QueueError, match="FAIL-REGRESS or missing: .*" + text.split("'")[0].replace("(", r"\(")):
            q.check_regress(bad)
    # 재감사 F-m1: 회귀가 불러온 파일이 지금 작업 트리와 다르거나 없거나 목록이 없으면 동결하지 않는다
    for change, text in (({"new_sources": {SRC_REL: "0" * 64}}, "changed since the regression"),
                         ({"new_sources": {"sim2d_gen3/no_such_file.py": "0" * 64}}, "is missing"),
                         ({"new_sources": {}}, "has no new_sources")):
        bad = copy.deepcopy(pre)
        bad["phase2_freeze"]["regress"].update(change)
        with pytest.raises(q.QueueError, match="FAIL-FREEZE: the code differs from the code the regression ran.*" + text):
            q.check_regress(bad)
    assert q.regress_source_changes({"new_sources": _new_sources()}) == []
    # freeze_values('tune')는 파일럿 네 보고 다음에 회귀 기록을 요구한다(둘 다 없으면 파일럿 쪽이 먼저)
    with_pilots = copy.deepcopy(prereg)
    with_pilots["phase2_freeze"]["pilot_reports"] = _good_pilots(q)
    with pytest.raises(q.QueueError, match="phase2_freeze.regress is not recorded"):
        q.freeze_values(with_pilots, "tune")


def test_s5_queue_pilot_reports_are_written_only_at_phase_zero_and_hashed(q, prereg, tmp_path, monkeypatch):
    """재감사 R-m2: ``report --write``(``--replace`` 포함)는 위상 0에서만 쓴다. 조정 동결이 ``pilot_reports_sha256``을 적고 평가 동결이 다시
    계산해 대조하므로 조정 동결 뒤에 바꾼 보고는 평가 동결에서 거부된다."""
    monkeypatch.setattr(q, "pilot_report", lambda pre, pilot, out, merge=(): {"pilot": pilot, "x": 1})
    monkeypatch.setattr(q, "_out", lambda: tmp_path)
    p0 = _canonical(tmp_path, prereg, "p0.json")
    assert q.cmd_report(_args(prereg=str(p0), pilot="a", merge=None, write=True, replace=False)) == 0
    assert json.loads(p0.read_text(encoding="utf-8"))["phase2_freeze"]["pilot_reports"] == {"a": {"pilot": "a", "x": 1}}
    assert q.cmd_report(_args(prereg=str(p0), pilot="a", merge=None, write=True, replace=True)) == 0          # 위상 0에서는 교체할 수 있다
    for phase in (1, 2):
        pn = _canonical(tmp_path, dict(copy.deepcopy(prereg), phase=phase), f"p{phase}.json")
        before = pn.read_bytes()
        for replace in (False, True):
            with pytest.raises(q.QueueError, match="written only at phase 0"):
                q.cmd_report(_args(prereg=str(pn), pilot="b", merge=None, write=True, replace=replace))
        assert pn.read_bytes() == before
        assert q.cmd_report(_args(prereg=str(pn), pilot="b", merge=None, write=False, replace=False)) == 0       # 읽기만 하면 위상과 무관
    # 해시: 조정 동결이 적는 값은 정규 JSON의 SHA-256이고 평가 동결이 같은 식으로 다시 계산한다
    pre = copy.deepcopy(prereg)
    pre["phase2_freeze"]["pilot_reports"] = _good_pilots(q)
    h = q.pilot_reports_hash(pre)
    assert h == hashlib.sha256(json.dumps(pre["phase2_freeze"]["pilot_reports"], sort_keys=True, separators=(",", ":"),
                                          ensure_ascii=False).encode("utf-8")).hexdigest()
    with pytest.raises(q.QueueError, match="pilot_reports_sha256 is missing"):
        q.check_pilot_hash(pre)
    pre["phase2_freeze"]["pilot_reports_sha256"] = h
    q.check_pilot_hash(pre)
    pre["phase2_freeze"]["pilot_reports"]["b"]["ik_s_by_period"]["5"] = 72.0                                  # (b)의 IK 시간을 바꾸면 축소 결정이 달라진다
    with pytest.raises(q.QueueError, match="pilot_reports changed after the tuning freeze"):
        q.check_pilot_hash(pre)
    # 키 순서만 다른 같은 내용은 같은 해시다
    reordered = copy.deepcopy(prereg)
    reordered["phase2_freeze"]["pilot_reports"] = dict(reversed(list(_good_pilots(q).items())))
    plain = copy.deepcopy(prereg)
    plain["phase2_freeze"]["pilot_reports"] = _good_pilots(q)
    assert q.pilot_reports_hash(reordered) == q.pilot_reports_hash(plain)


def test_s5_queue_eval_freeze_needs_the_recorded_s4_fields_and_checks_the_rules_commit(q, prereg, monkeypatch):
    """재감사 N5, N6: 평가 동결은 ``s4_queue_end_time``, ``s4_results_first_opened``, ``sealed_decision_recorded``가 비어 있으면 거부한다.
    두 동결 모두 규칙 커밋 대조를 하고 git을 읽을 수 없는 경우도 거부한다(죽은 except 가지 제거)."""
    pre = copy.deepcopy(prereg)
    with pytest.raises(q.QueueError, match=r"\['s4_queue_end_time', 's4_results_first_opened', 'sealed_decision_recorded'\] must be recorded"):
        q.check_eval_records(pre)
    for k in q.EVAL_RECORD_FIELDS:
        pre["phase2_freeze"][k] = "2026-12-16 10:00"
    q.check_eval_records(pre)
    for k in q.EVAL_RECORD_FIELDS:
        half = copy.deepcopy(pre)
        half["phase2_freeze"][k] = None
        with pytest.raises(q.QueueError, match=k):
            q.check_eval_records(half)
        half["phase2_freeze"][k] = ""
        with pytest.raises(q.QueueError, match=k):
            q.check_eval_records(half)
    # 규칙 커밋 대조: 규칙 칸이 바뀌면 거부한다(git을 읽을 수 있을 때), 읽을 수 없으면 문제로 올라와 거부한다
    _rules_json()
    q.check_rules_commit(prereg)
    changed = copy.deepcopy(prereg)
    changed["g5"]["superiority"]["rule"] = "weaker"
    with pytest.raises(q.QueueError, match="rules commit check: .*masked hash"):
        q.check_rules_commit(changed)
    monkeypatch.setattr(q, "g5_mod", lambda: SimpleNamespace(freeze_check=lambda p: {"problems": ["the JSON at the rules commit dc7559a75dcef cannot be read (git failed)"]}))
    with pytest.raises(q.QueueError, match="cannot be read"):
        q.check_rules_commit(prereg)


def test_s5_queue_two_freeze_writes_pass_the_judge_checks(q, prereg, tmp_path, monkeypatch):
    """조정 동결과 평가 동결을 이 도구로 차례로 쓴 JSON이 판정기의 ``freeze_check``(규칙 커밋 가린 해시), ``schedule_table_problems``,
    ``comparison_set``, ``phase2_problems``, ``plan_hash_problems``를 통과한다. 무거운 계산(조각 계획, 실효 설정 기대값)만 가벼운 대역으로
    바꾼다."""
    rules_json = _rules_json()
    g = q.g5_mod()
    assert g.RULES_COMMIT == RULES_COMMIT
    _light_tools(q, monkeypatch)
    plan = _plan(q)
    eps, failed, _names, _chosen = synth_all(q, plan)
    rec = q.selected_record(plan, q.select_tuning(plan, eps, failed), "a" * 64)
    path = _canonical(tmp_path, prereg)
    q.write_phase2(path, {"pilot_reports": _good_pilots(q)})
    load = lambda: json.loads(path.read_text(encoding="utf-8"))                  # noqa: E731
    # 조정 동결(위상 0 -> 1): ``freeze-values --stage tune --write``가 해시 셋, 계획, 기대값, status와 F1 네 칸을 쓴다
    def cmd(stage, out=None):
        return q.cmd_freeze_values(_args(prereg=str(path), stage=stage, write=True, out=out, seed_root=None))
    pre = load()
    filled = _apply(q, pre, q.f1_rule_values(pre, GOOD_C))                      # F1 칸이 이미 채워져 있으면 조정 동결을 쓰지 않는다
    p_filled = _canonical(tmp_path, filled, "filled.json")
    before = p_filled.read_bytes()
    with pytest.raises(q.QueueError, match="already filled"):
        q.cmd_freeze_values(_args(prereg=str(p_filled), stage="tune", write=True, out=None, seed_root=None))
    assert p_filled.read_bytes() == before
    # 회귀 기록(재감사 R-m1): 없거나 실패면 조정 동결을 쓰지 않는다. PASS 요약을 ``regress --write``로 쓴 뒤에야 쓴다
    before = path.read_bytes()
    with pytest.raises(q.QueueError, match="phase2_freeze.regress is not recorded"):
        cmd("tune")
    assert path.read_bytes() == before
    p_fail = tmp_path / "regress_failed.json"
    p_fail.write_bytes(before)
    fail_cmp = _compare_json(tmp_path, "fail_summary.json", state="FAIL-REGRESS", mismatches=["x"], problems=["x differs"])
    assert q.cmd_regress(_args(prereg=str(p_fail), compare=str(fail_cmp), write=True)) == 1
    with pytest.raises(q.QueueError, match="state is 'FAIL-REGRESS'"):
        q.cmd_freeze_values(_args(prereg=str(p_fail), stage="tune", write=True, out=None, seed_root=None))
    assert json.loads(p_fail.read_text(encoding="utf-8"))["phase"] == 0
    # 규칙 칸이 바뀐 사양은 조정 동결 앞에서 거부한다(재감사 N6: 조정 동결도 규칙 커밋 가린 해시를 대조한다)
    changed = load()
    changed["g5"]["superiority"]["rule"] = "weaker"
    p_rule = _canonical(tmp_path, changed, "rule_changed.json")
    with pytest.raises(q.QueueError, match="rules commit check"):
        q.cmd_freeze_values(_args(prereg=str(p_rule), stage="tune", write=False, out=None, seed_root=None))
    ok_cmp = _compare_json(tmp_path)
    assert q.cmd_regress(_args(prereg=str(path), compare=str(ok_cmp), write=True)) == 0
    assert cmd("tune") == 0
    mid = load()
    assert mid["phase2_freeze"]["pilot_reports_sha256"] == q.pilot_reports_hash(mid) and mid["phase2_freeze"]["regress"]["state"] == "PASS"
    assert mid["phase"] == 1 and mid["phase2_freeze"]["status"] == "tuning frozen"
    assert mid["f1"]["s_f_rule"]["s_f"] == 22 and mid["f1"]["s_f_rule"]["s_f_per_condition"] is None
    assert len(mid["f1"]["schedule_table"]["entries"]) == 150 and mid["f1"]["schedule_table"]["numpy_version"]
    assert {"source_hashes", "tuning_plan_sha256", "plans", "expect"} <= {k for k, v in mid["phase2_freeze"].items() if v}
    assert g.freeze_check(mid, rules_json, allow_injected=True)["ok"] is True
    with pytest.raises(q.QueueError, match="needs phase 0"):                      # 두 번 쓰지 않는다
        cmd("tune")
    # 선택과 무익 검사 값(해당 명령이 쓰는 값)
    deltas = {f"{a}|{c}": 0.01 for a in ("MB", "MO", "DC", "SH", "KF", "KT", "IK") for c in g.FUTILITY_II_CONDITIONS}
    q.write_phase2(path, {"selected": rec, "futility_deltas": deltas, "futility_status": "PASS"})
    # 평가 동결(위상 1 -> 2): F1 값을 다시 만들어 대조하고 팔 포함 여부, 설정, 축소 결과, status를 쓴다
    monkeypatch.setattr(q, "check_seeds", lambda prereg_, roots=None, exclude=(): {"checked": 0})
    monkeypatch.setattr(q, "seed_roots", lambda extra=None: [])
    # S4 기록 칸(재감사 N5): 비어 있으면 평가 동결을 쓰지 않는다. 채운 뒤에는 시드 검사 결과가 ``seed_check``로 함께 기록된다
    before = path.read_bytes()
    with pytest.raises(q.QueueError, match="must be recorded before the evaluation freeze"):
        cmd("eval")
    assert path.read_bytes() == before
    q.write_phase2(path, {"s4_queue_end_time": "2026-12-16 09:00", "s4_results_first_opened": "2026-12-16 09:30",
                          "sealed_decision_recorded": "none"})
    # 조정 동결 뒤에 파일럿 보고가 바뀌었으면(재감사 R-m2) 거부한다
    changed_report = load()
    changed_report["phase2_freeze"]["pilot_reports"]["b"]["ik_s_by_period"]["5"] = 1.0
    p_pil = _canonical(tmp_path, changed_report, "pilot_changed.json")
    before = p_pil.read_bytes()
    with pytest.raises(q.QueueError, match="pilot_reports changed after the tuning freeze"):
        q.cmd_freeze_values(_args(prereg=str(p_pil), stage="eval", write=True, out=None, seed_root=None))
    assert p_pil.read_bytes() == before
    tampered = load()
    first = sorted(tampered["f1"]["schedule_table"]["entries"])[0]
    tampered["f1"]["schedule_table"]["entries"][first][0][1] = (tampered["f1"]["schedule_table"]["entries"][first][0][1] + 1) % 16
    p_bad = _canonical(tmp_path, tampered, "tampered.json")
    before = p_bad.read_bytes()
    with pytest.raises(q.QueueError, match="differ from the values regenerated"):
        q.cmd_freeze_values(_args(prereg=str(p_bad), stage="eval", write=True, out=None, seed_root=None))
    assert p_bad.read_bytes() == before
    out_json = tmp_path / "fields.json"
    assert cmd("eval", out=str(out_json)) == 0
    final = load()
    assert final["phase"] == 2 and final["phase2_freeze"]["status"] == "frozen"
    assert final["phase2_freeze"]["eval_run"]["include"] == ["DC", "SH"]
    assert json.loads(out_json.read_text(encoding="utf-8"))["rule_values"] == {
        p: q.get_path(final, p) for p in list(q.ARM_PATHS) + [q.DOWNSCALE_PATH]}
    assert final["arms"]["DC"]["include"] is True and final["arms"]["SH"]["include"] is True
    assert final["downscale"]["result"] == final["phase2_freeze"]["eval_run"]["downscale"]
    with pytest.raises(q.QueueError, match="needs phase 1"):
        cmd("eval")
    fc = g.freeze_check(final, rules_json, allow_injected=True)
    assert fc["ok"] is True and fc["unresolved"] == [] and fc["reference_source"] == "injected", fc["problems"]
    maps, _sha = g.eval_maps(q.s4_prereg())
    assert g.schedule_table_problems(final, maps) == []
    comp = g.comparison_set(final, q.s4_prereg())
    assert comp["problems"] == [] and comp["S"] == ["MB", "MO", "DC", "SH", "KF", "KT", "IK"] and comp["excluded"] == []
    assert g.phase2_problems(final) == [] and set(g.PHASE2_FIELDS) <= set(final["phase2_freeze"])
    assert final["phase2_freeze"]["evaluation_plan_sha256"] == json.loads(out_json.read_text(encoding="utf-8"))["evaluation_plan_sha256"]
    # 판정기가 평가 계획 해시를 따로 다시 계산한 값이 이 도구가 쓴 값과 같다(재감사 N4). 시드 검사 결과와 파일럿 보고 해시도 기록된다
    p2f = final["phase2_freeze"]
    assert g.evaluation_plan_hash(p2f["plans"]["eval"], p2f["eval_run"]) == q.eval_plan_hash(p2f["plans"]["eval"], p2f["eval_run"]) == p2f["evaluation_plan_sha256"]
    assert g.plan_hash_problems(final) == [] and p2f["seed_check"] == {"checked": 0}
    assert p2f["pilot_reports_sha256"] == q.pilot_reports_hash(final) == mid["phase2_freeze"]["pilot_reports_sha256"]
    assert json.loads(out_json.read_text(encoding="utf-8"))["seed_check"] == {"checked": 0}
    assert all(final["phase2_freeze"][k] not in (None, "") for k in q.EVAL_RECORD_FIELDS)
    broken = copy.deepcopy(final)
    broken["phase2_freeze"]["plans"]["eval"]["shards"][0]["plan_sha256"] = "e" * 64
    assert any("differs from the value recomputed" in m for m in g.plan_hash_problems(broken))
    assert any("differs from the value recomputed" in m for m in q.judge_freeze_problems(broken))
    # 규칙 칸을 바꾸면 해시가 달라지고, 일정표가 바뀌면 판정기가 거부한다(일정표 칸은 가려져 해시에는 나타나지 않는다)
    rule_change = copy.deepcopy(final)
    rule_change["arms"]["P5"]["required"] = False
    assert g.freeze_check(rule_change, rules_json, allow_injected=True)["ok"] is False
    table_change = copy.deepcopy(final)
    first = sorted(table_change["f1"]["schedule_table"]["entries"])[0]
    table_change["f1"]["schedule_table"]["entries"][first][0][1] = (table_change["f1"]["schedule_table"]["entries"][first][0][1] + 1) % 16
    assert g.freeze_check(table_change, rules_json, allow_injected=True)["ok"] is True
    assert any("differ from the rule" in p for p in g.schedule_table_problems(table_change, maps))
    # 같은 평가 동결을 F1 값이 바뀐 사양으로 다시 만들면 거부한다
    with pytest.raises(q.QueueError, match="differ from the values regenerated"):
        q.freeze_values(table_change, "eval")
    # 판정기에 맞는 필드 이름과 null 없음: 필수 필드 아홉 개가 모두 있고 그 안에 null이 없다(기록용 칸은 규칙상 null 가능)
    assert q.Q3.s3tune().null_paths({k: final["phase2_freeze"][k] for k in g.PHASE2_FIELDS}) == []
    assert final["phase2_freeze"]["eval_run"]["ik_s"] in (71.0, 83.0)


def test_s5_queue_stop_records_written_by_the_tools_give_the_prereg_first_lines(q, prereg, tmp_path, monkeypatch):
    """재감사 R-M1: 이 도구가 쓴 그대로의 중단 사양(``regress --write``의 FAIL-REGRESS(위상 0), ``select --write``의 FAIL-INFEAS와
    ``futility --write``의 FAIL-FUTILE, FAIL-DATA(위상 1, 실제 조정 동결 뒤))를 판정기에 넣으면 사전등록 8.6, 8.7절의 첫 줄이 나온다:
    FAIL-FREEZE 없이 중단 코드만 붙고, DC와 SH는 S4 조정 선택(SELECTED)으로 비교 집합에 든다."""
    rules_json = _rules_json()
    g = q.g5_mod()
    _light_tools(q, monkeypatch)
    s4p = q.s4_prereg()
    assert g.s4_inclusion(s4p) == {"DC": True, "SH": True}
    plan = _plan(q)
    eps, failed, names, _chosen = synth_all(q, plan)
    load = lambda p: json.loads(p.read_text(encoding="utf-8"))                   # noqa: E731
    line = lambda gate, codes, S="MB MO DC SH KF KT IK": f"{gate}: FAIL (비교 집합 {S}; {codes}) [개발 세트(val_v2) 새 시드 비교]"  # noqa: E731

    def copy_to(src, name):
        dst = tmp_path / name
        dst.write_bytes(src.read_bytes())
        return dst

    def judged(path, s4=s4p):
        return g.judge_records([], load(path), out_root=str(tmp_path / "no_eval_output"), s4_record=s4, b=200,
                               freeze_loader=lambda c: copy.deepcopy(rules_json))

    def expect(res, codes, S="MB MO DC SH KF KT IK"):
        assert res["gates"]["G5"]["first_line"] == line("G5", codes, S) and res["gates"]["G5F"]["first_line"] == line("G5F", codes, S)
        assert res["gates"]["G5"]["codes"] == res["gates"]["G5F"]["codes"] == codes.split() and "FAIL-FREEZE" not in codes
        assert res["rules_commit_check"]["ok"] is True and res["arms"] == {}
        assert res["errors"][0].startswith("tuning stop "), res["errors"]            # 동결 불일치 문제는 중단 안내보다 앞에 나오므로 하나도 없다

    # --- FAIL-REGRESS(위상 0): regress --write가 쓴 기록
    base = _canonical(tmp_path, prereg)
    q.write_phase2(base, {"pilot_reports": _good_pilots(q)})
    reg0 = copy_to(base, "regress_fail.json")
    summary = _compare_json(tmp_path, "regress_fail_summary.json", state="FAIL-REGRESS", mismatches=["P5|rate1e4|f|1"],
                            problems=["P5|rate1e4|f|1: trace differs"])
    assert q.cmd_regress(_args(prereg=str(reg0), compare=str(summary), write=True)) == 1
    on_disk = load(reg0)
    assert on_disk["phase"] == 0 and on_disk["phase2_freeze"]["selected"] is None and on_disk["phase2_freeze"]["regress"]["state"] == "FAIL-REGRESS"
    assert g.stop_codes(on_disk) == ["FAIL-REGRESS"]
    expect(judged(reg0), "FAIL-REGRESS")
    with pytest.raises(q.QueueError, match="state is 'FAIL-REGRESS'"):                  # 조정 동결은 시작하지 않는다
        q.cmd_freeze_values(_args(prereg=str(reg0), stage="tune", write=True, out=None, seed_root=None))
    assert load(reg0)["phase"] == 0
    # 평가 출력 폴더 없이 운영 경로(judge)도 같은 줄을 낸다
    res = g.judge(tmp_path / "never_run", prereg_path=reg0, freeze_loader=lambda c: copy.deepcopy(rules_json))
    assert res["gates"]["G5"]["first_line"] == line("G5", "FAIL-REGRESS")

    # --- 조정 동결(위상 0 -> 1): PASS 회귀 기록 뒤에 쓴다
    tuned = copy_to(base, "tuned.json")
    assert q.cmd_regress(_args(prereg=str(tuned), compare=str(_compare_json(tmp_path)), write=True)) == 0
    assert q.cmd_freeze_values(_args(prereg=str(tuned), stage="tune", write=True, out=None, seed_root=None)) == 0
    assert load(tuned)["phase"] == 1 and g.stop_codes(load(tuned)) == []
    state = {"eps": eps, "failed": set(failed)}
    monkeypatch.setattr(q, "tuning_episodes", lambda p, pl, o, stage, transports=None: (
        (state["eps"], state["failed"], []) if stage == "tune_a" else ({}, set(), [])))

    # --- FAIL-INFEAS(위상 1): select --write가 쓴 기록(평가 동결 칸은 비어 있고 DC, SH include는 안내 문구다)
    infeas = copy_to(tuned, "infeas.json")
    sel_ok = copy_to(tuned, "selected.json")
    state["failed"] = set(failed) | set(names["P5"])
    assert q.cmd_select(_args(prereg=str(infeas), tune_a="A", tune_b="B", tune_c=None, out_dir=str(tmp_path / "sel1"), write=True)) == 1
    on_disk = load(infeas)
    assert on_disk["phase"] == 1 and on_disk["phase2_freeze"]["selected"]["status"] == "FAIL-INFEAS" and "P5" in on_disk["phase2_freeze"]["selected"]["reason"]
    assert on_disk["phase2_freeze"]["evaluation_plan_sha256"] is None and "fill_before_freeze" in str(on_disk["arms"]["DC"]["include"])
    res = judged(infeas)
    expect(res, "FAIL-INFEAS")
    assert res["comparison_set"] == ["MB", "MO", "DC", "SH", "KF", "KT", "IK"] and res["excluded"] == []
    res = g.judge(tmp_path / "never_run", prereg_path=infeas, freeze_loader=lambda c: copy.deepcopy(rules_json))      # 평가 대기열 없이 판정
    assert res["gates"]["G5F"]["first_line"] == line("G5F", "FAIL-INFEAS")
    no_dc = copy.deepcopy(s4p)                                                  # S4가 DC를 SELECTED하지 않았다면 제외 사유가 붙는다
    no_dc["phase2_freeze"]["selected"]["literature"]["DC"]["status"] = "FAIL-INFEAS"
    res = judged(infeas, no_dc)
    assert res["gates"]["G5"]["first_line"] == "G5: FAIL (비교 집합 MB MO SH KF KT IK, DC 제외: 조정 실행 불가; FAIL-INFEAS) [개발 세트(val_v2) 새 시드 비교]"
    with pytest.raises(q.QueueError, match="already written"):                  # 선택 기록은 한 번만
        q.cmd_select(_args(prereg=str(infeas), tune_a="A", tune_b="B", tune_c=None, out_dir=str(tmp_path / "sel1"), write=True))

    # --- 선택 성공(SELECTED) 뒤 무익 검사: FAIL-FUTILE과 FAIL-DATA(CUR 식별 불일치)와 PASS
    state["failed"] = set(failed)
    assert q.cmd_select(_args(prereg=str(sel_ok), tune_a="A", tune_b="B", tune_c=None, out_dir=str(tmp_path / "sel2"), write=True)) == 0
    assert load(sel_ok)["phase2_freeze"]["selected"]["status"] == "SELECTED" and g.stop_codes(load(sel_ok)) == []
    s4_eps = {a: synth_ep(q, plan, f) for a, f in (("MB", 1.05), ("MO", 1.0), ("DC", 1.1), ("SH", 1.1))}

    def futility(path, *, p5=None, s4_cur=None, write=True):
        e = dict(eps)
        if p5 is not None:
            e[names["P5"][2]] = synth_ep(q, plan, p5)
        monkeypatch.setattr(q, "tuning_episodes", lambda p, pl, o, stage, transports=None: (
            (e, set(), []) if stage == "tune_a" else ({}, set(), [])))
        monkeypatch.setattr(q, "s4_side", lambda s4p_, ta, tb: (s4_cur if s4_cur is not None else eps["CUR"], s4_eps))
        return q.cmd_futility(_args(prereg=str(path), tune_a="A", tune_b="B", s4_tune_b="C", s4_tune_a="D",
                                    out_dir=str(tmp_path / "fut"), write=write))
    fut, dat, ok = copy_to(sel_ok, "futile.json"), copy_to(sel_ok, "futility_data.json"), copy_to(sel_ok, "futility_pass.json")
    assert futility(fut, p5=1.3) == 1
    on_disk = load(fut)["phase2_freeze"]
    assert on_disk["selected"]["status"] == "SELECTED" and on_disk["futility_status"] == "FAIL-FUTILE" and on_disk["futility_deltas"]
    assert g.stop_codes(load(fut)) == ["FAIL-FUTILE"]
    expect(judged(fut), "FAIL-FUTILE")
    res = judged(fut, no_dc)
    assert res["gates"]["G5"]["first_line"] == "G5: FAIL (비교 집합 MB MO SH KF KT IK, DC 제외: 조정 실행 불가; FAIL-FUTILE) [개발 세트(val_v2) 새 시드 비교]"
    assert futility(dat, s4_cur=synth_ep(q, plan, 1.2)) == 1                      # S4 CUR와 S5 CUR의 D95가 다르다
    on_disk = load(dat)["phase2_freeze"]
    assert on_disk["futility_status"] == "FAIL-DATA" and on_disk["futility_deltas"] is None
    assert on_disk["futility_problems"] and all(isinstance(m, str) for m in on_disk["futility_problems"])
    assert q.Q3.refuse_nulls({"futility_problems": on_disk["futility_problems"]}) is None
    assert g.stop_codes(load(dat)) == ["FAIL-DATA"]
    res = judged(dat)
    expect(res, "FAIL-DATA")
    assert any(m in " ".join(res["errors"]) for m in on_disk["futility_problems"][:1])
    assert futility(ok) == 0 and load(ok)["phase2_freeze"]["futility_status"] == "PASS" and g.stop_codes(load(ok)) == []
    # 한 번만 쓰고(상태 또는 표가 이미 있으면 거부), 위상 1에서만 쓴다. 평가 동결은 중단 상태에서 시작하지 않는다
    for path in (fut, dat, ok):
        with pytest.raises(q.QueueError, match="already written"):
            futility(path)
    with pytest.raises(q.QueueError, match="only at phase 1"):
        futility(_canonical(tmp_path, dict(load(sel_ok), phase=2), "futility_phase2.json"))
    for path in (fut, dat):
        with pytest.raises(q.QueueError, match="FAIL-FUTILE or missing"):
            q.freeze_values(load(path), "eval")
    assert futility(copy_to(sel_ok, "dry.json"), write=False) == 0 and "futility_status" not in load(tmp_path / "dry.json")["phase2_freeze"]
