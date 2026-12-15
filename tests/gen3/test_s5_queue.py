"""S5 평가 대기열 도구(``scripts/gen3/benchmark_s5_queue.py``, 명세 6.4절). 합성 행과 임시 폴더만 쓴다(실제 ``outputs/gen3``와 WSL 출력
루트의 결과 행을 열지 않는다)."""
import copy
import importlib.util
import json
import os
from pathlib import Path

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


@pytest.fixture(scope="module")
def prereg(q):
    return q.load_prereg()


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
