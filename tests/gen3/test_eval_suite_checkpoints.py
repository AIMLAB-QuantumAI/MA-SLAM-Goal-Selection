"""[Gen.3.7] ``--checkpoints``(명세 C11)를 ``build_plan``에서 검증한다: ``--dry-run``도 잘못된 값을 거부한다(감사 A-I2 N3)."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BASE = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1", "--dry-run"]


def _harness():
    spec = importlib.util.spec_from_file_location("checkpoints_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("bad", ["0", "-3", "25,0", "abc", "2.5"])
def test_dry_run_rejects_bad_checkpoints(bad):
    h = _harness()
    args = h.make_parser().parse_args(BASE + ["--checkpoints", bad])
    with pytest.raises(ValueError, match="--checkpoints"):
        h.build_plan(args)
    with pytest.raises(ValueError, match="--checkpoints"):
        h.run(args)


def test_dry_run_carries_valid_checkpoints():
    h = _harness()
    plan = h.build_plan(h.make_parser().parse_args(BASE + ["--checkpoints", "25,5,25"]))
    assert plan["checkpoints"] == [5, 25] and plan["_checkpoints"] == (5, 25)
    assert h.run(h.make_parser().parse_args(BASE + ["--checkpoints", "25"])) == []
    default = h.build_plan(h.make_parser().parse_args(BASE))
    assert "checkpoints" not in default and default["_checkpoints"] == ()
