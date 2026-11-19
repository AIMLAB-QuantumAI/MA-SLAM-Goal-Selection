"""Gen.1.2 0부: Generation 2 조립 독립 감사(X10)의 결함 수정 시험.

모든 시험은 수정 전 코드에서 실패한다(결함 번호를 시험 이름과 주석에 적었다). 합성 노트북과 합성 루트만 쓰고, 게이트는 진짜 IPython 셸(커널 아님)과
가짜 셸 둘로 확인한다. 모듈은 셀이 임포트하는 것과 같은 이름(``scripts.governance.*``)으로 불러서 셀 안의 예외 클래스와 같은 객체가 되게 한다.
"""
import base64
import hashlib
import importlib
import json
import sys
from pathlib import Path

import pytest
from helpers_gov import code, md, nb

import lint_names as ln
import lint_notebooks as lnb

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
llc = importlib.import_module("scripts.governance.lib_legacy_cells")
guard = importlib.import_module("scripts.governance.lib_notebook_guard")
lib_results = importlib.import_module("scripts.governance.lib_results")

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n-fake-image-bytes-\x00\xff").decode()
GIF = base64.b64encode(b"GIF89a\x01\x00\x01\x00\x80\x00\x00-fake-gif-\x00\xff;").decode()
JPG = base64.b64encode(b"\xff\xd8\xff\xe0-fake-jpeg-\x00\xff\xd9").decode()


# ---------------------------------------------------------------------------------------------- 합성 노트북과 루트(test_lib_legacy_cells와 같은 형식)
def nbmd(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text}


def nbcode(text, outputs=None):
    return {"cell_type": "code", "metadata": {}, "source": text, "outputs": outputs or [], "execution_count": 3 if outputs else None}


def stream(text, name="stdout"):
    return {"output_type": "stream", "name": name, "text": text.splitlines(keepends=True)}


def display_data(data):
    return {"output_type": "display_data", "data": data, "metadata": {}}


def notebook_bytes(cells):
    return json.dumps({"cells": cells, "metadata": {"kernelspec": {"name": "python3"}}, "nbformat": 4, "nbformat_minor": 5}, ensure_ascii=False, indent=1).encode("utf-8")


def make_root(tmp_path, cells, rel="notebooks/06_demo.ipynb", revision="Gen.2.1", owner="gen2"):
    root = tmp_path / "proj"
    fp = root / rel
    fp.parent.mkdir(parents=True)
    data = notebook_bytes(cells)
    fp.write_bytes(data)
    sha = llc.normalized_sha256(data)
    owners = {owner: {"kind": "generation", "revision": revision, "frozen_manifest": {"files": {rel: sha}}}}
    (root / "generations").mkdir()
    (root / "generations" / "registry.json").write_text(json.dumps({"owners": owners}), encoding="utf-8")
    return root, llc.OriginalPin("06", rel, sha)


def tree_bytes(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(Path(folder).rglob("*")) if p.is_file()}


class Recorder:
    def __init__(self):
        self.items = []

    def __call__(self, kind, payload):
        self.items.append((kind, payload))


@pytest.fixture
def shell(tmp_path, monkeypatch):
    monkeypatch.setenv("IPYTHONDIR", str(tmp_path / "ipy"))
    from IPython.core.interactiveshell import InteractiveShell
    from traitlets.config import Config
    cfg = Config()
    cfg.HistoryManager.hist_file = ":memory:"                  # 입력 기록(_ih)은 쓰되 파일은 만들지 않는다
    InteractiveShell.clear_instance()
    sh = InteractiveShell.instance(config=cfg)
    sh.user_ns["__name__"] = "__main__"
    yield sh
    InteractiveShell.clear_instance()


def run(shell, src, history=False):
    res = shell.run_cell(src, store_history=history)
    return res.error_before_exec or res.error_in_exec


def legacy(original, generation=2, revision="Gen.2.1"):
    return llc.convert_code({"index": 1, "cell_type": "code", "source": original}, "06", generation, revision)["source"]


# ================================================================================================ P0-1 (X10-01): 표지 줄이 어긋나도 잠금 없이 실행되지 않는다
class FakeShell:
    """IPython이 없는 환경의 가짜 셸: 입력 기록과 입력 변환기만 가진다."""

    def __init__(self, ih, gate=True):
        self.user_ns = {"_ih": ih}
        self.input_transformers_post = [guard.legacy_gate_transformer] if gate else []


def test_gate_requires_the_exact_marker_line_in_the_current_cell_input_with_a_fake_shell():
    good = legacy("x = 1\n")
    drifted = good.replace(guard.legacy_marker(2), "#  ----- 원본 코드 시작: Generation 2 -----")      # '#' 뒤에 공백이 하나 더
    assert drifted != good
    guard.require_legacy_gate(FakeShell(["", good]))                                               # 정확한 표지 줄: 통과
    guard.require_legacy_gate(FakeShell(["", good.replace(guard.legacy_marker(2), guard.legacy_marker(2) + "  ")]))   # 뒤 공백은 변환기도 인식한다
    with pytest.raises(guard.LegacyGuardMissing, match="표지 줄"):
        guard.require_legacy_gate(FakeShell(["", drifted]))
    for broken in (good.replace("원본 코드 시작", "원본코드 시작"), good.replace("Generation 2", "generation 2"), good.replace("-----", "----"),
                   "\n".join(ln for ln in good.splitlines() if not ln.startswith("# -----"))):
        with pytest.raises(guard.LegacyGuardMissing):
            guard.require_legacy_gate(FakeShell(["", broken]))
    with pytest.raises(guard.LegacyGuardMissing, match="게이트"):                                    # 게이트가 없으면 예전처럼 멈춘다
        guard.require_legacy_gate(FakeShell(["", good], gate=False))


def test_gate_skips_the_marker_check_when_the_original_input_is_unavailable():
    good_drift = legacy("x = 1\n").replace(guard.legacy_marker(2), "#  -----")
    for ns in ({}, {"_ih": []}, {"_ih": None}, {"_ih": [""]}, {"_ih": ["", "x = 1\n"]}, {"_ih": ["", 5]}):
        sh = FakeShell([])
        sh.user_ns = ns
        guard.require_legacy_gate(sh)                                                              # 원본 입력을 얻지 못하면 이 확인만 건너뛴다
    sh = FakeShell(["", "이 셀의 입력이 아닌 앞 셀", good_drift.replace("require_legacy_gate(", "other_call(")])
    guard.require_legacy_gate(sh)                                                                  # require_legacy_gate(가 없는 글은 이 셀의 입력이 아니다
    assert guard.current_cell_input(FakeShell(["", "abc"])) == "abc" and guard.current_cell_input(FakeShell([])) is None


def test_drifted_marker_never_runs_the_original_code_in_a_real_shell(shell):
    assert run(shell, llc.control_cell_source(2, "Gen.2.1"), history=True) is None                  # 게이트를 건다. 스위치는 꺼짐
    good, drifted = legacy("body_ran = 1\n"), legacy("body_ran = 1\n").replace(guard.legacy_marker(2), "#  ----- 원본 코드 시작: Generation 2 -----")
    assert run(shell, good, history=True) is None and "body_ran" not in shell.user_ns              # 정확한 표지 줄: 꺼진 동안 아무 일도 하지 않는다
    err = run(shell, drifted, history=True)
    assert isinstance(err, guard.LegacyGuardMissing) and "body_ran" not in shell.user_ns            # 옛 코드: 원본 코드가 잠금 없이 실행되어 body_ran이 생겼다
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")
    assert run(shell, good, history=True) is None and shell.user_ns["body_ran"] == 1                # 풀고 맞는 문구면 원본처럼 실행된다
    shell.user_ns.pop("body_ran")
    assert isinstance(run(shell, drifted, history=True), guard.LegacyGuardMissing) and "body_ran" not in shell.user_ns


def test_embedded_cells_keep_the_marker_check_in_a_real_shell(shell):
    assert run(shell, llc.control_cell_source(2, "Gen.2.1"), history=True) is None
    embedded = legacy("%%capture out\nprint('안녕')\n")
    assert run(shell, embedded, history=True) is None
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")
    assert run(shell, embedded, history=True) is None and "안녕" in shell.user_ns["out"].stdout


# ================================================================================================ P0-2 (X10-04, X10-05): 이름 린터 면제
def test_lint_names_exemption_needs_the_hash_tag_and_the_naming_pattern_is_exact():
    cell = llc.convert_markdown({"index": 3, "cell_type": "markdown", "source": "## 구세대 기록\n신세대 결과 g2"}, "06")
    assert any(t.startswith("legacy_sha:") and len(t) == len("legacy_sha:") + 16 for t in cell["tags"])
    assert llc.source_digest(cell["source"]) == hashlib.sha256(cell["source"].encode("utf-8")).hexdigest()[:16]
    naming = json.loads((ROOT / "generations" / "naming.json").read_text(encoding="utf-8"))
    exempt = naming["text_rule_exempt"]
    assert "notebooks/0[1-9]_*.ipynb" not in exempt                                                  # 역할 노트북 01, 03, 04, 05를 통째로 면제하던 패턴
    olds = ["01_train_2d_ippo", "02_analyze_visualize", "03_launch_isaac_mappo", "04_benchmark_models", "05_simul_mockup", "06_train_external_maps",
            "07_benchmark_models", "08_simul_mockup", "09_component_task_environments"]
    assert [f"notebooks/backup/{n}.ipynb" for n in olds] == [e for e in exempt if e.startswith("notebooks/")]


def test_role_notebooks_are_not_exempt_from_the_name_rules_with_the_real_config():
    lin = ln.NameLinter(ROOT)
    for n in ("00_setup", "01_train", "02_visualize", "03_aux", "04_benchmark", "05_mockup"):
        assert not lin.text_exempt(f"notebooks/{n}.ipynb"), n
    assert lin.text_exempt("notebooks/backup/04_benchmark_models.ipynb") and lin.text_exempt("notebooks/backup/09_component_task_environments.ipynb")


# ================================================================================================ P0-3 (X10-06, X10-14): 색인의 파일 이름과 원본 해시
def sample_cells():
    return [nbmd("# 제목"), nbcode("print('a')", outputs=[stream("줄1\n")]), nbcode("show()", outputs=[display_data({"image/png": PNG, "text/plain": "x"})])]


@pytest.mark.parametrize("bad", ["../secret.txt", "..", "sub/x.txt", "sub\\x.txt", "C:/Windows/win.ini", "/etc/hosts", "\\\\host\\share\\x", "x.txt:stream", "", " cell_001_1.txt"])
def test_render_item_and_verify_refuse_file_names_that_leave_the_folder(tmp_path, bad):
    root, pin = make_root(tmp_path, sample_cells())
    dest = tmp_path / "dest"
    llc.extract_outputs(root / pin.rel, dest)
    (tmp_path / "secret.txt").write_text("비밀", encoding="utf-8")
    index = json.loads((dest / "index.json").read_text(encoding="utf-8"))
    index["cells"]["1"][0]["file"] = bad
    (dest / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    stored = llc.read_stored_outputs(dest)
    with pytest.raises(llc.LegacyCellsError):
        llc.render_item(dest, stored["index"]["cells"]["1"][0])
    problems = llc.verify_stored_outputs(dest)
    assert any("셀 1" in p for p in problems) and not any("비밀" in p for p in problems)             # 폴더 밖 파일은 읽지 않고 문제로 적는다
    rec = Recorder()
    llc.show_stored_outputs(stored, parts=[("전체", 0, 2)], part=1, emit=rec)
    assert any("읽지 않음" in str(p) for _, p in rec.items) and not any("비밀" in str(p) for _, p in rec.items)
    assert any(k == "image" for k, _ in rec.items)                                                    # 다른 항목은 계속 보인다


def test_render_item_refuses_a_link_that_points_outside_the_folder(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    dest = tmp_path / "dest"
    llc.extract_outputs(root / pin.rel, dest)
    outside = tmp_path / "outside.txt"
    outside.write_text("밖의 파일", encoding="utf-8")
    link = dest / "cell_001_1.txt"
    link.unlink()
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("이 환경은 심볼릭 링크를 만들 수 없다")
    stored = llc.read_stored_outputs(dest)
    with pytest.raises(llc.LegacyCellsError, match="밖"):
        llc.render_item(dest, stored["index"]["cells"]["1"][0])


def test_view_shows_only_when_the_index_source_hash_is_the_pinned_one(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    dest = tmp_path / "dest"
    llc.extract_outputs(root / pin.rel, dest)
    stored = llc.read_stored_outputs(dest)
    rec = Recorder()
    assert llc.show_stored_outputs(stored, parts=[("전체", 0, 2)], part=1, emit=rec, expected_sha256=pin.sha256) != []
    rec = Recorder()
    assert llc.show_stored_outputs(stored, parts=[("전체", 0, 2)], part=1, emit=rec, expected_sha256="0" * 64) == []
    assert len(rec.items) == 1 and rec.items[0][0] == "markdown" and "해시" in rec.items[0][1]        # 안내만 한다
    stored["index"]["source_sha256"] = "1" * 64                                                        # 다른 판의 원본에서 꺼낸 폴더
    rec = Recorder()
    assert llc.show_stored_outputs(stored, parts=[("전체", 0, 2)], part=1, emit=rec, expected_sha256=pin.sha256) == []


# ================================================================================================ P0-4 (X10-07): 보기 셀이 원본 코드의 이름을 덮어쓰지 않는다
def section_spec(tmp_path, cells, ranges, generation=2, revision="Gen.2.1", role="setup"):
    root, pin = make_root(tmp_path, cells, revision=revision, owner=f"gen{generation}")
    part = llc.PartSpec(key="06", ranges=ranges, title="합성 소절", intro="합성 소절의 한 줄 요약이다.\n\n둘째 문단.")
    return llc.SectionSpec(generation=generation, revision=revision, role=role, root=root, pins={"06": pin}, parts=[part], intro="합성 절")


def synth_cells():
    return [nbmd("# 06. 합성\n\n앞 설명"), nbcode("import json\nBASE = 3\n", outputs=[stream("준비\n")]), nbmd("## 1. 본문"),
            nbcode("print(BASE, json)\n", outputs=[stream("출력\n")]), nbmd("## 2. 뒤"), nbcode("print('끝')\n")]


def test_viewer_cell_keeps_names_the_original_code_may_use_x10_07(tmp_path, shell, monkeypatch):
    spec = section_spec(tmp_path, synth_cells(), [(0, 5)])
    view = next(c for c in llc.assemble_section(spec).cells if c["id"] == "view-06-000-005")["source"]
    monkeypatch.setattr(llc, "_emit_default", Recorder())
    import IPython.display as ipd
    monkeypatch.setattr(ipd, "display", lambda *a, **k: None)
    sentinels = {"state": "원본의 state", "stored": "원본의 stored", "Path": "원본의 Path", "display": "원본의 display", "Markdown": "원본의 Markdown",
                 "llc": "원본의 llc", "access_result": "원본의 access_result", "dest": "원본의 dest"}
    shell.user_ns.update(ROOT=spec.root, **sentinels)
    assert run(shell, llc.control_cell_source(2, "Gen.2.1")) is None
    before = set(shell.user_ns)
    assert run(shell, view) is None
    assert {k: shell.user_ns[k] for k in sentinels} == sentinels                                      # 옛 코드: state, stored, Path, display, Markdown, llc, access_result를 덮어썼다
    new = set(shell.user_ns) - before
    assert {n for n in new if not n.startswith("_") and not n.startswith("VIEW_")} == set(), new       # 보기 셀이 새로 만드는 이름은 VIEW_ 설정 값과 _view_ 임시 이름뿐이다
    assert {n for n in new if n.startswith("_view_")} >= {"_view_stored", "_view_state", "_view_base"}


def test_overview_cell_tells_that_generation_sections_share_one_kernel_namespace_x10_07():
    sys.path.insert(0, str(ROOT / "scripts" / "assembly"))
    try:
        la = importlib.import_module("lib_assembly")
        roles = importlib.import_module("roles")
        cell = la.overview_cell(roles.ROLES[0], [])["source"]
    finally:
        sys.path.remove(str(ROOT / "scripts" / "assembly"))
    assert "이름 공간을 공유" in cell and "커널을 다시 시작" in cell and "한 번에 한 세대" in cell


# ================================================================================================ P0-5 (X10-08): 나중 재정의를 노트북 안에서 알린다
def test_prerequisite_note_lists_later_redefinitions_x10_08(tmp_path):
    cells = [nbmd("# 06. 합성"), nbcode("OPTIONS = {'a': 1}\nBASE = 3\n"), nbmd("## 1. 중간"), nbcode("OPTIONS = dict(OPTIONS, b=2)\nlater = 1\n"),
             nbmd("## 2. 본문"), nbcode("print(OPTIONS, BASE)\n")]
    out = llc.assemble_section(section_spec(tmp_path, cells, [(4, 5)]))
    note = next(c["source"] for c in out.cells if c["id"].startswith("pre-md-"))
    assert "전제 셀" in note and "나중 재정의" in note and "`OPTIONS`(셀 1에서 가져옴, 원본 셀 3이 다시 정의한다)" in note
    assert "`BASE`(" not in note.split("나중 재정의")[1]                                                # 다시 정의되지 않는 이름은 적지 않는다
    assert out.report["parts"][0]["prerequisites"]["later_redefined"] == {"OPTIONS": [3]}
    plain = llc.assemble_section(section_spec(tmp_path / "two", [nbmd("# 06"), nbcode("A = 1\n"), nbmd("## 1"), nbcode("print(A)\n")], [(2, 3)]))
    assert "나중 재정의" not in next(c["source"] for c in plain.cells if c["id"].startswith("pre-md-"))   # 없으면 문단을 더하지 않는다


# ================================================================================================ P0-6 (X10-10): MIME 처리와 GEN<N>_CONFIRM
def mime_cells():
    return [nbmd("# 제목"),
            nbcode("g()", outputs=[display_data({"image/gif": GIF, "text/plain": "<IPython.core.display.Image object>"})]),                     # 1
            nbcode("j()", outputs=[display_data({"image/jpeg": JPG, "text/plain": "<IPython.core.display.Image object>"})]),                    # 2
            nbcode("s()", outputs=[display_data({"image/svg+xml": ["<svg>", "</svg>"], "text/plain": "<IPython.core.display.SVG object>"})]),   # 3
            nbcode("v()", outputs=[display_data({"application/vnd.plotly.v1+json": {"data": []}, "text/plain": "Figure({'data': []})"})]),      # 4
            nbcode("js()", outputs=[display_data({"application/javascript": "alert(1)", "text/plain": "<IPython.core.display.Javascript object>"})]),   # 5
            nbcode("both()", outputs=[display_data({"image/png": PNG, "application/vnd.foo+json": {"a": 1}, "text/plain": "x"})]),               # 6
            nbcode("txt()", outputs=[display_data({"text/plain": "그냥 글"})])]                                                                 # 7


def test_gif_jpeg_svg_are_stored_with_their_own_extension_and_unhandled_mimes_are_announced_x10_10(tmp_path):
    root, pin = make_root(tmp_path, mime_cells())
    idx = llc.extract_outputs(root / pin.rel, tmp_path / "d")
    files = tree_bytes(tmp_path / "d")
    assert files["cell_001_1.gif"] == base64.b64decode(GIF) and files["cell_002_1.jpg"] == base64.b64decode(JPG)       # 옛 코드: 그림이 text/plain 자리 표시 글자로 저장됐다
    assert files["cell_003_1.svg"] == b"<svg></svg>" and files["cell_006_1.png"] == base64.b64decode(PNG) and files["cell_007_1.txt"] == "그냥 글".encode()
    meta = {e["file"]: e for v in idx["cells"].values() for e in v}
    assert meta["cell_001_1.gif"]["mime"] == "image/gif" and meta["cell_001_1.gif"]["viewable"] is True
    for name, mime in (("cell_004_1.json", "application/vnd.plotly.v1+json"), ("cell_005_1.json", "application/javascript")):
        assert meta[name]["viewable"] is False and mime in meta[name]["mime"], name                                  # 원본 데이터 전체를 json으로 보관한다
        assert "text/plain" in json.loads(files[name])
    assert "application/vnd.foo+json" in meta["cell_006_1.png"]["also"] and meta["cell_006_1.png"]["viewable"] is True      # 풍부한 표현이 있으면 그것을 보관한다
    stored = llc.read_stored_outputs(tmp_path / "d")
    rec = Recorder()
    llc.show_stored_outputs(stored, parts=[("전체", 0, 7)], part=1, max_items=20, emit=rec)
    kinds = [k for k, _ in rec.items]
    assert kinds.count("image") == 3 and kinds.count("svg") == 1                                                     # gif, jpeg, png는 그림, svg는 SVG
    images = [Path(p) for k, p in rec.items if k == "image"]
    assert [p.suffix for p in images] == [".gif", ".jpg", ".png"] and images[0].read_bytes() == base64.b64decode(GIF)
    notices = [p for k, p in rec.items if k == "text" and "표시 형식 없음" in p]
    assert len(notices) == 2 and "application/vnd.plotly.v1+json" in notices[0] and "cell_004_1.json" in notices[0]    # 파일 이름과 MIME 이름
    assert "application/javascript" in notices[1] and "cell_005_1.json" in notices[1]
    assert llc.verify_stored_outputs(tmp_path / "d") == []


def test_default_emitter_uses_image_and_svg_display_objects_x10_10(tmp_path, monkeypatch):
    import IPython.display as ipd
    shown = []
    monkeypatch.setattr(ipd, "display", lambda *a, **k: shown.extend(a))
    gif = tmp_path / "a.gif"
    gif.write_bytes(base64.b64decode(GIF))
    llc._emit_default("image", gif)
    llc._emit_default("svg", "<svg></svg>")
    assert type(shown[0]).__name__ == "Image" and shown[0].format == "gif" and type(shown[1]).__name__ == "SVG"


def test_each_generation_section_has_its_own_confirm_variable_x10_10(shell):
    for g, rev in ((2, "Gen.2.1"), (1, "Gen.1.2")):
        control = llc.control_cell_source(g, rev)
        assert f'GEN{g}_CONFIRM = ""' in control and "LEGACY_CONFIRM" not in control and f'"GEN{g}_CONFIRM")' in control
        assert f'globals().get("GEN{g}_CONFIRM", "")' in legacy("x = 1\n", g, rev) and "LEGACY_CONFIRM" not in legacy("x = 1\n", g, rev)
    assert run(shell, llc.control_cell_source(2, "Gen.2.1")) is None and run(shell, llc.control_cell_source(1, "Gen.1.2")) is None
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")              # 두 번째 제어 셀이 문구를 지우지 않는다
    assert run(shell, legacy("g2_ran = 1\n", 2, "Gen.2.1")) is None and shell.user_ns["g2_ran"] == 1
    shell.user_ns.update(RUN_GEN1_SECTION=True, GEN1_UNLOCKED=True)                                               # Generation 1 문구는 아직 없다
    err = run(shell, legacy("g1_ran = 1\n", 1, "Gen.1.2"))
    assert isinstance(err, guard.LegacyLocked) and "GEN1_CONFIRM" in str(err) and "g1_ran" not in shell.user_ns
    shell.user_ns["GEN1_CONFIRM"] = "Gen.1.2 실행 확인"
    assert run(shell, legacy("g1_ran = 1\n", 1, "Gen.1.2")) is None and shell.user_ns["g1_ran"] == 1
    assert run(shell, legacy("g2_again = 1\n", 2, "Gen.2.1")) is None and shell.user_ns["GEN2_CONFIRM"] == "Gen.2.1 실행 확인"
    shell.user_ns["GEN2_CONFIRM"] = ""                                                                             # 한 세대의 문구를 지워도 다른 세대는 그대로
    assert isinstance(run(shell, legacy("g2_ran = 2\n", 2, "Gen.2.1")), guard.LegacyLocked)
    assert run(shell, legacy("g1_ran = 2\n", 1, "Gen.1.2")) is None and shell.user_ns["g1_ran"] == 2


def test_unlock_error_names_the_confirm_variable_of_the_caller():
    with pytest.raises(guard.LegacyLocked, match="GEN1_CONFIRM"):
        guard.require_legacy_unlock("Gen.1.2", False, "", "GEN1_CONFIRM")
    with pytest.raises(guard.LegacyLocked, match="GEN1_CONFIRM"):
        guard.require_legacy_unlock("Gen.1.2", True, "", "GEN1_CONFIRM")
    with pytest.raises(guard.LegacyLocked, match="LEGACY_CONFIRM"):                                                 # 표준 셀의 기본 이름은 그대로
        guard.require_legacy_unlock("Gen.1.2", False, "")


# ================================================================================================ P0-7 (X10-12): 역할 폴더 별칭은 한 곳
def test_role_folder_alias_has_one_source_x10_12(monkeypatch):
    for role in lib_results.ROLES:
        assert llc.results_folder(role) == lib_results.role_dir_name(role)
    monkeypatch.setitem(lib_results.ROLE_DIR, "aux", "extra_folder")                                                # 한쪽을 바꾸면 다른 쪽이 따라간다(옛 코드는 따로 있어 어긋났다)
    assert llc.results_folder("aux") == "extra_folder"
    pin = llc.OriginalPin("06", "notebooks/06_demo.ipynb", "0" * 64)
    assert llc.legacy_results_rel(1, "aux", pin) == "outputs/gen1/extra_folder/legacy_06_demo/"
    assert not hasattr(llc, "RESULT_FOLDER_ALIASES")


# ================================================================================================ P0-8 (X10-13): 실패하면 쓴 파일을 지운다, VIEW_MAX_ITEMS는 1 이상
def broken_cells():
    return [nbmd("# 제목"), nbcode("a()", outputs=[stream("줄1\n")]), nbcode("b()", outputs=[display_data({"image/png": PNG, "text/plain": "x"})]),
            nbcode("c()", outputs=[display_data({"image/png": "###not-base64###", "text/plain": "x"})])]


def test_extract_outputs_removes_what_it_wrote_when_it_fails_midway_x10_13(tmp_path):
    root, pin = make_root(tmp_path, broken_cells())
    with pytest.raises(llc.LegacyCellsError, match="셀 3"):
        llc.extract_outputs(root / pin.rel, tmp_path / "new" / "dest")
    assert not (tmp_path / "new" / "dest").exists()                                                                # 이 호출이 만든 폴더까지 지운다
    pre = tmp_path / "pre"
    pre.mkdir()
    with pytest.raises(llc.LegacyCellsError):
        llc.extract_outputs(root / pin.rel, pre)
    assert pre.is_dir() and list(pre.iterdir()) == []                                                              # 이미 있던 빈 폴더는 두고 안을 비운다
    good = notebook_bytes(broken_cells()[:3])                                                                      # 고친 입력으로 다시 꺼내면 된다(옛 코드는 FileExistsError)
    (root / pin.rel).write_bytes(good)
    assert llc.extract_outputs(root / pin.rel, pre)["items"] == 2 and (pre / "index.json").is_file()


def test_view_max_items_is_at_least_one_x10_13(tmp_path):
    root, pin = make_root(tmp_path, sample_cells())
    llc.extract_outputs(root / pin.rel, tmp_path / "d")
    stored = llc.read_stored_outputs(tmp_path / "d")
    for bad in (0, -3, "abc", None):
        rec = Recorder()
        shown = llc.show_stored_outputs(stored, parts=[("전체", 0, 2)], part=1, max_items=bad, emit=rec)
        text = " ".join(str(p) for _, p in rec.items)
        if isinstance(bad, int):
            assert len(shown) == 1 and "1 이상" in text and "나머지 1개" in text, (bad, text)                       # 0과 음수는 1로 본다(옛 코드: 0개, 음수는 엉뚱한 개수)
        else:
            assert len(shown) == 2 and "나머지" not in text, (bad, text)                                            # 숫자가 아니면 기본값 20
    assert len(llc.show_stored_outputs(stored, parts=[("전체", 0, 2)], part=1, max_items=2, emit=Recorder())) == 2


# ================================================================================================ 읽기 캐시(G12 지시서)
def test_original_is_read_once_per_file_and_the_hashes_are_checked_on_every_load(tmp_path, monkeypatch):
    llc.clear_original_cache()
    root, pin = make_root(tmp_path, [nbcode("x = 1\n")])
    reads = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: (reads.append(self.name), real(self))[1])
    a = llc.load_original(root, pin)
    b = llc.load_original(root, pin)
    assert reads.count("06_demo.ipynb") == 1 and a.cells == b.cells and a.cells is not b.cells                    # 한 번만 읽는다. 호출마다 따로 쓸 수 있는 목록이다
    b.cells[0]["source"] = "고침"
    assert llc.load_original(root, pin).cells[0]["source"] == "x = 1\n"
    with pytest.raises(llc.LegacyHashMismatch, match="고정한 값"):                                                  # 캐시에서 꺼낼 때도 고정 해시를 확인한다
        llc.load_original(root, llc.OriginalPin(pin.key, pin.rel, "0" * 64))
    registry = root / "generations" / "registry.json"
    registry.write_text(json.dumps({"owners": {"gen2": {"kind": "generation", "revision": "Gen.2.1",
                                                        "frozen_manifest": {"files": {pin.rel: "1" * 64}}}}}), encoding="utf-8")
    with pytest.raises(llc.LegacyHashMismatch, match="레지스트리"):                                                  # 레지스트리 동결 해시도 매번 확인한다
        llc.load_original(root, pin)
    assert llc.load_original(root, pin, owner=None).sha256 == pin.sha256
    assert reads.count("06_demo.ipynb") == 1


def test_changed_original_is_not_served_from_the_cache(tmp_path):
    llc.clear_original_cache()
    root, pin = make_root(tmp_path, [nbcode("x = 1\n")])
    llc.load_original(root, pin)
    (root / pin.rel).write_bytes(notebook_bytes([nbcode("x = 22222222\n")]))                                       # 크기가 다르게 다시 썼다
    with pytest.raises(llc.LegacyHashMismatch):
        llc.load_original(root, pin)


# ================================================================================================ 문장과 정렬(Generation 1 절에서 드러난 것)
def test_section_text_uses_the_right_josa_for_each_generation_number(tmp_path):
    assert [llc.josa_eun(n) for n in (1, 2, 3, 4, 5, 6, 7, 8, 9)] == ["은", "는", "은", "는", "는", "은", "은", "은", "는"]
    for g, rev, want in ((1, "Gen.1.2", "Generation 1은 동결 세대다."), (2, "Gen.2.1", "Generation 2는 동결 세대다.")):
        out = llc.assemble_section(section_spec(tmp_path / f"g{g}", synth_cells(), [(0, 5)], generation=g, revision=rev))
        assert want in next(c["source"] for c in out.cells if c["id"] == "intro")


def test_control_cell_comments_are_aligned_in_one_column():
    lines = [ln for ln in llc.control_cell_source(1, "Gen.1.2").splitlines() if ln.startswith(("RUN_GEN1_SECTION", "GEN1_UNLOCKED", "GEN1_CONFIRM", "SAVE_GEN1_OUTPUTS", "GEN1_RESULTS_BASE"))]
    assert len(lines) == 5 and len({ln.index("#") for ln in lines}) == 1


# ================================================================================================ Generation 1 원본의 줄표(U+2014)가 든 제목
def test_viewer_part_titles_carry_no_em_dash_from_original_headings(tmp_path):
    dash = chr(0x2014)
    cells = [nbmd("# 01. 제목"), nbmd(f"## 12-B. 백그라운드(detached) 학습 {dash} 커널이 꺼져도 계속 돈다"), nbcode("a = 1\n"), nbmd(f"## 14. 캠페인{dash}여러 조건"), nbcode("b = 2\n")]
    root, pin = make_root(tmp_path, cells)
    parts = llc.part_viewer_parts(llc.load_original(root, pin), [(0, 4)])
    assert [t for t, _, _ in parts] == ["절 앞부분", "12-B. 백그라운드(detached) 학습: 커널이 꺼져도 계속 돈다", "14. 캠페인: 여러 조건"]
    out = llc.assemble_section(section_spec(tmp_path / "two", cells, [(0, 4)]))
    viewer = next(c["source"] for c in out.cells if c["id"].startswith("view-0"))
    assert dash not in viewer and dash not in "".join(c["source"] for c in out.cells if c["cell_type"] == "markdown" and "legacy_original_text" not in c["tags"])
    assert any(dash in c["source"] for c in out.cells if c["cell_type"] == "markdown" and "legacy_original_text" in c["tags"])      # 원문 마크다운은 그대로 둔다


# ================================================================================================ 독립 감사 X11의 경미 결함 3건
def test_gate_check_also_works_when_the_cell_runs_with_store_history_false_x11_01(shell):
    """변환기가 셀 입력을 적어 두므로 store_history=False로 실행해도 어긋난 표지 줄을 잡는다(옛 코드는 이 확인을 건너뛰어 원본 코드가 실행됐다)."""
    assert run(shell, llc.control_cell_source(2, "Gen.2.1"), history=True) is None
    good = legacy("body_ran = 1\n")
    drifted = good.replace(guard.legacy_marker(2), "#  ----- 원본 코드 시작: Generation 2 -----")
    assert run(shell, good, history=False) is None and "body_ran" not in shell.user_ns
    err = run(shell, drifted, history=False)
    assert isinstance(err, guard.LegacyGuardMissing) and "body_ran" not in shell.user_ns
    shell.user_ns.update(RUN_GEN2_SECTION=True, GEN2_UNLOCKED=True, GEN2_CONFIRM="Gen.2.1 실행 확인")
    assert run(shell, good, history=False) is None and shell.user_ns["body_ran"] == 1               # 맞는 셀은 풀리면 원본처럼 실행된다
    shell.user_ns.pop("body_ran")
    assert isinstance(run(shell, drifted, history=False), guard.LegacyGuardMissing) and "body_ran" not in shell.user_ns


def test_recorded_input_wins_over_the_history_x11_01():
    sh = FakeShell(["", "이 기록은 이 셀의 것이 아니다"])
    sh._legacy_gate_last_input = legacy("x = 1\n")
    assert guard.current_cell_input(sh) == sh._legacy_gate_last_input


def test_marker_generation_must_match_the_generation_of_the_prologue_x11_02(shell):
    """표지 줄만 다른 세대로 고치면 변환기가 다른 세대의 스위치를 본다. 앞머리와 세대가 다르면 멈춘다(옛 코드는 통과해 원본 코드가 풀렸다)."""
    good2 = legacy("body_ran = 1\n", generation=2, revision="Gen.2.1")
    forged = good2.replace(guard.legacy_marker(2), guard.legacy_marker(1))
    assert forged != good2
    with pytest.raises(guard.LegacyGuardMissing, match="세대"):
        guard.require_legacy_gate(FakeShell(["", forged]))
    guard.require_legacy_gate(FakeShell(["", good2]))
    guard.require_legacy_gate(FakeShell(["", legacy("x = 1\n", generation=1, revision="Gen.1.2")]))
    # real shell: Generation 1 switch is on, Generation 2 is off and locked; the forged cell must not run
    assert run(shell, llc.control_cell_source(1, "Gen.1.2"), history=True) is None
    assert run(shell, llc.control_cell_source(2, "Gen.2.1"), history=True) is None
    shell.user_ns.update(RUN_GEN1_SECTION=True, GEN1_UNLOCKED=True, GEN1_CONFIRM="Gen.1.2 실행 확인")
    err = run(shell, forged, history=True)
    assert isinstance(err, guard.LegacyGuardMissing) and "body_ran" not in shell.user_ns


@pytest.mark.parametrize("bad", ["CON", "nul", "AUX.txt", "lpt1.log", "com3.png", "cell_001_0.png.", "cell_001_0.png "])
def test_viewer_refuses_windows_device_names_in_the_index_x11_03(tmp_path, bad):
    with pytest.raises(llc.LegacyCellsError):
        llc.stored_file_path(tmp_path, bad)
    assert llc.stored_file_path(tmp_path, "cell_001_0.png").parent == tmp_path.resolve()
