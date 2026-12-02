"""이름 린터와 노트북 린터 시험: 규칙마다 통과 예와 위반 예."""
import pytest
from helpers_gov import code, md, nb

import lint_names as ln
import lint_notebooks as lnb


# ---------------------------------------------------------------------------------------------- 이름(경로)
def path_rules(synth, *paths):
    lin = ln.NameLinter(synth.root)
    lin.run(list(paths), text=False)
    return sorted((f.rule, f.severity) for f in lin.findings)


def test_P1_P5_script_names(synth):
    assert path_rules(synth, "scripts/gen4/train_frontier.py", "scripts/gen4/cells_benchmark.py",
                      "scripts/gen4/build_mockup.py", "scripts/gen4/lib_link.py", "scripts/gen4/__init__.py") == []
    assert ("P1", "error") in path_rules(synth, "scripts/gen4/frontier_train.py")
    assert ("P5", "error") in path_rules(synth, "scripts/gen4/train_frontier_v2.py")
    assert ("P5", "error") in path_rules(synth, "scripts/gen4/train_frontier_gen3.py")
    assert ("P1", "error") in path_rules(synth, "scripts/gen4/cells_unknown.py")


def test_P2_new_flat_script_forbidden_but_existing_exempt(synth):
    assert ("P2", "error") in path_rules(synth, "scripts/new_flat.py")
    assert path_rules(synth, "scripts/old_tool.py") == []        # HEAD에 있는 평평한 스크립트는 전환 예외


def test_P3_notebook_names(synth):
    assert path_rules(synth, "notebooks/00_setup.ipynb", "notebooks/04_benchmark.ipynb") == []
    assert ("P3", "error") in path_rules(synth, "notebooks/06_train.ipynb")
    assert ("P3", "error") in path_rules(synth, "notebooks/01_benchmark.ipynb")      # 번호와 역할 불일치
    assert path_rules(synth, "notebooks/backup/11_gen2_train.ipynb") == []                   # 전환 예외(기존 노트북)


def test_P4_P6_dirs_and_tests(synth):
    assert ("P4", "warning") in path_rules(synth, "scripts/misc/train_x.py")
    assert path_rules(synth, "scripts/governance/check_x.py") == []
    assert path_rules(synth, "tests/gen4/test_link.py", "tests/gen4/conftest.py") == []
    assert ("P6", "error") in path_rules(synth, "tests/gen4/helper.py")
    assert path_rules(synth, "scripts/gen3/build_notebook_10.py", "tests/gen3/helper.py") == []   # Generation 3 전환 예외(파일 이름 정리 전)


# ---------------------------------------------------------------------------------------------- 이름(문장)
def text_rules(synth, text, path="docs/x.md"):
    lin = ln.NameLinter(synth.root)
    lin.check_text(path, text.encode("utf-8"))
    return sorted({(f.rule, f.severity) for f in lin.findings})


def test_text_rules_pass_examples(synth):
    ok = ("Generation 3의 결과. Gen 3 구어 표기. 개정 Gen.3.0과 Gen.1.0. 코드명 gen2(= Generation 3). "
          "경로 sim2d_gen2, scripts/gen2/eval_suite.py, 클래스 Gen2Env.")
    assert text_rules(synth, ok) == []


def test_T1_T2_forbidden_terms(synth):
    assert ("T1", "error") in text_rules(synth, "g2 실험 결과")
    assert ("T2", "error") in text_rules(synth, "구세대 노트북")
    assert ("T2", "error") in text_rules(synth, "신세대 환경")
    assert text_rules(synth, "구세대 노트북 <!-- lint-names: allow -->") == []


def test_T3_bare_gen2_and_T4_revision_format(synth):
    assert ("T3", "warning") in text_rules(synth, "gen2 환경에서 학습")
    assert ("T3", "warning") not in text_rules(synth, "정책은 gen2:<체크포인트> 접두사로 적는다")
    assert ("T4", "error") in text_rules(synth, "개정 Gen.3 진행")
    assert ("T4", "error") in text_rules(synth, "개정 Gen.03.1 진행")
    assert ("T4", "warning") in text_rules(synth, "Gen3 결과")


def test_text_rules_in_notebook_markdown_only(synth):
    t = nb([md("# 구세대 비교"), code("x = 'g1'  # 코드는 보지 않는다\n")])
    assert text_rules(synth, t, "notebooks/x.ipynb") == [("T2", "error")]


def tagged_md(text, tags):
    return {"cell_type": "markdown", "metadata": {"tags": tags}, "source": text}


def sha16(text):
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def preserved_md(text):
    """lib_legacy_cells.convert_markdown이 다는 태그와 같은 형식: 원문 보존 태그, 소스 해시 태그, 대응 태그."""
    return tagged_md(text, ["legacy_original_text", "legacy_sha:" + sha16(text), "legacy_src:06:3"])


def test_original_text_cells_are_exempt_from_the_sentence_rules_but_the_rest_is_not(synth):
    # Gen.2.1(D8): 동결 원본에서 옮긴 원문 보존 셀(legacy_original_text)은 옛 별칭을 담아도 T1~T4에서 뺀다. 우리가 쓴 안내 문구는 그대로 받는다.
    # Gen.1.2(X10-04): 원문 보존 태그와 함께 현재 셀 소스의 해시 태그(legacy_sha)가 맞아야 한다.
    original = "구세대 01~05와 신세대 06~08, g2 비교, 개정 Gen.3, gen2 환경\n"
    assert text_rules(synth, nb([preserved_md(original)]), "notebooks/x.ipynb") == []
    # 같은 글이 태그 없이 있으면(옛 코드의 동작) 그대로 걸린다: 예외가 태그 하나에만 걸려 있다는 증명
    assert {("T1", "error"), ("T2", "error"), ("T3", "warning"), ("T4", "error")} <= set(text_rules(synth, nb([md(original)]), "notebooks/x.ipynb"))
    assert ("T2", "error") in text_rules(synth, nb([tagged_md(original, ["nbcheck:light"])]), "notebooks/x.ipynb")        # 다른 태그는 면제가 아니다
    mixed = nb([preserved_md(original), md("우리가 쓴 문장에 구세대가 들어 있다.")])
    assert text_rules(synth, mixed, "notebooks/x.ipynb") == [("T2", "error")]                                             # 안내 문구는 계속 검사한다
    assert text_rules(synth, nb([{"cell_type": "markdown", "source": original}]), "notebooks/x.ipynb")                    # metadata 없는 셀도 안전하게 처리


def test_text_exempt_governance_docs(synth):
    synth.write("docs/governance/GLOSSARY.md", "구세대, 신세대, g1\n")
    lin = ln.NameLinter(synth.root)
    lin.run(["docs/governance/GLOSSARY.md"])
    assert lin.findings == []


def test_lint_names_cli_on_changed_files(synth):
    synth.write("scripts/gen3/benchmark_suite.py", "x = 1\n")
    synth.write("docs/note.md", "신세대 결과\n")
    assert ln.main(["--root", str(synth.root)]) == 1
    (synth.root / "docs" / "note.md").write_text("Generation 2 결과\n", encoding="utf-8")
    assert ln.main(["--root", str(synth.root)]) == 0


# ---------------------------------------------------------------------------------------------- 노트북
HEADER = md("# 01. 학습\n\n| 필드 | 값 |\n|---|---|\n| 역할 슬롯 | 01 train |\n| 포함 세대 | Generation 1 (Gen.1.0), "
            "Generation 3 (Gen.3.0) |\n| 입력 | 없음 |\n| 출력 | outputs/gen3/train/ |\n| 선행 노트북 | 00_setup |\n"
            "| 소요 시간 | 1분 |\n")
HEAD3 = "# 이 셀이 하는 일: 시험.\n# 바꿔도 되는 값: 없음.\n# 실행 시간 대략: 1초.\n"
LEGACY_OK = (HEAD3 + "RUN_GEN1_TRAIN = False\nLEGACY_LOCK = True\nLEGACY_CONFIRM = \"\"\nif RUN_GEN1_TRAIN:\n"
             "    require_legacy_unlock(\"Gen.1.0\", LEGACY_LOCK, LEGACY_CONFIRM)\n")
VIEW = code(HEAD3 + "# 저장된 결과 보기\nshow = 1\n")
READ = md("**결과를 읽는 법.** 표를 본다.")


def good_cells():
    return [HEADER,
            md("## 0. 개요"), md("설명"),
            md("## Generation 1 (Gen.1.0): 원본 학습"), code(LEGACY_OK), READ, VIEW, READ,
            md("## Generation 3 (Gen.3.0): 합성 링크 학습"), code(HEAD3 + "START_TRAIN = False\n"), READ, VIEW, READ]


def lint(synth, cells, name="notebooks/01_train.ipynb", kernel="env_2dsimul", only=None):
    lin = lnb.NotebookLinter(synth.root, frozen_gens={1, 2})
    lin.lint(name, nb(cells, kernel), only)
    return sorted({f.rule for f in lin.findings if f.severity == "error"}), lin.findings


def test_notebook_standard_pass(synth):
    errs, f = lint(synth, good_cells())
    assert errs == [], [(x.rule, x.message) for x in f]


def test_N1_N8_name_and_kernel(synth):
    errs, _ = lint(synth, good_cells(), name="notebooks/07_train.ipynb", kernel="python3")
    assert "N1" in errs and "N8" in errs


def test_N2_N3_N4_N5(synth):
    cells = good_cells()
    cells[0] = md("# 제목만")
    cells[1] = md("## 개요")
    cells[4] = code("RUN_GEN1_TRAIN = False\nLEGACY_LOCK = True\nrequire_legacy_unlock('Gen.1.0', LEGACY_LOCK, '')\n")
    del cells[5]
    del cells[6]
    errs, _ = lint(synth, cells)
    assert {"N2", "N3", "N4", "N5"} <= set(errs)


@pytest.mark.parametrize("label", ["**결과 해석**", "**결과 확인**"])
def test_N5_accepts_the_standard_result_labels(synth, label):
    cells = [md(label + "\n- 표를 본다.") if c is READ else c for c in good_cells()]
    errs, f = lint(synth, cells)
    assert errs == [], [(x.rule, x.message) for x in f]
    cells = [md("- 표를 본다.") if c is READ else c for c in good_cells()]
    assert "N5" in lint(synth, cells)[0]                   # 결과 안내가 없으면 여전히 오류


def test_N6_switch_default_true(synth):
    cells = good_cells()
    cells[9] = code(HEAD3 + "START_TRAIN = True\n")
    assert "N6" in lint(synth, cells)[0]


def test_N7_legacy_lock_missing_or_false(synth):
    cells = good_cells()
    cells[4] = code(HEAD3 + "RUN_GEN1_TRAIN = False\nif RUN_GEN1_TRAIN:\n    pass\n")
    assert "N7" in lint(synth, cells)[0]
    cells[4] = code(LEGACY_OK.replace("LEGACY_LOCK = True", "LEGACY_LOCK = False"))
    assert "N7" in lint(synth, cells)[0]
    errs, _ = lint(synth, good_cells())          # 활성 세대(3) 절은 잠금이 필요 없다
    assert "N7" not in errs


def test_N9_outputs_and_N10_saved_view(synth):
    cells = good_cells()
    cells[9] = code(HEAD3 + "START_TRAIN = False\n", outputs=[{"output_type": "stream", "text": "x"}], count=3)
    cells[11] = md("빈 칸")
    errs, _ = lint(synth, cells)
    assert "N9" in errs and "N10" in errs


def test_sealed_original_notebook_reports_but_does_not_block(synth):
    # 동결 세대의 원본 노트북(출력이 저장되어 있고 스위치가 켜져 있어도)은 경고로만 보고하고 훅을 막지 않는다.
    cells = good_cells()
    cells[9] = code(HEAD3 + "START_TRAIN = True\n", outputs=[{"output_type": "stream", "text": "x"}], count=3)
    errs, found = lint(synth, cells, name="notebooks/backup/04_benchmark_models.ipynb")
    assert errs == [], [(x.rule, x.message) for x in found]
    assert any(x.rule == "N9" and x.severity == "warning" for x in found)
    assert any(x.rule == "N6" and x.severity == "warning" for x in found)
    # 같은 내용이 활성 세대 노트북이나 역할 노트북이면 막는다.
    for name in ("notebooks/backup/11_gen2_train.ipynb", "notebooks/01_train.ipynb"):
        errs, _ = lint(synth, cells, name=name, only=lnb.FAST_RULES)
        assert {"N6", "N9"} <= set(errs), name


def test_sealed_original_json_error_still_blocks(synth):
    lin = lnb.NotebookLinter(synth.root, frozen_gens={1, 2})
    lin.lint("notebooks/backup/04_benchmark_models.ipynb", "{ not json")
    assert any(f.rule == "N0" and f.severity == "error" for f in lin.findings)


def test_fast_mode_only_checks_hook_rules(synth):
    cells = good_cells()
    cells[0] = md("# 제목만")
    errs, _ = lint(synth, cells, only=lnb.FAST_RULES)
    assert errs == []


def test_legacy_guard_runtime():
    import lib_notebook_guard as g
    import pytest
    with pytest.raises(g.LegacyLocked):
        g.require_legacy_unlock("Gen.1.0", True, "Gen.1.0 실행 확인")
    with pytest.raises(g.LegacyLocked):
        g.require_legacy_unlock("Gen.1.0", False, "Gen.2.0 실행 확인")
    g.require_legacy_unlock("Gen.1.0", False, " Gen.1.0 실행 확인 ")
    with pytest.raises(ValueError):
        g.confirm_phrase("Gen.1")


def test_old_notebook_names_at_the_top_level_are_name_errors_now(synth):
    # since Gen.1.3, Gen.2.2 and Gen.3.5 only the six role notebooks live in notebooks/; the older ones are in notebooks/backup/
    for old in ("notebooks/04_benchmark_models.ipynb", "notebooks/06_train_external_maps.ipynb", "notebooks/11_gen2_train.ipynb"):
        assert ("P3", "error") in path_rules(synth, old), old
