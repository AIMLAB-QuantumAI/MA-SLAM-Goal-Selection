"""노트북 13 점검: JSON 유효, 출력 없음, 모든 코드 셀 컴파일과 머리말, 스위치 기본 False, 절 순서와 '결과를 읽는 법', 생성기
일치, 평가를 시작·멈추는 셀의 점검 제외 태그, 셀 점검 도구 통과, 그리고 **아주 작은 실제 평가**(지도 1장, 4대, 20결정,
비학습 기준선 2개)로 셀을 순서대로 실행한 흐름(시작 셀이 실행기를 독립 프로세스로 띄우고, 상태·적재·표·비교·판정·근거·내보내기).

노트북 파일은 읽기만 한다. 학습은 하지 않는다. 시작 전 점검(GPU·커밋)은 시험에서 통과로 바꾼다.
"""
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NB = ROOT / "notebooks" / "backup" / "13_gen2_benchmark.ipynb"
BUILDER = ROOT / "scripts" / "gen3" / "build_notebook_13.py"
CHECKER = ROOT / "scripts" / "gen3" / "check_notebook_cells.py"
SWITCH = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
SECTION_TITLES = ["개요와 실행 안내", "실행 환경", "벤치마크 변수", "평가 계획표", "평가 시작", "결과 적재와 무결성 검사",
                  "모델별 벤치마크 표", "짝 비교", "열화 사다리와 규약 변형", "일반화 2x2", "용량표와 비용",
                  "성능 목표 판정표", "TMC 근거 현황", "내보내기", "다음 단계"]
SKIP_CELLS = {"nb13-start", "nb13-stop"}
EXPECTED_SWITCHES = {"START_EVAL", "WATCH_EVAL", "RUN_STOP_EVAL", "RERUN_COMPARE", "SAVE_TABLES", "SAVE_TABLES_OVERWRITE"}


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _src(cell):
    s = cell["source"]
    return "".join(s) if isinstance(s, list) else s


@pytest.fixture(scope="module")
def nb():
    return json.loads(NB.read_text(encoding="utf-8"))


def test_json_valid_kernel_and_empty_outputs(nb):
    import nbformat
    nbformat.validate(nbformat.reads(NB.read_text(encoding="utf-8"), as_version=4))
    ks = nb["metadata"]["kernelspec"]
    assert ks["name"] == "env_2dsimul" and ks["display_name"] == "MA-SLAM 2D (env_2dsimul)"
    assert nb["metadata"]["gen2_notebook"]["executed_by_agent"] is False
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            assert c["outputs"] == [] and c["execution_count"] is None


def test_code_cells_compile_with_headers_and_tags(nb):
    codes = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(codes) >= 16
    for c in codes:
        src = _src(c)
        compile(src, c["id"], "exec")
        head = src.splitlines()[:5]
        assert head[0].startswith("# 이 셀이 하는 일:"), c["id"]
        assert any(l.startswith("# 바꿔도 되는 값:") for l in head), c["id"]
        assert any(l.startswith("# 실행 시간 대략:") for l in head), c["id"]
        tags = set(c["metadata"]["tags"])
        assert tags & {"nbcheck:light", "nbcheck:skip"}, c["id"]
        assert ("nbcheck:skip" in tags) == (c["id"] in SKIP_CELLS), c["id"]


def test_switches_default_false_and_only_in_variables_cell(nb):
    found = {}
    for c in nb["cells"]:
        if c["cell_type"] != "code":
            continue
        for node in ast.walk(ast.parse(_src(c))):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and SWITCH.match(t.id):
                        assert isinstance(node.value, ast.Constant) and node.value.value is False, t.id
                        found.setdefault(t.id, []).append(c["id"])
    assert set(found) == EXPECTED_SWITCHES
    assert all(v == ["nb13-vars"] for v in found.values()), found


def test_sections_in_order_with_reading_notes_and_notices(nb):
    heads = [_src(c).splitlines()[0] for c in nb["cells"] if c["cell_type"] == "markdown" and _src(c).startswith("## ")]
    assert len(heads) == len(SECTION_TITLES)
    for i, (h, title) in enumerate(zip(heads, SECTION_TITLES)):
        assert h.startswith(f"## {i}. {title}"), h
    reads = [c for c in nb["cells"] if c["cell_type"] == "markdown" and _src(c).startswith("**결과를 읽는 법.**")]
    assert len(reads) == 14
    text = "\n".join(_src(c) for c in nb["cells"])
    assert "실제와 비슷하게 설계한 합성 링크" in text and "측정으로 보정되지 않았다" in text
    assert "성능 주장은 사전등록과 동결 뒤에만" in text and "미동결: 참고용" in text
    assert chr(0x2014) not in text


def test_generator_matches_and_is_deterministic(tmp_path):
    builder = _load(BUILDER)
    assert builder.render() == builder.render()
    assert builder.render() == NB.read_text(encoding="utf-8")
    out = tmp_path / "nb13.ipynb"
    assert builder.main(["--out", str(out)]) == 0 and builder.main(["--check", "--out", str(out)]) == 0
    out.write_text("{}", encoding="utf-8")
    assert builder.main(["--check", "--out", str(out)]) == 1


def test_checker_runs_light_cells_in_scratch():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, str(CHECKER), str(NB), "--json", "--timeout", "120"], cwd=str(ROOT),
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    report = json.loads(proc.stdout)
    assert proc.returncode == 0 and report["ok"], proc.stdout[-3000:]
    assert len(report["executed"]) >= 14 and all(r["status"] == "ok" for r in report["executed"])
    skipped = {r["index"] for r in report["skipped"]}
    nbj = json.loads(NB.read_text(encoding="utf-8"))
    assert {nbj["cells"][i]["id"] for i in skipped} == SKIP_CELLS


# ---------------------------------------------------------------------------------------------- 흐름(아주 작은 실제 평가)
def _cells(nb):
    return {c["id"]: _src(c) for c in nb["cells"] if c["cell_type"] == "code"}


def test_cells_end_to_end_with_tiny_real_evaluation(nb, tmp_path, monkeypatch):
    """2절 변수만 바꿔 셀을 순서대로 실행한다: 계획 -> 시작(독립 프로세스) -> 상태 -> 적재 -> 표 -> 비교 -> 열화 -> 2x2 ->
    용량 -> 판정 -> 근거 -> 내보내기. 같은 계획을 다시 시작하면 남은 단위가 없어 거부된다."""
    import matplotlib
    matplotlib.use("Agg")
    from sim2d_gen3.nbtools import train as nbt
    monkeypatch.setattr(nbt, "preflight", lambda *a, **k: nbt.Preflight(ok=True, rows=[{"점검": "시험", "값": "-",
                                                                                         "결과": "통과"}], reasons=[]))
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path / "out"))
    monkeypatch.chdir(ROOT / "notebooks")
    cells = _cells(nb)
    vars_src = cells["nb13-vars"]
    for old, new in (('BASELINES = ["R0", "R0b", "R1", "R2", "R3", "R1+AB"]', 'BASELINES = ["R0", "R1"]'),
                     ('TRAINED = "scan"', "TRAINED = []"),
                     ("MAX_MAPS = None", "MAX_MAPS = 1"), ("N_ROBOTS = 16", "N_ROBOTS = 4"),
                     ("CONDITIONS = None", 'CONDITIONS = ["nominal", "legacy_loss30", "proto_hop_arq_only"]'),
                     ("HORIZON = 1200", "HORIZON = 20"), ('"n_boot": 2000', '"n_boot": 200'),
                     ("START_EVAL = False", "START_EVAL = True"), ("SAVE_TABLES = False", "SAVE_TABLES = True")):
        assert old in vars_src, old
        vars_src = vars_src.replace(old, new)
    ns = {"__name__": "__main__"}
    exec(compile(cells["nb13-env"], "nb13-env", "exec"), ns)
    exec(compile(vars_src, "nb13-vars", "exec"), ns)
    for cid in ("nb13-plan", "nb13-start-check", "nb13-start"):
        exec(compile(cells[cid], cid, "exec"), ns)
    assert ns["STARTED"]["결과"] == "시작함" and ns["PLAN"]["split"] == "val_v2" and len(ns["PLAN"]["units"]) == 6
    from sim2d_gen3.nbtools import benchmark as nbb
    launch = json.loads((ns["DIRS"]["plans"] / f"{ns['PLAN']['plan_id']}.launch.json").read_text(encoding="utf-8"))
    t0 = time.time()
    while nbt.pid_alive(launch["pid"], launch["create_time"]) and time.time() - t0 < 240:
        time.sleep(0.5)
    for cid in ("nb13-status", "nb13-watch", "nb13-stop", "nb13-load", "nb13-table", "nb13-compare", "nb13-ladder",
                "nb13-grid", "nb13-capacity", "nb13-targets", "nb13-claims", "nb13-export", "nb13-next"):
        exec(compile(cells[cid], cid, "exec"), ns)
    assert ns["STATUS"]["state"] == "COMPLETED", ns["STATUS"]
    assert len(ns["RES"].rows) == 6 and ns["RES"].arms() == ["R0", "R1"]
    assert not any(c["등급"] == "오류" for c in ns["INTEGRITY"])
    assert {c["condition"] for c in ns["COMPS"]} == {"nominal", "legacy_loss30", "proto_hop_arq_only"}
    assert ns["TARGET_ROWS"] and all(r["표지"] == nbb.UNFROZEN for r in ns["TARGET_ROWS"])
    assert ns["EV_ROWS"] and all(r["판정"] for r in ns["EV_ROWS"])
    exports = ns["DIRS"]["exports"]
    assert (exports / "t07_paired_comparison.csv").is_file() and (exports / "fig07_forest_nominal.pdf").is_file()
    assert list(ns["DIRS"]["cache"].glob("compare_*.json"))
    exec(compile(cells["nb13-start-check"], "again", "exec"), ns)
    assert any("남은 단위가 없다" in b for b in ns["BLOCKERS"])
