"""역할 노트북 00_setup, 01_train, 04_benchmark, 05_mockup(Generation 3 절만 조립한 산출물)과 조립기 시험.

조립 결정성, ``--check``, 린터 오류 0, 코드 셀 컴파일·스위치 꺼짐·출력 비움·커널, 절 순서와 헤더, 절대 경로 없음, 셀 id 유일,
노트북 10~13의 셀이 역할 노트북에 빠짐없이 있는지(대응표), 저장된 결과 보기 셀의 빈 폴더와 실제 결과 두 상태, 조립기의 일반성(합성 루트),
점검 도구의 역할 노트북 확장. 조립기와 점검 도구는 모두 자식 프로세스로 부른다(노트북 파일은 읽기만 한다).
"""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NBDIR = ROOT / "notebooks"
ASM = ROOT / "scripts" / "assembly" / "build_role_notebooks.py"
LINT_NB = ROOT / "scripts" / "governance" / "lint_notebooks.py"
LINT_NAMES = ROOT / "scripts" / "governance" / "lint_names.py"
CHECKER = ROOT / "scripts" / "gen3" / "check_notebook_cells.py"
REGISTRY = ROOT / "generations" / "registry.json"
NAMING = ROOT / "generations" / "naming.json"

#: 역할 -> (역할 노트북 파일, 옛 노트북 파일, 옛 노트북 번호)
ROLES = {"setup": ("00_setup.ipynb", "10_gen2_experiment_design.ipynb", 10),
         "train": ("01_train.ipynb", "11_gen2_train.ipynb", 11),
         "benchmark": ("04_benchmark.ipynb", "13_gen2_benchmark.ipynb", 13),
         "mockup": ("05_mockup.ipynb", "12_gen2_simulate.ipynb", 12)}
SWITCH = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
ABS_PATH = re.compile(r"[A-Za-z]:\\|[A-Za-z]:/|/Users/")
HEAD = ("# 이 셀이 하는 일:", "# 바꿔도 되는 값:", "# 실행 시간 대략:")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", MPLBACKEND="Agg", CUDA_VISIBLE_DEVICES="")


def run(args, cwd=ROOT, timeout=900, env=None):
    return subprocess.run([sys.executable, *map(str, args)], cwd=str(cwd), env=env or ENV, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def src(cell):
    s = cell["source"]
    return "".join(s) if isinstance(s, list) else s


def revision_of(gen):
    return json.loads(REGISTRY.read_text(encoding="utf-8"))["owners"][gen]["revision"]


@pytest.fixture(scope="module", params=sorted(ROLES))
def role(request):
    return request.param


@pytest.fixture(scope="module")
def nb(role):
    return load(NBDIR / ROLES[role][0])


# ---------------------------------------------------------------------------------------------- 조립 결정성과 --check
def test_assembly_is_deterministic_and_matches_committed_notebooks(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for out in (a, b):
        r = run([ASM, "--out-dir", out])
        assert r.returncode == 0, r.stdout + r.stderr
    for name, *_ in ROLES.values():
        assert (a / name).read_bytes() == (b / name).read_bytes() == (NBDIR / name).read_bytes(), name
        assert b"\r\n" not in (a / name).read_bytes()          # 줄바꿈은 LF
    assert sorted(p.name for p in a.iterdir()) == sorted(v[0] for v in ROLES.values())   # 02, 03은 만들지 않는다


def test_check_passes_for_committed_notebooks_and_writes_nothing():
    before = {p.name: p.stat().st_mtime_ns for p in NBDIR.glob("0[0-5]_*.ipynb")}
    r = run([ASM, "--check"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("OK:") == 4 and "DIFFERS" not in r.stdout
    assert {p.name: p.stat().st_mtime_ns for p in NBDIR.glob("0[0-5]_*.ipynb")} == before


def test_check_detects_changed_and_missing_files(tmp_path):
    assert run([ASM, "--out-dir", tmp_path]).returncode == 0
    victim = tmp_path / "01_train.ipynb"
    victim.write_text(victim.read_text(encoding="utf-8").replace("학습", "훈련", 1), encoding="utf-8")
    r = run([ASM, "--check", "--out-dir", tmp_path])
    assert r.returncode == 1 and "DIFFERS" in r.stdout and "01_train.ipynb" in r.stdout
    assert r.stdout.count("OK:") == 3
    (tmp_path / "05_mockup.ipynb").unlink()
    r = run([ASM, "--check", "--out-dir", tmp_path])
    assert r.returncode == 1 and r.stdout.count("DIFFERS") == 2 and "파일이 없다" in r.stdout


def test_check_does_not_write_even_when_different(tmp_path):
    victim = tmp_path / "00_setup.ipynb"
    victim.write_text("{}", encoding="utf-8")
    r = run([ASM, "--check", "--role", "setup", "--out-dir", tmp_path])
    assert r.returncode == 1 and victim.read_text(encoding="utf-8") == "{}"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["00_setup.ipynb"]


def test_check_accepts_crlf_checkouts(tmp_path):
    """core.autocrlf=true로 체크아웃한 사본(CRLF)도 같은 내용이면 같다고 본다. 조립 결과 자체는 항상 LF다."""
    assert run([ASM, "--role", "benchmark", "--out-dir", tmp_path]).returncode == 0
    f = tmp_path / "04_benchmark.ipynb"
    f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    r = run([ASM, "--check", "--role", "benchmark", "--out-dir", tmp_path])
    assert r.returncode == 0 and "OK:" in r.stdout, r.stdout


def test_roles_without_sections_are_skipped_and_reported(tmp_path):
    r = run([ASM, "--out-dir", tmp_path])
    assert r.returncode == 0
    assert "건너뜀: 02_visualize.ipynb" in r.stdout and "건너뜀: 03_aux.ipynb" in r.stdout
    assert not (tmp_path / "02_visualize.ipynb").exists() and not (tmp_path / "03_aux.ipynb").exists()
    r = run([ASM, "--role", "visualize", "--out-dir", tmp_path])
    assert r.returncode == 0 and "건너뜀" in r.stdout and list(tmp_path.glob("02_*")) == []


def test_unknown_role_is_a_usage_error(tmp_path):
    r = run([ASM, "--role", "sleep", "--out-dir", tmp_path])
    assert r.returncode == 2 and "알 수 없는 역할" in r.stdout


def test_role_table_matches_naming_rules():
    """roles.py의 번호, 이름, 파일 이름이 generations/naming.json과 같다(조립기 모듈은 자식 프로세스에서만 읽는다)."""
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import roles; "
            "print(json.dumps([[r.number, r.slug, r.filename, r.heading] for r in roles.ROLES], ensure_ascii=False))")
    r = run(["-c", code, ROOT / "scripts" / "assembly"])
    assert r.returncode == 0, r.stderr
    table = json.loads(r.stdout)
    naming = json.loads(NAMING.read_text(encoding="utf-8"))
    assert {n: s for n, s, *_ in table} == naming["roles"]
    rx = re.compile(naming["notebook_file_regex"])
    assert all(rx.match(fn) for _, _, fn, _ in table)
    assert [h for *_, h in table][0] == "00. 설정"


# ---------------------------------------------------------------------------------------------- 린터
def test_lint_notebooks_full_rules_have_zero_errors_and_warnings():
    names = [str(Path("notebooks") / v[0]) for v in ROLES.values()]
    r = run([LINT_NB, *names, "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["ok"] and rep["errors"] == 0 and rep["warnings"] == 0, r.stdout[-2000:]
    assert rep["notebooks"] == 4


def test_lint_names_text_rules_pass_for_role_notebooks():
    names = [str(Path("notebooks") / v[0]) for v in ROLES.values()] + ["scripts/assembly/lib_assembly.py"]
    r = run([LINT_NAMES, "--paths", *names, "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["errors"] == 0 and rep["warnings"] == 0, r.stdout[-2000:]


# ---------------------------------------------------------------------------------------------- 구조
def test_json_valid_kernel_and_outputs_empty(nb, role):
    import nbformat
    nbformat.validate(nbformat.reads(json.dumps(nb), as_version=4))
    ks = nb["metadata"]["kernelspec"]
    assert ks["name"] == "env_2dsimul" and ks["display_name"] == "MA-SLAM 2D (env_2dsimul)"
    assert nb["metadata"]["ma_slam_role_notebook"]["role"] == role
    assert nb["metadata"]["ma_slam_role_notebook"]["executed_by_agent"] is False
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            assert c["outputs"] == [] and c["execution_count"] is None, c["id"]


def test_code_cells_compile_have_header_comments_and_switches_off(nb):
    codes = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(codes) >= 14
    found = set()
    for c in codes:
        s = src(c)
        compile(s, c["id"], "exec")
        lines = [ln for ln in s.splitlines() if ln.strip()][:3]
        assert len(lines) == 3 and all(lines[i].startswith(HEAD[i]) for i in range(3)), c["id"]
        assert c["metadata"]["tags"] and set(c["metadata"]["tags"]) <= {"nbcheck:light", "nbcheck:heavy", "nbcheck:skip"}, c["id"]
        for node in ast.parse(s).body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and SWITCH.match(t.id):
                        assert isinstance(node.value, ast.Constant) and node.value.value is False, (c["id"], t.id)
                        found.add(t.id)
    assert found, "스위치가 하나도 없다"


def test_section_order_header_fields_and_revision(nb, role):
    cells = nb["cells"]
    header = src(cells[0])
    num = ROLES[role][0][:2]
    assert header.startswith(f"# {num}. ")
    for field in ("역할 슬롯", "포함 세대", "입력", "출력", "선행 노트북", "소요 시간"):
        assert f"| {field} |" in header, field
    assert f"`{num} {role}`" in header
    rev = revision_of("gen3")
    assert f"Generation 3 ({rev})" in header
    heads = []
    for c in cells:
        if c["cell_type"] == "markdown":
            heads += re.findall(r"^## (.+)$", src(c), re.M)
    assert len(heads) == 3, heads
    assert heads[0].startswith("0. 개요와 실행 안내") and heads[1].startswith("1. 실행 환경")
    assert re.fullmatch(rf"Generation 3 \({re.escape(rev)}\): \S.*", heads[2]), heads[2]
    # 세대 절 안의 소절은 ### 이고, 공통 절 바로 뒤에 세대 절이 온다
    order = [c["id"] for c in cells]
    assert order[:5] == [f"{role}-common-header", f"{role}-common-sec0", f"{role}-common-sec1", f"{role}-common-env",
                         f"{role}-common-env-read"]
    assert order[5] == f"{role}-gen3-heading"
    gen_md = "\n".join(src(c) for c in cells[6:] if c["cell_type"] == "markdown")
    assert not re.search(r"^#{1,2} ", gen_md, re.M)


def test_common_sections_describe_rules_and_origin(nb, role):
    sec0 = next(src(c) for c in nb["cells"] if c["id"] == f"{role}-common-sec0")
    for needle in ("조립 산출물", "손으로 고치지 않는다", "기본값이 `False`", "프로젝트 루트 기준 상대 경로", "없으면 해당 스위치를 켰을 때만 생성",
                   "env_2dsimul", "Generation 3, 2, 1", f"scripts/gen3/cells_{role}.py", ROLES[role][1]):
        assert needle in sec0, needle
    intro = next(src(c) for c in nb["cells"] if c["id"] == f"{role}-gen3-intro")
    assert "| 10 | `00_setup` |" in intro and "| 13 | `04_benchmark` |" in intro      # 옛 노트북 번호 대응표


def test_no_absolute_paths_no_em_dash_and_unique_ids(nb, role):
    ids = [c["id"] for c in nb["cells"]]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) for i in ids)
    assert all(i.startswith(f"{role}-common-") or i.startswith(f"{role}-gen3-") for i in ids)
    for c in nb["cells"]:
        assert not ABS_PATH.search(src(c)), c["id"]
        assert chr(0x2014) not in src(c), c["id"]
        assert not re.search("[" + chr(0x4E00) + "-" + chr(0x9FFF) + "]", src(c)), c["id"]      # 한자 없음


def test_every_generation_section_has_saved_view_and_reading_guides(nb, role):
    ids = [c["id"] for c in nb["cells"]]
    view = next(c for c in nb["cells"] if c["id"] == f"{role}-gen3-view")
    s = src(view)
    assert "access_result(" in s and "저장된 결과 보기" in s and "nbc.output_root(ROOT)" in s
    assert ids.index(f"{role}-gen3-view-md") + 1 == ids.index(f"{role}-gen3-view") == ids.index(f"{role}-gen3-view-read") - 1
    assert "저장된 결과 보기" in src(nb["cells"][ids.index(f"{role}-gen3-view-md")])
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    reads = [c for c in nb["cells"] if c["cell_type"] == "markdown" and "**결과를 읽는 법.**" in src(c)]
    assert len(reads) >= len(code_cells) // 3
    # 보기 셀은 파일을 쓰지 않는다: 스위치 변수도 produce 인자도 쓰지 않는다
    assert not re.search(r"^(RUN|START|SAVE|WATCH|RERUN)_[A-Z_]+\s*=", s, re.M) and "produce=" not in s and "mkdir" not in s and "write" not in s


# ---------------------------------------------------------------------------------------------- 옛 노트북 10~13과의 대응
def _significant(source):
    return [ln.strip() for ln in source.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def test_every_legacy_cell_is_present_in_the_role_notebook(nb, role):
    """노트북 10~13의 셀 하나하나가 역할 노트북에 같은 코드로 있다(대응표). 제목·실행 환경 머리 셀만 공통 절과 세대 도구 셀로 나뉜다."""
    n = ROLES[role][2]
    legacy = load(NBDIR / ROLES[role][1])
    rcells = {c["id"]: c for c in nb["cells"]}
    only_legacy = {f"nb{n}-title", f"nb{n}-sec1", f"nb{n}-env"}
    mapping = {}
    for c in legacy["cells"]:
        cid = c["id"]
        if cid in only_legacy:
            if cid == f"nb{n}-env":
                pool = set(_significant(src(rcells[f"{role}-common-env"]))) | set(_significant(src(rcells[f"{role}-gen3-{cid}-gen3"])))
                missing = [ln for ln in _significant(src(c)) if ln not in pool]
                assert not missing, missing
                mapping[cid] = [f"{role}-common-env", f"{role}-gen3-{cid}-gen3"]
            continue
        rc = rcells[f"{role}-gen3-{cid}"]
        assert rc["cell_type"] == c["cell_type"], cid
        if c["cell_type"] == "code":
            assert src(rc) == src(c), cid                                              # 코드는 한 글자도 다르지 않다
            assert rc["metadata"]["tags"] == c["metadata"]["tags"], cid                # nbcheck 태그도 그대로
        else:
            assert src(rc) == re.sub(r"^## ", "### ", src(c), flags=re.M), cid         # 절 제목만 소절로 내려간다
        mapping[cid] = [rc["id"]]
    legacy_code = [c for c in legacy["cells"] if c["cell_type"] == "code"]
    role_code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    # 역할 노트북 = 옛 코드 셀 - 환경 셀 1 + (공통 환경 1, 세대 도구 1, 저장된 결과 보기 1)
    assert len(role_code) == len(legacy_code) + 2, (len(role_code), len(legacy_code))
    assert len(mapping) == len(legacy["cells"]) - 2          # 제목, sec1 두 셀은 공통 절과 세대 절 머리말이 대신한다


def test_legacy_notebooks_changed_only_in_header_comments():
    """노트북 10~13이 이 개정에서 바뀐 곳은 머리 주석 순서뿐이다(셀 id, 순서, 태그, 줄 모음 동일)."""
    expected_changed = {"nb10-course-arena", "nb10-link-protocols", "nb10-link-ladder", "nb11-start-check", "nb11-control",
                        "nb12-playback-run"}
    changed = set()
    for _role, (_name, legacy_name, n) in ROLES.items():
        cur = load(NBDIR / legacy_name)
        for c in cur["cells"]:
            if c["cell_type"] == "code":
                lines = [ln for ln in src(c).splitlines() if ln.strip()]
                if c["id"] in expected_changed:
                    changed.add(c["id"])
                    assert all(lines[i].startswith(HEAD[i]) for i in range(3)), c["id"]
    assert changed == expected_changed


# ---------------------------------------------------------------------------------------------- 저장된 결과 보기(빈 폴더와 실제 결과)
VIEW_HELPER = r'''
import json, os, sys
import IPython.display as _d

def _show(*objs, **kw):
    for o in objs:
        print(getattr(o, "data", o))

_d.display = _show
nb = json.load(open(sys.argv[1], encoding="utf-8"))
cells = {c["id"]: "".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"}
role, empty_root, real_root = sys.argv[2], sys.argv[3], sys.argv[4]
env_gen3 = next(i for i in cells if i.endswith("-env-gen3"))
ns = {"__name__": "__main__"}
os.environ["MA_SLAM_GEN3_OUT"] = empty_root
for cid in (role + "-common-env", env_gen3):
    exec(compile(cells[cid], cid, "exec"), ns)
view = role + "-gen3-view"
print("@@EMPTY")
exec(compile(cells[view], view, "exec"), dict(ns))
if real_root:
    os.environ["MA_SLAM_GEN3_OUT"] = real_root
    print("@@REAL")
    exec(compile(cells[view], view, "exec"), dict(ns))
print("@@DONE")
'''


def _tree(path):
    path = Path(path)
    return sorted((p.relative_to(path).as_posix(), p.stat().st_size, p.stat().st_mtime_ns) for p in path.rglob("*")) if path.exists() else []


def test_view_cell_on_empty_and_real_results_reads_only(role, tmp_path):
    real = ROOT / "outputs" / "gen3"
    use_real = (real / "real_scale_20261119").is_dir()
    empty = tmp_path / "빈 결과 폴더"
    empty.mkdir()
    before_real = _tree(real) if use_real else []
    r = run(["-c", VIEW_HELPER, NBDIR / ROLES[role][0], role, empty, real if use_real else ""], cwd=NBDIR)
    assert r.returncode == 0 and "@@DONE" in r.stdout, r.stdout[-2500:] + r.stderr[-2500:]
    assert "Traceback" not in r.stdout + r.stderr
    empty_part = r.stdout.split("@@EMPTY")[1].split("@@REAL")[0].split("@@DONE")[0]
    assert "저장된 결과가 없다" in empty_part                       # 없으면 안내만 한다
    assert list(empty.iterdir()) == []                              # 아무것도 만들지 않는다
    if use_real:
        real_part = r.stdout.split("@@REAL")[1].split("@@DONE")[0]
        assert _tree(real) == before_real                           # 실제 결과는 읽기만 한다
        expect = {"setup": "공정성", "train": "학습 실행", "benchmark": "arm", "mockup": "재생 기록"}[role]
        assert expect in real_part, real_part[:1500]
    else:
        pytest.skip("outputs/gen3/real_scale_20261119가 없어 실제 결과 쪽은 확인하지 않았다")


# ---------------------------------------------------------------------------------------------- 조립기의 일반성(합성 루트)
def _synthetic_root(tmp_path, gens=(3, 2, 1), bad=None):
    root = tmp_path / "proj"
    (root / "generations").mkdir(parents=True)
    owners = {f"gen{g}": {"kind": "generation", "official": f"Generation {g}", "status": "active" if g == 3 else "frozen",
                          "revision": f"Gen.{g}.{g + 4}"} for g in (1, 2, 3)}
    owners["shared_docs"] = {"kind": "shared"}
    (root / "generations" / "registry.json").write_text(json.dumps({"owners": owners}), encoding="utf-8")
    for g in gens:
        d = root / "scripts" / f"gen{g}"
        d.mkdir(parents=True)
        body = (
            f'SECTION = {{"generation": {g}, "title": "합성 {g}", "inputs": ["입력 {g}"], "outputs": ["출력 {g}"],'
            f' "prerequisites": ["없음"], "duration": "{g}초", "origin": {{"number": {g}, "file": "0{g}_x.ipynb"}}}}\n'
            f'def cells():\n    return [{{"cell_type": "markdown", "id": "intro", "source": "### 소개 {g}", "tags": []}},\n'
            f'            {{"cell_type": "code", "id": "run", "source": "# 이 셀이 하는 일: x\\n# 바꿔도 되는 값: 없음\\n# 실행 시간 대략: 1초\\nx = {g}", "tags": ["nbcheck:light"]}}]\n')
        if bad and g == 3:
            body = bad
        (d / "cells_setup.py").write_text(body, encoding="utf-8")
    return root


def test_assembler_orders_generations_and_reads_revisions_from_registry(tmp_path):
    root = _synthetic_root(tmp_path)
    out = tmp_path / "out"
    r = run([ASM, "--root", root, "--out-dir", out, "--role", "setup"])
    assert r.returncode == 0, r.stdout + r.stderr
    nb = load(out / "00_setup.ipynb")
    heads = [h for c in nb["cells"] if c["cell_type"] == "markdown" for h in re.findall(r"^## (.+)$", src(c), re.M)]
    assert heads[2:] == ["Generation 3 (Gen.3.7): 합성 3", "Generation 2 (Gen.2.6): 합성 2", "Generation 1 (Gen.1.5): 합성 1"]
    ids = [c["id"] for c in nb["cells"]]
    assert "setup-gen3-run" in ids and "setup-gen2-intro" in ids and "setup-gen1-heading" in ids
    assert ids.index("setup-gen3-heading") < ids.index("setup-gen2-heading") < ids.index("setup-gen1-heading")
    header = src(nb["cells"][0])
    assert "Generation 3 (Gen.3.7), Generation 2 (Gen.2.6), Generation 1 (Gen.1.5)" in header
    assert "Generation 3: 입력 3 / Generation 2: 입력 2 / Generation 1: 입력 1" in header
    assert load(out / "00_setup.ipynb") == nb and r.stdout.count("wrote") == 1


def test_assembler_skips_generations_without_a_section_module(tmp_path):
    root = _synthetic_root(tmp_path, gens=(3, 1))
    out = tmp_path / "out"
    assert run([ASM, "--root", root, "--out-dir", out, "--role", "setup"]).returncode == 0
    ids = [c["id"] for c in load(out / "00_setup.ipynb")["cells"]]
    assert any(i.startswith("setup-gen3-") for i in ids) and any(i.startswith("setup-gen1-") for i in ids)
    assert not any(i.startswith("setup-gen2-") for i in ids)


@pytest.mark.parametrize("body,needle", [
    ('SECTION = {"generation": 3, "title": "t", "inputs": [], "outputs": [], "prerequisites": [], "duration": ""}\n'
     'def cells():\n    return [{"cell_type": "markdown", "id": "a", "source": "## 제목", "tags": []}]\n', "'#' 또는 '##' 제목"),
    ('SECTION = {"generation": 3, "title": "t", "inputs": [], "outputs": [], "prerequisites": [], "duration": ""}\n'
     'def cells():\n    return [{"cell_type": "markdown", "id": "a", "source": "x", "tags": []},'
     ' {"cell_type": "code", "id": "a", "source": "x = 1", "tags": []}]\n', "겹친다"),
    ('SECTION = {"generation": 3, "title": "t"}\ndef cells():\n    return []\n', "SECTION에 'inputs'"),
    ('SECTION = {"generation": 2, "title": "t", "inputs": [], "outputs": [], "prerequisites": [], "duration": ""}\n'
     'def cells():\n    return []\n', "폴더의 세대 3"),
    ('SECTION = {"generation": 3, "title": "t", "inputs": [], "outputs": [], "prerequisites": [], "duration": ""}\n'
     'def cells():\n    return [{"cell_type": "markdown", "id": "bad id!", "source": "x", "tags": []}]\n', "id가 형식"),
    ('x = 1\n', "SECTION 또는 cells()"),
])
def test_assembler_rejects_malformed_section_modules(tmp_path, body, needle):
    root = _synthetic_root(tmp_path, gens=(3,), bad=body)
    out = tmp_path / "out"
    r = run([ASM, "--root", root, "--out-dir", out, "--role", "setup"])
    assert r.returncode == 2 and needle in r.stdout, r.stdout + r.stderr
    assert not out.exists() or list(out.iterdir()) == []


def test_assembler_allows_headings_inside_code_fences(tmp_path):
    body = ('SECTION = {"generation": 3, "title": "t", "inputs": [], "outputs": [], "prerequisites": [], "duration": ""}\n'
            'def cells():\n    return [{"cell_type": "markdown", "id": "a", "source": "```\\n# 주석\\n## 둘\\n```", "tags": []}]\n')
    root = _synthetic_root(tmp_path, gens=(3,), bad=body)
    assert run([ASM, "--root", root, "--out-dir", tmp_path / "out", "--role", "setup"]).returncode == 0


# ---------------------------------------------------------------------------------------------- 점검 도구의 역할 노트북 확장
def test_checker_roles_flag_checks_all_role_notebooks_statically():
    r = run([CHECKER, "--roles", "--no-exec", "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["ok"], r.stdout[-2000:]
    assert [Path(x["notebook"]).name for x in rep["reports"]] == [v[0] for v in sorted(ROLES.values())]
    assert all(x["valid"] and not x["cells_with_outputs"] and not x["duplicate_ids"] for x in rep["reports"])


def test_checker_single_notebook_keeps_the_old_report_format():
    r = run([CHECKER, str(NBDIR / "13_gen2_benchmark.ipynb"), "--no-exec", "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["ok"] and "reports" not in rep and rep["valid"] and rep["duplicate_ids"] == []


def test_checker_runs_light_cells_of_a_role_notebook_in_scratch():
    """역할 노트북 00_setup의 가벼운 셀(공통 환경, 세대 도구, 1~6절, 저장된 결과 보기)을 스크래치 프로세스에서 실행한다."""
    nb_bytes = (NBDIR / "00_setup.ipynb").read_bytes()
    r = run([CHECKER, str(NBDIR / "00_setup.ipynb"), "--json", "--timeout", "180"], timeout=1200)
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["ok"], r.stdout[-3000:]
    nb = load(NBDIR / "00_setup.ipynb")
    ids = {i: c["id"] for i, c in enumerate(nb["cells"])}
    executed = {ids[x["index"]] for x in rep["executed"] if x["status"] == "ok"}
    assert {"setup-common-env", "setup-gen3-view"} <= executed and "setup-gen3-nb10-baseline-preview" not in executed
    assert (NBDIR / "00_setup.ipynb").read_bytes() == nb_bytes


def test_checker_reports_duplicate_cell_ids(tmp_path):
    cell = {"cell_type": "code", "execution_count": None, "id": "same-id", "metadata": {}, "outputs": [], "source": "x = 1"}
    raw = {"cells": [cell, dict(cell, source="y = 2")], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    (tmp_path / "dup.ipynb").write_text(json.dumps(raw), encoding="utf-8")
    r = run([CHECKER, str(tmp_path / "dup.ipynb"), "--no-exec", "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 1 and not rep["ok"] and rep["duplicate_ids"] == ["same-id"]


def test_checker_without_arguments_is_a_usage_error():
    r = run([CHECKER])
    assert r.returncode == 2 and "no notebook given" in r.stdout


# ---------------------------------------------------------------------------------------------- 학습기 출력 뿌리 기본값(X9-12)
TRAIN_ROOT_NOTEBOOKS = ["01_train.ipynb", "04_benchmark.ipynb", "05_mockup.ipynb",
                        "11_gen2_train.ipynb", "12_gen2_simulate.ipynb", "13_gen2_benchmark.ipynb"]
LEARN_ROOT_LINE = "LEARN_ROOT = (nbc.output_root(ROOT) / TRAIN_OUT_ROOT).resolve() if TRAIN_OUT_ROOT else nbt.learn_out_root(ROOT)"


@pytest.mark.parametrize("name", TRAIN_ROOT_NOTEBOOKS)
def test_learner_output_root_default_is_the_same_in_every_notebook(name):
    """학습한 모델을 04, 05가 기본값 그대로 찾으려면 11, 12, 13과 역할 노트북 01, 04, 05의 기본값이 같아야 한다."""
    text = chr(10).join(src(c) for c in load(NBDIR / name)["cells"] if c["cell_type"] == "code")
    assert re.search(r'^TRAIN_OUT_ROOT = "learn" ', text, re.M), name
    assert LEARN_ROOT_LINE in text, name


def test_learner_output_root_default_resolves_under_the_generation_results_folder(tmp_path, monkeypatch):
    """바뀐 줄의 상대 이름 갈래(기본값)를 실제로 실행한다: 결과 폴더 아래 learn, 환경변수로 옮기면 따라가고, 절대 경로는 그대로."""
    from sim2d_gen3.nbtools import common as nbc
    from sim2d_gen3.nbtools import train as nbt
    monkeypatch.delenv(nbc.OUTPUT_ENV, raising=False)
    ns = {"nbc": nbc, "nbt": nbt, "ROOT": tmp_path, "TRAIN_OUT_ROOT": "learn"}
    exec(LEARN_ROOT_LINE, ns)
    assert ns["LEARN_ROOT"] == (tmp_path / "outputs" / "gen3" / "learn").resolve()
    monkeypatch.setenv(nbc.OUTPUT_ENV, str(tmp_path / "elsewhere"))
    exec(LEARN_ROOT_LINE, ns)
    assert ns["LEARN_ROOT"] == (tmp_path / "elsewhere" / "learn").resolve()
    ns["TRAIN_OUT_ROOT"] = str(tmp_path / "abs")
    exec(LEARN_ROOT_LINE, ns)
    assert ns["LEARN_ROOT"] == (tmp_path / "abs").resolve()


def test_train_viewer_follows_the_learner_root_of_the_section():
    text = chr(10).join(src(c) for c in load(NBDIR / "01_train.ipynb")["cells"] if c["cell_type"] == "code")
    assert 'VIEW_LEARN_ROOT = globals().get("LEARN_ROOT")' in text


def test_headers_describe_the_learner_output_root_default():
    nb01 = load(NBDIR / "01_train.ipynb")
    whole = chr(10).join(src(c) for c in nb01["cells"])
    assert "outputs/gen3/learn" in whole and "없으면 프로젝트 루트)에 쓴다" not in whole
