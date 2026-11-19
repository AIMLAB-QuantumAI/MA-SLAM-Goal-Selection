"""노트북 11 점검: JSON 유효, 출력 없음, 모든 코드 셀 컴파일과 머리말, 스위치 기본 False, 절 순서, 생성기 일치,
학습을 시작하는 셀의 점검 제외 태그, 셀 점검 도구 통과, 그리고 **가짜 학습기**로 셀을 순서대로 실행한 흐름.

노트북 파일은 읽기만 한다. 실제 학습은 시작하지 않는다(시작 셀의 명령을 가짜 학습 스크립트로 바꾼다).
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
NB = ROOT / "notebooks" / "backup" / "11_gen2_train.ipynb"
BUILDER = ROOT / "scripts" / "gen3" / "build_notebook_11.py"
CHECKER = ROOT / "scripts" / "gen3" / "check_notebook_cells.py"
SWITCH = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
SECTION_TITLES = ["개요와 실행 안내", "실행 환경", "실행 변수", "계획표", "처리량 측정", "시작", "상태와 감시",
                  "재개와 중단", "모델 카드", "다음 단계와 학습 실패 점검표"]
SKIP_CELLS = {"nb11-start", "nb11-control"}
EXPECTED_SWITCHES = {"RUN_BENCH", "START_TRAIN", "WATCH_TRAIN", "RUN_STOP", "RUN_RESUME", "SAVE_CARDS",
                     "SAVE_CARDS_OVERWRITE"}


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
    assert len(codes) >= 12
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
    assert all(v == ["nb11-vars"] for v in found.values()), found


def test_sections_in_order_with_reading_notes(nb):
    heads = [_src(c).splitlines()[0] for c in nb["cells"] if c["cell_type"] == "markdown"
             and _src(c).startswith("## ")]
    assert len(heads) == len(SECTION_TITLES)
    for i, (h, title) in enumerate(zip(heads, SECTION_TITLES)):
        assert h.startswith(f"## {i}. {title}"), h
    reads = [c for c in nb["cells"] if c["cell_type"] == "markdown" and _src(c).startswith("**결과를 읽는 법.**")]
    assert len(reads) == 9
    text = "\n".join(_src(c) for c in nb["cells"])
    assert "실제와 비슷하게 설계한 합성 링크" in text and "측정으로 보정되지 않았다" in text
    assert chr(0x2014) not in text


def test_generator_matches_and_is_deterministic(tmp_path):
    builder = _load(BUILDER)
    assert builder.render() == builder.render()
    assert builder.render() == NB.read_text(encoding="utf-8")
    out = tmp_path / "nb11.ipynb"
    assert builder.main(["--out", str(out)]) == 0 and builder.main(["--check", "--out", str(out)]) == 0
    out.write_text("{}", encoding="utf-8")
    assert builder.main(["--check", "--out", str(out)]) == 1


def test_checker_runs_light_cells_in_scratch():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, str(CHECKER), str(NB), "--json", "--timeout", "120"], cwd=str(ROOT),
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    report = json.loads(proc.stdout)
    assert proc.returncode == 0 and report["ok"], proc.stdout[-3000:]
    assert len(report["executed"]) >= 9 and all(r["status"] == "ok" for r in report["executed"])
    skipped = {r["index"] for r in report["skipped"]}
    nbj = json.loads(NB.read_text(encoding="utf-8"))
    assert {nbj["cells"][i]["id"] for i in skipped} == SKIP_CELLS


# ---------------------------------------------------------------------------------------------- 흐름(가짜 학습기)
def _cells(nb):
    return {c["id"]: _src(c) for c in nb["cells"] if c["cell_type"] == "code"}


def test_cells_end_to_end_with_fake_trainer(nb, tmp_path, monkeypatch):
    """2절 변수만 바꿔 셀을 순서대로 실행한다: 시작(가짜 학습기) -> 상태 -> 재개 표 -> 카드 저장."""
    import matplotlib
    matplotlib.use("Agg")
    helper = _load(Path(__file__).with_name("test_nbtools_train.py"))
    FAKE_TRAINER, _fake_builder = helper.FAKE_TRAINER, helper._fake_builder
    from sim2d_gen3.nbtools import train as nbt
    script = tmp_path / "fake_trainer.py"
    script.write_text(FAKE_TRAINER, encoding="utf-8")
    monkeypatch.setattr(nbt, "runner_command", _fake_builder(script))
    monkeypatch.setattr(nbt, "preflight", lambda *a, **k: nbt.Preflight(ok=True, rows=[{"점검": "시험", "값": "-",
                                                                                         "결과": "통과"}], reasons=[]))
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path / "out"))
    monkeypatch.chdir(ROOT / "notebooks")
    cells = _cells(nb)
    vars_src = cells["nb11-vars"]
    for old, new in (('ARM_SOURCE = "design_10"', "ARM_SOURCE = None"),
                     ('ARM_PRESETS = ["b0_nominal", "m2c_bc_only", "m2a_guidance_channels", "m3_privileged_critic",\n'
                      '               "m7a_degradation_training", "b0_degradation_matched"]', 'ARM_PRESETS = ["smoke"]'),
                     ('TRAIN_OUT_ROOT = "learn"', f"TRAIN_OUT_ROOT = {str(tmp_path / 'learn')!r}"),
                     ("START_TRAIN = False", "START_TRAIN = True"), ("SAVE_CARDS = False", "SAVE_CARDS = True")):
        assert old in vars_src, old
        vars_src = vars_src.replace(old, new)
    ns = {"__name__": "__main__"}
    for cid in ("nb11-env",):
        exec(compile(cells[cid], cid, "exec"), ns)
    exec(compile(vars_src, "nb11-vars", "exec"), ns)
    for cid in ("nb11-plan", "nb11-bench", "nb11-start-check", "nb11-start"):
        exec(compile(cells[cid], cid, "exec"), ns)
    assert ns["STARTED"][0]["결과"] == "시작함" and len(ns["TO_START"]) == 1
    rec = nbt.launch_records(ns["LAUNCH_DIR"])[0]
    t0 = time.time()
    while nbt.pid_alive(rec["pid"], rec["create_time"]) and time.time() - t0 < 60:
        time.sleep(0.2)
    for cid in ("nb11-status", "nb11-watch", "nb11-control-table", "nb11-control", "nb11-cards", "nb11-next"):
        exec(compile(cells[cid], cid, "exec"), ns)
    assert ns["VIEWS"] and nbt.watch_rows(ns["VIEWS"])[0]["상태"] == "완료"
    assert len(ns["CARDS"]) == 1 and ns["CARDS"][0]["arm"] == "smoke"
    assert sorted(p.suffix for p in (tmp_path / "out" / "train_11" / "cards").iterdir()) == [".json", ".md"]
    # 같은 항목은 다시 시작하지 않는다(시작 대상이 비고 이미 완료 표시)
    exec(compile(cells["nb11-start-check"], "again", "exec"), ns)
    assert ns["TO_START"] == []
