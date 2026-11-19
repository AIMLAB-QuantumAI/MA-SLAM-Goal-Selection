"""노트북 12 점검: JSON 유효, 출력 없음, 모든 코드 셀 컴파일과 머리말, 스위치 기본 False, 절 순서, 생성기 일치,
재생을 시작하는 셀의 점검 제외 태그, 셀 점검 도구 통과, 그리고 작은 설정(3대, 6결정, 커널 모드)으로 셀을 순서대로
실행한 흐름(재생 -> 비교 표 -> 장면·GIF·비교 판 -> 진단 -> 저장). 노트북 파일은 읽기만 한다."""
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NB = ROOT / "notebooks" / "backup" / "12_gen2_simulate.ipynb"
BUILDER = ROOT / "scripts" / "gen3" / "build_notebook_12.py"
CHECKER = ROOT / "scripts" / "gen3" / "check_notebook_cells.py"
SWITCH = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
SECTION_TITLES = ["개요와 실행 안내", "실행 환경", "재생 변수", "모델 스캔 표", "재생 실행", "한눈에 비교 표",
                  "애니메이션과 장면", "장면 진단", "저장", "다음 단계"]
SKIP_CELLS = {"nb12-playback-run"}
EXPECTED_SWITCHES = {"RUN_PLAYBACK", "RERUN_PLAYBACK", "SAVE_OUTPUTS", "SAVE_OUTPUTS_OVERWRITE"}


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
    assert nb["metadata"]["kernelspec"]["name"] == "env_2dsimul"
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
        head = src.splitlines()[:6]
        assert head[0].startswith("# 이 셀이 하는 일:"), c["id"]
        assert any(l.startswith("# 바꿔도 되는 값:") for l in head), c["id"]
        assert any(l.startswith("# 실행 시간 대략:") for l in head), c["id"]
        tags = set(c["metadata"]["tags"])
        assert ("nbcheck:skip" in tags) == (c["id"] in SKIP_CELLS), c["id"]
        assert tags & {"nbcheck:light", "nbcheck:skip"}, c["id"]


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
    assert all(v == ["nb12-vars"] for v in found.values()), found


def test_sections_notices_and_wording(nb):
    heads = [_src(c).splitlines()[0] for c in nb["cells"] if c["cell_type"] == "markdown"
             and _src(c).startswith("## ")]
    assert len(heads) == len(SECTION_TITLES)
    for i, (h, title) in enumerate(zip(heads, SECTION_TITLES)):
        assert h.startswith(f"## {i}. {title}"), h
    text = "\n".join(_src(c) for c in nb["cells"])
    assert "실제와 비슷하게 설계한 합성 링크" in text
    assert "패킷 손실 사건은 트래픽에 따라" in text            # 짝 비교 한계 명시
    assert "**단일 에피소드" in text or "SINGLE_EPISODE_NOTE" in text
    assert chr(0x2014) not in text


def test_generator_matches_and_is_deterministic(tmp_path):
    builder = _load(BUILDER)
    assert builder.render() == builder.render() == NB.read_text(encoding="utf-8")
    out = tmp_path / "nb12.ipynb"
    assert builder.main(["--out", str(out)]) == 0 and builder.main(["--check", "--out", str(out)]) == 0


def test_checker_runs_light_cells_in_scratch():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, str(CHECKER), str(NB), "--json", "--timeout", "120"], cwd=str(ROOT),
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    report = json.loads(proc.stdout)
    assert proc.returncode == 0 and report["ok"], proc.stdout[-3000:]
    nbj = json.loads(NB.read_text(encoding="utf-8"))
    assert {nbj["cells"][r["index"]]["id"] for r in report["skipped"]} == SKIP_CELLS


def test_held_out_set_is_refused_in_variables_cell(nb, monkeypatch, tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    from sim2d_gen3.nbtools.common import NotebookToolError
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path))
    monkeypatch.chdir(ROOT / "notebooks")
    cells = {c["id"]: _src(c) for c in nb["cells"] if c["cell_type"] == "code"}
    ns = {"__name__": "__main__"}
    exec(compile(cells["nb12-env"], "env", "exec"), ns)
    src = cells["nb12-vars"].replace('PLAYBACK_SET = "val_v2"', 'PLAYBACK_SET = "test_id"')
    with pytest.raises(NotebookToolError, match="보류 집합"):
        exec(compile(src, "vars", "exec"), ns)


def test_cells_end_to_end_small_kernel_playback(nb, monkeypatch, tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path / "out"))
    monkeypatch.chdir(ROOT / "notebooks")
    cells = {c["id"]: _src(c) for c in nb["cells"] if c["cell_type"] == "code"}
    src = cells["nb12-vars"]
    for old, new in (('MODELS = ["R0", "R0b", "R1", "R2", "R3", "R1+AB"]', 'MODELS = ["R0", "R1+AB"]'),
                     ("N_ROBOTS = 16", "N_ROBOTS = 3"), ("MAX_DECISIONS = 1200", "MAX_DECISIONS = 6"),
                     ("MAX_FRAMES = 60", "MAX_FRAMES = 3"), ('PLAYBACK_MODE = "detached"', 'PLAYBACK_MODE = "kernel"'),
                     ('TRAIN_OUT_ROOT = "learn"', f"TRAIN_OUT_ROOT = {str(tmp_path / 'learn')!r}"),
                     ("RUN_PLAYBACK = False", "RUN_PLAYBACK = True"), ("SAVE_OUTPUTS = False", "SAVE_OUTPUTS = True")):
        assert old in src, old
        src = src.replace(old, new)
    from sim2d_gen3.nbtools import train as nbt
    seen = []

    def fake_preflight(*a, **k):                      # [F6] 실제 GPU·커밋 상태와 무관하게 셀 흐름만 본다
        seen.append(k)
        return nbt.Preflight(ok=True, rows=[{"점검": "시험", "값": "-", "결과": "통과"}], reasons=[], n_to_start=1,
                             purpose=k.get("purpose"))
    monkeypatch.setattr(nbt, "preflight", fake_preflight)
    ns = {"__name__": "__main__"}
    exec(compile(cells["nb12-env"], "nb12-env", "exec"), ns)
    exec(compile(src, "nb12-vars", "exec"), ns)
    before = len(plt.get_fignums())
    for cid in ("nb12-scan", "nb12-playback-status", "nb12-playback-check", "nb12-playback-run", "nb12-compare", "nb12-scenes", "nb12-gifs",
                "nb12-board", "nb12-diagnose", "nb12-save", "nb12-next"):
        exec(compile(cells[cid], cid, "exec"), ns)
    assert [r["meta"]["model"]["label"] for r in ns["RECORDS"]] == ["R0", "R1+AB"]
    # 점검 셀 1번 + 커널 재생 모델 2개마다 1번(공용 점검, 용도 playback, CPU, 예상 커밋 추정값)
    assert len(seen) == 3 and all(k["purpose"] == "playback" and k["device"] == "cpu" for k in seen)
    assert all(k["expected_commit_gb"] >= 3.0 for k in seen)
    assert len(ns["DIAGS"]) == 2
    names = {p.name for p in ns["FIG_DIR"].iterdir()}
    assert {"R0.gif", "R1+AB.gif", "comparison_board.png"} <= names
    assert len(plt.get_fignums()) == before                     # 셀이 그림을 닫는다
    # 다시 실행하면 재생하지 않고 기록을 재사용한다
    exec(compile(cells["nb12-playback-run"], "again", "exec"), ns)
