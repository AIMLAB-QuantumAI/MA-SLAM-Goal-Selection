"""F2(2026-11-19) X4a-03 회귀 시험: 외부 평가 공급기(factory)의 집합·목적·스위트·동결 기록 검사.

감사 재현(``x4a_probe.py``의 ``factory_bypass``): 학습 지도 공급기 + 요청 ``test_id`` + 동결 기록 없음이 결과 행을 냈다.
에피소드 실행은 가짜로 바꾼다(평가하지 않는다). 보류 집합 지도는 열지 않는다.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import torch

from sim2d_gen3.experiment import get_preset
from sim2d_gen3.learn import evaluate as ev
from sim2d_gen3.learn.assembly import assemble, build_policy
from sim2d_gen3.learn.evaluate import EvaluationSetError, check_eval_factory, context_of
from sim2d_gen3.learn.spec_adapter import adapt

torch.set_num_threads(1)


@pytest.fixture
def b0():
    cfg = adapt(get_preset("b0_nominal"), device_probe=False)
    bundle = assemble(cfg.method, context=context_of(cfg))
    policy = build_policy(bundle, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=0)
    return cfg, bundle, policy


@pytest.fixture
def stub_episode(monkeypatch):
    monkeypatch.setattr(ev, "_run_episode", lambda *a, **k: {})
    monkeypatch.setattr(ev, "make_row", lambda h, **k: {"split": k["split"], "map_id": k["map_id"],
                                                         "unlock": k["unlock"], **(k.get("arm_meta") or {})})


def test_audit_repro_train_factory_for_held_out_split_is_rejected(b0, stub_episode):
    cfg, bundle, policy = b0
    fake_env = SimpleNamespace(gen3_map_metadata={})
    factory = SimpleNamespace(horizon=1, ids=["TRAIN_MAP"], env=lambda _: fake_env, unlock=None,
                              suite=SimpleNamespace(kind="stub"), split="train_v2")
    with pytest.raises((EvaluationSetError, RuntimeError)):
        ev.evaluate_policy(policy, bundle, cfg=cfg, split="test_id", factory=factory, horizon=1, seeds=[0])
    # 집합 이름을 맞춰도(공급기 split=test_id) 동결 기록이 없으면 거부(공급기 유무와 무관한 require_unlock)
    factory.split, factory.purpose = "test_id", "eval"
    factory.suite = SimpleNamespace(kind="stub", root=cfg.suite_dir, split="test_id", ids=["TRAIN_MAP"])
    with pytest.raises(RuntimeError, match="BLOCKED"):
        ev.evaluate_policy(policy, bundle, cfg=cfg, split="test_id", factory=factory, horizon=1, seeds=[0])


def test_select_factory_for_select_set_passes(b0, stub_episode):
    from sim2d_gen3.learn.env_factory import EnvFactory
    cfg, bundle, policy = b0
    factory = EnvFactory(cfg, "val_v2", "select", max_maps=1, horizon=3)
    try:
        factory.env = lambda _m: SimpleNamespace(gen3_map_metadata={})      # 지도를 열지 않는다
        rows = ev.evaluate_policy(policy, bundle, cfg=cfg, split="val_v2", factory=factory, horizon=3, seeds=[0])
    finally:
        factory.close()
    assert len(rows) == 1 and rows[0]["split"] == "val_v2" and rows[0]["unlock"] is None
    assert set(ev.EXTRA_ROW_KEYS) <= set(rows[0])


@pytest.mark.parametrize("change,match", [
    ({"split": "val_v2", "purpose": "train"}, "목적"),
    ({"split": "train_v2"}, "요청 집합"),
    ({"purpose": "select", "split": "val_v2", "_request": "train_v2"}, "요청 집합|select_set"),
])
def test_mismatched_factories_are_rejected(b0, change, match):
    cfg, _bundle, _policy = b0
    request = change.pop("_request", "val_v2")
    base = dict(split="val_v2", purpose="eval", horizon=3, ids=[], unlock=None,
                suite=SimpleNamespace(kind="v2", root=cfg.suite_dir, split=change.get("split", "val_v2"), ids=[]))
    base.update(change)
    with pytest.raises(EvaluationSetError, match=match):
        check_eval_factory(SimpleNamespace(**base), cfg=cfg, split=request, horizon=3)


def test_factory_without_purpose_or_with_other_suite_is_rejected(b0, tmp_path):
    cfg, _b, _p = b0
    with pytest.raises(EvaluationSetError, match="속성"):
        check_eval_factory(SimpleNamespace(split="val_v2", horizon=3, ids=[], suite=SimpleNamespace(root=cfg.suite_dir)),
                           cfg=cfg, split="val_v2", horizon=3)
    other = SimpleNamespace(split="val_v2", purpose="eval", horizon=3, ids=[], unlock=None,
                            suite=SimpleNamespace(root=tmp_path, split="val_v2", ids=[]))
    with pytest.raises(EvaluationSetError, match="스위트"):
        check_eval_factory(other, cfg=cfg, split="val_v2", horizon=3)


def test_already_unlocked_factory_is_revalidated(b0, tmp_path):
    """이미 열린 보류 공급기도 요청 집합과 동결 기록을 다시 검증한다(기록이 바뀌었거나 다른 기록이면 거부)."""
    cfg, _b, _p = b0
    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps({"status": "DRAFT"}), encoding="utf-8")
    fac = SimpleNamespace(split="test_id", purpose="eval", horizon=3, ids=[],
                          suite=SimpleNamespace(root=cfg.suite_dir, split="test_id", ids=[]),
                          unlock={"record": str(draft), "record_sha256": "0" * 64, "protocol_sha256": "0" * 64})
    with pytest.raises(RuntimeError, match="BLOCKED"):
        check_eval_factory(fac, cfg=cfg, split="test_id", horizon=3)
    other = tmp_path / "other.json"
    other.write_text("{}", encoding="utf-8")
    with pytest.raises(EvaluationSetError, match="동결 기록"):
        check_eval_factory(fac, cfg=cfg, split="test_id", horizon=3, unlock_record=str(other))
    # 공급기의 동결 기록이 그 집합을 위한 것이어도 요청 집합이 다르면 거부
    with pytest.raises(EvaluationSetError):
        check_eval_factory(fac, cfg=cfg, split="test_family", horizon=3)
