"""역할 노트북 00_setup, 01_train, 03_aux, 04_benchmark, 05_mockup(Generation 3 절과 Generation 2 절을 조립한 산출물)과 조립기 시험.

조립 결정성, ``--check``, 린터 오류 0, 코드 셀 컴파일·스위치 꺼짐·출력 비움·커널, 절 순서와 헤더, 절대 경로 없음, 셀 id 유일,
노트북 10~13의 셀이 역할 노트북에 빠짐없이 있는지(대응표), 저장된 결과 보기 셀의 빈 폴더와 실제 결과 두 상태, 조립기의 일반성(합성 루트),
점검 도구의 역할 노트북 확장. 조립기와 점검 도구는 모두 자식 프로세스로 부른다(노트북 파일은 읽기만 한다).

Generation 2 절(Gen.2.1): 동결 원본 노트북 06~09의 셀이 역할 노트북에 대응표대로 들어갔는지를 원본 파일과 직접 대조한다(코드 셀은 앞머리를
뺀 나머지가 원본 소스와 바이트까지 같다, 마크다운은 제목 수준만 한 단계 내려갔다, 모든 원본 셀이 정확히 한 번 배정된다, 전제 셀, 잠금 앞머리와
표지 줄, 스위치 기본값, 문자열로 실은 셀, 보관 폴더 경로). 이 파일은 세대 모듈을 임포트하지 않는다(조립기와 같은 이유로 자식 프로세스로만 부른다).
"""
import ast
import hashlib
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

#: Generation 2 절이 있는 역할 노트북(02_visualize는 Generation 2에 해당 절이 없다)
ALL_ROLES = {"setup": "00_setup.ipynb", "train": "01_train.ipynb", "aux": "03_aux.ipynb", "benchmark": "04_benchmark.ipynb", "mockup": "05_mockup.ipynb"}
ALL_NAMES = sorted(ALL_ROLES.values())
#: 동결 원본 노트북 06~09(키는 원본 번호)
ORIGINALS = {"06": "06_train_external_maps.ipynb", "07": "07_benchmark_models.ipynb", "08": "08_simul_mockup.ipynb", "09": "09_component_task_environments.ipynb"}
#: 역할별 Generation 2 절의 원본 구간(D4, 끝 포함). 06의 셀 95(부록 A.4 메모)는 부록 A와 함께 benchmark에 둔다.
G2_PARTS = {"setup": {"06": [(0, 53)]}, "train": {"06": [(54, 77)]}, "aux": {"06": [(84, 94)], "09": [(0, 109)]},
            "benchmark": {"06": [(78, 83), (95, 95)], "07": [(0, 51)]}, "mockup": {"08": [(0, 67)]}}
#: 보관 폴더의 역할 폴더 이름(aux는 Windows 예약 장치 이름이라 auxiliary)
RESULT_FOLDER = {"setup": "setup", "train": "train", "aux": "auxiliary", "benchmark": "benchmark", "mockup": "mockup"}
#: 정적 분석이 앞쪽 셀에서 정의를 찾지 못한 이름(원본 노트북 안에 정의가 없다): 06 셀 39의 `v_cached`, 06 7~9절 셀의 `ROOT`(역할 노트북의 공통 환경 셀이 정의), `md_table`
UNRESOLVED_IN_ORIGINALS = {("setup", "06"): ["v_cached"], ("aux", "06"): ["ROOT", "md_table"]}
MARKER = re.compile(r"^# ----- 원본 코드 시작: Generation ([1-9][0-9]*) -----[ \t]*$", re.M)
LEGACY_TAGS = {"legacy_original_text", "legacy_original_code", "legacy_prerequisite"}
FENCE = re.compile(r"^\s*(```|~~~)")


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


def h12_outside_fences(text):
    """코드 울타리 밖의 ``#``, ``##`` 제목 줄(조립기가 세대 절 안에서 거부하는 줄)."""
    fenced, found = False, []
    for line in text.split("\n"):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and re.match(r"^#{1,2}\s", line):
            found.append(line)
    return found


def headings2(text):
    """코드 울타리 밖의 ``## `` 제목 본문."""
    fenced, found = False, []
    for line in text.split("\n"):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and re.match(r"^## ", line):
            found.append(line[3:])
    return found


def ours_only(cell):
    """검사 대상 글: 동결 원본에서 옮긴 부분을 뺀 우리가 쓴 부분. 원문 보존 마크다운은 통째로 뺀다(None). 원본 코드 셀은 표지 줄까지만 본다."""
    s = src(cell)
    tags = cell.get("metadata", {}).get("tags", [])
    if cell["cell_type"] == "markdown":
        return None if "legacy_original_text" in tags else s
    m = MARKER.search(s)
    return s[:m.end()] if m else s


def is_gen2_cell(cell, role):
    return cell["id"].startswith(f"{role}-gen2-")


def legacy_src(cell):
    """셀의 ``legacy_src:<원본 번호>:<셀 번호>`` 태그를 (원본 번호, 셀 번호)로. 없으면 None."""
    for t in cell.get("metadata", {}).get("tags", []):
        if t.startswith("legacy_src:"):
            _, key, idx = t.split(":")
            return key, int(idx)
    return None


def original_of(cell_source):
    """변환된 코드 셀에서 원본 코드를 되돌린다(표지 줄 아래, 문자열로 실은 셀은 리터럴을 푼다)."""
    m = MARKER.search(cell_source)
    assert m, "표지 줄이 없다"
    body = cell_source[m.end() + 1:] if cell_source[m.end():m.end() + 1] == "\n" else cell_source[m.end():]
    if body.startswith("LEGACY_ORIGINAL_SOURCE = "):
        for node in ast.parse(body).body:
            if isinstance(node, ast.Assign) and node.targets[0].id == "LEGACY_ORIGINAL_SOURCE":
                return ast.literal_eval(node.value)
    return body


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
    for name in ALL_NAMES:
        assert (a / name).read_bytes() == (b / name).read_bytes() == (NBDIR / name).read_bytes(), name
        assert b"\r\n" not in (a / name).read_bytes()          # 줄바꿈은 LF
    assert sorted(p.name for p in a.iterdir()) == ALL_NAMES    # 02는 Generation 1에만 해당하므로 아직 만들지 않는다


def test_check_passes_for_committed_notebooks_and_writes_nothing():
    before = {p.name: p.stat().st_mtime_ns for p in NBDIR.glob("0[0-5]_*.ipynb")}
    r = run([ASM, "--check"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("OK:") == 5 and "DIFFERS" not in r.stdout
    assert {p.name: p.stat().st_mtime_ns for p in NBDIR.glob("0[0-5]_*.ipynb")} == before


def test_check_detects_changed_and_missing_files(tmp_path):
    assert run([ASM, "--out-dir", tmp_path]).returncode == 0
    victim = tmp_path / "01_train.ipynb"
    victim.write_text(victim.read_text(encoding="utf-8").replace("학습", "훈련", 1), encoding="utf-8")
    r = run([ASM, "--check", "--out-dir", tmp_path])
    assert r.returncode == 1 and "DIFFERS" in r.stdout and "01_train.ipynb" in r.stdout
    assert r.stdout.count("OK:") == 4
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
    assert "건너뜀: 02_visualize.ipynb" in r.stdout and "건너뜀: 03_aux.ipynb" not in r.stdout      # 03_aux는 Generation 2 절이 있다
    assert not (tmp_path / "02_visualize.ipynb").exists() and (tmp_path / "03_aux.ipynb").is_file()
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
def test_lint_notebooks_full_rules_have_zero_errors_and_only_original_code_warnings():
    names = [str(Path("notebooks") / n) for n in ALL_NAMES]
    r = run([LINT_NB, *names, "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["ok"] and rep["errors"] == 0, r.stdout[-2000:]
    assert rep["notebooks"] == 5
    # 경고는 원본 코드가 가진 RUN_ 접두사 변수(참·거짓이 아닌 값)뿐이다. 원본 코드는 바꾸지 않으므로 그대로 보고만 한다.
    warnings = [x for x in rep["findings"] if x["severity"] == "warning"]
    assert warnings and rep["warnings"] == len(warnings)
    for f in warnings:
        cell = load(ROOT / f["notebook"])["cells"][f["cell"]]
        assert f["rule"] == "N6" and "legacy_original_code" in cell["metadata"]["tags"], f
        assert re.search(r"RUN_(DIR|CATALOG|IDS)", f["message"]), f
    assert {re.search(r"RUN_[A-Z]+", f["message"]).group(0) for f in warnings} == {"RUN_DIR", "RUN_CATALOG", "RUN_IDS"}


def test_lint_names_text_rules_pass_for_role_notebooks_and_generation_2_modules():
    names = ([str(Path("notebooks") / n) for n in ALL_NAMES] + ["scripts/assembly/lib_assembly.py", "scripts/governance/lib_legacy_cells.py"]
             + [f"scripts/gen2/cells_{role}.py" for role in ALL_ROLES])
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


def test_code_cells_compile_have_header_comments_and_switches_off(nb, role):
    codes = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(codes) >= 14
    found = set()
    allowed = {"nbcheck:light", "nbcheck:heavy", "nbcheck:skip"} | LEGACY_TAGS
    for c in codes:
        s = src(c)
        compile(s, c["id"], "exec")
        lines = [ln for ln in s.splitlines() if ln.strip()][:3]
        assert len(lines) == 3 and all(lines[i].startswith(HEAD[i]) for i in range(3)), c["id"]
        tags = c["metadata"]["tags"]
        assert tags and all(t in allowed or t.startswith("legacy_src:") for t in tags), c["id"]
        # 스위치 기본값은 우리가 쓴 부분(Generation 3 셀, 공통 셀, Generation 2 절의 제어·보기 셀과 원본 코드 셀의 앞머리)에서 본다.
        # 원본 코드(표지 줄 아래)는 원문이라 `RUN_DIR = None` 같은 줄을 그대로 둔다(린터는 경고로만 보고한다).
        for node in ast.parse(ours_only(c)).body:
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
    rev, rev2 = revision_of("gen3"), revision_of("gen2")
    assert f"Generation 3 ({rev}), Generation 2 ({rev2})" in header                   # 포함 세대: 활성 세대가 앞
    assert "Generation 2: " in header and "Generation 3: " in header
    heads = []
    for c in cells:
        if c["cell_type"] == "markdown":
            heads += headings2(src(c))
    assert len(heads) == 4, heads
    assert heads[0].startswith("0. 개요와 실행 안내") and heads[1].startswith("1. 실행 환경")
    assert re.fullmatch(rf"Generation 3 \({re.escape(rev)}\): \S.*", heads[2]), heads[2]
    assert re.fullmatch(rf"Generation 2 \({re.escape(rev2)}\): \S.*", heads[3]), heads[3]
    # 세대 절 안의 소절은 ### 이고, 공통 절 바로 뒤에 세대 절이 온다(Generation 3, 2 순서)
    order = [c["id"] for c in cells]
    assert order[:5] == [f"{role}-common-header", f"{role}-common-sec0", f"{role}-common-sec1", f"{role}-common-env",
                         f"{role}-common-env-read"]
    assert order[5] == f"{role}-gen3-heading" and order.index(f"{role}-gen3-heading") < order.index(f"{role}-gen2-heading")
    assert order.index(f"{role}-gen3-view-read") < order.index(f"{role}-gen2-heading")
    assert not [ln for c in cells[6:] if c["cell_type"] == "markdown" and not c["id"].endswith("-heading") for ln in h12_outside_fences(src(c))]


def test_common_sections_describe_rules_and_origin(nb, role):
    sec0 = next(src(c) for c in nb["cells"] if c["id"] == f"{role}-common-sec0")
    for needle in ("조립 산출물", "손으로 고치지 않는다", "기본값이 `False`", "프로젝트 루트 기준 상대 경로", "없으면 해당 스위치를 켰을 때만 생성",
                   "env_2dsimul", "Generation 3, 2, 1", f"scripts/gen3/cells_{role}.py", f"scripts/gen2/cells_{role}.py", ROLES[role][1]):
        assert needle in sec0, needle
    for key in G2_PARTS[role]:
        assert f"{int(key)} (`{ORIGINALS[key]}`)" in sec0, key                            # 옛 노트북 열에 Generation 2 원본이 적힌다
    intro = next(src(c) for c in nb["cells"] if c["id"] == f"{role}-gen3-intro")
    assert "| 10 | `00_setup` |" in intro and "| 13 | `04_benchmark` |" in intro      # 옛 노트북 번호 대응표


def test_no_absolute_paths_no_em_dash_and_unique_ids(nb, role):
    ids = [c["id"] for c in nb["cells"]]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) for i in ids)
    assert all(i.startswith(f"{role}-common-") or i.startswith(f"{role}-gen3-") or i.startswith(f"{role}-gen2-") for i in ids)
    for c in nb["cells"]:
        ours = ours_only(c)
        if ours is None:                                      # 동결 원본에서 옮긴 원문 보존 마크다운: 원문의 줄표를 바꾸지 않는다(절대 경로는 아래에서 따로 본다)
            assert not ABS_PATH.search(src(c)), c["id"]
            continue
        assert not ABS_PATH.search(ours), c["id"]
        assert chr(0x2014) not in ours, c["id"]
        assert not re.search("[" + chr(0x4E00) + "-" + chr(0x9FFF) + "]", ours), c["id"]      # 한자 없음


def test_every_generation_section_has_saved_view_and_reading_guides(nb, role):
    ids = [c["id"] for c in nb["cells"]]
    view = next(c for c in nb["cells"] if c["id"] == f"{role}-gen3-view")
    s = src(view)
    assert "access_result(" in s and "저장된 결과 보기" in s and "nbc.output_root(ROOT)" in s
    assert ids.index(f"{role}-gen3-view-md") + 1 == ids.index(f"{role}-gen3-view") == ids.index(f"{role}-gen3-view-read") - 1
    assert "저장된 결과 보기" in src(nb["cells"][ids.index(f"{role}-gen3-view-md")])
    gen3 = [c for c in nb["cells"] if c["id"].startswith((f"{role}-common-", f"{role}-gen3-"))]
    code_cells = [c for c in gen3 if c["cell_type"] == "code"]
    reads = [c for c in gen3 if c["cell_type"] == "markdown" and "**결과를 읽는 법.**" in src(c)]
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
    role_code = [c for c in nb["cells"] if c["cell_type"] == "code" and not is_gen2_cell(c, role)]       # Generation 2 절은 아래 시험이 대조한다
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


# ---------------------------------------------------------------------------------------------- Generation 2 절: 동결 원본 06~09와의 대응
@pytest.fixture(scope="module")
def originals():
    return {k: load(NBDIR / v) for k, v in ORIGINALS.items()}


@pytest.fixture(scope="module")
def role_nbs():
    return {role: load(NBDIR / name) for role, name in ALL_ROLES.items()}


def part_cells(nbk, role):
    """역할 노트북 Generation 2 절 안의 원본 셀(대응 태그가 있는 셀)."""
    return [c for c in nbk["cells"] if is_gen2_cell(c, role) and legacy_src(c)]


def flat(ranges):
    return [i for a, b in ranges for i in range(a, b + 1)]


def test_generation_2_cells_match_the_original_notebooks_exactly_and_cover_every_original_cell_once(originals, role_nbs):
    """원본 충실도(인수 조건 2): 코드 셀은 앞머리를 뺀 나머지가 원본 소스와 바이트까지 같고, 마크다운은 제목 수준만 한 단계 내려갔다.
    전제 셀을 뺀 모든 원본 셀이 역할 노트북 중 정확히 한 곳에 한 번 들어 있다."""
    assigned = {k: [] for k in ORIGINALS}
    for role, nbk in role_nbs.items():
        for c in part_cells(nbk, role):
            key, idx = legacy_src(c)
            o = originals[key]["cells"][idx]
            assert c["cell_type"] == o["cell_type"], (role, key, idx)
            tags = c["metadata"]["tags"]
            is_pre = "legacy_prerequisite" in tags
            if c["cell_type"] == "code":
                assert original_of(src(c)) == src(o), (role, key, idx)                         # 원본 코드는 한 글자도 다르지 않다
                assert c["outputs"] == [] and c["execution_count"] is None
                assert "legacy_original_code" in tags and c["id"] == f"{role}-gen2-nb{key}-c{idx:03d}" + ("-pre" if is_pre else "")
            else:
                assert tags[0] == "legacy_original_text" and not is_pre and c["id"] == f"{role}-gen2-nb{key}-c{idx:03d}"
                old, new = src(o).split("\n"), src(c).split("\n")
                assert len(old) == len(new)
                fenced = False
                for a, b in zip(old, new):
                    if FENCE.match(a):
                        fenced = not fenced
                        assert a == b
                        continue
                    m = None if fenced else re.match(r"^(#{1,6})[ \t]+(.*?)[ \t]*$", a)
                    if m is None:
                        assert a == b, (role, key, idx, a)                                    # 제목이 아닌 줄은 한 글자도 바뀌지 않는다
                    elif len(m.group(1)) == 1:
                        assert b == f"**원본 노트북 {key}: " + re.sub(r"^[0-9]+\.[ \t]+", "", m.group(2)) + "**"
                    else:
                        assert b == "#" * min(len(m.group(1)) + 1, 6) + " " + m.group(2), (role, key, idx, a, b)
            if not is_pre:
                assigned[key].append(idx)
    for key, o in originals.items():
        assert sorted(assigned[key]) == list(range(len(o["cells"]))), key                    # 모든 원본 셀이 정확히 한 번(빠짐 0, 겹침 0)


def test_generation_2_parts_follow_the_role_split_table(role_nbs):
    for role, nbk in role_nbs.items():
        got = {}
        for c in part_cells(nbk, role):
            if "legacy_prerequisite" not in c["metadata"]["tags"]:
                key, idx = legacy_src(c)
                got.setdefault(key, []).append(idx)
        assert {k: sorted(v) for k, v in got.items()} == {k: flat(r) for k, r in G2_PARTS[role].items()}, role


def test_prerequisite_cells_precede_their_part_in_original_order_and_match_the_static_analysis(role_nbs):
    code_for_analysis = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from scripts.governance import lib_legacy_cells as llc
out = {}
for key, name, ranges in json.loads(sys.argv[2]):
    nb = json.load(open(sys.argv[1] + "/notebooks/" + name, encoding="utf-8"))
    cells = [{"index": i, "cell_type": c["cell_type"], "source": "".join(c["source"]) if isinstance(c["source"], list) else c["source"]} for i, c in enumerate(nb["cells"])]
    idx = [i for a, b in ranges for i in range(a, b + 1)]
    rep = llc.analyze_prerequisites(cells, idx)
    out[key + ":" + json.dumps(ranges)] = {"cells": rep.cells, "unresolved": [[n, u] for n, u in rep.unresolved], "star": rep.star_imports, "syntax": rep.syntax_errors}
print(json.dumps(out))
'''
    for role, nbk in role_nbs.items():
        ids = [c["id"] for c in nbk["cells"]]
        for key, ranges in G2_PARTS[role].items():
            r = run(["-c", code_for_analysis, ROOT, json.dumps([[key, ORIGINALS[key], ranges]])])
            assert r.returncode == 0, r.stderr[-2000:]
            expected = json.loads(r.stdout)[f"{key}:{json.dumps(ranges)}"]
            mine = [c for c in part_cells(nbk, role) if legacy_src(c)[0] == key]
            pre = [legacy_src(c)[1] for c in mine if "legacy_prerequisite" in c["metadata"]["tags"]]
            body = [c for c in mine if "legacy_prerequisite" not in c["metadata"]["tags"]]
            assert pre == expected["cells"] == sorted(pre), (role, key)                      # 최소 집합, 원본 순서
            assert expected["syntax"] == [] and expected["star"] == []
            if pre:
                assert max(pre) < min(flat(ranges)) and all(c["cell_type"] == "code" for c in mine if c["id"].endswith("-pre"))
                last_pre = max(ids.index(c["id"]) for c in mine if c["id"].endswith("-pre"))
                assert last_pre < ids.index(body[0]["id"]), (role, key)                       # 전제 셀이 구간보다 먼저 실행된다
            # 정적 분석이 풀지 못한 이름: 원본 노트북 안에 정의하는 셀이 없다(저장된 출력으로 보아 원본은 정의를 지운 셀을 실행했던 것으로 보이나 확인하지 못함)
            names = sorted(n for n, _ in expected["unresolved"])
            assert names == UNRESOLVED_IN_ORIGINALS.get((role, key), []), (role, key, names)


def test_generation_2_control_cell_lock_prologue_and_switch_defaults(role_nbs):
    rev2 = revision_of("gen2")
    for role, nbk in role_nbs.items():
        g2 = [c for c in nbk["cells"] if is_gen2_cell(c, role)]
        controls = [c for c in g2 if c["id"] == f"{role}-gen2-control"]
        assert len(controls) == 1 and g2.index(controls[0]) < min(g2.index(c) for c in g2 if legacy_src(c))      # 제어 셀이 원본 셀보다 먼저
        values = {t.id: n.value.value for n in ast.parse(src(controls[0])).body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                  for t in n.targets if isinstance(t, ast.Name)}
        assert values == {"RUN_GEN2_SECTION": False, "GEN2_UNLOCKED": False, "LEGACY_CONFIRM": "", "SAVE_GEN2_OUTPUTS": False,
                          "GEN2_RESULTS_BASE": None, "LEGACY_LOCK": True}, role
        assert f'"{rev2} 실행 확인"' in src(controls[0]) and f'require_legacy_unlock("{rev2}"' in src(controls[0])
        assert "install_legacy_gate()" in src(controls[0])
        for c in g2:
            if c["cell_type"] != "code" or not legacy_src(c):
                continue
            s, head = src(c), ours_only(c)
            assert re.search(r"^LEGACY_LOCK\s*=\s*True\b", head, re.M) and f'require_legacy_unlock("{rev2}", LEGACY_LOCK' in head, c["id"]
            assert "require_legacy_gate()" in head and not re.search(r"^LEGACY_LOCK\s*=\s*False\b", s, re.M), c["id"]
            assert MARKER.search(s).group(1) == "2" and "nbcheck:light" in c["metadata"]["tags"], c["id"]
            assert 'globals().get("RUN_GEN2_SECTION", False)' in head and 'globals().get("GEN2_UNLOCKED", False)' in head, c["id"]


def test_generation_2_viewer_cells_one_per_origin_with_relative_paths_and_pinned_hashes(role_nbs):
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))["owners"]["gen2"]["frozen_manifest"]["files"]
    for role, nbk in role_nbs.items():
        ids = [c["id"] for c in nbk["cells"]]
        views = [c for c in nbk["cells"] if re.fullmatch(rf"{role}-gen2-view-\d\d-\d{{3}}-\d{{3}}", c["id"]) and c["cell_type"] == "code"]
        assert sorted(re.search(r"view-(\d\d)-", c["id"]).group(1) for c in views) == sorted(G2_PARTS[role]), role
        for c in views:
            s = src(c)
            key = re.search(r"view-(\d\d)-", c["id"]).group(1)
            rel = re.search(r'^VIEW_SOURCE = "(.+)"$', s, re.M).group(1)
            sha = re.search(r'^VIEW_SOURCE_SHA256 = "([0-9a-f]{64})"$', s, re.M).group(1)
            assert rel == f"notebooks/{ORIGINALS[key]}" and reg[rel] == sha                       # 레지스트리 동결 해시와 같다
            assert hashlib.sha256((ROOT / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == sha      # 디스크의 원본과 같다
            assert re.search(r'^VIEW_REL = "(.+)"$', s, re.M).group(1) == f"outputs/gen2/{RESULT_FOLDER[role]}/legacy_{Path(rel).stem}/"
            assert ast.literal_eval(re.search(r"^VIEW_CELLS = (.+)$", s, re.M).group(1)) == [tuple(r) for r in G2_PARTS[role][key]]
            parts = ast.literal_eval("[" + re.search(r"^VIEW_PARTS = \[\n(.*?)^\]$", s, re.M | re.S).group(1) + "]")
            first, last = flat(G2_PARTS[role][key])[0], flat(G2_PARTS[role][key])[-1]
            assert parts[0][1] == first and parts[-1][2] == last and all(b[1] > a[2] for a, b in zip(parts, parts[1:])), (role, key)
            assert "access_result(" in s and "produce=" in s and "run=bool(" in s and "read=llc.read_stored_outputs" in s and "저장된 결과 보기" in s
            assert "RUN_" not in s and "START_" not in s and "VIEW_PART = 1" in s and "VIEW_MAX_ITEMS = 20" in s
            assert not re.search(r"^(RUN|START|WATCH|SAVE)_[A-Z0-9_]+\s*=", s, re.M)              # 보기 셀은 스위치를 정의하지 않는다(제어 셀이 정한다)
            slug = c["id"].split("view-", 1)[1]
            assert ids.index(f"{role}-gen2-view-md-{slug}") + 1 == ids.index(c["id"]) == ids.index(f"{role}-gen2-view-read-{slug}") - 1
            assert "**결과를 읽는 법.**" in src(nbk["cells"][ids.index(f"{role}-gen2-view-read-{slug}")])
    assert "outputs/gen2/aux/" not in json.dumps(role_nbs["aux"], ensure_ascii=False)             # `aux`는 Windows 예약 장치 이름이다


def test_original_notebooks_are_byte_identical_to_the_frozen_hashes():
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))["owners"]["gen2"]["frozen_manifest"]["files"]
    for name in ORIGINALS.values():
        data = (NBDIR / name).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == reg[f"notebooks/{name}"], name


def test_exactly_one_original_cell_is_embedded_as_a_string_and_no_true_switch_line_remains(role_nbs, originals):
    embedded = []
    for role, nbk in role_nbs.items():
        for c in nbk["cells"]:
            s = src(c)
            if c["cell_type"] == "code" and "LEGACY_ORIGINAL_SOURCE = " in s:
                embedded.append(c["id"])
            if is_gen2_cell(c, role) and c["cell_type"] == "code":
                assert not re.search(r"^(RUN|START|WATCH|SAVE)_[A-Z0-9_]+\s*=\s*True\b", s, re.M), c["id"]
    assert embedded == ["mockup-gen2-nb08-c012"]
    assert "RUN_LEGACY_MOCKUPS = True" in src(originals["08"]["cells"][12])                  # 원본에는 그 줄이 그대로 있다


def test_original_code_keeps_its_absolute_paths_and_dashes_as_listed(role_nbs, originals):
    """원본 코드와 원문 마크다운은 원문 그대로다. 절대 경로, 줄표(U+2014), 한자가 든 셀을 목록으로 고정해 새로 생기면 알아차린다."""
    abs_code, dash_code, dash_md, hanja = set(), set(), set(), set()
    for key, o in originals.items():
        for i, c in enumerate(o["cells"]):
            s = src(c)
            if c["cell_type"] == "code":
                if ABS_PATH.search(s):
                    abs_code.add((key, i))
                if chr(0x2014) in s:
                    dash_code.add((key, i))
            else:
                assert not ABS_PATH.search(s), (key, i)
                if chr(0x2014) in s:
                    dash_md.add((key, i))
            if re.search("[" + chr(0x4E00) + "-" + chr(0x9FFF) + "]", s):
                hanja.add((key, i))
    assert abs_code == {("06", 15), ("07", 6), ("08", 9)} and dash_code == {("07", 32), ("08", 53)} and hanja == set()
    assert dash_md == {("06", 48), ("06", 84), ("06", 87), ("06", 95), ("07", 13), ("07", 15), ("07", 17), ("07", 19), ("07", 47), ("08", 40), ("08", 67)}
    # 역할 노트북의 대응 셀(전제 셀 복사본 포함)도 같은 목록이다
    got = {legacy_src(c) for role, nbk in role_nbs.items() for c in part_cells(nbk, role)
           if c["cell_type"] == "code" and ABS_PATH.search(original_of(src(c)))}          # 문자열로 실은 셀은 리터럴을 풀어서 본다(repr의 `\n`이 `e:\`처럼 보이지 않게)
    assert got == abs_code


def test_markdown_tags_are_kept_for_generation_2_and_absent_for_generation_3(role_nbs):
    for role, nbk in role_nbs.items():
        for c in nbk["cells"]:
            if c["cell_type"] != "markdown":
                continue
            if c["id"].startswith(f"{role}-gen2-nb"):
                assert c["metadata"]["tags"][0] == "legacy_original_text", c["id"]
            else:
                assert "tags" not in c["metadata"], c["id"]                               # 우리가 쓴 안내 문구와 Generation 3 셀은 태그가 없다(옛 형식 그대로)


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


def test_assembler_keeps_markdown_tags_and_lists_several_origin_notebooks(tmp_path):
    """Gen.2.1 확장: 원문 보존 마크다운의 셀 태그가 메타데이터에 남고(없으면 tags 키를 만들지 않는다), 한 절이 원본 둘에서 오면 개요 표에 둘 다 적는다."""
    body = ('SECTION = {"generation": 2, "title": "t", "inputs": ["i"], "outputs": ["o"], "prerequisites": ["p"], "duration": "d",\n'
            '           "origin": [{"number": 6, "file": "06_a.ipynb"}, {"number": 9, "file": "09_b.ipynb"}]}\n'
            'def cells():\n    return [{"cell_type": "markdown", "id": "m1", "source": "원문", "tags": ["legacy_original_text"]},\n'
            '            {"cell_type": "markdown", "id": "m2", "source": "우리 문장", "tags": []},\n'
            '            {"cell_type": "code", "id": "c1", "source": "# 이 셀이 하는 일: x\\n# 바꿔도 되는 값: 없음\\n# 실행 시간 대략: 1초\\nx = 1", "tags": ["nbcheck:light"]}]\n')
    root = _synthetic_root(tmp_path, gens=(3, 1))
    (root / "scripts" / "gen2").mkdir(parents=True)
    (root / "scripts" / "gen2" / "cells_setup.py").write_text(body, encoding="utf-8")
    out = tmp_path / "out"
    assert run([ASM, "--root", root, "--out-dir", out, "--role", "setup"]).returncode == 0
    nbk = load(out / "00_setup.ipynb")
    cells = {c["id"]: c for c in nbk["cells"]}
    assert cells["setup-gen2-m1"]["metadata"] == {"tags": ["legacy_original_text"]} and cells["setup-gen2-m2"]["metadata"] == {}
    assert cells["setup-gen3-intro"]["metadata"] == {}
    overview = src(cells["setup-common-sec0"])
    assert "6 (`06_a.ipynb`), 9 (`09_b.ipynb`)" in overview and "| Generation 3 |" in overview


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
    assert [Path(x["notebook"]).name for x in rep["reports"]] == ALL_NAMES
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
    # Generation 2 절: 제어 셀이 게이트를 걸고, 원본 코드 셀은 스위치가 꺼진 잠금 상태에서 오류 없이 끝나며, 잠금 확인(스위치를 켠 앞머리)이 LegacyLocked를 낸다
    legacy = [i for i, c in enumerate(nb["cells"]) if c["cell_type"] == "code" and MARKER.search(src(c))]
    assert len(legacy) > 3 and "setup-gen2-control" in executed
    probes = {x["index"]: x["lock_probe"] for x in rep["executed"] if x["index"] in legacy}
    assert sorted(probes) == legacy and set(probes.values()) == {"LegacyLocked"} and all(x["status"] == "ok" for x in rep["executed"])


def checker_copy(tmp_path, role_name, edit):
    """역할 노트북 사본을 고쳐서 점검 도구로 실행한다(프로젝트 루트는 환경변수로 알려 준다. 원본 파일은 건드리지 않는다)."""
    nbk = load(NBDIR / role_name)
    edit(nbk["cells"])
    fp = tmp_path / role_name
    fp.write_text(json.dumps(nbk, ensure_ascii=False), encoding="utf-8")
    r = run([CHECKER, str(fp), "--json", "--timeout", "120"], env=dict(ENV, MA_SLAM_GEN3_PROJECT_ROOT=str(ROOT)), timeout=900)
    return r, json.loads(r.stdout), nbk


def test_checker_fails_when_the_section_control_cell_is_missing(tmp_path):
    """게이트를 거는 제어 셀이 없으면 원본 코드 셀이 멈춰야 한다(LegacyGuardMissing). 잠금 없이 원본 코드가 도는 일이 없다."""
    r, rep, nbk = checker_copy(tmp_path, "03_aux.ipynb", lambda cells: cells.remove(next(c for c in cells if c["id"] == "aux-gen2-control")))
    assert r.returncode == 1 and not rep["ok"]
    bad = [x for x in rep["executed"] if x["status"] != "ok"]
    gated = [i for i, c in enumerate(nbk["cells"]) if c["cell_type"] == "code" and MARKER.search(src(c))]
    assert [x["index"] for x in bad] == gated and all("LegacyGuardMissing" in x["error"] for x in bad)


def test_checker_lock_probe_catches_a_prologue_that_does_not_check_the_lock(tmp_path):
    def weaken(cells):
        cell = next(c for c in cells if c["id"] == "aux-gen2-nb09-c002")
        cell["source"] = re.sub(r"if globals\(\)\.get\(\"RUN_GEN2_SECTION\", False\):\n    require_legacy_unlock\([^\n]*\n", "pass\n", src(cell))
        assert "require_legacy_unlock(" not in cell["source"]            # 앞머리가 잠금과 확인 문구를 보지 않는 셀로 바꿨다
    r, rep, nbk = checker_copy(tmp_path, "03_aux.ipynb", weaken)
    ids = {i: c["id"] for i, c in enumerate(nbk["cells"])}
    bad = [x for x in rep["executed"] if x["status"] != "ok"]
    assert r.returncode == 1 and [ids[x["index"]] for x in bad] == ["aux-gen2-nb09-c002"] and "lock probe" in bad[0]["error"]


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
