"""lib_legacy_cells(동결 세대 원본 노트북 -> 역할 노트북 절)와 lib_notebook_guard의 실행 게이트 시험.

합성 노트북과 합성 루트만 쓴다(실제 노트북 06~09는 tests/gen3/test_role_notebooks.py가 대조한다). 게이트는 진짜 IPython 셸
(``InteractiveShell``, 커널 아님)에서 실행해 확인한다. 모듈은 셀이 임포트하는 것과 같은 이름(``scripts.governance.*``)으로 불러서
예외 클래스와 모듈 상태가 셀 안의 것과 같은 객체가 되게 한다.
"""
import base64
import hashlib
import importlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
llc = importlib.import_module("scripts.governance.lib_legacy_cells")
guard = importlib.import_module("scripts.governance.lib_notebook_guard")
access_result = importlib.import_module("scripts.governance.lib_results").access_result

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n-fake-image-bytes-\x00\xff").decode()


# ---------------------------------------------------------------------------------------------- 합성 노트북과 루트
def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text}


def code(text, outputs=None):
    return {"cell_type": "code", "metadata": {}, "source": text, "outputs": outputs or [], "execution_count": 3 if outputs else None}


def stream(text, name="stdout"):
    return {"output_type": "stream", "name": name, "text": text.splitlines(keepends=True)}


def display_data(data):
    return {"output_type": "display_data", "data": data, "metadata": {}}


def notebook_bytes(cells, crlf=False):
    text = json.dumps({"cells": cells, "metadata": {"kernelspec": {"name": "python3"}}, "nbformat": 4, "nbformat_minor": 5}, ensure_ascii=False, indent=1)
    return (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")


def make_root(tmp_path, cells, rel="notebooks/06_demo.ipynb", registry_hash="same", crlf=False):
    root = tmp_path / "proj"
    fp = root / rel
    fp.parent.mkdir(parents=True)
    data = notebook_bytes(cells, crlf=crlf)
    fp.write_bytes(data)
    sha = llc.normalized_sha256(data)
    reg_sha = sha if registry_hash == "same" else registry_hash
    owners = {"gen2": {"kind": "generation", "revision": "Gen.2.1", "frozen_manifest": {"files": ({rel: reg_sha} if reg_sha else {})}}}
    (root / "generations").mkdir()
    (root / "generations" / "registry.json").write_text(json.dumps({"owners": owners}), encoding="utf-8")
    return root, llc.OriginalPin("06", rel, sha)


# ---------------------------------------------------------------------------------------------- 해시와 원본 읽기
def test_normalized_hash_treats_crlf_like_lf_and_is_the_governance_scheme():
    lf = notebook_bytes([md("a"), code("x = 1")])
    assert llc.normalized_sha256(lf) == llc.normalized_sha256(lf.replace(b"\n", b"\r\n")) == hashlib.sha256(lf).hexdigest()
    lg = importlib.import_module("scripts.governance.lib_governance")
    assert llc.normalized_sha256(lf) == lg.normalized_sha256(lf)
    assert llc.normalized_sha256(b"a\r\nb\0") == hashlib.sha256(b"a\r\nb\0").hexdigest()      # 이진은 그대로


def test_module_also_imports_by_bare_name_like_the_linters_do():
    bare = importlib.import_module("lib_legacy_cells")                         # tests/governance/conftest가 거버넌스 폴더를 경로에 둔다
    assert bare.normalized_sha256(b"x") == llc.normalized_sha256(b"x") and bare.guard.legacy_marker(2) == guard.legacy_marker(2)


def test_load_original_reads_cells_and_accepts_crlf_checkout(tmp_path):
    root, pin = make_root(tmp_path, [md("# 제목"), code("x = 1\n", outputs=[stream("hi")])], crlf=True)
    orig = llc.load_original(root, pin)
    assert [c["cell_type"] for c in orig.cells] == ["markdown", "code"] and orig.cells[1]["source"] == "x = 1\n"
    assert orig.cells[1]["outputs"][0]["output_type"] == "stream" and orig.sha256 == pin.sha256


def test_hash_mismatch_with_the_pin_stops_assembly(tmp_path):
    root, pin = make_root(tmp_path, [code("x = 1")])
    (root / pin.rel).write_bytes(notebook_bytes([code("x = 2")]))                       # 동결 원본이 바뀌었다
    with pytest.raises(llc.LegacyHashMismatch, match="해시"):
        llc.load_original(root, pin)


def test_registry_frozen_hash_must_match_the_pin_too(tmp_path):
    root, pin = make_root(tmp_path, [code("x = 1")], registry_hash="0" * 64)
    with pytest.raises(llc.LegacyHashMismatch, match="레지스트리"):
        llc.load_original(root, pin)
    root2, pin2 = make_root(tmp_path / "two", [code("x = 1")], registry_hash="")        # 목록에 파일이 없다
    with pytest.raises(llc.LegacyHashMismatch, match="없어"):
        llc.load_original(root2, pin2)
    assert llc.load_original(root, pin, owner=None).sha256 == pin.sha256                # 레지스트리 확인을 끄면 통과
    assert llc.registry_revision(root, "gen2") == "Gen.2.1"
    with pytest.raises(llc.LegacyCellsError):
        llc.registry_revision(root, "gen9")


def test_load_original_never_writes_to_the_notebook(tmp_path):
    root, pin = make_root(tmp_path, [code("x = 1")])
    fp = root / pin.rel
    before = (fp.read_bytes(), fp.stat().st_mtime_ns)
    llc.load_original(root, pin)
    assert (fp.read_bytes(), fp.stat().st_mtime_ns) == before


# ---------------------------------------------------------------------------------------------- 구간
def test_normalize_ranges_validates():
    assert llc.normalize_ranges([(0, 3), (5, 5)], 6) == [(0, 3), (5, 5)]
    assert llc.indexes_in([(0, 2), (5, 5)]) == [0, 1, 2, 5]
    for bad in ([(3, 2)], [(0, 6)], [(0, 3), (3, 4)], [(2, 3), (0, 1)], [], [(0,)], [(0, True)], [("a", 1)]):
        with pytest.raises(llc.LegacyCellsError):
            llc.normalize_ranges(bad, 6)
    assert llc.in_ranges(4, None) and llc.in_ranges(4, [(2, 4)]) and not llc.in_ranges(5, [(2, 4)])


# ---------------------------------------------------------------------------------------------- 마크다운
def test_demote_markdown_lowers_headings_and_turns_the_title_into_a_bold_line():
    src = "# 06. 외부 산업 지도 학습\n\n본문 # 은 그대로\n## 1. 실행\n### 1.1 환경\n#### 1.1.1 커널\n##### 깊은\n###### 가장 깊은\n#해시태그는 제목 아님\n    # 들여쓴 줄\n"
    out = llc.demote_markdown(src, "06")
    assert out.split("\n") == ["**원본 노트북 06: 외부 산업 지도 학습**", "", "본문 # 은 그대로", "### 1. 실행", "#### 1.1 환경", "##### 1.1.1 커널",
                               "###### 깊은", "###### 가장 깊은", "#해시태그는 제목 아님", "    # 들여쓴 줄", ""]
    assert llc.demote_markdown("# 07. 중계와 공간 합집합의 진단", "09") == "**원본 노트북 09: 중계와 공간 합집합의 진단**"     # 제목 안의 옛 번호는 뗀다
    assert llc.demote_markdown("# 번호 없는 제목", "06") == "**원본 노트북 06: 번호 없는 제목**"


def test_demote_markdown_leaves_code_fences_alone_and_leaves_no_h1_or_h2_outside_them():
    src = "## 절\n```python\n# 주석\n## 둘\n```\n~~~\n# 또 주석\n~~~\n## 다음 절\n"
    out = llc.demote_markdown(src, "06")
    assert "### 절" in out and "### 다음 절" in out and "```python\n# 주석\n## 둘\n```" in out and "~~~\n# 또 주석\n~~~" in out
    fenced, heads = False, []
    for line in out.split("\n"):
        if re.match(r"^\s*(```|~~~)", line):
            fenced = not fenced
        elif not fenced and re.match(r"^#{1,2}\s", line):
            heads.append(line)
    assert heads == []


def test_convert_markdown_gets_the_original_text_tag_and_a_stable_id():
    cell = llc.convert_markdown({"index": 12, "cell_type": "markdown", "source": "## 4. 학습 준비\n본문"}, "06")
    assert cell == {"cell_type": "markdown", "id": "nb06-c012", "source": "### 4. 학습 준비\n본문",
                    "tags": ["legacy_original_text", "legacy_sha:" + hashlib.sha256("### 4. 학습 준비\n본문".encode("utf-8")).hexdigest()[:16], "legacy_src:06:12"]}


# ---------------------------------------------------------------------------------------------- 코드 셀
ORIGINALS = ["x = 1\n", "x = 1", "# 주석만\n", "def f():\n    return 1\n\n\nprint(f())\n", "s = '한글 \\\\ \"따옴표\"'  \nif s:\n\ty = 2\t\n", "\n\n  \nz = 0\n",
             "RUN_DIR = None\nRUN_X = False  # 꺼짐\nprint(RUN_X)\n", ""]


@pytest.mark.parametrize("original", ORIGINALS)
def test_converted_code_keeps_every_byte_of_the_original_after_the_marker(original):
    cell = llc.convert_code({"index": 7, "cell_type": "code", "source": original}, "06", 2, "Gen.2.1")
    parts = guard.split_legacy_cell(cell["source"], 2)
    assert parts is not None and parts[1] == original
    assert llc.original_code_of(cell["source"], 2) == original
    assert cell["source"].endswith(original)
    assert cell["id"] == "nb06-c007" and cell["tags"] == ["nbcheck:light", "legacy_original_code", "legacy_src:06:7"] and cell["embedded"] is False
    compile(cell["source"], "cell", "exec")


def test_converted_code_has_three_head_comments_and_the_lock_prologue_the_linter_looks_for():
    cell = llc.convert_code({"index": 7, "cell_type": "code", "source": "x = 1\n"}, "06", 2, "Gen.2.1", prerequisite=True)
    lines = [ln for ln in cell["source"].splitlines() if ln.strip()]
    assert lines[0].startswith("# 이 셀이 하는 일: ") and lines[1].startswith("# 바꿔도 되는 값: ") and lines[2].startswith("# 실행 시간 대략: ")
    assert re.search(r"^LEGACY_LOCK\s*=\s*True\b", cell["source"], re.M) and "require_legacy_unlock(" in cell["source"]
    assert not re.search(r"^LEGACY_LOCK\s*=\s*False\b", cell["source"], re.M)
    assert '"Gen.2.1"' in cell["source"] and "RUN_GEN2_SECTION" in cell["source"] and "GEN2_UNLOCKED" in cell["source"]
    assert cell["id"] == "nb06-c007-pre" and "legacy_prerequisite" in cell["tags"] and "전제 셀" in lines[0]
    # 같은 도우미가 Generation 1 절도 만든다(세대와 개정은 매개변수)
    g1 = llc.convert_code({"index": 1, "cell_type": "code", "source": "y = 1\n"}, "02", 1, "Gen.1.1")["source"]
    assert "RUN_GEN1_SECTION" in g1 and "GEN1_UNLOCKED" in g1 and '"Gen.1.1"' in g1 and guard.legacy_marker(1) in g1


EMBED_CASES = {
    "cellmagic": "%%capture out\nprint('안녕')\n",
    "future": "from __future__ import annotations\nx = 1\n",
    "switch_true": "RUN_LEGACY = True  # 원본 기본값\nprint(RUN_LEGACY)\n",
}


@pytest.mark.parametrize("name", sorted(EMBED_CASES))
def test_cells_that_cannot_take_a_prologue_are_embedded_and_round_trip_exactly(name):
    original = EMBED_CASES[name]
    assert llc.needs_embedding(original)
    cell = llc.convert_code({"index": 3, "cell_type": "code", "source": original}, "08", 2, "Gen.2.1")
    assert cell["embedded"] is True and llc.original_code_of(cell["source"], 2) == original
    compile(cell["source"], "cell", "exec")
    # 줄 맨 앞에 N6이 보는 스위치 줄이 남지 않는다
    assert not [m for m in llc.SWITCH_LINE_RE.finditer(cell["source"]) if m.group(2).strip() == "True"]
    assert "문자열로 싣고" in cell["source"].splitlines()[0]


def test_plain_cells_are_not_embedded():
    for original in ("x = 1\n", "RUN_X = False\n", "RUN_DIR = None\n", "print('RUN_X = True')\n", "    RUN_X = True\n"):
        assert llc.needs_embedding(original) is None, original


# ---------------------------------------------------------------------------------------------- 게이트(진짜 IPython 셸)
@pytest.fixture
def shell(tmp_path, monkeypatch):
    monkeypatch.setenv("IPYTHONDIR", str(tmp_path / "ipy"))
    from IPython.core.interactiveshell import InteractiveShell
    InteractiveShell.clear_instance()
    sh = InteractiveShell.instance()
    sh.user_ns["__name__"] = "__main__"
    yield sh
    InteractiveShell.clear_instance()


def run(shell, src):
    res = shell.run_cell(src, store_history=False)
    return res.error_before_exec or res.error_in_exec


def legacy(original, generation=2, revision="Gen.2.1"):
    return llc.convert_code({"index": 1, "cell_type": "code", "source": original}, "06", generation, revision)["source"]


def control(g=2, rev="Gen.2.1"):
    return llc.control_cell_source(g, rev)


def test_gate_off_runs_nothing_and_raises_nothing(shell):
    assert run(shell, control()) is None
    for original in ("body_ran = 'plain'\n", EMBED_CASES["switch_true"], "boom = 1 / 0\n"):
        assert run(shell, legacy(original)) is None
    assert "body_ran" not in shell.user_ns and "RUN_LEGACY" not in shell.user_ns        # 원본 코드는 실행되지 않았다(1/0도)


def test_switch_on_but_locked_raises_legacy_locked_and_runs_nothing(shell):
    assert isinstance(run(shell, control().replace("RUN_GEN2_SECTION = False", "RUN_GEN2_SECTION = True")), guard.LegacyLocked)   # 제어 셀이 바로 알린다
    assert isinstance(run(shell, legacy("body_ran = 1\n")), guard.LegacyLocked)
    assert "body_ran" not in shell.user_ns


def test_switch_on_unlocked_with_a_wrong_phrase_is_refused(shell):
    guard.install_legacy_gate(shell)
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.0 실행 확인")
    assert isinstance(run(shell, legacy("body_ran = 1\n")), guard.LegacyLocked)
    assert "body_ran" not in shell.user_ns
    shell.user_ns["GEN2_CONFIRM"] = "Gen.1.1 실행 확인"                                   # 다른 세대의 문구도 거부
    assert isinstance(run(shell, legacy("body_ran = 1\n")), guard.LegacyLocked)


def test_switch_on_unlocked_with_the_phrase_runs_the_original_code_as_is(shell):
    guard.install_legacy_gate(shell)
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")
    assert run(shell, legacy("body_ran = 'plain'\nimport math\ncirc = round(math.pi, 2)\n")) is None
    assert shell.user_ns["body_ran"] == "plain" and shell.user_ns["circ"] == 3.14
    assert run(shell, legacy(EMBED_CASES["switch_true"])) is None and shell.user_ns["RUN_LEGACY"] is True
    assert run(shell, legacy(EMBED_CASES["cellmagic"])) is None and "안녕" in shell.user_ns["out"].stdout        # %%capture 본문도 원본처럼 돈다
    assert isinstance(run(shell, legacy("1 / 0\n")), ZeroDivisionError)                 # 원본 코드의 오류는 그대로 난다
    shell.user_ns["RUN_GEN2_SECTION"] = False                                           # 다시 끄면 조용해진다
    shell.user_ns.pop("body_ran")
    assert run(shell, legacy("body_ran = 'again'\n")) is None and "body_ran" not in shell.user_ns


def test_cell_without_the_gate_stops_before_the_original_code(shell):
    assert guard.has_legacy_gate(shell) is False
    err = run(shell, legacy("body_ran = 1\n"))
    assert isinstance(err, guard.LegacyGuardMissing) and "body_ran" not in shell.user_ns
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")
    assert isinstance(run(shell, legacy("body_ran = 1\n")), guard.LegacyGuardMissing)       # 켜져 있어도 게이트 없이는 실행하지 않는다
    assert "body_ran" not in shell.user_ns
    assert guard.install_legacy_gate(shell) is True and guard.install_legacy_gate(shell) is False       # 두 번 걸지 않는다
    assert sum(getattr(f, "_legacy_gate", False) for f in shell.input_transformers_post) == 1


def test_generation_1_cells_use_their_own_switch(shell):
    assert run(shell, control(1, "Gen.1.1")) is None
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")      # 2번 스위치는 1번 절 셀에 영향 없다
    assert run(shell, legacy("g1_ran = 1\n", 1, "Gen.1.1")) is None and "g1_ran" not in shell.user_ns


def test_gate_transformer_keeps_line_numbers_so_tracebacks_match(shell):
    lines = ["a = 1\n", guard.legacy_marker(2) + "\n", "b = 2\n", "c = 3"]
    shell.user_ns["RUN_GEN2_SECTION"] = False
    assert guard.legacy_gate_transformer(lines) == ["a = 1\n", guard.legacy_marker(2) + "\n", "\n", ""]
    shell.user_ns["RUN_GEN2_SECTION"] = True
    assert guard.legacy_gate_transformer(lines) == lines
    assert guard.legacy_gate_transformer(["x = 1\n"]) == ["x = 1\n"]                  # 표지가 없는 셀은 그대로


def test_install_without_ipython_shell_is_refused(monkeypatch):
    monkeypatch.setattr(guard, "_current_shell", lambda: None)
    with pytest.raises(guard.LegacyGuardMissing):
        guard.install_legacy_gate()
    assert guard.has_legacy_gate() is False
    with pytest.raises(guard.LegacyGuardMissing):
        guard.require_legacy_gate()


def test_split_legacy_cell_and_marker_format():
    assert guard.split_legacy_cell("x = 1\n") is None
    cell = legacy("a = 1\n")
    head, body = guard.split_legacy_cell(cell)
    assert head.rstrip("\n").endswith(guard.legacy_marker(2)) and body == "a = 1\n"
    assert guard.split_legacy_cell(cell, 1) is None and guard.split_legacy_cell(cell, 2) is not None
    with pytest.raises(ValueError):
        guard.legacy_marker(0)
    assert guard.LEGACY_MARKER_RE.match(guard.legacy_marker(12)).group(1) == "12"


# ---------------------------------------------------------------------------------------------- 출력 꺼내기
def sample_cells():
    return [
        md("# 제목"),
        code("print('a')", outputs=[stream("줄1\n줄2\n"), stream("경고\n", name="stderr")]),                             # 1: 스트림 둘
        code("show()", outputs=[display_data({"image/png": PNG, "text/plain": "<Figure size 640x480>"})]),                  # 2: 그림(PNG)
        md("설명"),
        code("tbl()", outputs=[display_data({"text/markdown": "| a |\n| --- |\n| 1 |", "text/plain": "<Markdown>"})]),   # 4: 표(마크다운)
        code("html()", outputs=[display_data({"text/html": "<b>굵게</b>", "text/plain": "x"})]),                           # 5: html
        code("only()", outputs=[{"output_type": "execute_result", "execution_count": 3, "data": {"text/plain": "42"}, "metadata": {}}]),   # 6
        code("w()", outputs=[display_data({"application/vnd.jupyter.widget-view+json": {"model_id": "abc"}})]),            # 7: 표시 형식 없음
        code("1/0", outputs=[{"output_type": "error", "ename": "ZeroDivisionError", "evalue": "division by zero",
                              "traceback": ["\x1b[31m---------------------\x1b[39m", "ZeroDivisionError: division by zero"]}]),  # 8
        code("svg()", outputs=[display_data({"image/svg+xml": ["<svg>", "</svg>"], "text/plain": "x"}),
                               display_data({"application/json": {"b": 2, "a": 1}})]),                                   # 9: svg, json
        code("none()"),                                                                                                   # 10: 출력 없음
    ]


def tree_bytes(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def test_extract_outputs_writes_one_file_per_item_with_mime_specific_formats(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    idx = llc.extract_outputs(root / pin.rel, tmp_path / "dest", expected_sha256=pin.sha256)
    files = tree_bytes(tmp_path / "dest")
    assert sorted(files) == sorted(["index.json", "cell_001_1.txt", "cell_001_2.txt", "cell_002_1.png", "cell_004_1.md", "cell_005_1.html",
                                    "cell_006_1.txt", "cell_007_1.json", "cell_008_1.json", "cell_009_1.svg", "cell_009_2.json"])
    assert files["cell_001_1.txt"] == "줄1\n줄2\n".encode() and files["cell_001_2.txt"] == "경고\n".encode()
    assert files["cell_002_1.png"] == base64.b64decode(PNG) and files["cell_004_1.md"].startswith(b"| a |")
    assert files["cell_005_1.html"] == "<b>굵게</b>".encode() and files["cell_006_1.txt"] == b"42" and files["cell_009_1.svg"] == b"<svg></svg>"
    assert json.loads(files["cell_009_2.json"]) == {"a": 1, "b": 2}
    assert idx["cells_with_outputs"] == 8 and idx["items"] == 10 and idx["source_sha256"] == pin.sha256 and idx["hash_scheme"] == "lf-normalized-v1"
    assert json.loads(files["index.json"]) == idx and idx["cells"]["2"][0]["also"] == ["text/plain"]
    meta = {e["file"]: e for v in idx["cells"].values() for e in v}
    assert meta["cell_007_1.json"]["viewable"] is False and "widget" in meta["cell_007_1.json"]["mime"]
    assert meta["cell_008_1.json"]["kind"] == "error" and meta["cell_001_2.txt"]["name"] == "stderr"
    assert llc.verify_stored_outputs(tmp_path / "dest") == []


def test_extract_outputs_is_deterministic_down_to_the_bytes(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    llc.extract_outputs(root / pin.rel, tmp_path / "one")
    (root / pin.rel).touch()                                                  # 원본의 수정 시각이 달라도
    llc.extract_outputs(root / pin.rel, tmp_path / "two")
    assert tree_bytes(tmp_path / "one") == tree_bytes(tmp_path / "two") != {}
    assert not re.search(rb"\d{4}-\d{2}-\d{2}T", (tmp_path / "one" / "index.json").read_bytes())          # 시각 문자열이 없다


def test_extract_outputs_cell_filter_hash_check_and_no_overwrite(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    idx = llc.extract_outputs(root / pin.rel, tmp_path / "part", cells=[(1, 2), (9, 9)])
    assert sorted(idx["cells"]) == ["1", "2", "9"] and idx["ranges"] == [[1, 2], [9, 9]]
    assert not list((tmp_path / "part").glob("cell_004_*"))
    with pytest.raises(FileExistsError):
        llc.extract_outputs(root / pin.rel, tmp_path / "part")                  # 이미 있는 보관 폴더는 덮어쓰지 않는다
    assert tree_bytes(tmp_path / "part")["cell_001_1.txt"] == "줄1\n줄2\n".encode()
    with pytest.raises(llc.LegacyHashMismatch):
        llc.extract_outputs(root / pin.rel, tmp_path / "bad", expected_sha256="0" * 64)
    assert not (tmp_path / "bad").exists()                                      # 해시가 다르면 아무것도 만들지 않는다
    with pytest.raises(llc.LegacyCellsError):
        llc.extract_outputs(root / pin.rel, tmp_path / "range", cells=[(0, 99)])
    with pytest.raises(llc.LegacyCellsError):
        llc.extract_outputs(root / "missing.ipynb", tmp_path / "x")


def test_extract_outputs_does_not_touch_the_source_notebook(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    fp = root / pin.rel
    before = (fp.read_bytes(), fp.stat().st_mtime_ns)
    llc.extract_outputs(fp, tmp_path / "dest")
    assert (fp.read_bytes(), fp.stat().st_mtime_ns) == before


def test_verify_detects_edited_missing_and_extra_files(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    llc.extract_outputs(root / pin.rel, tmp_path / "d")
    (tmp_path / "d" / "cell_001_1.txt").write_bytes(b"changed")
    (tmp_path / "d" / "cell_002_1.png").unlink()
    (tmp_path / "d" / "stray.txt").write_text("x", encoding="utf-8")
    problems = llc.verify_stored_outputs(tmp_path / "d")
    assert len(problems) == 3 and any("stray.txt" in p for p in problems)
    with pytest.raises(llc.LegacyCellsError, match="index.json"):
        llc.read_stored_outputs(tmp_path / "nothing")


# ---------------------------------------------------------------------------------------------- 보기
class Recorder:
    def __init__(self):
        self.items = []

    def __call__(self, kind, payload):
        self.items.append((kind, payload))


def test_show_stored_outputs_by_part_with_cap_and_all_item_kinds(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    llc.extract_outputs(root / pin.rel, tmp_path / "d")
    stored = llc.read_stored_outputs(tmp_path / "d")
    parts = [("앞부분", 0, 4), ("뒷부분", 5, 10), ("빈 구간", 10, 10)]
    rec = Recorder()
    shown = llc.show_stored_outputs(stored, parts=parts, part=2, max_items=20, emit=rec)
    assert shown == ["cell_005_1.html", "cell_006_1.txt", "cell_007_1.json", "cell_008_1.json", "cell_009_1.svg", "cell_009_2.json"]
    kinds = [k for k, _ in rec.items]
    assert kinds[0] == "markdown" and "| 2 | 뒷부분 | 5~10 | 6 |" in rec.items[0][1] and "| 1 | 앞부분 | 0~4 | 4 |" in rec.items[0][1]
    texts = [p for k, p in rec.items if k == "text"]
    assert "42" in texts and any("표시 형식 없음" in t for t in texts)
    err = next(t for t in texts if "저장된 오류 출력" in t)
    assert "ZeroDivisionError: division by zero" in err and "\x1b" not in err
    assert [p for k, p in rec.items if k == "html"][0].startswith("<b>")
    rec = Recorder()
    llc.show_stored_outputs(stored, parts=parts, part=1, max_items=3, emit=rec)                    # 상한: 앞의 3개(글 둘, 그림 하나)
    assert [k for k, _ in rec.items].count("image") == 1 and any("나머지 1개" in str(p) for k, p in rec.items)
    img = next(p for k, p in rec.items if k == "image")
    assert Path(img).read_bytes() == base64.b64decode(PNG)
    rec = Recorder()
    assert llc.show_stored_outputs(stored, parts=parts, part=3, emit=rec) == [] and any("저장된 출력이 없다" in str(p) for _, p in rec.items)
    rec = Recorder()
    assert llc.show_stored_outputs(stored, parts=parts, part=0, emit=rec) == [] and len(rec.items) == 1                # 목록만
    rec = Recorder()
    assert llc.show_stored_outputs(stored, parts=parts, part=9, emit=rec) == [] and any("0부터 3" in str(p) for _, p in rec.items)


def test_part_viewer_parts_split_at_original_h2_headings(tmp_path):
    cells = [md("# 제목"), md("앞 설명"), md("## 1. 가"), code("a"), md("### 1.1 소"), code("b"), md("```\n## 울타리 안\n```"), md("## 2. 나"), code("c")]
    root, pin = make_root(tmp_path, cells)
    orig = llc.load_original(root, pin)
    assert llc.part_viewer_parts(orig, [(0, 8)]) == [("절 앞부분", 0, 1), ("1. 가", 2, 6), ("2. 나", 7, 8)]
    assert llc.part_viewer_parts(orig, [(3, 5)]) == [("절 앞부분", 3, 5)]
    assert llc.part_viewer_parts(orig, [(7, 8)]) == [("2. 나", 7, 8)]


def test_aux_results_folder_is_not_a_windows_device_name(tmp_path):
    assert llc.results_folder("aux") == "auxiliary" and llc.results_folder("setup") == "setup"
    root, pin = make_root(tmp_path, [code("x")])
    assert llc.legacy_results_rel(2, "aux", pin) == "outputs/gen2/auxiliary/legacy_06_demo/"
    with pytest.raises(ValueError, match="예약 장치"):                          # `aux` 그대로면 access_result가 거부한다(이름을 바꾼 이유)
        access_result(tmp_path, "outputs/gen2/aux/legacy_06_demo/")
    value, state = access_result(tmp_path, llc.legacy_results_rel(2, "aux", pin))             # 바꾼 이름은 통과(없으니 missing)
    assert value is None and state == "missing"


# ---------------------------------------------------------------------------------------------- 전제 셀 분석
def cellset(*sources):
    return [{"index": i, "cell_type": "markdown" if s is None else "code", "source": s or "", "outputs": []} for i, s in enumerate(sources)]


def test_prerequisites_find_the_earliest_defining_cells_and_follow_chains():
    cells = cellset(
        "import os, json\nfrom pathlib import Path\n",                       # 0
        "ROOT = Path(os.getcwd())\n",                                        # 1  (0이 필요)
        "def table(rows):\n    return json.dumps(rows)\n",                   # 2  (json은 함수 몸체 안)
        "OPTIONS = {'a': ROOT}\n",                                           # 3  (1이 필요)
        "OPTIONS = dict(OPTIONS, b=1)\nplot = 1\n",                          # 4  (나중 재정의: 가져오지 않음)
        None,                                                                # 5  마크다운
        "print(OPTIONS)\nprint(table([ROOT]))\nunused = 5\n",                 # 6  구간 시작
        "print(plot)\n",                                                     # 7
    )
    rep = llc.analyze_prerequisites(cells, [6])
    assert rep.cells == [0, 1, 2, 3] and rep.reasons[3] == ["OPTIONS"] and set(rep.reasons[0]) == {"Path", "json", "os"}
    assert rep.later_redefined == {"OPTIONS": [4]} and rep.unresolved == []
    rep = llc.analyze_prerequisites(cells, [6, 7])
    assert rep.cells == [0, 1, 2, 3, 4] and rep.reasons[4] == ["plot"]


def test_prerequisites_ignore_names_the_range_defines_itself_and_local_names():
    cells = cellset("a = 1\n", "b = 2\n", "x = a + 1\ndef f(p):\n    q = p + x\n    return [z for z in range(q)]\nvalues = [i * x for i in range(3)]\n", "print(f(1), values)\n")
    assert llc.analyze_prerequisites(cells, [2, 3]).cells == [0]
    rep = llc.analyze_prerequisites(cells, [3])
    assert rep.cells == [0, 2] and rep.reasons == {0: ["a"], 2: ["f", "values"]}
    cells = cellset("n = 0\n", "n = n + 1\nm = n\n")                           # 같은 셀에서 n을 정의하지만 우변은 앞쪽 n을 쓴다
    assert llc.analyze_prerequisites(cells, [1]).cells == [0]
    cells = cellset("v = 0\n", "def g():\n    return v\n", "late = 1\n")        # 함수 몸체의 사용은 구간 안 어디서든 정의되면 충족
    assert llc.analyze_prerequisites(cells, [1, 2]).cells == [0]
    cells = cellset("def g():\n    return later_name\n", "later_name = 1\n")
    assert llc.analyze_prerequisites(cells, [0, 1]).cells == []


def test_prerequisites_report_unresolved_star_imports_and_syntax_errors():
    cells = cellset("from pkg import *\n", "def broken(:\n", "globals()['dyn'] = 1\n", "print(dyn, undefined_name, len([1]), get_ipython)\n")
    rep = llc.analyze_prerequisites(cells, [3])
    assert rep.cells == [] and [n for n, _ in rep.unresolved] == ["dyn", "undefined_name"] and rep.star_imports == [0] and rep.syntax_errors == [1]


def test_prerequisite_scan_handles_the_forms_the_originals_use():
    names = llc.scan_cell("import numpy as np, os.path\nfrom a import b as c, d\nfor i, (j, k) in x:\n    pass\nwith open(p) as fh:\n    pass\n"
                          "try:\n    pass\nexcept ValueError as err:\n    pass\nclass K(Base):\n    attr = 1\n"
                          "if (w := 3) > 2:\n    pass\ntotal += 1\n%matplotlib inline\n")
    assert {"np", "os", "c", "d", "i", "j", "k", "fh", "err", "K", "w", "total"} <= set(names.defs)
    assert {"x", "p", "Base"} <= {n for n, _ in names.uses}
    assert llc.scan_cell("x: int = 5\ny: int\nlam = lambda q: q + outer\n").deferred == {"outer"}


# ---------------------------------------------------------------------------------------------- 절 만들기
def section_spec(tmp_path, cells, ranges, role="setup", intro="합성 절"):
    root, pin = make_root(tmp_path, cells)
    part = llc.PartSpec(key="06", ranges=ranges, title="합성 소절", intro="합성 소절의 한 줄 요약이다.\n\n둘째 문단.")
    return llc.SectionSpec(generation=2, revision="Gen.2.1", role=role, root=root, pins={"06": pin}, parts=[part], intro=intro)


def synth_cells():
    return [md("# 06. 합성\n\n앞 설명"), code("import json\nBASE = 3\n", outputs=[stream("준비\n")]), md("## 1. 본문"), code("print(BASE, json)\n", outputs=[stream("출력\n")]),
            md("## 2. 뒤"), code("print('끝')\n")]


def test_assemble_section_structure_prerequisites_viewers_and_report(tmp_path):
    spec = section_spec(tmp_path, synth_cells(), [(2, 5)])
    out = llc.assemble_section(spec)
    ids = [c["id"] for c in out.cells]
    assert ids[:4] == ["intro", "control-md", "control", "control-read"] and len(ids) == len(set(ids))
    assert ids.index("part-06-002-005") < ids.index("pre-md-06-002-005") < ids.index("nb06-c001-pre") < ids.index("nb06-c002") < ids.index("nb06-c005")
    assert ids[-3:] == ["view-md-06-002-005", "view-06-002-005", "view-read-06-002-005"]
    by_id = {c["id"]: c for c in out.cells}
    assert llc.original_code_of(by_id["nb06-c001-pre"]["source"]) == "import json\nBASE = 3\n" and "legacy_prerequisite" in by_id["nb06-c001-pre"]["tags"]
    assert by_id["nb06-c002"]["source"] == "### 1. 본문" and by_id["nb06-c002"]["tags"][0] == "legacy_original_text"
    assert "embedded" not in by_id["nb06-c003"]
    rep = out.report
    assert rep["counts"] == {"markdown": 2, "code": 2, "embedded": 0, "prerequisite": 1}
    part = rep["parts"][0]
    assert part["cells"] == [2, 3, 4, 5] and part["prerequisites"]["cells"] == [1] and part["prerequisites"]["reasons"] == {1: ["BASE", "json"]}
    assert part["view_rel"] == "outputs/gen2/setup/legacy_06_demo/"
    for c in out.cells:
        if c["cell_type"] == "code":
            compile(c["source"], c["id"], "exec")
            assert "nbcheck:light" in c["tags"]
    control_src = by_id["control"]["source"]
    for needle in ("RUN_GEN2_SECTION = False", "GEN2_UNLOCKED = False", 'GEN2_CONFIRM = ""', "SAVE_GEN2_OUTPUTS = False", "GEN2_RESULTS_BASE = None",
                   "Gen.2.1 실행 확인", "install_legacy_gate()", "LEGACY_LOCK = True"):
        assert needle in control_src, needle
    assert llc.TAG_TEXT == "legacy_original_text" and by_id["intro"]["tags"] == []


def test_assemble_section_is_deterministic_and_ranges_are_checked(tmp_path):
    spec = section_spec(tmp_path, synth_cells(), [(0, 5)])
    assert llc.assemble_section(spec).cells == llc.assemble_section(spec).cells
    with pytest.raises(llc.LegacyCellsError):
        llc.assemble_section(section_spec(tmp_path / "x", synth_cells(), [(0, 9)]))
    (spec.root / spec.pins["06"].rel).write_bytes(notebook_bytes([code("changed")]))
    with pytest.raises(llc.LegacyHashMismatch):
        llc.assemble_section(spec)                                              # 원본이 바뀌면 조립을 멈춘다


def test_assembled_section_has_no_h1_or_h2_headings_outside_code_fences(tmp_path):
    out = llc.assemble_section(section_spec(tmp_path, [md("# 06. 제목\n## 1. 가\n```\n# 코드\n```"), code("x = 1\n")], [(0, 1)]))
    for c in out.cells:
        if c["cell_type"] == "markdown":
            fenced = False
            for line in c["source"].split("\n"):
                if re.match(r"^\s*(```|~~~)", line):
                    fenced = not fenced
                elif not fenced:
                    assert not re.match(r"^#{1,2}\s", line), (c["id"], line)


def test_viewer_cell_reads_only_without_the_switch_then_extracts_once_and_never_overwrites(tmp_path, shell, monkeypatch):
    spec = section_spec(tmp_path, synth_cells(), [(0, 5)])
    out = llc.assemble_section(spec)
    view = next(c for c in out.cells if c["id"] == "view-06-000-005")["source"]
    rec = Recorder()
    monkeypatch.setattr(llc, "_emit_default", rec)
    shown = []
    import IPython.display as ipd
    monkeypatch.setattr(ipd, "display", lambda *a, **k: shown.extend(getattr(o, "data", o) for o in a))
    shell.user_ns.update(ROOT=spec.root)
    dest = spec.root / "outputs" / "gen2" / "setup" / "legacy_06_demo"
    assert run(shell, control()) is None
    assert run(shell, view) is None
    assert not (spec.root / "outputs").exists() and any("저장된 결과가 없다" in str(s) for s in shown) and any("SAVE_GEN2_OUTPUTS" in str(s) for s in shown)
    shell.user_ns["SAVE_GEN2_OUTPUTS"] = True                                          # 스위치를 켜면 원본에서 꺼내 저장한 뒤 저장된 파일을 읽는다
    assert run(shell, view) is None
    assert (dest / "index.json").is_file() and sorted(p.name for p in dest.glob("cell_*")) == ["cell_001_1.txt", "cell_003_1.txt"]
    assert ("text", "준비\n") in rec.items                                              # 1번 소절(절 앞부분)의 보관 출력이 보인다
    mtimes = {p.name: p.stat().st_mtime_ns for p in dest.iterdir()}
    (dest / "cell_003_1.txt").write_bytes("직접 고친 보관본\n".encode())
    assert run(shell, view) is None                                                    # 이미 있으면 읽기만 한다(덮어쓰지 않는다)
    assert (dest / "cell_003_1.txt").read_text(encoding="utf-8") == "직접 고친 보관본\n"
    assert {p.name: p.stat().st_mtime_ns for p in dest.iterdir() if p.name != "cell_003_1.txt"} == {k: v for k, v in mtimes.items() if k != "cell_003_1.txt"}
    (tmp_path / "elsewhere").mkdir()                                                   # 결과 뿌리를 돌리면 거기서 찾는다(없으면 안내만, 아무것도 만들지 않음)
    shell.user_ns.update(GEN2_RESULTS_BASE=str(tmp_path / "elsewhere"), SAVE_GEN2_OUTPUTS=False)
    shown.clear()
    assert run(shell, view) is None and any("저장된 결과가 없다" in str(s) for s in shown) and not any((tmp_path / "elsewhere").iterdir())


def test_viewer_cell_has_no_run_or_start_names_and_follows_the_notebook_standard(tmp_path):
    out = llc.assemble_section(section_spec(tmp_path, synth_cells(), [(0, 5)], role="aux"))
    view = next(c for c in out.cells if c["id"] == "view-06-000-005")["source"]
    lines = [ln for ln in view.splitlines() if ln.strip()]
    assert lines[0].startswith("# 이 셀이 하는 일: 저장된 결과 보기") and lines[1].startswith("# 바꿔도 되는 값: ") and lines[2].startswith("# 실행 시간 대략: ")
    assert "RUN_" not in view and "START_" not in view and "access_result(" in view and "outputs/gen2/auxiliary/legacy_06_demo/" in view
    assert "VIEW_PART = 1" in view and "VIEW_MAX_ITEMS = 20" in view and f'VIEW_SOURCE_SHA256 = "{llc.normalized_sha256(notebook_bytes(synth_cells()))}"' in view
    assert not re.search(r"^(RUN|START|WATCH)_", view, re.M)
