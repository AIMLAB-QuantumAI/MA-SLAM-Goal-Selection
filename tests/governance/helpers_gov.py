"""거버넌스 시험 도우미: 가짜 세대 구조 저장소와 노트북 조립."""
import json
import subprocess
from pathlib import Path

GOV = Path(__file__).resolve().parents[2] / "scripts" / "governance"
REAL_NAMING = GOV.parents[1] / "generations" / "naming.json"


def synth_registry():
    return {
        "schema": "ma_slam_generation_registry_v1",
        "hash_scheme": "lf-normalized-v1",
        "scope": ["scripts/**", "notebooks/**", "tests/**", "docs/**", "lib/**", "generations/**", "*.py"],
        "out_of_scope": ["**/__pycache__/**"],
        "owners": {
            "gen1": {"kind": "generation", "official": "Generation 1", "status": "frozen", "revision": "Gen.1.0",
                     "notebooks": ["notebooks/01_old.ipynb"], "flat_scripts": ["scripts/old_tool.py"],
                     "tests": ["tests/test_old_tool.py"], "results_root": "outputs/gen1", "frozen_manifest": None},
            "gen2": {"kind": "generation", "official": "Generation 2", "status": "active", "revision": "Gen.2.0",
                     "code": ["scripts/gen2/**"], "tests": ["tests/gen2/**"], "results_root": "outputs/gen2"},
            "gen3": {"kind": "generation", "official": "Generation 3", "status": "active", "revision": "Gen.3.0",
                     "code": ["scripts/gen3/**"], "tests": ["tests/gen3/**"], "results_root": "outputs/gen3",
                     "results_legacy_locations": ["outputs/legacy3"]},
            "shared_sealed": {"kind": "shared", "protected": True, "status": "frozen", "code": ["lib/**"],
                              "frozen_manifest": None},
            "shared_docs": {"kind": "shared", "protected": False, "fallback": True, "counts_as_bucket": False,
                            "include": ["docs/**"]},
            "governance": {"kind": "governance", "include": ["generations/**", "scripts/governance/**"],
                           "importable_by_generations": ["scripts/governance/lib_notebook_guard.py"]},
        },
    }


class Synth:
    def __init__(self, root: Path):
        self.root = root

    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=str(self.root), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert r.returncode == 0, r.stderr.decode()
        return r.stdout.decode()

    def write(self, rel, text, binary=False):
        fp = self.root / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        if binary:
            fp.write_bytes(text)
        else:
            fp.write_bytes(text.encode("utf-8"))
        return fp

    def commit(self, msg="chore: Snapshot"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def registry(self):
        return json.loads((self.root / "generations" / "registry.json").read_text(encoding="utf-8"))

    def set_registry(self, data):
        self.write("generations/registry.json", json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    def check(self, staged=False, rules="ABCDEF", today="2026-11-19"):
        import check_generations as cg
        return cg.Checker(self.root, staged=staged, rules=rules, today=today).run()


def nb(cells, kernel="env_2dsimul"):
    return json.dumps({"cells": cells, "metadata": {"kernelspec": {"name": kernel, "display_name": "x"}},
                       "nbformat": 4, "nbformat_minor": 5}, ensure_ascii=False)


def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text}


def code(text, outputs=None, count=None):
    return {"cell_type": "code", "metadata": {}, "source": text, "outputs": outputs or [], "execution_count": count}


