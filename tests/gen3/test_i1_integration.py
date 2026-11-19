"""I1(2026-11-18): 설정층·학습 코어 통합 보완 시험.

모듈 옵션 경로, 보조 벡터 0 초기화, 모듈 통계, 행동 -> 칸 사상(M1 + M5m), 단계 실행(M2c E1 -> E2), 평가 쪽 spec 반영,
결과 행 메타데이터, 전송 계층 공개 접근자, legacy 규약 ACK, 기준선 변형 등록, 대표 결합 스모크(실제 환경, CPU).
모든 시험은 CPU, 작은 규모(로봇 2~4대, 지도 1~2장, 업데이트 2~3회)다.
"""
from __future__ import annotations

import json
import warnings
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from sim2d_gen3.experiment import ExperimentSpec, module_options_table
from sim2d_gen3.experiment.presets import preset_names
from sim2d_gen3.experiment.spec import HASH_DROP_IF_DEFAULT
from sim2d_gen3.learn import spec_adapter
from sim2d_gen3.learn.assembly import AssemblyError, assemble, build_policy
from sim2d_gen3.learn.evaluate import context_of, needs_teacher_at_inference
from sim2d_gen3.learn.policies import B0Policy, SpatialPolicyV2
from sim2d_gen3.learn.spec_adapter import adapt
from sim2d_gen3.learn.testing import assert_policy_matches_b0, make_collector, random_batch

#: I1 이전(2026-11-18 작업 시작 시점)에 기록한 프리셋 해시. 새 필드의 기본값이 해시를 바꾸지 않아야 한다.
PRE_I1_HASH = {
    "b0_nominal": ("9658c723ee1a4dba700c54d75dd5b5a60b7b5b28203971592a8a57648bd08bd8",
                   "8cd501a8776b171944e2ea2e5f595b0781db13d8e45cdedebfc8e392f508fc2c"),
    "m1_nodes": ("522cb92af4efb2cef45e50cb47bc812265ac2b4c9cd0a8ff8dfb564e64396f3a",
                 "2f2ce94044536379b35c4fb18c38ac6866efdb8068ea9fca845acd59d8e740e0"),
    "m2c_bc_warmstart": ("e4ad5540357ec44cbf91182ccc0521b25965bed2c3e70fa2f59f244a27a7ff77", None),
    "m7a_degradation_training": ("4b88432569d19e75ff42ba89083bf6b6f72e8c08a3587600cb18e911620bb4d7",
                                 "47d94ffed16bc052f9fe8abd0dd4f5a109771afd8747261a0faece37dcace0aa"),
}


def _bundle(spec: ExperimentSpec):
    cfg = adapt(spec, device_probe=False)
    return assemble(cfg.method, context=context_of(cfg), info_structure=cfg.link["info_structure"]), cfg


# ---------------------------------------------------------------------------------------------------- 1. module options
def test_default_hash_unchanged_and_new_fields_dropped():
    for name, (p_hash, l_hash) in PRE_I1_HASH.items():
        spec = ExperimentSpec.preset(name)
        assert spec.spec_sha256() == p_hash, name
        if l_hash is not None:
            assert adapt(spec, device_probe=False).spec_sha256() == l_hash, name
    for name in preset_names():
        payload = ExperimentSpec.preset(name).hash_payload()
        for path in HASH_DROP_IF_DEFAULT:
            head, key = path.split(".")
            assert key not in payload[head], (name, path)
    assert dict(HASH_DROP_IF_DEFAULT) == spec_adapter.HASH_DROP_IF_DEFAULT


def test_dotted_module_options_roundtrip_and_hash():
    base = ExperimentSpec.preset("m1_nodes")
    spec = base.with_(**{"method.module_options.frontier_nodes.max_nodes": 16})   # 새 키도 점 표기로
    assert dict(spec.method.module_options["frontier_nodes"]) == {"max_nodes": 16}
    assert spec.spec_sha256() != base.spec_sha256()
    again = ExperimentSpec.from_json(spec.to_json())
    assert again == spec and again.spec_sha256() == spec.spec_sha256()
    spec2 = spec.with_(**{"method.module_options.frontier_nodes.tile_size": 4})
    assert dict(spec2.method.module_options["frontier_nodes"]) == {"max_nodes": 16, "tile_size": 4}
    with pytest.raises(Exception):
        base.with_(**{"train.ppo.not_a_key": 1})            # 다른 사전 필드의 규칙("이미 있는 키만")은 그대로


def test_module_args_alias_merges_with_options_priority():
    d = ExperimentSpec.preset("m1_nodes").with_(**{"method.module_options.frontier_nodes.max_nodes": 16}).to_dict()
    d["method"]["module_args"] = {"frontier_nodes": {"max_nodes": 12, "tile_size": 4}}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        spec = ExperimentSpec.from_dict(d)
    assert dict(spec.method.module_options["frontier_nodes"]) == {"max_nodes": 16, "tile_size": 4}
    assert any("module_args" in str(w.message) for w in caught)
    cfg = adapt(d, device_probe=False)
    assert cfg.method["module_options"]["frontier_nodes"] == {"max_nodes": 16, "tile_size": 4}
    assert "module_args" not in cfg.method and any("module_args" in w for w in cfg.warnings)


def test_options_reach_module_constructors():
    s = ExperimentSpec.preset("m1_nodes").with_(**{"method.module_options.frontier_nodes.max_nodes": 16,
                                                   "method.module_options.node_attention.n_layers": 1})
    b, cfg = _bundle(s)
    assert b.observation[0].params.max_nodes == 16 and b.codec.params.max_nodes == 16
    pol = build_policy(b, map_width=33, map_height=33, hidden_dim=16, env_aux_dim=46)
    assert pol.n_layers == 1
    assert not cfg.warnings
    s = ExperimentSpec.preset("m2b_residual_logits").with_(**{"method.module_options.residual_logits.prior_scale": 2.5})
    b, _ = _bundle(s)
    assert build_policy(b, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=4).prior_scale == 2.5
    s = ExperimentSpec.preset("m5m_voronoi_mask").with_(**{"method.module_options.voronoi_mask.metric": "euclidean"})
    assert _bundle(s)[0].mask_modifiers[0].metric == "euclidean"
    s = ExperimentSpec.preset("m7a_degradation_training").with_(**{
        "method.module_options.link_randomizer.spread": 0.1,
        "method.module_options.message_dropout.distribution": "uniform"})
    b, _ = _bundle(s)
    assert b.training_distribution[0].spread == 0.1 and b.training_distribution[1].distribution == "uniform"


def test_unknown_option_keys_and_modules_are_clear_errors():
    s = ExperimentSpec.preset("m1_nodes").with_(**{"method.module_options.frontier_nodes.max_nodez": 3})
    with pytest.raises(AssemblyError, match=r"max_nodez.*max_nodes"):
        _bundle(s)
    s = ExperimentSpec.preset("m2b_residual_logits").with_(**{"method.module_options.residual_logits.prior": 1.0})
    with pytest.raises(AssemblyError, match="prior_scale"):
        _bundle(s)
    s = ExperimentSpec.preset("b0_nominal").with_(**{"method.module_options.frontier_nodez.max_nodes": 3})
    assert [f.severity for f in s.validate().all() if f.check_id == "R8"] == ["error"]
    with pytest.raises(AssemblyError, match="frontier_nodez"):
        _bundle(s)
    s = ExperimentSpec.preset("b0_nominal").with_(**{"method.module_options.frontier_nodes.max_nodes": 3})
    assert [f.severity for f in s.validate().all() if f.check_id == "R8"] == ["warning"]   # 켜지 않은 모듈


def test_describe_shows_enabled_module_options():
    s = ExperimentSpec.preset("m1_nodes").with_(**{"method.module_options.frontier_nodes.max_nodes": 16})
    assert "frontier_nodes: max_nodes=16" in s.describe(markdown=True)
    table = module_options_table(s)
    assert "| frontier_nodes | max_nodes | 16 | 예 |" in table
    assert module_options_table(ExperimentSpec.preset("b0_nominal")).startswith("모듈 옵션 없음")


# ---------------------------------------------------------------------------------------------------- 2. extra aux
def test_extra_aux_zero_init_matches_b0_start():
    torch.manual_seed(3)
    pol = SpatialPolicyV2(15, 15, 16, aux_dim=4, extra_aux_dim=6)
    assert pol.extra_aux_embed is not None and not pol.is_plain
    assert assert_policy_matches_b0(pol, seed=3) == 0.0                  # 모듈 aux에 0이 아닌 값을 넣어도 같은 출력
    batch = random_batch(pol, seed=9)
    assert batch["aux"].shape == (4, 10)
    torch.manual_seed(3)
    ref = B0Policy(15, 15, 16, aux_dim=4)
    with torch.no_grad():
        lv, vv = pol(batch)
        lr, vr = ref(dict(batch, aux=batch["aux"][:, :4]))
    assert torch.equal(lv, lr) and torch.equal(vv, vr)
    pol.extra_aux_embed.weight.data.fill_(0.1)                            # 학습되면 영향이 생긴다
    with torch.no_grad():
        assert not torch.equal(pol(batch)[0], lr)


def test_m7b_preset_policy_splits_env_and_module_aux():
    b, _ = _bundle(ExperimentSpec.preset("m7b_link_state_obs"))
    torch.manual_seed(5)
    pol = build_policy(b, map_width=33, map_height=33, hidden_dim=16, env_aux_dim=46)
    assert isinstance(pol, SpatialPolicyV2) and pol.aux_dim == 46 and pol.extra_aux_dim == 6
    assert_policy_matches_b0(pol, seed=5)
    b0, _ = _bundle(ExperimentSpec.preset("b0_nominal"))
    assert type(build_policy(b0, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=4)) is B0Policy


def test_node_policy_extra_aux_zero_init():
    from sim2d_gen3.learn.modules.m1_nodes import NodeAttentionPolicy
    torch.manual_seed(2)
    a = NodeAttentionPolicy(33, 33, 16, aux_dim=4)
    torch.manual_seed(2)
    b = NodeAttentionPolicy(33, 33, 16, aux_dim=4, extra_aux_dim=3)
    g = torch.Generator().manual_seed(0)
    k = 8
    extras = {"frontier_nodes.features": torch.rand((2, k, 9), generator=g),
              "frontier_nodes.cells": torch.randint(0, 33 * 33, (2, k), generator=g),
              "frontier_nodes.exists": torch.ones((2, k), dtype=torch.bool)}
    aux = torch.rand((2, 7), generator=g)
    with torch.no_grad():
        la, va = a({"obs": torch.rand((2, 5, 33, 33)), "extras": extras, "aux": aux[:, :4]})
        lb, vb = b({"obs": torch.rand((2, 5, 33, 33)), "extras": extras, "aux": aux})
    assert torch.equal(la, lb) and torch.equal(va, vb)


# ---------------------------------------------------------------------------------------------------- 3, 4. stats, cells
def test_m1_with_voronoi_mask_partitions_nodes_on_real_env():
    from sim2d_gen3.learn.smoke import smoke_spec
    spec = smoke_spec("m1_nodes", n_robots=4, extra={"method.mask_modifiers": ["voronoi_mask"],
                                                     "method.module_options.voronoi_mask.metric": "euclidean"})
    col, pol, bundle, layout, cfg, fac = make_collector(spec, rollout_steps=4)
    try:
        vm = bundle.mask_modifiers[0]
        decided = 0
        for k in range(3):
            if k == 0:
                col.start_episode()
            else:
                col.collect()
            mask = col.pending["mask"]
            assert mask.shape == (4, bundle.codec.params.max_nodes)
            assert (mask.any(axis=1) | ~col.pending["frontier_nodes.exists"].any(axis=1)).all()   # 최소 한 노드
            kept = vm.last["kept_global"]
            for a in kept:
                for b in kept:
                    if a < b:
                        assert np.intersect1d(kept[a], kept[b]).size == 0     # 대표 칸이 서로소
            decided += vm.last["robot_decisions"]
        assert decided > 0, "the partition never ran (robots never shared a component)"
        assert bundle.codec.action_cells(col._ctx()).shape == (4, bundle.codec.params.max_nodes)
        stats = bundle.observation[0].stats()
        assert stats["robot_states"] > 0 and 0.0 <= stats["clip_robot_frac"] <= 1.0
        assert bundle.observation[0].stats()["robot_states"] == 0.0           # 창 규약: 읽으면 0으로
    finally:
        fac.close()


def test_cell_codec_action_cells_is_identity():
    from sim2d_gen3.learn.modules.b0 import CellCodec
    obs = np.zeros((2, 5, 3, 3), np.float32)
    ctx = SimpleNamespace(obs=obs, env_mask=np.ones((2, 9), bool), mask=None)
    cells = CellCodec().action_cells(ctx)
    assert cells.dtype == np.int64 and (cells == np.arange(9)).all()


def test_module_stats_m2c_and_m7a():
    from sim2d_gen3.learn.modules.m7_degradation import LinkRandomizer, MessageDropout
    from sim2d_gen3.learn.protocols import EpisodeConditions
    lr = LinkRandomizer(profiles=["wifi5_office"], protocols=["e2e_message_arq"], spread=0.1)
    md = MessageDropout(prob=0.2)
    rng = np.random.default_rng(0)
    cond = EpisodeConditions(map_id="m")
    for _ in range(3):
        md.sample(rng, 0, base=lr.sample(rng, 0, base=cond))
    md.on_episode_end({"gen2": {"map_drops": 5}})
    assert lr.stats() == {"episodes": 3.0, "profile.wifi5_office": 3.0, "protocol.e2e_message_arq": 3.0}
    s = md.stats()
    assert s["episodes"] == 3.0 and s["map_drops"] == 5.0 and s["mean_drop_prob"] == pytest.approx(0.2)
    assert lr.stats() == {} and md.stats()["episodes"] == 0.0


# ---------------------------------------------------------------------------------------------------- 6, 12, 13
def test_eval_only_lists_link_fairness_and_m7a():
    from sim2d_gen3.learn.modules.m7_degradation import EVAL_ONLY_PROFILES, LinkRandomizer
    s = ExperimentSpec.preset("m7a_degradation_training")
    assert s.link.eval_only_profiles == () and LinkRandomizer(context={"link": adapt(s, device_probe=False).link}) \
        .eval_only_profiles == EVAL_ONLY_PROFILES                          # 비어 있으면 계획서 5.3절 기본 배정
    leak = s.with_(**{"link.eval_only_profiles": ["wifi24_office"]})
    assert "L6" in leak.validate().ids("error")
    with pytest.raises(ValueError, match="evaluation-only"):
        _bundle(leak)
    ok = s.with_(**{"link.eval_only_profiles": ["cluttered_degraded", "sub_ghz_lowrate"],
                    "link.eval_only_protocols": ["hop_arq_only", "unreliable"]})
    rep = ok.validate()
    assert "L6" not in rep.ids("error") and "L6" in rep.ids("warning")     # legacy 사다리 조건은 어느 목록에도 없다
    assert ok.spec_sha256() != s.spec_sha256()


def test_legacy_conditions_use_ack_10s_in_training_and_evaluation_paths():
    from sim2d_gen3.learn.env_factory import load_eval_suite, protocol_config
    from sim2d_gen3.learn.evaluate import _condition
    from sim2d_gen3.learn.modules.m7_degradation import LinkRandomizer
    from sim2d_gen3.learn.rollout import DefaultTrainingDistribution
    h = load_eval_suite()
    args = SimpleNamespace(encoding="json", routing="etx")
    assert h.make_protocol(args, "e2e_message_arq", "rate1e4").ack_timeout_s == 10.0
    assert h.make_protocol(args, "e2e_message_arq", "wifi5_office").ack_timeout_s == 2.0
    assert h.make_protocol(args, "e2e_message_arq").ack_timeout_s == 2.0
    cfg = adapt(ExperimentSpec.preset("b0_nominal"), device_probe=False)
    for name in ("legacy_rate100", "legacy_loss30"):
        prof, proto, enc = _condition(cfg, name)
        assert protocol_config(proto, enc, profile=prof).ack_timeout_s == 10.0
    prof, proto, enc = _condition(cfg, "nominal")
    assert protocol_config(proto, enc, profile=prof).ack_timeout_s == 2.0
    dist = DefaultTrainingDistribution(["m"], ["loss30", "wifi5_office"], ["e2e_message_arq"], "json")
    seen = {}
    for i in range(20):
        c = dist.sample(np.random.default_rng(i), i)
        seen[c.link_profile] = c.protocol.ack_timeout_s
    assert seen == {"loss30": 10.0, "wifi5_office": 2.0}
    rnd = LinkRandomizer(profiles=["rate1e4"], protocols=["e2e_message_arq"], spread=0.0)
    from sim2d_gen3.learn.protocols import EpisodeConditions
    assert rnd.sample(np.random.default_rng(0), 0, base=EpisodeConditions("m")).protocol.ack_timeout_s == 10.0


def test_r0b_norm_variant_registered_and_preset_valid():
    from sim2d_gen3.experiment import get_module
    e = get_module("r0b_cost_utility_norm")
    assert e.status == "implemented" and not e.learned and e.info_class == "self"
    assert e.factory_kwargs == {"kind": "r0_cost_utility_norm"}
    spec = ExperimentSpec.preset("r0b_cost_utility_norm")
    assert spec.method.kind == "heuristic" and spec.validate().ok
    assert "R0와 같은 목표" in get_module("r0b_cost_utility").description
    from sim2d_gen3.learn.env_factory import load_eval_suite
    assert "r0_cost_utility_norm" in load_eval_suite().POLICIES


def test_transport_and_env_public_accessors():
    from sim2d_gen3.learn.smoke import smoke_spec
    col, pol, bundle, layout, cfg, fac = make_collector(smoke_spec("b0_nominal", n_robots=3), rollout_steps=6)
    try:
        col.collect()
        env = col.env
        tr = env.transport
        assert tr is env._transport
        assert [tr.queued_bytes(i) for i in range(3)] == [int(v) for v in tr._queued_bytes[:3]]
        assert tr.message_count() == len(tr._sizes) and tr.message_keys(0) == list(tr._sizes)
        assert sum(sum(tr.message_outcomes(o)) for o in range(3)) == len(tr._sizes)
        rx = env.last_map_rx_s
        assert rx.shape == (3,) and (rx >= 0).all() and (rx <= env.transport_clock_s).all()
        rx[:] = -1.0
        assert (env.last_map_rx_s >= 0).all()                               # 사본을 돌려준다
        assert env.wire_state is env._gen3_wire_state
    finally:
        fac.close()


# ---------------------------------------------------------------------------------------------------- 5, 7, 10
def test_m2c_two_stages_e2_starts_from_e1_weights(tmp_path):
    from sim2d_gen3.learn import state_io
    from sim2d_gen3.learn.run import run_stages
    from sim2d_gen3.learn.smoke import smoke_spec
    spec = smoke_spec("m2c_bc_warmstart", n_robots=2, updates=2, extra={"train.ppo.lr": 0.0})   # lr 0: E2가 가중치를 바꾸지 않음
    out = run_stages(spec, out_root=str(tmp_path), console=False)
    st = out["status"]
    assert st["state"] == "COMPLETED" and st["stages"]["stage"] == "E2"
    e1 = state_io.load(out["e1"]["status"]["e1_checkpoint"])
    last = state_io.load(st["last_checkpoint"])
    for k, v in e1["model_state_dict"].items():
        assert torch.equal(v, last["model_state_dict"][k]), k
    rows = [json.loads(x) for x in (out["logs_dir"] / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    init = [r for r in rows if r["mode"] == "init"]
    assert len(init) == 1 and init[0]["kind"] == "e1_bc"
    derived = json.loads((out["model_dir"] / "spec.json").read_text(encoding="utf-8"))
    assert derived["train"]["stages"] == ["ppo"] and derived["train"]["init_checkpoint"]
    arm = ExperimentSpec.from_dict({k: v for k, v in spec.items() if k != "learn"}).spec_sha256()
    assert st["stages"]["arm_spec_sha256"] == arm
    assert any(k.startswith("module.bc_aux.") for r in rows if r["mode"] == "train" for k in r)


def test_rows_of_learned_checkpoint_and_baseline_share_meta_keys(tmp_path):
    from sim2d_gen3.learn.env_factory import load_eval_suite
    from sim2d_gen3.learn.smoke import run_smoke
    r = run_smoke("m2a_guidance_channels", tmp_path, n_robots=2, updates=2)
    assert r["completed"] and r["evaluated"], r["error"]
    h = load_eval_suite()
    out = tmp_path / "pair.jsonl"
    h.main(["--split", "val_v2", "--policy", f"r0_nearest,gen2:{r['checkpoint']}", "--seeds", "0", "--max-maps", "1",
            "--agents", "2", "--horizon", "3", "--link-profile", "wifi5_office", "--out", str(out)])
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    base = next(x for x in rows if x["policy"] == "r0_nearest")
    learned = next(x for x in rows if x["policy"].startswith("gen2:"))
    assert set(base) == set(learned) and set(h.ROW_META_KEYS) <= set(base)
    assert base["params"] == 0 and base["info_class"] == "self" and base["spec_sha256"] is None
    assert learned["info_class"] == "heuristic_guided" and learned["needs_teacher_at_inference"] is True
    assert learned["params"] == r["params"] and learned["training_seed"] == 7
    assert learned["env"]["spawn_mode"] == base["env"]["spawn_mode"] == "random"


def test_needs_teacher_rule_from_module_metadata():
    for preset, expect in (("m2a_guidance_channels", True), ("m2b_residual_logits", True),
                           ("m2c_bc_warmstart", False), ("m1_nodes", False), ("m3_privileged_critic", False)):
        b, _ = _bundle(ExperimentSpec.preset(preset).with_(**{"train.stages": ["ppo"]}))
        pol = build_policy(b, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=4)
        assert needs_teacher_at_inference(b, pol)["needs_teacher_at_inference"] is expect, preset


def test_eval_suite_spawn_mode_from_spec_and_mixed_runs_refused(tmp_path):
    from sim2d_gen3.learn.env_factory import load_eval_suite
    from sim2d_gen3.learn.smoke import run_smoke
    r = run_smoke("b0_nominal", tmp_path, n_robots=2, updates=2, extra={"team.spawn_mode": "clustered"})
    assert r["completed"] and r["evaluated"], r["error"]
    h = load_eval_suite()
    ev = [json.loads(x) for x in (tmp_path / "eval" / f"{r['run_name']}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert ev[0]["env"]["spawn_mode"] == "clustered"                      # spec에서 온 배치
    base = ["--split", "val_v2", "--seeds", "0", "--max-maps", "1", "--agents", "2", "--horizon", "2",
            "--link-profile", "wifi5_office", "--dry-run"]
    with pytest.raises(ValueError, match="spawn"):
        h.main(base + ["--policy", f"r0_nearest,gen2:{r['checkpoint']}"])
    h.main(base + ["--policy", f"r0_nearest,gen2:{r['checkpoint']}", "--spawn-mode", "clustered"])


@pytest.mark.parametrize("preset,extra", [
    ("m1_m2a_nodes_guided", None),
    ("combo_m1_m2a_m3", None),
    ("m7b_link_state_obs", None),
    ("m1_nodes", {"method.mask_modifiers": ["voronoi_mask"]}),
])
def test_combination_smoke_trains_and_evaluates(tmp_path, preset, extra):
    """실제 환경 CPU 스모크: 4대, 3업데이트(2번째 업데이트의 선택 평가 뒤에도 학습이 이어진다), 5결정 평가."""
    from sim2d_gen3.learn.smoke import run_smoke
    r = run_smoke(preset, tmp_path, n_robots=4, updates=3, extra=extra)
    assert r["error"] is None and r["completed"] and r["evaluated"], r
    assert r["invalid_goals"] == 0 and r["eval_invalid_goals"] == 0
    if preset != "m7b_link_state_obs":
        assert any(k.startswith("module.frontier_nodes.") for k in r["module_stat_keys"])
    else:
        assert any(k.startswith("module.link_randomizer.") for k in r["module_stat_keys"])
    if extra:
        assert any(k.startswith("module.voronoi_mask.") for k in r["module_stat_keys"])
