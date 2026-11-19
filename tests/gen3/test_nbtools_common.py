"""sim2d_gen3.nbtools.common: 루트 탐색, 표, 캐시 우선, 스위치 규약, 출력 폴더 규칙."""
from pathlib import Path

import pytest

from sim2d_gen3.nbtools import common as nbc

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------------------------- 루트 탐색
def test_find_root_from_project_and_subfolder(monkeypatch):
    monkeypatch.delenv(nbc.PROJECT_ROOT_ENV, raising=False)
    assert nbc.find_project_root(ROOT) == ROOT
    assert nbc.find_project_root(ROOT / "notebooks") == ROOT
    assert nbc.find_project_root(ROOT / "sim2d_gen3" / "nbtools") == ROOT


def test_find_root_from_parent_via_projects_folder(monkeypatch):
    monkeypatch.delenv(nbc.PROJECT_ROOT_ENV, raising=False)
    if ROOT.parent.name != "projects":
        pytest.skip("project is not under a projects/ folder")
    assert nbc.find_project_root(ROOT.parent.parent) == ROOT


def test_find_root_env_override_and_bad_value(monkeypatch, tmp_path):
    monkeypatch.setenv(nbc.PROJECT_ROOT_ENV, str(ROOT))
    assert nbc.find_project_root(tmp_path) == ROOT
    monkeypatch.setenv(nbc.PROJECT_ROOT_ENV, str(tmp_path))
    with pytest.raises(nbc.NotebookToolError, match="프로젝트 루트가 아니다"):
        nbc.find_project_root()


def test_find_root_fails_with_korean_hint(monkeypatch, tmp_path):
    monkeypatch.delenv(nbc.PROJECT_ROOT_ENV, raising=False)
    with pytest.raises(nbc.NotebookToolError, match="찾지 못했다"):
        nbc.find_project_root(tmp_path)


def test_setup_paths_is_idempotent():
    import sys
    before = list(sys.path)
    try:
        nbc.setup_paths(ROOT)
        second = nbc.setup_paths(ROOT)
        assert second == []
        assert str(ROOT) in sys.path and str(ROOT / "scripts") in sys.path
        assert sys.path.index(str(ROOT)) < sys.path.index(str(ROOT / "scripts"))
    finally:
        sys.path[:] = before


def test_environment_report_shape():
    rep = nbc.environment_report(ROOT, packages=("numpy", "no_such_package_xyz"))
    assert {"ok", "problems", "python", "executable", "packages", "threads"} <= set(rep)
    pk = {r["패키지"]: r for r in rep["packages"]}
    assert pk["numpy"]["설치"] == "예" and pk["no_such_package_xyz"]["설치"] == "아니오"
    rows = nbc.environment_rows(rep)
    assert rows[-1]["항목"] == "판정"


# ---------------------------------------------------------------------------------------------- 표
def test_table_renders_markdown_with_escaping_and_columns():
    md = nbc.table([{"a": 1, "b": "x|y"}, {"a": 2.5, "c": None}])
    lines = md.splitlines()
    assert lines[0] == "| a | b | c |"
    assert lines[1] == "|---|---|---|"
    assert lines[2] == "| 1 | x/y | - |"
    assert lines[3] == "| 2.5 | - | - |"


def test_table_column_order_lists_and_truncation():
    md = nbc.table([{"x": [1, 2], "y": 0.123456}] * 5, columns=["y", "x"], max_rows=2)
    assert md.splitlines()[0] == "| y | x |"
    assert "| 0.1235 | 1, 2 |" in md
    assert "3행 생략" in md
    assert nbc.table([]) == "(표에 넣을 행이 없다)"


# ---------------------------------------------------------------------------------------------- 캐시
def test_read_cached_builds_once_then_reads(tmp_path):
    calls = []

    def builder():
        calls.append(1)
        return {"v": len(calls)}

    p = tmp_path / "sub" / "cache.json"
    assert nbc.read_cached(p, builder) == {"v": 1}
    assert p.is_file()
    assert nbc.read_cached(p, builder) == {"v": 1}
    assert len(calls) == 1                        # 있으면 만들지 않는다
    assert nbc.read_cached(p, builder, rerun=True) == {"v": 2}
    assert len(calls) == 2


def test_read_cached_build_false_returns_none_and_writes_nothing(tmp_path):
    p = tmp_path / "missing.json"
    assert nbc.read_cached(p, lambda: {"x": 1}, build=False) is None
    assert not p.exists() and not any(tmp_path.iterdir())


def test_read_cached_text_and_errors(tmp_path):
    p = tmp_path / "note.md"
    assert nbc.read_cached(p, lambda: "hello") == "hello"
    assert p.read_text(encoding="utf-8") == "hello"
    with pytest.raises(nbc.NotebookToolError, match="문자열만"):
        nbc.read_cached(tmp_path / "bad.txt", lambda: {"x": 1})
    with pytest.raises(nbc.NotebookToolError, match="builder"):
        nbc.read_cached(tmp_path / "none.json")


# ---------------------------------------------------------------------------------------------- 스위치
def test_switch_report_and_assert_off():
    ns = {"RUN_TRAIN": False, "SAVE_MATRIX": False, "SHOW_HELDOUT_PREVIEW": False, "OUT_DIR": "x",
          "RUNNER": True, "run_x": True}
    assert nbc.switch_names(ns) == ["RUN_TRAIN", "SAVE_MATRIX", "SHOW_HELDOUT_PREVIEW"]
    assert nbc.assert_switches_off(ns) == ["RUN_TRAIN", "SAVE_MATRIX", "SHOW_HELDOUT_PREVIEW"]
    ns["SAVE_MATRIX"] = True
    with pytest.raises(nbc.NotebookToolError, match="SAVE_MATRIX"):
        nbc.assert_switches_off(ns)
    assert nbc.assert_switches_off(ns, allow=["SAVE_MATRIX"])
    ns["RUN_TRAIN"] = 0                           # 0은 False가 아니다(규약 위반)
    rows = {r["스위치"]: r for r in nbc.switch_report(ns)}
    assert rows["RUN_TRAIN"]["규약"].startswith("부적합")
    with pytest.raises(nbc.NotebookToolError):
        nbc.assert_switches_off(ns, allow=["SAVE_MATRIX"])


# ---------------------------------------------------------------------------------------------- 출력 폴더
def test_output_root_env_and_default(monkeypatch, tmp_path):
    monkeypatch.setenv(nbc.OUTPUT_ENV, str(tmp_path / "o"))
    assert nbc.output_root() == (tmp_path / "o").resolve()
    monkeypatch.delenv(nbc.OUTPUT_ENV)
    assert nbc.output_root(ROOT) == (ROOT / "outputs" / "gen3").resolve()


def test_output_dir_creates_only_on_request(monkeypatch, tmp_path):
    monkeypatch.setenv(nbc.OUTPUT_ENV, str(tmp_path))
    p = nbc.output_dir("design_10")
    assert p == (tmp_path / "design_10").resolve() and not p.exists()
    assert nbc.output_dir("design_10", create=True).is_dir()


@pytest.mark.parametrize("bad", ["..", "../x", "a/../../b", "", "C:/abs", "/abs"])
def test_safe_join_rejects_escapes(tmp_path, bad):
    with pytest.raises(nbc.NotebookToolError):
        nbc.safe_join(tmp_path, bad)


def test_safe_join_accepts_nested(tmp_path):
    assert nbc.safe_join(tmp_path, "a", "b.json") == (tmp_path / "a" / "b.json").resolve()


def test_korean_font_returns_name_or_warns():
    import matplotlib
    import warnings
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        name = nbc.setup_korean_font(10)
    if name is None:
        assert any("한글 글꼴" in str(x.message) for x in w)
    else:
        assert matplotlib.rcParams["font.family"][0] == name
    assert matplotlib.rcParams["axes.unicode_minus"] is False
