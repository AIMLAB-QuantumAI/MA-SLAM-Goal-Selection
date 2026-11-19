"""결과 접근 도우미 `lib_results.access_result` 시험(RESULTS_SCHEMA.md 7절).

경계: 절대 경로, `..`, 드라이브 문자, 빈 폴더, 생성 실패 정리, run 꺼짐, 이미 있는 값은 produce를 부르지 않음,
쓰기 위치는 root 안뿐. 임시 폴더 밖은 만지지 않는다.
"""
import os
from pathlib import Path

import pytest

import lib_results as lr


def tree(root: Path):
    """root 아래의 모든 경로(폴더 포함, 상대 경로) 집합."""
    root = Path(root)
    return {p.relative_to(root).as_posix() for p in root.rglob("*")} if root.exists() else set()


class Spy:
    """produce와 read 호출 기록."""

    def __init__(self, content="값", fail=None, partial=True):
        self.content, self.fail, self.partial = content, fail, partial
        self.produced, self.read_paths = [], []

    def produce(self, path):
        self.produced.append(Path(path))
        if self.partial:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).with_name(Path(path).name + ".partial").write_text("부분", encoding="utf-8")
        if self.fail is not None:
            raise self.fail
        Path(path).write_text(self.content, encoding="utf-8")

    def read(self, path):
        self.read_paths.append(Path(path))
        return Path(path).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------------------- 경로 검사
@pytest.mark.parametrize("rel", [
    "/etc/passwd", "\\\\server\\share\\x", "\\x", "C:\\Users\\x", "C:x", "D:/a/b", "a/../b", "..", "../x", "a\\..\\b",
    "a/b/..", "", "   ", ".", "./", "a:b", "x\x00y",
])
def test_bad_relative_paths_raise_value_error(tmp_path, rel):
    spy = Spy()
    with pytest.raises(ValueError):
        lr.access_result(tmp_path, rel, produce=spy.produce, run=True, read=spy.read)
    assert spy.produced == [] and tree(tmp_path) == set()


@pytest.mark.parametrize("rel", [None, 3, b"abc", ["a"]])
def test_non_string_relative_path_raises_value_error(tmp_path, rel):
    with pytest.raises(ValueError):
        lr.access_result(tmp_path, rel)


def test_link_that_leaves_root_is_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.txt").write_text("밖", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("이 환경에서는 심볼릭 링크를 만들 수 없다")
    with pytest.raises(ValueError):
        lr.access_result(root, "link/x.txt")


# ---------------------------------------------------------------------------------------------- 있으면 읽는다
def test_existing_file_is_read_without_calling_produce(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "r.json").write_text("{}", encoding="utf-8")
    spy = Spy()
    before = tree(tmp_path)
    value, status = lr.access_result(tmp_path, "a/r.json", produce=spy.produce, run=True, read=spy.read)
    assert (value, status) == ("{}", "read") and spy.produced == [] and spy.read_paths == [tmp_path / "a" / "r.json"]
    assert tree(tmp_path) == before
    assert status.message == ""


def test_existing_directory_with_content_is_read(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f.txt").write_text("x", encoding="utf-8")
    spy = Spy()
    value, status = lr.access_result(tmp_path, "d/", produce=spy.produce, run=True, read=lambda p: sorted(q.name for q in p.iterdir()))
    assert value == ["f.txt"] and status == "read" and spy.produced == []


def test_read_none_returns_the_path(tmp_path):
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    value, status = lr.access_result(tmp_path, "f.txt")
    assert value == tmp_path / "f.txt" and status == "read"


def test_read_error_for_existing_result_propagates(tmp_path):
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    with pytest.raises(KeyError):
        lr.access_result(tmp_path, "f.txt", read=lambda p: (_ for _ in ()).throw(KeyError("읽기 실패")))
    assert (tmp_path / "f.txt").read_text(encoding="utf-8") == "x"


# ---------------------------------------------------------------------------------------------- 없으면 안내만(run 꺼짐)
def test_missing_with_run_off_creates_nothing_and_explains(tmp_path):
    spy = Spy()
    before = tree(tmp_path)
    value, status = lr.access_result(tmp_path, "design_10/matrix.json", produce=spy.produce, run=False, read=spy.read,
                                     label="설계 행렬(SAVE_MATRIX=True로 저장)")
    assert value is None and status == "missing" and isinstance(status, str)
    assert "SAVE_MATRIX=True" in status.message and "design_10/matrix.json" in status.message and "run" in status.message
    assert spy.produced == [] and spy.read_paths == [] and tree(tmp_path) == before


def test_missing_root_with_run_off_does_not_create_root(tmp_path):
    root = tmp_path / "없는 폴더"
    value, status = lr.access_result(root, "a/b.json", produce=Spy().produce, run=False)
    assert value is None and status == "missing" and not root.exists()


def test_missing_with_run_on_but_no_produce_is_missing(tmp_path):
    value, status = lr.access_result(tmp_path, "a.json", run=True, label="기록")
    assert value is None and status == "missing" and "produce" in status.message and tree(tmp_path) == set()


def test_unpacks_as_two_tuple(tmp_path):
    out = lr.access_result(tmp_path, "x.json")
    assert isinstance(out, tuple) and len(out) == 2


# ---------------------------------------------------------------------------------------------- 없으면 생성, 저장, 읽기
def test_missing_with_run_on_generates_saves_and_reads_back(tmp_path):
    spy = Spy(content="저장된 값", partial=False)
    value, status = lr.access_result(tmp_path, "bundle/run1/out.txt", produce=spy.produce, run=True, read=spy.read)
    target = tmp_path / "bundle" / "run1" / "out.txt"
    assert (value, status) == ("저장된 값", "generated")
    assert spy.produced == [target] and spy.read_paths == [target]        # 저장된 파일에서 다시 읽는다
    assert target.read_text(encoding="utf-8") == "저장된 값"
    # 두 번째 호출은 계산하지 않고 읽는다
    value2, status2 = lr.access_result(tmp_path, "bundle/run1/out.txt", produce=spy.produce, run=True, read=spy.read)
    assert (value2, status2) == ("저장된 값", "read") and len(spy.produced) == 1


def test_directory_result_with_trailing_slash(tmp_path):
    def produce(path):
        assert path.is_dir()                      # 끝이 /이면 폴더를 먼저 만들어 준다
        (path / "a.txt").write_text("a", encoding="utf-8")

    value, status = lr.access_result(tmp_path, "x/y/", produce=produce, run=True, read=lambda p: [q.name for q in p.iterdir()])
    assert value == ["a.txt"] and status == "generated"


def test_existing_empty_directory_counts_as_missing_and_is_filled(tmp_path):
    (tmp_path / "empty").mkdir()
    value, status = lr.access_result(tmp_path, "empty", produce=lambda p: (p / "f.txt").write_text("1", encoding="utf-8"),
                                     run=True, read=lambda p: [q.name for q in p.iterdir()])
    assert (value, status) == (["f.txt"], "generated")


def test_existing_empty_directory_with_run_off_is_missing(tmp_path):
    (tmp_path / "empty").mkdir()
    value, status = lr.access_result(tmp_path, "empty", produce=Spy().produce, run=False)
    assert value is None and status == "missing" and tree(tmp_path) == {"empty"}


def test_zero_byte_file_counts_as_missing(tmp_path):
    (tmp_path / "z.json").write_text("", encoding="utf-8")
    spy = Spy(content="채움", partial=False)
    value, status = lr.access_result(tmp_path, "z.json", produce=spy.produce, run=True, read=spy.read)
    assert (value, status) == ("채움", "generated")


def test_root_itself_is_created_when_generating(tmp_path):
    root = tmp_path / "새 뿌리"
    spy = Spy(partial=False)
    value, status = lr.access_result(root, "a/b.txt", produce=spy.produce, run=True, read=spy.read)
    assert status == "generated" and (root / "a" / "b.txt").is_file()


# ---------------------------------------------------------------------------------------------- 생성 실패 정리
def test_failed_produce_leaves_no_partial_result_and_keeps_existing_folders(tmp_path):
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / "old.txt").write_text("옛 파일", encoding="utf-8")
    before = tree(tmp_path)
    spy = Spy(fail=RuntimeError("계산 실패"))
    with pytest.raises(RuntimeError, match="계산 실패"):
        lr.access_result(tmp_path, "keep/new/deep/out.json", produce=spy.produce, run=True, read=spy.read)
    assert spy.produced and tree(tmp_path) == before           # new/ 와 그 아래 부분 파일이 모두 사라졌다
    assert (tmp_path / "keep" / "old.txt").read_text(encoding="utf-8") == "옛 파일"


def test_failed_produce_in_existing_parent_removes_only_the_target(tmp_path):
    (tmp_path / "p").mkdir()
    before = tree(tmp_path)

    def produce(path):
        path.write_text("반쪽", encoding="utf-8")
        raise ValueError("중간 실패")

    with pytest.raises(ValueError):
        lr.access_result(tmp_path, "p/out.json", produce=produce, run=True)
    assert tree(tmp_path) == before


def test_failed_produce_into_existing_empty_folder_keeps_the_folder_but_empties_it(tmp_path):
    (tmp_path / "res").mkdir()

    def produce(path):
        (path / "half").mkdir()
        (path / "half" / "x.txt").write_text("x", encoding="utf-8")
        (path / "y.txt").write_text("y", encoding="utf-8")
        raise OSError("디스크 오류")

    with pytest.raises(OSError):
        lr.access_result(tmp_path, "res", produce=produce, run=True)
    assert tree(tmp_path) == {"res"}


def test_produce_that_creates_nothing_is_an_error_and_cleans_up(tmp_path):
    before = tree(tmp_path)
    with pytest.raises(RuntimeError, match="아무것도"):
        lr.access_result(tmp_path, "a/b/c.json", produce=lambda p: None, run=True, label="기록")
    assert tree(tmp_path) == before


def test_keyboard_interrupt_also_cleans_up(tmp_path):
    def produce(path):
        path.write_text("x", encoding="utf-8")
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        lr.access_result(tmp_path, "z/out.txt", produce=produce, run=True)
    assert tree(tmp_path) == set()


def test_read_error_after_generation_keeps_the_saved_result(tmp_path):
    spy = Spy(partial=False)
    with pytest.raises(KeyError):
        lr.access_result(tmp_path, "g/out.txt", produce=spy.produce, run=True, read=lambda p: (_ for _ in ()).throw(KeyError("읽기")))
    assert (tmp_path / "g" / "out.txt").is_file()               # 저장은 끝났으므로 결과는 남는다


# ---------------------------------------------------------------------------------------------- 쓰기 위치
def test_access_result_itself_writes_only_inside_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    snapshot_outside = tree(tmp_path) - {"root"}
    spy = Spy(partial=False)
    lr.access_result(root, "a/b/c.json", produce=spy.produce, run=True, read=spy.read)
    after = tree(tmp_path)
    assert {p for p in after if not p.startswith("root")} == snapshot_outside
    assert all(p.startswith("root") for p in after)
    for bad in ("../escape.json", "a/../../escape.json"):
        with pytest.raises(ValueError):
            lr.access_result(root, bad, produce=spy.produce, run=True)
    assert not (tmp_path / "escape.json").exists()


def test_status_behaves_like_a_plain_string(tmp_path):
    _, status = lr.access_result(tmp_path, "x.json")
    assert status in ("read", "generated", "missing") and f"{status}" == "missing" and status.upper() == "MISSING"
    assert lr.ACCESS_MISSING == "missing"


# ---------------------------------------------------------------------------------------------- 독립 감사 X9의 경미 결함
def test_missing_root_drive_raises_instead_of_looping(tmp_path):
    # X9-01: a root on a drive that does not exist used to loop forever when run=True
    if os.name != "nt":
        pytest.skip("드라이브 문자는 Windows에서만 의미가 있다")
    free = next((c for c in "QRSTUVWXYZ" if not Path(c + ":" + os.sep).exists()), None)
    if free is None:
        pytest.skip("비어 있는 드라이브 문자가 없다")
    spy = Spy()
    root = free + ":" + os.sep + "nodrive" + os.sep + "root"
    with pytest.raises(OSError):
        lr.access_result(root, "a/b.json", produce=spy.produce, run=True, read=spy.read)
    assert spy.produced == []


@pytest.mark.parametrize("rel", ["con", "NUL", "aux.txt", "a/COM1", "a/lpt9.log", "prn.tar.gz"])
def test_windows_reserved_device_names_are_rejected(tmp_path, rel):
    # X9-02: such names open a device on Windows, even with an extension
    spy = Spy()
    with pytest.raises(ValueError):
        lr.access_result(tmp_path, rel, produce=spy.produce, run=True, read=spy.read)
    assert spy.produced == [] and tree(tmp_path) == set()


@pytest.mark.parametrize("rel", ["a/b.", "a/b ", "a/.../x", "...", "a/b./c"])
def test_parts_ending_with_space_or_dot_are_rejected(tmp_path, rel):
    # X9-06: Windows strips trailing spaces and dots, so these resolved to other places or failed with PermissionError
    with pytest.raises(ValueError):
        lr.access_result(tmp_path, rel, produce=Spy().produce, run=True)
    assert tree(tmp_path) == set()


def test_failed_produce_keeps_an_existing_empty_file(tmp_path):
    # X9-03: a zero-byte file counts as "missing", but this call did not create it, so a failure must not delete it
    target = tmp_path / "z.json"
    target.write_bytes(b"")
    spy = Spy(fail=RuntimeError("boom"), partial=False)
    with pytest.raises(RuntimeError):
        lr.access_result(tmp_path, "z.json", produce=spy.produce, run=True, read=spy.read)
    assert target.is_file() and target.read_bytes() == b""


def test_failed_produce_restores_an_existing_empty_file_after_it_was_written(tmp_path):
    target = tmp_path / "z.json"
    target.write_bytes(b"")

    def produce(path):
        Path(path).write_text("halb", encoding="utf-8")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        lr.access_result(tmp_path, "z.json", produce=produce, run=True)
    assert target.is_file() and target.read_bytes() == b""


def test_missing_message_for_read_only_access_tells_what_to_do(tmp_path):
    value, status = lr.access_result(tmp_path, "a/b.json", label="설계 행렬")
    assert value is None and status == "missing" and "읽기 전용" in status.message and "스위치" in status.message
