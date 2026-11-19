"""C1 for assembled role notebooks: code cells under a '## Generation N (Gen.N.R)' section are owned by that generation.

The role notebooks belong to the assembly owner (imports from generation code are not allowed there), but their
generation sections must call the code of their own generation. A section may import its own generation only,
and the shared cells (overview, environment) may import no generation code.
"""
from helpers_gov import code, md, nb


def assembled(synth, cells):
    reg = synth.registry()
    reg["owners"]["assembly"] = {"kind": "assembly", "counts_as_bucket": False, "import_policy": "cells_only",
                                 "include": ["notebooks/00_setup.ipynb", "scripts/assembly/**"]}
    synth.set_registry(reg)
    synth.write("notebooks/00_setup.ipynb", nb(cells))
    return synth.check(rules="C")


def c1_files(rep):
    return sorted((v["file"], v["message"]) for v in rep["violations"] if v["rule"] == "C1")


SECTION3 = md("## Generation 3 (Gen.3.3): 절")
SECTION2 = md("## Generation 2 (Gen.2.0): 절")


def test_generation_section_may_import_its_own_generation(synth):
    rep = assembled(synth, [md("# 00. 설정"), md("## 0. 개요"), code("import os\n"), SECTION3, code("import train_beta\n")])
    assert c1_files(rep) == [], rep["violations"]


def test_generation_section_may_not_import_another_generation(synth):
    rep = assembled(synth, [md("# 00. 설정"), SECTION3, code("import train_alpha\n")])
    found = c1_files(rep)
    assert len(found) == 1 and found[0][0] == "notebooks/00_setup.ipynb", rep["violations"]


def test_common_section_may_not_import_generation_code(synth):
    rep = assembled(synth, [md("# 00. 설정"), md("## 1. 실행 환경"), code("import train_beta\n"), SECTION3, code("import train_beta\n")])
    found = c1_files(rep)
    assert len(found) == 1 and "셀 2" in found[0][1], rep["violations"]


def test_section_ownership_changes_at_the_next_heading(synth):
    cells = [md("# 00. 설정"), SECTION2, code("import train_alpha\n"), SECTION3, code("import train_beta\n"),
             md("## 9. 마무리"), code("import os\n")]
    assert c1_files(assembled(synth, cells)) == []
    cells[4] = code("import train_alpha\n")           # Generation 3 section now imports Generation 2 code
    assert len(c1_files(assembled(synth, cells))) == 1


FENCED_HEADING = md("설명 예시:\n```\n## Generation 3 (Gen.3.3): 예시일 뿐\n```\n끝")
FENCED_OTHER = md("설명 예시:\n```\n## 예시 제목\n```\n끝")


def test_heading_inside_a_code_fence_does_not_change_the_section(synth):
    # X9-07: a fenced "## Generation 3" line must not turn a shared cell into a Generation 3 cell (that hid the import)
    rep = assembled(synth, [md("# 00. 설정"), md("## 1. 실행 환경"), FENCED_HEADING, code("import train_beta\n")])
    assert len(c1_files(rep)) == 1, rep["violations"]
    # and a fenced "## title" must not end a Generation 3 section (that reported a legitimate import)
    rep = assembled(synth, [md("# 00. 설정"), SECTION3, FENCED_OTHER, code("import train_beta\n")])
    assert c1_files(rep) == [], rep["violations"]


def test_unknown_generation_heading_is_reported_not_a_crash(synth):
    # X9-08: "## Generation 9" is not in the registry; the checker used to die with KeyError
    rep = assembled(synth, [md("# 00. 설정"), md("## Generation 9 (Gen.9.0): 오타"), code("import train_beta\n")])
    c4 = [v for v in rep["violations"] if v["rule"] == "C4" and "Generation 9" in v["message"]]
    assert len(c4) == 1 and len(c1_files(rep)) == 1, rep["violations"]       # its cells are checked as shared cells


def test_shared_cell_may_not_import_a_cells_module_but_the_assembler_may(synth):
    # X9-09: only the assembler script may import cells_*.py; shared cells of a notebook may not
    synth.write("scripts/gen3/cells_setup.py", "def cells():\n    return []\n")
    synth.write("scripts/assembly/build.py", "import cells_setup\n")
    rep = assembled(synth, [md("# 00. 설정"), md("## 1. 실행 환경"), code("import cells_setup\n"), SECTION3, code("import cells_setup\n")])
    files = c1_files(rep)
    assert len(files) == 1 and files[0][0] == "notebooks/00_setup.ipynb" and "공통 절" in files[0][1], rep["violations"]
