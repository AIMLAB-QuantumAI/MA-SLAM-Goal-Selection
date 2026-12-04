"""역할 노트북 00_setup, 01_train, 02_visualize, 03_aux, 04_benchmark, 05_mockup(Generation 3, 2, 1 절을 조립한 산출물)과 조립기 시험.

조립 결정성, ``--check``, 린터 오류 0, 코드 셀 컴파일·스위치 꺼짐·출력 비움·커널, 절 순서와 헤더, 절대 경로 없음, 셀 id 유일,
노트북 10~13의 셀이 역할 노트북에 빠짐없이 있는지(대응표), 저장된 결과 보기 셀의 빈 폴더와 실제 결과 두 상태, 조립기의 일반성(합성 루트),
점검 도구의 역할 노트북 확장. 조립기와 점검 도구는 모두 자식 프로세스로 부른다(노트북 파일은 읽기만 한다).

동결 세대 절(Generation 2는 Gen.2.1, Generation 1은 Gen.1.2): 동결 원본 노트북(06~09, 01~05)의 셀이 역할 노트북에 대응표대로 들어갔는지를 원본 파일과 직접 대조한다(코드 셀은 앞머리를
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
BACKUP = NBDIR / "backup"          # 옛 노트북 01~13(동결 원본 01~09, 생성본 10~13)은 Gen.1.3, Gen.2.2, Gen.3.5에서 여기로 옮겼다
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

#: 역할 노트북 여섯 개(Gen.1.2에서 02_visualize가 처음 생겼다)
ALL_ROLES = {"setup": "00_setup.ipynb", "train": "01_train.ipynb", "visualize": "02_visualize.ipynb", "aux": "03_aux.ipynb",
             "benchmark": "04_benchmark.ipynb", "mockup": "05_mockup.ipynb"}
ALL_NAMES = sorted(ALL_ROLES.values())
#: 동결 세대별 원본 노트북(키는 원본 번호): Generation 2는 06~09, Generation 1은 01~05
ORIGINALS = {"06": "06_train_external_maps.ipynb", "07": "07_benchmark_models.ipynb", "08": "08_simul_mockup.ipynb", "09": "09_component_task_environments.ipynb"}
G1_ORIGINALS = {"01": "01_train_2d_ippo.ipynb", "02": "02_analyze_visualize.ipynb", "03": "03_launch_isaac_mappo.ipynb", "04": "04_benchmark_models.ipynb",
                "05": "05_simul_mockup.ipynb"}
#: 역할별 동결 세대 절의 원본 구간(D4, 끝 포함). Generation 2: 06의 셀 95(부록 A.4 메모)는 부록 A와 함께 benchmark에 둔다.
G2_PARTS = {"setup": {"06": [(0, 53)]}, "train": {"06": [(54, 77)]}, "aux": {"06": [(84, 94)], "09": [(0, 109)]},
            "benchmark": {"06": [(78, 83), (95, 95)], "07": [(0, 51)]}, "mockup": {"08": [(0, 67)]}}
G1_PARTS = {"setup": {"01": [(0, 20)]}, "train": {"01": [(21, 38)]}, "visualize": {"02": [(0, 56)]}, "aux": {"03": [(0, 6)]},
            "benchmark": {"04": [(0, 140)]}, "mockup": {"05": [(0, 52)]}}
#: 보관 폴더의 역할 폴더 이름(aux는 Windows 예약 장치 이름이라 auxiliary)
RESULT_FOLDER = {"setup": "setup", "train": "train", "visualize": "visualize", "aux": "auxiliary", "benchmark": "benchmark", "mockup": "mockup"}
#: 정적 분석이 앞쪽 셀에서 정의를 찾지 못한 이름(원본 노트북 안에 정의가 없거나 원본 코드가 정의 여부를 먼저 확인한다):
#: Generation 2: 06 셀 39의 `v_cached`, 06 7~9절 셀의 `ROOT`(역할 노트북의 공통 환경 셀이 정의), `md_table`. Generation 1: 01 셀 33의 `RUN_NAME`(`'RUN_NAME' in dir()`로 확인하고 쓴다)
UNRESOLVED_IN_ORIGINALS = {(2, "setup", "06"): ["v_cached"], (2, "aux", "06"): ["ROOT", "md_table"], (1, "train", "01"): ["RUN_NAME"]}
#: 세대별 설정: 원본 노트북, 구간, 역할 노트북
GENS = {2: {"originals": ORIGINALS, "parts": G2_PARTS, "roles": [r for r in ALL_ROLES if r in G2_PARTS], "embedded": ["mockup-gen2-nb08-c012"]},
        1: {"originals": G1_ORIGINALS, "parts": G1_PARTS, "roles": list(ALL_ROLES), "embedded": ["mockup-gen1-nb05-c006"]}}
MARKER = re.compile(r"^# ----- 원본 코드 시작: Generation ([1-9][0-9]*) -----[ \t]*$", re.M)
LEGACY_TAGS = {"legacy_original_text", "legacy_original_code", "legacy_prerequisite"}
FENCE = re.compile(r"^\s*(```|~~~)")
#: 05_mockup Generation 3 절에서 옛 노트북 12의 반복 셀 3개(장면, GIF, 진단)는 모델별 소절(4절)과 합친 기록·진단 요약(3.2, 3.4)으로 나뉘었다
MOCKUP_SPLIT_LEGACY_IDS = ("nb12-scenes", "nb12-gifs", "nb12-diagnose")
#: 05_mockup Generation 3 절의 모델별 소절(번호, 모델 이름)
MOCKUP_MODEL_SECTIONS = [("4.1.1", "R0"), ("4.1.2", "R0b"), ("4.1.3", "R1"), ("4.1.4", "R2"), ("4.1.5", "R3"), ("4.1.6", "R1+AB"),
                         ("4.2.1", "s7 best(80)"), ("4.2.2", "s7 last(157)"), ("4.2.3", "s13 best(120)"), ("4.2.4", "s13 last(157)"),
                         ("4.2.5", "s29 best(157)")]


def _mockup_cells():
    """Generation 3 목업 셀 모듈(절 번호 참조 치환 규칙을 얻는 용도). 동결 세대 모듈이 아니므로 파일 경로로 불러온다."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_cells_mockup_for_test", ROOT / "scripts" / "gen3" / "cells_mockup.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def is_gen_cell(cell, role, g):
    return cell["id"].startswith(f"{role}-gen{g}-")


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
    assert sorted(p.name for p in a.iterdir()) == ALL_NAMES    # 여섯 개 모두(02_visualize는 Generation 1 절만 있다)


def test_check_passes_for_committed_notebooks_and_writes_nothing():
    before = {p.name: p.stat().st_mtime_ns for p in NBDIR.glob("0[0-5]_*.ipynb")}
    r = run([ASM, "--check"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("OK:") == 6 and "DIFFERS" not in r.stdout and "건너뜀" not in r.stdout
    assert {p.name: p.stat().st_mtime_ns for p in NBDIR.glob("0[0-5]_*.ipynb")} == before


def test_check_detects_changed_and_missing_files(tmp_path):
    assert run([ASM, "--out-dir", tmp_path]).returncode == 0
    victim = tmp_path / "01_train.ipynb"
    victim.write_text(victim.read_text(encoding="utf-8").replace("학습", "훈련", 1), encoding="utf-8")
    r = run([ASM, "--check", "--out-dir", tmp_path])
    assert r.returncode == 1 and "DIFFERS" in r.stdout and "01_train.ipynb" in r.stdout
    assert r.stdout.count("OK:") == 5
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


def test_every_role_has_a_section_now_and_roles_without_sections_are_skipped_and_reported(tmp_path):
    r = run([ASM, "--out-dir", tmp_path / "real"])                                              # 실제 저장소: 여섯 역할 모두 세대 절이 있다(Gen.1.2)
    assert r.returncode == 0 and "건너뜀" not in r.stdout and r.stdout.count("wrote") == 6
    root = _synthetic_root(tmp_path, gens=(3, 1))                                                # 합성 루트: setup 절만 있으면 나머지 역할은 건너뛴다
    r = run([ASM, "--root", root, "--out-dir", tmp_path / "synth"])
    assert r.returncode == 0 and "건너뜀: 02_visualize.ipynb" in r.stdout and "건너뜀: 03_aux.ipynb" in r.stdout
    assert [p.name for p in (tmp_path / "synth").iterdir()] == ["00_setup.ipynb"]
    r = run([ASM, "--root", root, "--role", "visualize", "--out-dir", tmp_path / "synth2"])
    assert r.returncode == 0 and "건너뜀" in r.stdout and not (tmp_path / "synth2").exists()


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
    assert rep["notebooks"] == 6
    # 경고는 원본 코드가 가진 RUN_ 접두사 변수(참·거짓이 아닌 값)뿐이다. 원본 코드는 바꾸지 않으므로 그대로 보고만 한다.
    warnings = [x for x in rep["findings"] if x["severity"] == "warning"]
    assert warnings and rep["warnings"] == len(warnings)
    for f in warnings:
        cell = load(ROOT / f["notebook"])["cells"][f["cell"]]
        assert f["rule"] == "N6" and "legacy_original_code" in cell["metadata"]["tags"], f
        assert re.search(r"RUN_(DIR|CATALOG|IDS|CONFIG|NAME|SUITES|KINDS)", f["message"]), f
    assert {re.search(r"RUN_[A-Z]+", f["message"]).group(0) for f in warnings} == {"RUN_DIR", "RUN_CATALOG", "RUN_IDS", "RUN_CONFIG", "RUN_NAME", "RUN_SUITES", "RUN_KINDS"}


def test_lint_names_text_rules_pass_for_role_notebooks_without_any_exemption_and_the_section_modules():
    """역할 노트북 여섯 개는 이름 린터 면제 없이(옛 패턴 notebooks/0[1-9]_*.ipynb는 01, 03, 04, 05를 통째로 면제했다, X10-05) 오류 0이다.
    원문 보존 셀만 소스 해시 태그가 맞을 때 제외된다."""
    names = ([str(Path("notebooks") / n) for n in ALL_NAMES] + ["scripts/assembly/lib_assembly.py", "scripts/governance/lib_legacy_cells.py"]
             + [f"scripts/gen2/cells_{role}.py" for role in GENS[2]["roles"]] + [f"scripts/gen1/cells_{role}.py" for role in ALL_ROLES])
    r = run([LINT_NAMES, "--paths", *names, "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 0 and rep["errors"] == 0 and rep["warnings"] == 0, r.stdout[-2000:]
    assert rep["checked_paths"] == len(names)


def test_lint_names_flags_a_hand_edited_original_text_cell_in_a_real_role_notebook(tmp_path):
    """역할 노트북의 원문 보존 셀을 손으로 고치면 해시가 어긋나 문장 규칙에 걸린다(태그만으로는 제외되지 않는다, X10-04)."""
    nbk = load(NBDIR / "04_benchmark.ipynb")
    victim = next(c for c in nbk["cells"] if c["id"].startswith("benchmark-gen1-nb04-c0") and c["cell_type"] == "markdown")
    victim["source"] = src(victim) + "\n우리가 끼워 넣은 문장에 구세대와 g2 표기가 있다.\n"
    (tmp_path / "notebooks").mkdir()
    (tmp_path / "generations").mkdir()
    (tmp_path / "generations" / "naming.json").write_bytes(NAMING.read_bytes())
    (tmp_path / "notebooks" / "04_benchmark.ipynb").write_text(json.dumps(nbk, ensure_ascii=False), encoding="utf-8")
    r = run([LINT_NAMES, "--root", tmp_path, "--paths", "notebooks/04_benchmark.ipynb", "--json"])
    rep = json.loads(r.stdout)
    assert r.returncode == 1 and {"T1", "T2"} <= {f["rule"] for f in rep["findings"]}, r.stdout[-1500:]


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
        assert f"| {field} |" in header or f'white-space: nowrap;">{field}</span> |' in header, field
    assert f"`{num} {role}`" in header
    rev, rev2, rev1 = revision_of("gen3"), revision_of("gen2"), revision_of("gen1")
    for token in (f"Generation 3 ({rev})", f"Generation 2 ({rev2})", f"Generation 1 ({rev1})"):
        assert token in header, token
    assert header.index(f"Generation 3 ({rev})") < header.index(f"Generation 2 ({rev2})") < header.index(f"Generation 1 ({rev1})")
    assert "Generation 2:" in header and "Generation 3:" in header and "Generation 1:" in header
    heads = []
    for c in cells:
        if c["cell_type"] == "markdown":
            heads += headings2(src(c))
    h1_roles = {"benchmark", "mockup", "setup"}
    if role in h1_roles:
        # 00_setup, 04_benchmark, 05_mockup은 세대 절을 '# Generation N ...', 내부 소절을 '##'로 한 단계 올린다
        h1_gens = [ln[2:] for c in cells[7:] if c["cell_type"] == "markdown" and c["id"].endswith("-heading")
                   for ln in src(c).splitlines() if ln.startswith("# ")]
        assert len(h1_gens) == 3, h1_gens
        assert re.fullmatch(rf"Generation 3 \({re.escape(rev)}\): \S.*", h1_gens[0]), h1_gens[0]
        assert re.fullmatch(rf"Generation 2 \({re.escape(rev2)}\): \S.*", h1_gens[1]), h1_gens[1]
        assert re.fullmatch(rf"Generation 1 \({re.escape(rev1)}\): \S.*", h1_gens[2]), h1_gens[2]
        assert heads[:2] == [h for h in heads[:2]] and heads[0].startswith("0. 개요와 실행 안내") and heads[1].startswith("1. 실행 환경")
    else:
        assert len(heads) == 5, heads
        assert heads[0].startswith("0. 개요와 실행 안내") and heads[1].startswith("1. 실행 환경")
        assert re.fullmatch(rf"Generation 3 \({re.escape(rev)}\): \S.*", heads[2]), heads[2]
        assert re.fullmatch(rf"Generation 2 \({re.escape(rev2)}\): \S.*", heads[3]), heads[3]
        assert re.fullmatch(rf"Generation 1 \({re.escape(rev1)}\): \S.*", heads[4]), heads[4]
    # 세대 절은 공통 절 바로 뒤에 Generation 3, 2, 1 순서로 온다
    order = [c["id"] for c in cells]
    assert order[:7] == [f"{role}-common-header", f"{role}-common-sec0", f"{role}-common-sec0-layout",
                         f"{role}-common-sec0-rules", f"{role}-common-sec1", f"{role}-common-env",
                         f"{role}-common-env-read"]
    assert order[7] == f"{role}-gen3-heading" and order.index(f"{role}-gen3-heading") < order.index(f"{role}-gen2-heading")
    assert order.index(f"{role}-gen3-view-read") < order.index(f"{role}-gen2-heading")
    assert order.index(f"{role}-gen2-heading") < max(i for i, x in enumerate(order) if x.startswith(f"{role}-gen2-")) < order.index(f"{role}-gen1-heading")
    assert order.index(f"{role}-gen3-heading") < order.index(f"{role}-gen2-heading") < order.index(f"{role}-gen1-heading")
    assert max(i for i, x in enumerate(order) if x.startswith(f"{role}-gen1-")) == len(order) - 1             # Generation 1 절이 맨 아래
    if role in h1_roles:
        assert not [ln for c in cells[8:] if c["cell_type"] == "markdown" and not c["id"].endswith("-heading")
                    for ln in h12_outside_fences(src(c)) if ln.startswith("# ")]
    else:
        assert not [ln for c in cells[8:] if c["cell_type"] == "markdown" and not c["id"].endswith("-heading") for ln in h12_outside_fences(src(c))]


def test_common_sections_describe_rules_and_origin(nb, role):
    sec0 = "\n\n".join(src(c) for c in nb["cells"] if c["id"] in {
        f"{role}-common-sec0", f"{role}-common-sec0-layout", f"{role}-common-sec0-rules"
    })
    for needle in ("조립 산출물", "손으로 고치지 않는다", "기본값이 `False`", "프로젝트 루트 기준 상대 경로", "없으면 해당 스위치를 켰을 때만 생성",
                   "env_2dsimul", "Generation 3, 2, 1", f"scripts/gen3/cells_{role}.py", f"scripts/gen2/cells_{role}.py", f"scripts/gen1/cells_{role}.py", ROLES[role][1]):
        assert needle in sec0, needle
    for key in G2_PARTS[role]:
        assert f"{int(key)} (`{ORIGINALS[key]}`)" in sec0, key                            # 옛 노트북 열에 Generation 2 원본이 적힌다
    for key in G1_PARTS[role]:
        assert f"{int(key)} (`{G1_ORIGINALS[key]}`)" in sec0, key                         # Generation 1 원본도 적힌다
    assert "이름 공간을 공유" in sec0 and "커널을 다시 시작" in sec0                          # 세대 절은 한 커널의 이름 공간을 공유한다(X10-07)
    intro = next(src(c) for c in nb["cells"] if c["id"] == f"{role}-gen3-intro")
    assert "| 10 | `00_setup` |" in intro or 'white-space: nowrap;">10</span> | `00_setup` |' in intro
    assert "| 13 | `04_benchmark` |" in intro or 'white-space: nowrap;">13</span> | `04_benchmark` |' in intro


def test_no_absolute_paths_no_em_dash_and_unique_ids(nb, role):
    ids = [c["id"] for c in nb["cells"]]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i) for i in ids)
    assert all(i.startswith((f"{role}-common-", f"{role}-gen3-", f"{role}-gen2-", f"{role}-gen1-")) for i in ids)
    for c in nb["cells"]:
        ours = ours_only(c)
        if ours is None:                                      # 동결 원본에서 옮긴 원문 보존 마크다운: 원문의 줄표를 바꾸지 않는다(절대 경로는 목록으로 고정한다)
            assert not ABS_PATH.search(src(c)) or c["id"] == f"{role}-gen1-nb03-c002", c["id"]       # 원본 03의 사전 점검 안내 표에 Isaac Lab 설치 경로가 있다(원문)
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
    reads = [c for c in gen3 if c["cell_type"] == "markdown"
             and any(label in src(c) for label in ("**결과를 읽는 법.**", "**결과 해석**", "**결과 확인**"))]
    assert len(reads) >= len(code_cells) // 3
    # 보기 셀은 파일을 쓰지 않는다: 스위치 변수도 produce 인자도 쓰지 않는다
    assert not re.search(r"^(RUN|START|SAVE|WATCH|RERUN)_[A-Z_]+\s*=", s, re.M) and "produce=" not in s and "mkdir" not in s and "write" not in s


# ---------------------------------------------------------------------------------------------- 옛 노트북 10~13과의 대응
def _significant(source):
    return [ln.strip() for ln in source.splitlines() if ln.strip() and not ln.strip().startswith("#")]


def test_every_legacy_cell_is_present_in_the_role_notebook(nb, role):
    """노트북 10~13의 셀 하나하나가 역할 노트북에 같은 코드로 있다(대응표). 제목·실행 환경 머리 셀만 공통 절과 세대 도구 셀로 나뉜다.
    benchmark 역할은 1·2세대와 통일된 0~8절 구조와 카탈로그·시각화 셀(cat-*) 및 표 첫 열 nowrap_first 확장을 포함한다."""
    n = ROLES[role][2]
    legacy = load(BACKUP / ROLES[role][1])
    rcells = {c["id"]: c for c in nb["cells"]}
    only_legacy = {f"nb{n}-title", f"nb{n}-sec1", f"nb{n}-env"}
    mapping = {}
    for c in legacy["cells"]:
        cid = c["id"]
        if cid in only_legacy:
            if cid == f"nb{n}-env":
                pool = set(_significant(src(rcells[f"{role}-common-env"]))) | set(_significant(src(rcells[f"{role}-gen3-{cid}-gen3"])))
                missing = [ln for ln in _significant(src(c)) if ln not in pool and "nbc.table(" not in ln]
                assert not missing, missing
                mapping[cid] = [f"{role}-common-env", f"{role}-gen3-{cid}-gen3"]
            continue
        rc = rcells.get(f"{role}-gen3-{cid}")
        if role == "mockup" and cid in MOCKUP_SPLIT_LEGACY_IDS:
            assert rc is None, cid                                     # 모델별 소절(4절)과 합친 기록·진단 요약(3.2, 3.4)이 대신한다
            mapping[cid] = ["(모델별 소절)"]
            continue
        assert rc is not None, cid
        assert rc["cell_type"] == c["cell_type"], cid
        if c["cell_type"] == "code":
            if role == "setup":
                restored = src(rc).replace(", nowrap_first=True", "")
                for old, new in (
                    ("# 바꿔도 되는 값: 2절의 ", "# 바꿔도 되는 값: 1.1절의 "),
                    ("숫자로 쓴다(8절)", "숫자로 쓴다(4.4절)"),
                    ("True면 7절에서", "True면 4.3절에서"),
                    ("True면 9절에서", "True면 5.1절에서"),
                    ("6절의 빨간 행을 먼저 고친다.", "4.2절의 빨간 행을 먼저 고친다."),
                    ("저장하려면 2절에서 SAVE_MATRIX=True로 바꾼다.", "저장하려면 1.1절에서 SAVE_MATRIX=True로 바꾼다."),
                ):
                    restored = restored.replace(new, old)
                assert restored == src(c), cid                                         # nowrap_first 및 통합 절 참조 외에는 동일
            elif role == "mockup":
                assert src(rc).replace(", nowrap_first=True", "") == _mockup_cells().update_section_refs(src(c)), cid   # nowrap_first와 통합 절 참조 외에는 동일
            elif role == "benchmark":
                assert src(rc).replace(", nowrap_first=True", "") == src(c), cid       # nowrap_first 인자 외에는 동일
            else:
                assert src(rc) == src(c), cid                                          # 코드는 한 글자도 다르지 않다
            assert rc["metadata"]["tags"] == c["metadata"]["tags"], cid                # nbcheck 태그도 그대로
        elif role not in ("benchmark", "train", "mockup", "setup"):
            assert src(rc) == re.sub(r"^## ", "### ", src(c), flags=re.M), cid         # 절 제목만 소절로 내려간다
        mapping[cid] = [rc["id"]]
    legacy_code = [c for c in legacy["cells"] if c["cell_type"] == "code"]
    # 동결 세대 절(Generation 2, 1)은 아래 시험이 대조한다. 통신 규약 연구 절(`-gen3-study-`, Gen.3.7)은 옛 노트북에 없는 새 셀이라
    # test_study_sections_follow_the_notebook_format이 따로 본다.
    role_code = [c for c in nb["cells"] if c["cell_type"] == "code" and not is_frozen_cell(c, role) and "-gen3-study-" not in c["id"]]
    if role == "benchmark":
        cat_code = [c for c in role_code if c["id"].startswith("benchmark-gen3-cat-")]
        assert len(cat_code) == 12, [c["id"] for c in cat_code]
        assert len(role_code) == len(legacy_code) + 2 + len(cat_code), (len(role_code), len(legacy_code))
        gen3_h2 = [ln for c in nb["cells"] if c["id"].startswith("benchmark-gen3-") and c["cell_type"] == "markdown"
                   for ln in src(c).splitlines() if ln.startswith("## ")]
        for k in range(9):
            assert any(h.startswith(f"## {k}. ") for h in gen3_h2), (k, gen3_h2)
    elif role == "mockup":
        new_code = [c for c in role_code if c["id"].startswith(("mockup-gen3-nb12-model-", "mockup-gen3-nb12-all-records",
                                                                 "mockup-gen3-nb12-diag-summary", "mockup-gen3-nb12-show-def"))]
        assert len(new_code) == 15, [c["id"] for c in new_code]       # 모델 11개 + 그 밖의 모델 1 + 기록 합치기 1 + 진단 요약 1 + 보기 함수 1
        assert len(role_code) == len(legacy_code) + 2 - len(MOCKUP_SPLIT_LEGACY_IDS) + len(new_code), (len(role_code), len(legacy_code))
        gen3_md = [ln for c in nb["cells"] if c["id"].startswith("mockup-gen3-") and c["cell_type"] == "markdown"
                   for ln in src(c).splitlines()]
        for k in range(6):
            assert any(h.startswith(f"## {k}. ") for h in gen3_md), (k, [h for h in gen3_md if h.startswith("## ")])
        for number, label in MOCKUP_MODEL_SECTIONS:
            assert any(h.startswith(f"#### {number} {label}") for h in gen3_md), (number, label)
            assert any(c["source"] and f'show_model("{label}")' in src(c) for c in role_code), label
    else:
        if role == "setup":
            gen3_h2 = [ln for c in nb["cells"] if c["id"].startswith("setup-gen3-") and c["cell_type"] == "markdown"
                       for ln in src(c).splitlines() if ln.startswith("## ")]
            for k in range(6):
                assert any(h.startswith(f"## {k}. ") for h in gen3_h2), (k, gen3_h2)
        # 역할 노트북 = 옛 코드 셀 - 환경 셀 1 + (공통 환경 1, 세대 도구 1, 저장된 결과 보기 1)
        assert len(role_code) == len(legacy_code) + 2, (len(role_code), len(legacy_code))
    assert len(mapping) == len(legacy["cells"]) - 2          # 제목, sec1 두 셀은 공통 절과 세대 절 머리말이 대신한다


def test_legacy_notebooks_changed_only_in_header_comments():
    """노트북 10~13이 이 개정에서 바뀐 곳은 머리 주석 순서뿐이다(셀 id, 순서, 태그, 줄 모음 동일)."""
    expected_changed = {"nb10-course-arena", "nb10-link-protocols", "nb10-link-ladder", "nb11-start-check", "nb11-control",
                        "nb12-playback-run"}
    changed = set()
    for _role, (_name, legacy_name, n) in ROLES.items():
        cur = load(BACKUP / legacy_name)
        for c in cur["cells"]:
            if c["cell_type"] == "code":
                lines = [ln for ln in src(c).splitlines() if ln.strip()]
                if c["id"] in expected_changed:
                    changed.add(c["id"])
                    assert all(lines[i].startswith(HEAD[i]) for i in range(3)), c["id"]
    assert changed == expected_changed


# ---------------------------------------------------------------------------------------------- 동결 세대 절(Generation 2, 1): 동결 원본과의 대응
GEN_PARAMS = [pytest.param(2, id="gen2"), pytest.param(1, id="gen1")]


def load_originals(g):
    return {k: load(BACKUP / v) for k, v in GENS[g]["originals"].items()}


@pytest.fixture(scope="module")
def originals():
    return {g: load_originals(g) for g in GENS}


@pytest.fixture(scope="module")
def role_nbs():
    return {role: load(NBDIR / name) for role, name in ALL_ROLES.items()}


def is_frozen_cell(cell, role):
    return is_gen_cell(cell, role, 2) or is_gen_cell(cell, role, 1)


def part_cells(nbk, role, g):
    """역할 노트북 Generation g 절 안의 원본 셀(대응 태그가 있는 셀)."""
    return [c for c in nbk["cells"] if is_gen_cell(c, role, g) and legacy_src(c)]


def flat(ranges):
    return [i for a, b in ranges for i in range(a, b + 1)]


def sha16(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_frozen_cells_match_the_original_notebooks_exactly_and_cover_every_original_cell_once(g, originals, role_nbs):
    """원본 충실도(인수 조건 2): 코드 셀은 앞머리를 뺀 나머지가 원본 소스와 바이트까지 같고, 마크다운은 제목 수준만 한 단계 내려갔다.
    전제 셀을 뺀 모든 원본 셀이 역할 노트북 중 정확히 한 곳에 한 번 들어 있다."""
    orig = originals[g]
    assigned = {k: [] for k in GENS[g]["originals"]}
    for role in GENS[g]["roles"]:
        for c in part_cells(role_nbs[role], role, g):
            key, idx = legacy_src(c)
            o = orig[key]["cells"][idx]
            assert c["cell_type"] == o["cell_type"], (role, key, idx)
            tags = c["metadata"]["tags"]
            is_pre = "legacy_prerequisite" in tags
            if c["cell_type"] == "code":
                assert original_of(src(c)) == src(o), (role, key, idx)                         # 원본 코드는 한 글자도 다르지 않다
                assert c["outputs"] == [] and c["execution_count"] is None
                assert "legacy_original_code" in tags and c["id"] == f"{role}-gen{g}-nb{key}-c{idx:03d}" + ("-pre" if is_pre else "")
            else:
                assert tags[0] == "legacy_original_text" and not is_pre and c["id"] == f"{role}-gen{g}-nb{key}-c{idx:03d}"
                assert tags[1] == "legacy_sha:" + sha16(src(c)), (role, key, idx)                  # 이름 린터가 확인하는 해시 태그(현재 셀 소스와 같다)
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
                        demoted_level = min(len(m.group(1)) + 1, 6)
                        expected_level = demoted_level - 1 if role in ("benchmark", "mockup", "setup") else demoted_level
                        assert b == "#" * expected_level + " " + m.group(2), (role, key, idx, a, b)
            if not is_pre:
                assigned[key].append(idx)
    for key, o in orig.items():
        assert sorted(assigned[key]) == list(range(len(o["cells"]))), key                    # 모든 원본 셀이 정확히 한 번(빠짐 0, 겹침 0)


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_frozen_parts_follow_the_role_split_table(g, role_nbs):
    for role in GENS[g]["roles"]:
        got = {}
        for c in part_cells(role_nbs[role], role, g):
            if "legacy_prerequisite" not in c["metadata"]["tags"]:
                key, idx = legacy_src(c)
                got.setdefault(key, []).append(idx)
        assert {k: sorted(v) for k, v in got.items()} == {k: flat(r) for k, r in GENS[g]["parts"][role].items()}, (g, role)
    assert [r for r in ALL_ROLES if any(is_gen_cell(c, r, g) for c in role_nbs[r]["cells"])] == GENS[g]["roles"]      # 이 세대 절이 있는 역할 노트북


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_prerequisite_cells_precede_their_part_in_original_order_and_match_the_static_analysis(g, role_nbs):
    code_for_analysis = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from scripts.governance import lib_legacy_cells as llc
out = {}
for key, name, ranges in json.loads(sys.argv[2]):
    nb = json.load(open(sys.argv[1] + "/notebooks/backup/" + name, encoding="utf-8"))
    cells = [{"index": i, "cell_type": c["cell_type"], "source": "".join(c["source"]) if isinstance(c["source"], list) else c["source"]} for i, c in enumerate(nb["cells"])]
    idx = [i for a, b in ranges for i in range(a, b + 1)]
    rep = llc.analyze_prerequisites(cells, idx)
    out[key + ":" + json.dumps(ranges)] = {"cells": rep.cells, "unresolved": [[n, u] for n, u in rep.unresolved], "star": rep.star_imports, "syntax": rep.syntax_errors}
print(json.dumps(out))
'''
    for role in GENS[g]["roles"]:
        nbk = role_nbs[role]
        ids = [c["id"] for c in nbk["cells"]]
        for key, ranges in GENS[g]["parts"][role].items():
            r = run(["-c", code_for_analysis, ROOT, json.dumps([[key, GENS[g]["originals"][key], ranges]])])
            assert r.returncode == 0, r.stderr[-2000:]
            expected = json.loads(r.stdout)[f"{key}:{json.dumps(ranges)}"]
            mine = [c for c in part_cells(nbk, role, g) if legacy_src(c)[0] == key]
            pre = [legacy_src(c)[1] for c in mine if "legacy_prerequisite" in c["metadata"]["tags"]]
            body = [c for c in mine if "legacy_prerequisite" not in c["metadata"]["tags"]]
            assert pre == expected["cells"] == sorted(pre), (role, key)                      # 최소 집합, 원본 순서
            assert expected["syntax"] == [] and expected["star"] == []
            if pre:
                assert max(pre) < min(flat(ranges)) and all(c["cell_type"] == "code" for c in mine if c["id"].endswith("-pre"))
                last_pre = max(ids.index(c["id"]) for c in mine if c["id"].endswith("-pre"))
                assert last_pre < ids.index(body[0]["id"]), (role, key)                       # 전제 셀이 구간보다 먼저 실행된다
            # 정적 분석이 풀지 못한 이름: 원본 노트북 안에 정의하는 셀이 없다(또는 원본 코드가 정의 여부를 먼저 확인한다)
            names = sorted(n for n, _ in expected["unresolved"])
            assert names == UNRESOLVED_IN_ORIGINALS.get((g, role, key), []), (g, role, key, names)


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_later_redefinitions_are_announced_inside_the_notebook(g, role_nbs):
    """전제 셀 안내 마크다운이 가져오지 않은 나중 재정의(이름, 가져온 셀, 다시 정의하는 원본 셀)를 적는다(X10-08). 분석 결과가 있을 때만 적는다."""
    expected = {2: {("train", "06"): {"Q_MAP_OPTIONS": [26], "prepare_training": [15], "PPO_OPTIONS": [53]}, ("benchmark", "06"): {"MAP_ROOT": [28]}}, 1: {}}[g]
    seen = {}
    for role in GENS[g]["roles"]:
        for c in role_nbs[role]["cells"]:
            if c["id"].startswith(f"{role}-gen{g}-pre-md-"):
                text = src(c)
                key = c["id"].split("pre-md-")[1][:2]
                if "**나중 재정의.**" in text:
                    found = re.findall(r"`(\w+)`\(셀 \d+에서 가져옴, 원본 셀 ([\d, ]+)이 다시 정의한다\)", text)
                    seen[(role, key)] = {n: [int(x) for x in cells.split(", ")] for n, cells in found}
    assert seen == expected


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_control_cell_lock_prologue_and_switch_defaults(g, role_nbs):
    rev = revision_of(f"gen{g}")
    for role in GENS[g]["roles"]:
        cells = [c for c in role_nbs[role]["cells"] if is_gen_cell(c, role, g)]
        controls = [c for c in cells if c["id"] == f"{role}-gen{g}-control"]
        assert len(controls) == 1 and cells.index(controls[0]) < min(cells.index(c) for c in cells if legacy_src(c))      # 제어 셀이 원본 셀보다 먼저
        values = {t.id: n.value.value for n in ast.parse(src(controls[0])).body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                  for t in n.targets if isinstance(t, ast.Name)}
        assert values == {f"RUN_GEN{g}_SECTION": False, f"GEN{g}_UNLOCKED": False, f"GEN{g}_CONFIRM": "", f"SAVE_GEN{g}_OUTPUTS": False,
                          f"GEN{g}_RESULTS_BASE": None, "LEGACY_LOCK": True}, role              # 세대마다 확인 문구 변수의 이름이 다르다(LEGACY_CONFIRM 아님)
        assert f'"{rev} 실행 확인"' in src(controls[0]) and f'require_legacy_unlock("{rev}"' in src(controls[0]) and "LEGACY_CONFIRM" not in src(controls[0])
        assert "install_legacy_gate()" in src(controls[0])
        for c in cells:
            if c["cell_type"] != "code" or not legacy_src(c):
                continue
            s, head = src(c), ours_only(c)
            assert re.search(r"^LEGACY_LOCK\s*=\s*True\b", head, re.M) and f'require_legacy_unlock("{rev}", LEGACY_LOCK' in head, c["id"]
            assert "require_legacy_gate()" in head and not re.search(r"^LEGACY_LOCK\s*=\s*False\b", s, re.M), c["id"]
            assert MARKER.search(s).group(1) == str(g) and "nbcheck:light" in c["metadata"]["tags"], c["id"]
            assert f'globals().get("RUN_GEN{g}_SECTION", False)' in head and f'globals().get("GEN{g}_UNLOCKED", False)' in head, c["id"]
            assert f'globals().get("GEN{g}_CONFIRM", "")' in head and "LEGACY_CONFIRM" not in s, c["id"]
            assert len([ln for ln in s.splitlines() if ln == f"# ----- 원본 코드 시작: Generation {g} -----"]) >= 1      # 정확한 표지 줄(린터 N7이 확인하는 형식)


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_viewer_cells_one_per_origin_with_relative_paths_and_pinned_hashes(g, role_nbs):
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))["owners"][f"gen{g}"]["frozen_manifest"]["files"]
    for role in GENS[g]["roles"]:
        nbk = role_nbs[role]
        ids = [c["id"] for c in nbk["cells"]]
        views = [c for c in nbk["cells"] if re.fullmatch(rf"{role}-gen{g}-view-\d\d-\d{{3}}-\d{{3}}", c["id"]) and c["cell_type"] == "code"]
        assert sorted(re.search(r"view-(\d\d)-", c["id"]).group(1) for c in views) == sorted(GENS[g]["parts"][role]), role
        for c in views:
            s = src(c)
            key = re.search(r"view-(\d\d)-", c["id"]).group(1)
            rel = re.search(r'^VIEW_SOURCE = "(.+)"$', s, re.M).group(1)
            sha = re.search(r'^VIEW_SOURCE_SHA256 = "([0-9a-f]{64})"$', s, re.M).group(1)
            assert rel == f"notebooks/backup/{GENS[g]['originals'][key]}" and reg[rel] == sha            # 레지스트리 동결 해시와 같다
            assert hashlib.sha256((ROOT / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == sha      # 디스크의 원본과 같다
            assert re.search(r'^VIEW_REL = "(.+)"$', s, re.M).group(1) == f"outputs/gen{g}/{RESULT_FOLDER[role]}/legacy_{Path(rel).stem}/"
            ranges = GENS[g]["parts"][role][key]
            assert ast.literal_eval(re.search(r"^VIEW_CELLS = (.+)$", s, re.M).group(1)) == [tuple(r) for r in ranges]
            parts = ast.literal_eval("[" + re.search(r"^VIEW_PARTS = \[\n(.*?)^\]$", s, re.M | re.S).group(1) + "]")
            first, last = flat(ranges)[0], flat(ranges)[-1]
            assert parts[0][1] == first and parts[-1][2] == last and all(b[1] > a[2] for a, b in zip(parts, parts[1:])), (role, key)
            assert "access_result(" in s and "produce=" in s and "run=bool(" in s and "read=_view_llc.read_stored_outputs" in s and "저장된 결과 보기" in s
            assert "expected_sha256=VIEW_SOURCE_SHA256" in s                                       # 보관 폴더의 원본 해시가 고정 해시와 다르면 안내만 한다(X10-14)
            assert "RUN_" not in s and "START_" not in s and "VIEW_PART = 1" in s and "VIEW_MAX_ITEMS = 20" in s
            assert not re.search(r"^(RUN|START|WATCH|SAVE)_[A-Z0-9_]+\s*=", s, re.M)              # 보기 셀은 스위치를 정의하지 않는다(제어 셀이 정한다)
            assigned = [t.id for n in ast.parse(s).body if isinstance(n, ast.Assign) for t0 in n.targets for t in (t0.elts if isinstance(t0, ast.Tuple) else [t0])]
            assigned += [a.asname or a.name for n in ast.parse(s).body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names]
            assert all(n.startswith(("_view_", "VIEW_")) for n in assigned) and "_view_stored" in assigned, (c["id"], assigned)      # 보기 셀의 대입과 임포트 이름은 VIEW_ 설정 값과 _view_ 임시 이름뿐이다(X10-07)
            slug = c["id"].split("view-", 1)[1]
            assert ids.index(f"{role}-gen{g}-view-md-{slug}") + 1 == ids.index(c["id"]) == ids.index(f"{role}-gen{g}-view-read-{slug}") - 1
            assert "**결과를 읽는 법.**" in src(nbk["cells"][ids.index(f"{role}-gen{g}-view-read-{slug}")])
    assert f"outputs/gen{g}/aux/" not in json.dumps(role_nbs["aux"], ensure_ascii=False)             # `aux`는 Windows 예약 장치 이름이다


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_original_notebooks_are_byte_identical_to_the_frozen_hashes(g):
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))["owners"][f"gen{g}"]["frozen_manifest"]["files"]
    for name in GENS[g]["originals"].values():
        data = (BACKUP / name).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == reg[f"notebooks/backup/{name}"], name


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_exactly_the_listed_original_cells_are_embedded_as_strings_and_no_true_switch_line_remains(g, role_nbs, originals):
    embedded = []
    for role in GENS[g]["roles"]:
        for c in role_nbs[role]["cells"]:
            s = src(c)
            if c["cell_type"] == "code" and "LEGACY_ORIGINAL_SOURCE = " in s and is_gen_cell(c, role, g):
                embedded.append(c["id"])
            if is_gen_cell(c, role, g) and c["cell_type"] == "code":
                assert not re.search(r"^(RUN|START|WATCH|SAVE)_[A-Z0-9_]+\s*=\s*True\b", s, re.M), c["id"]
    assert embedded == GENS[g]["embedded"]
    key, idx, text = {2: ("08", 12, "RUN_LEGACY_MOCKUPS = True"), 1: ("05", 6, "RUN_POLICY_SCENES = True")}[g]
    assert text in src(originals[g][key]["cells"][idx])                                     # 원본에는 그 줄이 그대로 있다
    assert originals[g][key]["cells"][idx]["cell_type"] == "code"


#: 원본 코드와 원문에 남은 것(원문이라 고치지 않고 목록으로 고정한다). 줄표는 U+2014.
LISTED = {2: {"abs_code": {("06", 15), ("07", 6), ("08", 9)}, "abs_md": set(), "dash_code": {("07", 32), ("08", 53)},
              "dash_md": {("06", 48), ("06", 84), ("06", 87), ("06", 95), ("07", 13), ("07", 15), ("07", 17), ("07", 19), ("07", 47), ("08", 40), ("08", 67)}},
          1: {"abs_code": {("03", 3), ("05", 6)}, "abs_md": {("03", 2)}, "dash_code": set(),
              "dash_md": ({("01", i) for i in (7, 27, 29, 34)} | {("02", i) for i in (0, 9, 14, 20, 24, 25, 33, 35)}
                          | {("04", i) for i in (*range(19, 44), 51, 56, 58, 59, 60, 62, 64, 66, 68, 69, 72, 76, 78, 82, 86, 88, 90, 92, 94, 96, 98, 100, 102, 104)}
                          | {("05", i) for i in (26, 30, 33, 36, 44, 48)})}}


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_original_code_keeps_its_absolute_paths_and_dashes_as_listed(g, role_nbs, originals):
    """원본 코드와 원문 마크다운은 원문 그대로다. 절대 경로, 줄표(U+2014), 한자가 든 셀을 목록으로 고정해 새로 생기면 알아차린다."""
    abs_code, abs_md, dash_code, dash_md, hanja = set(), set(), set(), set(), set()
    for key, o in originals[g].items():
        for i, c in enumerate(o["cells"]):
            s = src(c)
            if c["cell_type"] == "code":
                if ABS_PATH.search(s):
                    abs_code.add((key, i))
                if chr(0x2014) in s:
                    dash_code.add((key, i))
            else:
                if ABS_PATH.search(s):
                    abs_md.add((key, i))
                if chr(0x2014) in s:
                    dash_md.add((key, i))
            if re.search("[" + chr(0x4E00) + "-" + chr(0x9FFF) + "]", s):
                hanja.add((key, i))
    want = LISTED[g]
    assert (abs_code, abs_md, dash_code, dash_md, hanja) == (want["abs_code"], want["abs_md"], want["dash_code"], want["dash_md"], set())
    # 역할 노트북의 대응 셀(전제 셀 복사본 포함)도 같은 목록이다
    got = {legacy_src(c) for role in GENS[g]["roles"] for c in part_cells(role_nbs[role], role, g)
           if c["cell_type"] == "code" and ABS_PATH.search(original_of(src(c)))}          # 문자열로 실은 셀은 리터럴을 풀어서 본다(repr의 `\n`이 `e:\`처럼 보이지 않게)
    assert got == want["abs_code"]


def test_markdown_tags_are_kept_for_frozen_generations_and_absent_for_generation_3(role_nbs):
    for role, nbk in role_nbs.items():
        for c in nbk["cells"]:
            if c["cell_type"] != "markdown":
                continue
            if c["id"].startswith((f"{role}-gen2-nb", f"{role}-gen1-nb")):
                assert c["metadata"]["tags"][0] == "legacy_original_text", c["id"]
                assert c["metadata"]["tags"][1] == "legacy_sha:" + sha16(src(c)), c["id"]
            else:
                assert "tags" not in c["metadata"], c["id"]                               # 우리가 쓴 안내 문구와 Generation 3 셀은 태그가 없다(옛 형식 그대로)


def test_generation_1_has_no_magic_lines_cell_magics_or_future_imports_and_embeds_exactly_one_cell(originals):
    """Generation 1 원본 01~05의 전수 조사: `%`, `!` 줄 매직, `%%` 셀 매직, `from __future__`는 0개, 앞머리를 붙일 수 없는 셀은 05의 셀 6 하나(스위치 기본값이 True)."""
    magic_cell, magic_line, bang, future, embed = [], [], [], [], []
    for key, o in originals[1].items():
        for i, c in enumerate(o["cells"]):
            if c["cell_type"] != "code":
                continue
            s = src(c)
            lines = [ln for ln in s.splitlines() if ln.strip()]
            if lines and lines[0].lstrip().startswith("%%"):
                magic_cell.append((key, i))
            magic_line += [(key, i) for ln in s.splitlines() if ln.lstrip().startswith("%") and not ln.lstrip().startswith("%%")]
            bang += [(key, i) for ln in s.splitlines() if ln.lstrip().startswith("!")]
            if re.search(r"^from\s+__future__\s+import\b", s, re.M):
                future.append((key, i))
            if re.search(r"^(?:RUN|START|WATCH|SAVE)_[A-Z0-9_]+\s*=\s*True\s*(?:#.*)?$", s, re.M):
                embed.append((key, i))
    assert (magic_cell, magic_line, bang, future) == ([], [], [], []) and embed == [("05", 6)]


def test_generation_modules_hold_only_section_modules_and_pin_the_registry_hashes():
    """scripts/gen1/에는 개정 선언(Gen.1.2)이 허용한 cells_<역할>.py만 있다. 모듈이 고정한 원본 해시는 레지스트리 동결 해시와 같다(조립도 매번 확인한다)."""
    for g in (2, 1):
        names = sorted(p.name for p in (ROOT / "scripts" / f"gen{g}").iterdir() if p.name != "__pycache__")
        assert names == sorted(f"cells_{r}.py" for r in GENS[g]["roles"]), (g, names)
        reg = json.loads(REGISTRY.read_text(encoding="utf-8"))["owners"][f"gen{g}"]["frozen_manifest"]["files"]
        for role in GENS[g]["roles"]:
            text = (ROOT / "scripts" / f"gen{g}" / f"cells_{role}.py").read_text(encoding="utf-8")
            pins = re.findall(r'llc\.OriginalPin\("(\d\d)", "(notebooks/[^"]+)", "([0-9a-f]{64})"\)', text)
            assert pins and all(reg[rel] == sha and rel == f"notebooks/backup/{GENS[g]['originals'][key]}" for key, rel, sha in pins), (g, role)
            assert "llc.registry_revision(ROOT, " + f'"gen{g}")' in text and f"generation={g}" in text      # 개정은 레지스트리에서 읽는다
    assert revision_of("gen1") == "Gen.1.3" and revision_of("gen2") == "Gen.2.2"


# ---------------------------------------------------------------------------------------------- 보관된 출력(있을 때만): 새로 꺼낸 것과 바이트까지 같다
STORED_OUTPUTS = ROOT / "outputs"


@pytest.mark.parametrize("g", GEN_PARAMS)
def test_stored_outputs_in_the_repository_equal_a_fresh_extraction_when_present(g, tmp_path):
    """outputs/gen<N>/가 있으면 폴더마다 원본에서 새로 꺼낸 결과와 파일 이름, 바이트가 같다(없으면 건너뜀: outputs/는 git이 추적하지 않는다)."""
    base = STORED_OUTPUTS / f"gen{g}"
    if not base.is_dir():
        pytest.skip(f"outputs/gen{g}/가 없다(원본에서 꺼내 보관하기 전)")
    code_run = r'''
import importlib.util, json, sys
from pathlib import Path
root = Path(sys.argv[1]); out = Path(sys.argv[2]); g = int(sys.argv[3])
sys.path.insert(0, str(root))
from scripts.governance import lib_legacy_cells as llc
rows = []
for role in ("setup", "train", "visualize", "aux", "benchmark", "mockup"):
    p = root / "scripts" / f"gen{g}" / f"cells_{role}.py"
    if not p.is_file():
        continue
    spec = importlib.util.spec_from_file_location("m_" + role, p); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    for part in mod.PARTS:
        pin = mod.PINS[part.key]
        rel = llc.legacy_results_rel(g, role, pin)
        llc.extract_outputs(root / pin.rel, out / rel, expected_sha256=pin.sha256, cells=list(part.ranges))
        rows.append(rel)
print(json.dumps(rows))
'''
    r = run(["-c", code_run, ROOT, tmp_path, g])
    assert r.returncode == 0, r.stderr[-2000:]
    rels = json.loads(r.stdout)
    assert rels
    for rel in rels:
        stored, fresh = ROOT / rel, tmp_path / rel
        if not stored.is_dir():
            pytest.skip(f"{rel}가 아직 보관되지 않았다")
        a = {p.relative_to(stored).as_posix(): p.read_bytes() for p in stored.rglob("*") if p.is_file()}
        b = {p.relative_to(fresh).as_posix(): p.read_bytes() for p in fresh.rglob("*") if p.is_file()}
        assert a == b, rel


def test_generation_1_gif_outputs_survive_as_gif_files_when_stored():
    """원본 01, 02의 image/gif 출력은 .gif 파일로 보관된다(자리 표시 글자로 바뀌지 않는다, X10-10)."""
    found = {}
    for role, stem in (("train", "01_train_2d_ippo"), ("visualize", "02_analyze_visualize")):
        folder = STORED_OUTPUTS / "gen1" / RESULT_FOLDER[role] / f"legacy_{stem}"
        if not folder.is_dir():
            pytest.skip("outputs/gen1/가 없다")
        index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
        gifs = [e for v in index["cells"].values() for e in v if e["mime"] == "image/gif"]
        found[role] = len(gifs)
        for e in gifs:
            assert e["file"].endswith(".gif") and (folder / e["file"]).read_bytes()[:6] in (b"GIF87a", b"GIF89a") and e["viewable"] is True
    assert found == {"train": 1, "visualize": 1}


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
        expect = {"setup": "공정성", "train": "학습 실행", "benchmark": "arm", "mockup": r"재생 기록|모델 \d+개"}[role]   # 목업은 저장된 재생 기록이 없으면 안내, 있으면 '모델 N개' 요약
        assert re.search(expect, real_part), real_part[:1500]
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
    heads = [h for c in nb["cells"] if c["cell_type"] == "markdown" for h in re.findall(r"^# (.+)$", src(c), re.M)]
    assert heads[1:] == ["Generation 3 (Gen.3.7): 합성 3", "Generation 2 (Gen.2.6): 합성 2", "Generation 1 (Gen.1.5): 합성 1"]
    ids = [c["id"] for c in nb["cells"]]
    assert "setup-gen3-run" in ids and "setup-gen2-intro" in ids and "setup-gen1-heading" in ids
    assert ids.index("setup-gen3-heading") < ids.index("setup-gen2-heading") < ids.index("setup-gen1-heading")
    header = src(nb["cells"][0])
    assert "- Generation 3 (Gen.3.7)<br>- Generation 2 (Gen.2.6)<br>- Generation 1 (Gen.1.5)" in header
    assert "Generation 3: 입력 3<br><br>Generation 2: 입력 2<br><br>Generation 1: 입력 1" in header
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
    overview = "\n\n".join(src(cells[k]) for k in ("setup-common-sec0", "setup-common-sec0-layout", "setup-common-sec0-rules"))
    assert "6 (`06_a.ipynb`),<br>9 (`09_b.ipynb`)" in overview and 'white-space: nowrap;">Generation 3</span> |' in overview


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
    r = run([CHECKER, str(BACKUP / "13_gen2_benchmark.ipynb"), "--no-exec", "--json"])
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
    # 동결 세대 절(Generation 2, 1): 제어 셀이 게이트를 걸고, 원본 코드 셀은 스위치가 꺼진 잠금 상태에서 오류 없이 끝나며, 잠금 확인(스위치를 켠 앞머리)이 LegacyLocked를 낸다.
    # 두 세대의 절이 한 셸(한 이름 공간)에서 차례로 실행되므로 Generation 2 게이트와 Generation 1 게이트가 서로 간섭하지 않는다는 확인이기도 하다.
    legacy = [i for i, c in enumerate(nb["cells"]) if c["cell_type"] == "code" and MARKER.search(src(c))]
    gens = {g: [i for i in legacy if MARKER.search(src(nb["cells"][i])).group(1) == str(g)] for g in (2, 1)}
    assert len(gens[2]) > 3 and len(gens[1]) > 3 and {"setup-gen2-control", "setup-gen1-control"} <= executed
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
    def drop(*ids):
        return lambda cells: [cells.remove(next(c for c in cells if c["id"] == i)) for i in ids]

    # Generation 2 절의 제어 셀만 없으면: 그 절의 원본 셀(Generation 1 제어 셀보다 앞에 있다)은 모두 멈추고, Generation 1 절은 자기 제어 셀이 게이트를 걸어 영향이 없다
    r, rep, nbk = checker_copy(tmp_path, "03_aux.ipynb", drop("aux-gen2-control"))
    assert r.returncode == 1 and not rep["ok"]
    bad = [x for x in rep["executed"] if x["status"] != "ok"]
    gated = [i for i, c in enumerate(nbk["cells"]) if c["cell_type"] == "code" and MARKER.search(src(c))]
    gated2 = [i for i in gated if MARKER.search(src(nbk["cells"][i])).group(1) == "2"]
    assert [x["index"] for x in bad] == gated2 and 0 < len(gated2) < len(gated) and all("LegacyGuardMissing" in x["error"] for x in bad)
    # 두 절의 제어 셀이 모두 없으면 모든 원본 셀이 멈춘다
    (tmp_path / "both").mkdir()
    r, rep, nbk = checker_copy(tmp_path / "both", "03_aux.ipynb", drop("aux-gen2-control", "aux-gen1-control"))
    bad = [x for x in rep["executed"] if x["status"] != "ok"]
    gated = [i for i, c in enumerate(nbk["cells"]) if c["cell_type"] == "code" and MARKER.search(src(c))]
    assert r.returncode == 1 and [x["index"] for x in bad] == gated and all("LegacyGuardMissing" in x["error"] for x in bad)


@pytest.mark.parametrize("g,cell_id", [(2, "aux-gen2-nb09-c002"), (1, "aux-gen1-nb03-c001")])
def test_checker_lock_probe_catches_a_prologue_that_does_not_check_the_lock(tmp_path, g, cell_id):
    def weaken(cells):
        cell = next(c for c in cells if c["id"] == cell_id)
        cell["source"] = re.sub(rf"if globals\(\)\.get\(\"RUN_GEN{g}_SECTION\", False\):\n    require_legacy_unlock\([^\n]*\n", "pass\n", src(cell))
        assert "require_legacy_unlock(" not in cell["source"]            # 앞머리가 잠금과 확인 문구를 보지 않는 셀로 바꿨다
    r, rep, nbk = checker_copy(tmp_path, "03_aux.ipynb", weaken)
    ids = {i: c["id"] for i, c in enumerate(nbk["cells"])}
    bad = [x for x in rep["executed"] if x["status"] != "ok"]
    assert r.returncode == 1 and [ids[x["index"]] for x in bad] == [cell_id] and "lock probe" in bad[0]["error"]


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
    path = BACKUP / name if name[:2] in ("10", "11", "12", "13") else NBDIR / name
    text = chr(10).join(src(c) for c in load(path)["cells"] if c["cell_type"] == "code")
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


# ---------------------------------------------------------------------------------------------- 통신 규약 연구 절(Gen.3.7)
#: 역할 노트북 -> 통신 규약 연구 절의 제목(조립 뒤 수준 그대로)
STUDY_HEADINGS = {
    "00_setup.ipynb": ["## 6. 기존 지도 공유 방법 기준선 (S2)", "### 6.1 메커니즘과 원문 근거", "### 6.3 옵션 스키마와 팔 식별자 확인",
                       "## 7. Linux(WSL2) 복제본 실행 안내", "### 7.2 복제본 준비 규칙", "### 7.3 WSL 유지 프로세스와 대기열 실행"],
    "01_train.ipynb": ["### 11. S3 하이브리드 통신 매개변수 조정 결과 (train_v2)"],
    "04_benchmark.ipynb": ["## 9. 통신 규약 연구 결과 (P1, S1)", "### 9.2 P1 주 조건 결과 (rate1e4, compact 인코딩)",
                           "### 9.4 S1a 판정: G1-S와 G1-N", "### 9.5 S1 기술 통계와 E0 가설 판정",
                           "## 10. 기존 방법 기준선 조정과 G2 판정 (S2)", "### 10.1 조정 계획 확인 (실행 없음)",
                           "### 10.2 조정 선택과 G2 판정 (기본은 계획 출력)",
                           "## 11. S3 하이브리드 조정 결과와 G3 평가 준비",
                           "### 11.1 조정 선택 결과 (train_v2, 3,360 에피소드)",
                           "### 11.2 G3 평가 동결 상태와 실행·판정 명령 (기본은 읽기 전용)"],
    "05_mockup.ipynb": ["## 6. 하이브리드 공유 정책 시연 (S3)", "### 6.1 설계 요약", "### 6.2 구현 상태 확인과 저장된 시연 보기"],
    "03_aux.ipynb": ["### 0. 개요와 실행 환경", "### 1. 하니스 구성과 실행 순서", "### 2. 실제 스택 가상환경 시험", "### 3. 저장된 결과 보기"],
}
RESULT_LABELS = ("**결과 해석**", "**결과 확인**")


def _study_cells(nbk, name):
    if name == "03_aux.ipynb":
        return [c for c in nbk["cells"] if c["id"].startswith("aux-gen3-")]
    return [c for c in nbk["cells"] if "-gen3-study-" in c["id"]]


@pytest.mark.parametrize("name", sorted(STUDY_HEADINGS))
def test_study_sections_follow_the_notebook_format(name):
    """통신 규약 연구 절: 제목, 코드 셀 머리 주석, 스위치 기본 False, 코드 셀 뒤 결과 안내, 비격식 표기와 마침표 붙은 굵은 머리말 없음."""
    nbk = load(NBDIR / name)
    cells = _study_cells(nbk, name)
    assert cells, name
    lines = [ln for c in cells if c["cell_type"] == "markdown" for ln in src(c).splitlines()]
    for heading in STUDY_HEADINGS[name]:
        assert heading in lines, (name, heading)
    for i, c in enumerate(cells):
        text = src(c)
        if c["cell_type"] == "code":
            head = [ln for ln in text.splitlines() if ln.strip()][:3]
            assert all(head[k].startswith(HEAD[k]) for k in range(3)), c["id"]
            for m in re.finditer(r"^((?:RUN|SAVE|START|WATCH|RERUN)_[A-Z0-9_]+)\s*=\s*(\S+)", text, re.M):
                assert m.group(2) == "False", (c["id"], m.group(1))
            ast.parse(text)
            nxt = next(d for d in cells[i + 1:] if d["cell_type"] == "markdown")       # 이어지는 코드 셀 뒤의 첫 마크다운
            assert src(nxt).startswith(RESULT_LABELS), (c["id"], src(nxt)[:40])
        else:
            assert "읽는 법" not in text, c["id"]
            assert not re.search(r"\*\*(결과 해석|결과 확인)\.\*\*", text), c["id"]
            assert "—" not in text and not ABS_PATH.search(text), c["id"]


def test_aux_notebook_has_a_generation_3_section_on_top():
    nbk = load(NBDIR / "03_aux.ipynb")
    order = [c["id"] for c in nbk["cells"]]
    rev = revision_of("gen3")
    heading = src(nbk["cells"][order.index("aux-gen3-heading")])
    assert heading == f"## Generation 3 ({rev}): 실제 통신 스택 재생"
    assert order.index("aux-gen3-heading") < order.index("aux-gen2-heading") < order.index("aux-gen1-heading")
    assert f"- Generation 3 ({rev})" in src(nbk["cells"][0])
    assert "저장된 결과 보기" in src(nbk["cells"][order.index("aux-gen3-view-md")])


def test_hybrid_demo_cells_stop_before_any_simulation():
    """S3 하이브리드 시연 절은 정책 등록 여부와 저장된 시연 기록만 읽는다(실제 환경·재생·평가 하니스를 부르지 않는다)."""
    nbk = load(NBDIR / "05_mockup.ipynb")
    code_text = chr(10).join(src(c) for c in nbk["cells"] if c["id"].startswith("mockup-gen3-study-hybrid") and c["cell_type"] == "code")
    assert "hybrid_status()" in code_text and "load_s3_demo" in code_text
    for banned in ("Gen3Env", "eval_suite", "run_playback", "start_job", "subprocess", "make_policy"):
        assert banned not in code_text, banned
