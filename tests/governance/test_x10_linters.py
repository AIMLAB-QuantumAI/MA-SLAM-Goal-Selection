"""Gen.1.2 0부: 린터 쪽 감사 X10 결함 수정 시험(X10-01의 N7, X10-04와 X10-05의 이름 린터). 모두 수정 전 코드에서 실패한다."""
import hashlib

from helpers_gov import code, md, nb

import lint_names as ln
import lint_notebooks as lnb

HEADER = md("# 03. 보조\n\n| 필드 | 값 |\n|---|---|\n| 역할 슬롯 | 03 aux |\n| 포함 세대 | Generation 2 (Gen.2.1) |\n| 입력 | 없음 |\n| 출력 | outputs/gen2/ |\n"
            "| 선행 노트북 | 00_setup |\n| 소요 시간 | 1분 |\n")
HEAD3 = "# 이 셀이 하는 일: 시험.\n# 바꿔도 되는 값: 없음.\n# 실행 시간 대략: 1초.\n"
VIEW = code(HEAD3 + "# 저장된 결과 보기\nshow = 1\n")
READ = md("**결과를 읽는 법.** 표를 본다.")
GATE_HEAD = (HEAD3 + "from scripts.governance.lib_notebook_guard import require_legacy_gate, require_legacy_unlock\n"
             "LEGACY_LOCK = True\nLEGACY_LOCK = LEGACY_LOCK and not globals().get(\"GEN2_UNLOCKED\", False)\nrequire_legacy_gate()\n"
             "if globals().get(\"RUN_GEN2_SECTION\", False):\n    require_legacy_unlock(\"Gen.2.1\", LEGACY_LOCK, globals().get(\"GEN2_CONFIRM\", \"\"))\n")
MARK2 = "# ----- 원본 코드 시작: Generation 2 -----"


def sha16(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def tagged_md(text, tags):
    return {"cell_type": "markdown", "metadata": {"tags": tags}, "source": text}


def preserved_md(text):
    return tagged_md(text, ["legacy_original_text", "legacy_sha:" + sha16(text), "legacy_src:06:3"])


def text_rules(synth, cell_list, path="notebooks/x.ipynb"):
    lin = ln.NameLinter(synth.root)
    lin.check_text(path, nb(cell_list).encode("utf-8"))
    return {(f.rule, f.severity) for f in lin.findings}


# ---------------------------------------------------------------------------------------------- X10-04
def test_original_text_exemption_needs_the_matching_source_hash(synth):
    original = "구세대 01~05와 신세대 06~08, g2 비교, 개정 Gen.3, gen2 환경\n"
    assert text_rules(synth, [preserved_md(original)]) == set()                                           # 해시가 맞으면 제외
    assert {"T1", "T2", "T4"} <= {r for r, _ in text_rules(synth, [tagged_md(original, ["legacy_original_text"])])}   # 태그만 붙인 셀은 제외되지 않는다(옛 코드는 제외했다)
    edited = tagged_md(original + "손으로 더한 구세대 문장\n", ["legacy_original_text", "legacy_sha:" + sha16(original), "legacy_src:06:3"])
    assert ("T2", "error") in text_rules(synth, [edited])                                                  # 태그를 단 뒤 고친 셀은 제외되지 않는다
    assert ("T2", "error") in text_rules(synth, [tagged_md(original, ["legacy_original_text", "legacy_sha:" + "0" * 16])])
    twice = tagged_md(original, ["legacy_original_text", "legacy_sha:" + sha16(original), "legacy_sha:" + sha16("다른 글")])
    assert ("T2", "error") in text_rules(synth, [twice])                                                   # 해시 태그가 둘이면 모호하므로 제외하지 않는다
    assert ("T2", "error") in text_rules(synth, [tagged_md(original, ["legacy_sha:" + sha16(original)])])  # 해시 태그만 있고 원문 보존 태그가 없다


def test_hash_tag_is_computed_over_the_joined_source_lines(synth):
    text = "## 구세대 기록\n신세대 결과"
    cell = tagged_md(text, ["legacy_original_text", "legacy_sha:" + sha16(text)])
    cell["source"] = text.splitlines(keepends=True)                                                         # 노트북 파일에는 줄 목록으로 저장된다
    assert text_rules(synth, [cell]) == set()


# ---------------------------------------------------------------------------------------------- X10-05
def test_text_rule_exemption_names_only_the_old_original_notebooks(synth):
    lin = ln.NameLinter(synth.root)
    olds = ["01_train_2d_ippo", "02_analyze_visualize", "03_launch_isaac_mappo", "04_benchmark_models", "05_simul_mockup", "06_train_external_maps",
            "07_benchmark_models", "08_simul_mockup", "09_component_task_environments"]
    assert all(lin.text_exempt(f"notebooks/backup/{n}.ipynb") for n in olds)
    roles = ["00_setup", "01_train", "02_visualize", "03_aux", "04_benchmark", "05_mockup"]
    assert not any(lin.text_exempt(f"notebooks/{n}.ipynb") for n in roles)                                  # 역할 노트북은 면제하지 않는다
    for n in ("04_benchmark", "01_train", "03_aux", "05_mockup"):                                          # 옛 패턴 notebooks/0[1-9]_*.ipynb는 이 넷을 통째로 면제했다
        synth.write(f"notebooks/{n}.ipynb", nb([md("옛 별칭 신세대와 g2 그리고 개정 Gen.3이 들어 있는 우리 문장")]))
        lin = ln.NameLinter(synth.root)
        lin.run([f"notebooks/{n}.ipynb"], text=True)
        assert {"T1", "T2", "T4"} <= {f.rule for f in lin.findings}, n


# ---------------------------------------------------------------------------------------------- X10-01
def gate_cells(cell_source):
    return [HEADER, md("## 0. 개요"), md("## Generation 2 (Gen.2.1): 절"), code(cell_source), READ, VIEW, READ]


def lint(synth, cells, name="notebooks/03_aux.ipynb"):
    lin = lnb.NotebookLinter(synth.root, frozen_gens={1, 2})
    lin.lint(name, nb(cells))
    return sorted({f.rule for f in lin.findings if f.severity == "error"}), lin.findings


def test_N7_gate_cell_needs_the_exact_marker_line(synth):
    errs, found = lint(synth, gate_cells(GATE_HEAD + MARK2 + "\nx = 1\n"))
    assert "N7" not in errs, [(f.rule, f.message) for f in found]
    for drifted in ("#  ----- 원본 코드 시작: Generation 2 -----", "# ----- 원본 코드 시작: Generation 2 ----", "# ---- 원본 코드 시작: Generation 2 -----",
                    MARK2 + " ", "  " + MARK2, "# ----- 원본 코드 시작: Generation -----"):
        errs, found = lint(synth, gate_cells(GATE_HEAD + drifted + "\nx = 1\n"))
        assert "N7" in errs, drifted
    assert "N7" in lint(synth, gate_cells(GATE_HEAD))[0]                                                    # 표지 줄이 아예 없다
    errs, found = lint(synth, gate_cells(GATE_HEAD + MARK2.replace("Generation 2", "Generation 1") + "\nx = 1\n"))
    assert "N7" in errs and any("맞지 않는다" in f.message for f in found)                                   # 표지 줄의 세대와 이 셀의 스위치가 다르다
    assert "N7" not in lint(synth, gate_cells(HEAD3 + "x = 1\n"))[0]                                        # 게이트를 부르지 않는 셀은 이 검사 대상이 아니다


def test_N7_marker_check_also_runs_in_the_fast_hook_path(synth):
    lin = lnb.NotebookLinter(synth.root, frozen_gens={1, 2})
    lin.lint("notebooks/03_aux.ipynb", nb(gate_cells(GATE_HEAD + "#  ----- 원본 코드 시작: Generation 2 -----\nx = 1\n")), only=lnb.FAST_RULES)
    assert any(f.rule == "N7" and f.severity == "error" for f in lin.findings)


def test_N7_marker_error_in_a_sealed_original_stays_a_warning(synth):
    lin = lnb.NotebookLinter(synth.root, frozen_gens={1, 2})
    lin.lint("notebooks/backup/06_train_external_maps.ipynb", nb(gate_cells(GATE_HEAD + "#  ----- 원본 코드 시작: Generation 2 -----\nx = 1\n")))
    assert not any(f.rule == "N7" and f.severity == "error" for f in lin.findings)
    assert any(f.rule == "N7" and f.severity == "warning" for f in lin.findings)
