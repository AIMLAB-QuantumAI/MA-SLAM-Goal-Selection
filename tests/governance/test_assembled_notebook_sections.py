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
