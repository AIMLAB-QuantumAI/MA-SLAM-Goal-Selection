"""F3 연계 시험(F2 완료 뒤 요청 1~5): 평가 하네스의 F2 행 키와 ``--allow-manifest-mismatch``, spec 전체로 하는 2x2 분류,
예산 표시(``effective_decisions``), 결과 적재의 ``run_manifest_sha256``, 노트북 생성기의 새 변수.

자식 프로세스를 띄우지 않는다(시작 함수는 ``launch_detached``를 가짜 함수로 바꾼다). 시험 끝에 자식이 남지 않았음을 단언한다.
"""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.experiment import get_preset  # noqa: E402
from sim2d_gen3.experiment import levels  # noqa: E402
from sim2d_gen3.experiment.budget import effective_decisions  # noqa: E402
from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402
from sim2d_gen3.nbtools import common as nbc  # noqa: E402
from sim2d_gen3.nbtools import design as nbd  # noqa: E402
from sim2d_gen3.nbtools import train as nbt  # noqa: E402

from .test_nbtools_benchmark import MAPS, make_row, write_units  # noqa: E402

nbc.setup_paths(ROOT)


def _children():
    import psutil
    return {p.pid for p in psutil.Process().children(recursive=True)}


@pytest.fixture(autouse=True)
def no_leftover_children():
    before = _children()
    yield
    assert _children() - before == set(), "시험이 자식 프로세스를 남겼다"


def _randomized_spec():
    """학습 분포 모듈의 모듈 옵션이 링크 구획의 학습 목록과 다른 spec(F2 시험과 같은 구성)."""
    return get_preset("b0_nominal").with_(**{"method.training_distribution": ["link_randomizer"],
                                            "method.module_options.link_randomizer.profiles": ["wifi24_office"]})


# ---------------------------------------------------------------------------------------------- 요청 1: 하네스 행 키
def test_harness_extra_keys_match_learned_rows_and_env_name():
    from sim2d_gen3.learn import evaluate as ev
    h = nbd.load_eval_suite(ROOT)
    assert tuple(h.EXTRA_ROW_KEYS) == tuple(ev.EXTRA_ROW_KEYS) == tuple(nbb.EXTRA_KEYS)
    assert h.ALLOW_MISMATCH_ENV == ev.ALLOW_MISMATCH_ENV
    setup = h.policy_setup("r0_nearest")
    meta = setup["row_meta"]
    assert {k: meta[k] for k in h.EXTRA_ROW_KEYS} == {"trainable_params": 0, "actor_params": 0, "params_scope": "none",
                                                     "train_budget": None, "run_manifest_sha256": None}
    base = h.row_meta(setup, {"policy_ms_per_decision": 2.0})
    learned_like = h.row_meta({"row_meta": {k: 1 for k in h.ROW_META_KEYS + h.EXTRA_ROW_KEYS}, "training_seed": 7}, {})
    assert set(base) == set(learned_like) and set(h.EXTRA_ROW_KEYS) <= set(base)


def test_harness_cli_allow_manifest_mismatch_default_refuses():
    h = nbd.load_eval_suite(ROOT)
    base = ["--split", "val_v2", "--policy", "r0_nearest", "--seeds", "0"]
    assert h.make_parser().parse_args(base).allow_manifest_mismatch is False
    assert h.make_parser().parse_args(base + ["--allow-manifest-mismatch"]).allow_manifest_mismatch is True


def test_policy_setup_passes_allow_switch_only_for_that_call(monkeypatch):
    """``policy_setup(gen2:..., allow_manifest_mismatch=True)``는 F2 규약의 환경변수를 그 호출 동안만 켜고 되돌린다."""
    from sim2d_gen3.learn import evaluate as ev
    h = nbd.load_eval_suite(ROOT)
    seen = []
    monkeypatch.delenv(ev.ALLOW_MISMATCH_ENV, raising=False)
    monkeypatch.setattr(ev, "harness_setup", lambda path, **kw: seen.append((path, os.environ.get(ev.ALLOW_MISMATCH_ENV)))
                        or {"name": "gen2"})
    h.policy_setup("gen2:some/ckpt.pt")
    h.policy_setup("gen2:some/ckpt.pt", allow_manifest_mismatch=True)
    assert seen == [("some/ckpt.pt", None), ("some/ckpt.pt", "1")]
    assert os.environ.get(ev.ALLOW_MISMATCH_ENV) is None                    # 되돌렸다
    monkeypatch.setenv(ev.ALLOW_MISMATCH_ENV, "0")
    h.policy_setup("gen2:x.pt", allow_manifest_mismatch=True)
    assert seen[-1][1] == "1" and os.environ[ev.ALLOW_MISMATCH_ENV] == "0"


def test_benchmark_plan_flag_reaches_harness_argv(tmp_path):
    """계획의 ``allow_manifest_mismatch`` 표지가 있을 때만 실행기가 하네스에 인자를 넘긴다(기본 없음, 계획 이름 불변)."""
    models = nbb.baseline_models(["R1"])
    conds = nbb.resolve_conditions(["nominal"])
    kw = dict(models=models, conditions=conds, split="val_v2", maps=["m00"], seeds=[0], n_robots=4, horizon=5)
    p0, p1 = nbb.make_plan(**kw), nbb.make_plan(**kw, allow_manifest_mismatch=True)
    assert "allow_manifest_mismatch" not in p0 and p1["allow_manifest_mismatch"] is True
    assert p0["plan_id"] != p1["plan_id"]
    assert nbb.make_plan(**kw)["plan_id"] == p0["plan_id"]


# ---------------------------------------------------------------------------------------------- 요청 2: spec 전체로 분류
def test_training_distribution_helper_reflects_module_options():
    s = _randomized_spec()
    d = nbc.training_distribution(s)
    assert d["profiles"] == ["wifi24_office"] and "module_options" in d["source"]
    assert nbc.training_distribution(s.to_dict())["profiles"] == ["wifi24_office"]
    old = nbc.training_distribution(s.link)                                  # 링크 구획만: 예전 동작
    assert old["profiles"] == list(s.link.train_profiles) and "미반영" in old["source"]
    assert nbb.training_distribution is nbc.training_distribution is nbd.training_distribution


def test_design_ladder_and_matrix_use_whole_spec():
    s = _randomized_spec()
    by_spec = {r["조건"]: r["2x2 칸"] for r in nbd.ladder_rows(s)}
    by_link = {r["조건"]: r["2x2 칸"] for r in nbd.ladder_rows(s.link)}
    assert by_link["nominal"] == nbd.CELL_KO[levels.SEEN_SEEN]               # 링크 구획만이면 결과 불변
    assert by_spec["nominal"] != by_link["nominal"]
    assert by_spec["nominal"] == nbd.CELL_KO[levels.classify_condition(s, "nominal")]
    g = nbd.generalization_matrix(s)
    assert "wifi24_office" in g["profiles"]
    b0 = get_preset("b0_nominal")
    assert nbd.ladder_rows(b0) == nbd.ladder_rows(b0.link)                   # 모듈 옵션이 없으면 같다


def test_benchmark_generalization_rows_use_whole_spec():
    s = _randomized_spec()
    comps = [{"arm": "M", "condition": "nominal", "ratio": {"point": 0.9, "ci": [0.8, 0.95]}, "complete": True}]
    by_spec = nbb.generalization_rows(comps, s)
    by_link = nbb.generalization_rows(comps, s.link)
    assert by_link[0]["칸"] == levels.SEEN_SEEN and by_spec[0]["칸"] == levels.classify_condition(s, "nominal")
    assert by_spec[0]["칸"] != levels.SEEN_SEEN


# ---------------------------------------------------------------------------------------------- 요청 3: 예산 표시
def test_notebook11_plan_rows_show_effective_budget(tmp_path):
    arms = nbt.load_arms(presets=["b0_nominal", "m2c_bc_only", "r0_nearest"],
                         spec_overrides={"train.total_decisions": 4096})
    items = nbt.plan(arms, seeds=[7], root=ROOT, out_root=tmp_path, launch_dir=tmp_path / "launches")
    rows = {r["arm"]: r for r in nbt.plan_rows(items)}
    labels = [a.label for a in arms]
    b0, bc, r0 = (rows[l] for l in labels)
    e = effective_decisions(arms[0].spec)
    assert b0["예산 종류"] == "ppo" and b0["예산 계산"] == e["budget_accounting"]
    assert b0["실제 총 환경 결정(BC 포함)"] == f"{int(e['total_env_decisions']):,}"
    ebc = effective_decisions(arms[1].spec)
    assert bc["예산 종류"] == "bc_only" == ebc["budget_kind"]
    assert bc["실제 총 환경 결정(BC 포함)"] == f"{int(ebc['total_env_decisions']):,}"
    assert r0["예산 종류"] == "-" and r0["실제 총 환경 결정(BC 포함)"] == "-"
    it = items[0]
    est = nbt.estimate_seconds(it.budget, {"seconds_per_decision": 0.01})
    assert est == pytest.approx(0.01 * e["total_env_decisions"])            # 예상 시간도 실제 결정 수로


def test_notebook11_budget_none_stays_undefined(tmp_path):
    arms = nbt.load_arms(presets=["b0_nominal"])
    items = nbt.plan(arms, seeds=[7], root=ROOT, out_root=tmp_path, launch_dir=tmp_path / "launches")
    row = nbt.plan_rows(items)[0]
    assert row["예산 종류"] == "ppo" and row["실제 총 환경 결정(BC 포함)"] == "미정"


def test_notebook13_plan_status_rows_show_budget_with_models(tmp_path):
    spec = get_preset("b0_nominal").with_(**{"train.total_decisions": 4096}).to_dict()
    learned = nbb.ModelSpec(label="B0_s7", kind="gen2", policy="gen2:x.pt", spec=spec)
    models = nbb.baseline_models(["R1"]) + [learned]
    plan = nbb.make_plan(models=models, conditions=nbb.resolve_conditions(["nominal"]), split="val_v2", maps=["m00"],
                         seeds=[0], n_robots=4, horizon=5)
    rows = {r["모델"]: r for r in nbb.plan_status_rows(plan, tmp_path / "units", {}, models=models)}
    e = effective_decisions(spec)
    assert rows["B0_s7"]["예산 종류"] == "ppo" and rows["B0_s7"]["실제 총 환경 결정(BC 포함)"] == f"{e['total_env_decisions']:,}"
    assert rows["R1"]["예산 종류"] == "-"
    assert "예산 종류" not in nbb.plan_status_rows(plan, tmp_path / "units", {})[0]     # models 없으면 예전 열


# ---------------------------------------------------------------------------------------------- 요청 4: 재개 인자
def test_runner_command_allow_flag_only_on_resume(tmp_path):
    kw = dict(spec_path=tmp_path / "s.json", seed=7, run_name="r", out_root=tmp_path)
    assert "--allow-manifest-mismatch" not in nbt.runner_command("core", resume=True, **kw)
    cmd = nbt.runner_command("core", resume=True, allow_manifest_mismatch=True, **kw)
    assert cmd[-3:] == ["--resume", "--break-stale-lock", "--allow-manifest-mismatch"]
    with pytest.raises(nbc.NotebookToolError):
        nbt.runner_command("core", allow_manifest_mismatch=True, **kw)


def test_resume_run_passes_allow_flag_and_records_it(tmp_path):
    arm = nbt.load_arms(presets=["b0_nominal"])[0]
    out_dir = tmp_path / "nb11"
    rec = {"key": "k1", "run_name": "run_x", "model_dir": str(tmp_path / "model"), "spec_path": str(tmp_path / "spec.json"),
           "out_root": str(tmp_path), "stdout_log": str(tmp_path / "x.out")}
    (tmp_path / "spec.json").write_text("{}", encoding="utf-8")
    item = nbt.PlanItem(arm, 7, "core", "", "12345678", {"code": "stopped", "상태": "중단"}, rec, {})
    calls = []

    def fake_launch(cmd, **kw):
        calls.append(cmd)
        return {"pid": os.getpid(), "create_time": nbt.process_identity(os.getpid())}
    with patch.object(nbt, "launch_detached", fake_launch):
        nbt.resume_run(item, enabled=True, root=ROOT, out_dir=out_dir, preflight_report=nbt.Preflight(True, [], []))
        nbt.resume_run(item, enabled=True, root=ROOT, out_dir=out_dir, preflight_report=nbt.Preflight(True, [], []),
                       allow_manifest_mismatch=True)
    assert "--allow-manifest-mismatch" not in calls[0] and calls[1][-1] == "--allow-manifest-mismatch"
    saved = json.loads((out_dir / "launches" / "k1.json").read_text(encoding="utf-8"))
    assert saved["allow_manifest_mismatch"] is True


# ---------------------------------------------------------------------------------------------- 요청 5: 결과 적재 manifest
def _rows(policy, d95, manifest, **kw):
    out = []
    for m in MAPS:
        r = make_row(policy, "nominal", m, 0, None, d95, **kw)
        r["run_manifest_sha256"] = manifest
        out.append(r)
    return out


def test_slim_row_keeps_run_manifest_and_integrity_warns_between_models(tmp_path):
    r = nbb.slim_row(_rows("r1_local_window", 50, "man_A")[0], "x", nbb.condition_key_map())
    assert r["run_manifest_sha256"] == "man_A"
    same = nbb.load_results([write_units(tmp_path / "s", _rows("r1_local_window", 50, "man_A")
                                         + _rows("r0_nearest", 40, "man_A"), "x")])
    integ, _flag, _ = nbb.integrity_check(same, reference="R1")
    assert not any("manifest" in c["점검"] for c in integ)
    diff = nbb.load_results([write_units(tmp_path / "d", _rows("r1_local_window", 50, "man_A")
                                         + _rows("r0_nearest", 40, "man_B"), "x")])
    integ, _flag, _ = nbb.integrity_check(diff, reference="R1")
    warn = [c for c in integ if "manifest" in c["점검"]]
    # [F4 변경] 모델 사이 run_manifest_sha256 차이는 경고가 아니라 정보다(평가 조건 일치는 eval_condition_sha256으로 검사)
    assert warn and all(c["등급"] == "정보" for c in warn) and any("모델 사이" in c["점검"] for c in warn)


# ---------------------------------------------------------------------------------------------- 노트북 생성기
def _cells(n):
    path = next((ROOT / "notebooks" / "backup").glob(f"{n}_*.ipynb"))
    nb = json.loads(path.read_text(encoding="utf-8"))
    return {c["id"]: "".join(c["source"]) for c in nb["cells"]}


def test_generated_notebooks_use_whole_spec_and_new_switches():
    c10 = _cells(10)
    assert "nbd.ladder_rows(SPEC)" in c10["nb10-link-ladder"] and "SPEC.link)" not in c10["nb10-link-ladder"]
    c13 = _cells(13)
    src13 = "\n".join(c13.values())
    assert "GRID_LINK = SPEC0 " in c13["nb13-grid"] and "generalization_rows(COMPS, SPEC0," in src13
    assert "plan_status_rows(PLAN, DIRS[\"units\"], EP_SECONDS, models=MODELS)" in src13
    assert "ALLOW_MANIFEST_MISMATCH = False" in c13["nb13-vars"]
    assert "allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH" in src13
    c11 = _cells(11)
    assert "ALLOW_MANIFEST_MISMATCH = False" in c11["nb11-vars"]
    assert "allow_manifest_mismatch=ALLOW_MANIFEST_MISMATCH" in c11["nb11-control"]
    for n in (11, 12, 13):
        assert "run_manifest" in "\n".join(_cells(n).values()), n
