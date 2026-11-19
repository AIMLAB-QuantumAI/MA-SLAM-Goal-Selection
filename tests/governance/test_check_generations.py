"""세대 검사기(check_generations.py) 합성 저장소 시험: 규칙마다 통과 예와 위반 예."""
import json

import lib_governance as lg


def rules(rep, sev="error"):
    return sorted({v["rule"] for v in rep["violations"] if v["severity"] == sev})


def files_of(rep, rule):
    return sorted(v["file"] for v in rep["violations"] if v["rule"] == rule)


# ---------------------------------------------------------------------------------------------- 기본 상태
def test_clean_repo_passes(synth):
    rep = synth.check()
    assert rep["ok"], rep["violations"]
    assert rep["info"]["ownership_counts"]["gen1"] == 3


def test_glob_supports_double_star_class_and_braces():
    assert lg.glob_match("a/b/c.py", "a/**/*.py")
    assert lg.glob_match("a/c.py", "a/**/*.py")
    assert lg.glob_match("docs/x/20261118_a.md", "docs/x/2026111[89]_*.md")
    assert not lg.glob_match("docs/x/20261117_a.md", "docs/x/2026111[89]_*.md")
    assert lg.glob_match("n/01_train.ipynb", "n/0{1,2}_train.ipynb")
    assert not lg.glob_match("a/b/c.py", "a/*.py")


# ---------------------------------------------------------------------------------------------- A 소유
def test_A1_unowned_file(synth):
    synth.write("scripts/stray.py", "x = 1\n")
    rep = synth.check(rules="A")
    assert files_of(rep, "A1") == ["scripts/stray.py"]
    assert not rep["ok"]


def test_A_fallback_owner_for_docs(synth):
    synth.write("docs/new/note.md", "새 문서\n")
    rep = synth.check(rules="A")
    assert rep["ok"]


def test_A2_ambiguous_owner(synth):
    reg = synth.registry()
    reg["owners"]["gen3"]["code"].append("scripts/gen2/train_alpha.py")
    synth.set_registry(reg)
    rep = synth.check(rules="A")
    assert files_of(rep, "A2") == ["scripts/gen2/train_alpha.py"]


# ---------------------------------------------------------------------------------------------- B 동결 무결성
def test_B1_frozen_hash_mismatch(synth):
    synth.write("scripts/old_tool.py", "import lib.core\nprint(2)\n")
    rep = synth.check(rules="B")
    assert files_of(rep, "B1") == ["scripts/old_tool.py"]


def test_B_crlf_only_change_is_not_a_change(synth):
    fp = synth.root / "scripts" / "old_tool.py"
    fp.write_bytes(fp.read_bytes().replace(b"\n", b"\r\n"))
    rep = synth.check(rules="B")
    assert rep["ok"], rep["violations"]
    assert lg.normalized_sha256(b"a\r\nb\r\n") == lg.normalized_sha256(b"a\nb\n")
    assert lg.normalized_sha256(b"\0\r\n") != lg.normalized_sha256(b"\0\n")   # 이진 파일은 정규화하지 않는다


def test_B2_frozen_file_deleted_and_B3_new_file(synth):
    (synth.root / "tests" / "test_old_tool.py").unlink()
    reg = synth.registry()
    reg["owners"]["gen1"]["flat_scripts"].append("scripts/old_extra.py")
    synth.set_registry(reg)
    synth.write("scripts/old_extra.py", "x = 1\n")
    rep = synth.check(rules="B")
    assert files_of(rep, "B2") == ["tests/test_old_tool.py"]
    assert files_of(rep, "B3") == ["scripts/old_extra.py"]


def test_B0_missing_manifest_is_warning(synth):
    reg = synth.registry()
    reg["owners"]["gen1"]["frozen_manifest"] = None
    synth.set_registry(reg)
    rep = synth.check(rules="B")
    assert rep["ok"] and "B0" in rules(rep, "warning")


# ---------------------------------------------------------------------------------------------- C 임포트
def test_C1_other_generation_import(synth):
    synth.write("scripts/gen3/train_gamma.py", "from scripts.gen2 import train_alpha\nimport old_tool\n")
    rep = synth.check(rules="C")
    msgs = [v["message"] for v in rep["violations"] if v["rule"] == "C1"]
    assert len(msgs) == 2 and any("gen2" in m for m in msgs) and any("gen1" in m for m in msgs)


def test_C_shared_and_own_imports_pass(synth):
    synth.write("scripts/gen3/train_delta.py", "import lib.core\nfrom scripts.gen3 import train_beta\nimport json\n")
    rep = synth.check(rules="C")
    assert rep["ok"] and not rep["violations"]


def test_C1_in_notebook_code_cell(synth):
    from helpers_gov import code, md, nb
    reg = synth.registry()
    reg["owners"]["gen3"]["notebooks"] = ["notebooks/13_new.ipynb"]
    synth.set_registry(reg)
    synth.write("notebooks/13_new.ipynb", nb([md("# n"), code("%matplotlib inline\nimport old_tool\n")]))
    rep = synth.check(rules="C")
    assert files_of(rep, "C1") == ["notebooks/13_new.ipynb"]


def test_C3_dynamic_import_warns_and_C1_when_literal_points_elsewhere(synth):
    synth.write("scripts/gen3/train_eps.py",
                "import importlib\nname = 'x'\nm = importlib.import_module(name)\nn = importlib.import_module('old_tool')\n"
                "s = __import__('json')\n")
    rep = synth.check(rules="C")
    assert "C3" in rules(rep, "warning")
    assert files_of(rep, "C1") == ["scripts/gen3/train_eps.py"]
    assert len(files_of(rep, "C3")) == 1     # json(표준 라이브러리)은 경고하지 않는다


def test_C2_governance_import_only_whitelisted(synth):
    synth.write("scripts/governance/lib_notebook_guard.py", "x = 1\n")
    synth.write("scripts/governance/check_x.py", "y = 1\n")
    synth.write("scripts/gen3/train_zeta.py",
                "from scripts.governance import lib_notebook_guard\nfrom scripts.governance import check_x\n")
    rep = synth.check(rules="C")
    assert len(files_of(rep, "C2")) == 1 and rep["ok"]


# ---------------------------------------------------------------------------------------------- D 교차 세대
def test_D1_cross_generation_change_staged(synth):
    synth.write("scripts/gen2/train_alpha.py", "import lib.core\nprint(1)\n")
    synth.write("scripts/gen3/train_beta.py", "from lib import core\nprint(1)\n")
    synth.git("add", "-A")
    rep = synth.check(staged=True, rules="D")
    assert sorted(files_of(rep, "D1")) == ["scripts/gen2/train_alpha.py", "scripts/gen3/train_beta.py"]


def test_D_single_generation_plus_shared_docs_passes(synth):
    synth.write("scripts/gen3/train_beta.py", "from lib import core\nprint(1)\n")
    synth.write("docs/readme.md", "문서 갱신\n")
    synth.git("add", "-A")
    assert synth.check(staged=True, rules="D")["ok"]


def test_D_exception_needs_approval(synth):
    synth.write("scripts/gen2/train_alpha.py", "import lib.core\nprint(1)\n")
    synth.write("scripts/gen3/train_beta.py", "from lib import core\nprint(1)\n")
    exc = {"schema": "x", "exceptions": [{"id": "E1", "paths": ["scripts/gen2/**"], "reason": "공통 인터페이스 동시 수정",
                                         "approved_by": "", "approved_on": "", "expires": ""}]}
    synth.write("generations/cross_gen_exceptions.json", json.dumps(exc, ensure_ascii=False))
    synth.git("add", "scripts")
    rep = synth.check(staged=True, rules="D")
    assert "D1" in rules(rep) and "D2" in rules(rep, "warning")
    exc["exceptions"][0].update(approved_by="연구 책임자", approved_on="2026-11-19", expires="2026-12-01")
    synth.write("generations/cross_gen_exceptions.json", json.dumps(exc, ensure_ascii=False))
    assert synth.check(staged=True, rules="D")["ok"]
    exc["exceptions"][0]["expires"] = "2026-11-01"       # 만료되면 효력 없음
    synth.write("generations/cross_gen_exceptions.json", json.dumps(exc, ensure_ascii=False))
    assert not synth.check(staged=True, rules="D")["ok"]


# ---------------------------------------------------------------------------------------------- E, F 동결·봉인 수정
REV = """---
revision: Gen.1.1
generation: gen1
status: approved
reason: 버그 수정
approved_by: 연구 책임자
approved_on: 2026-11-19
files:
  - scripts/old_tool.py
---
본문
"""


def test_E1_frozen_generation_change_without_declaration(synth):
    synth.write("scripts/old_tool.py", "import lib.core\nprint(3)\n")
    rep = synth.check(rules="E")
    assert files_of(rep, "E1") == ["scripts/old_tool.py"]


def test_E_declared_revision_allows_change_and_suppresses_B(synth):
    synth.write("scripts/old_tool.py", "import lib.core\nprint(3)\n")
    synth.write("generations/revisions/Gen.1.1.md", REV)
    rep = synth.check(rules="BE")
    assert rep["ok"], rep["violations"]


def test_E2_declaration_without_approver_does_not_count(synth):
    synth.write("scripts/old_tool.py", "import lib.core\nprint(3)\n")
    synth.write("generations/revisions/Gen.1.1.md", REV.replace("approved_by: 연구 책임자", "approved_by:"))
    rep = synth.check(rules="E")
    assert set(rules(rep)) == {"E1", "E2"}


def test_E_declaration_of_other_generation_does_not_cover(synth):
    synth.write("scripts/old_tool.py", "import lib.core\nprint(3)\n")
    synth.write("generations/revisions/Gen.3.1.md",
                REV.replace("Gen.1.1", "Gen.3.1").replace("generation: gen1", "generation: gen3"))
    assert "E1" in rules(synth.check(rules="E"))


def test_E_template_file_is_ignored(synth):
    synth.write("generations/revisions/_TEMPLATE.md", "---\nrevision: Gen.N.R\n---\n")
    assert synth.check(rules="E")["ok"]


def test_F1_shared_sealed_change_and_declaration(synth):
    synth.write("lib/core.py", "def f():\n    return 2\n")
    rep = synth.check(rules="F")
    assert files_of(rep, "F1") == ["lib/core.py"]
    synth.write("generations/revisions/Gen.3.1.md",
                REV.replace("Gen.1.1", "Gen.3.1").replace("generation: gen1", "generation: gen3")
                .replace("scripts/old_tool.py", "lib/core.py"))
    assert synth.check(rules="F")["ok"]


def test_cli_exit_codes_and_json(synth, capsys):
    import check_generations as cg
    assert cg.main(["--root", str(synth.root), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    synth.write("scripts/stray.py", "x = 1\n")
    assert cg.main(["--root", str(synth.root)]) == 1
    (synth.root / "generations" / "registry.json").write_text("{\"schema\": \"bad\", \"owners\": {}}", encoding="utf-8")
    assert cg.main(["--root", str(synth.root)]) == 2
