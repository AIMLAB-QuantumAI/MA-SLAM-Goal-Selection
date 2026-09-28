"""Tests for scripts/run_campaign.py's pure helpers (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md
section 0 hard rule). The actual training + checkpoint-protection flow (run_one) is exercised manually with a tiny
(--total-updates 2) run rather than in the automated suite -- it launches a real train.py subprocess and touches the
live checkpoints/ directory, which this test suite must not do."""
import hashlib
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("run_campaign", ROOT / "scripts" / "run_campaign.py")
run_campaign = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("run_campaign", run_campaign)
_SPEC.loader.exec_module(run_campaign)


def test_train_args_always_leads_with_run_name():
    args = run_campaign._train_args("C0_seed7", {})
    assert args == ["--run-name", "C0_seed7"]


def test_train_args_renders_scalars_and_json_payloads():
    args = run_campaign._train_args("C1", {"seed": 7, "total-updates": 400, "reward-json": {"team_scaling_mode": "inv_n"}})
    assert args[:2] == ["--run-name", "C1"]
    assert "--seed" in args and args[args.index("--seed") + 1] == "7"
    assert "--total-updates" in args and args[args.index("--total-updates") + 1] == "400"
    assert "--reward-json" in args
    payload = args[args.index("--reward-json") + 1]
    assert payload == '{"team_scaling_mode": "inv_n"}'


def test_train_args_bool_true_is_a_bare_flag_and_false_is_omitted():
    args = run_campaign._train_args("C0", {"no-cuda": True, "aux-obs": False})
    assert "--no-cuda" in args
    assert "--aux-obs" not in args


def test_train_args_none_is_omitted():
    args = run_campaign._train_args("C0", {"seed": None})
    assert "--seed" not in args


def test_sha256_matches_hashlib_directly(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"some checkpoint bytes" * 1000)
    assert run_campaign._sha256(p) == hashlib.sha256(p.read_bytes()).hexdigest()


def test_sha256_differs_for_different_content(tmp_path):
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    a.write_bytes(b"one")
    b.write_bytes(b"two")
    assert run_campaign._sha256(a) != run_campaign._sha256(b)
