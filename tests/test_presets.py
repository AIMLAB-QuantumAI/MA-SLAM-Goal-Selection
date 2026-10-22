"""sim2d.presets: named configs of docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 9 and the JSON override helper."""
import dataclasses
import json

import numpy as np
import pytest

from env import MultiAgentExplorationEnv, RewardConfig
from sim2d.comm import CommConfig
from sim2d.faults import AgentStatus, FaultConfig
from sim2d.presets import (
    COMM_PRESET_NAMES,
    FAULT_PRESET_NAMES,
    REWARD_PRESET_NAMES,
    apply_overrides,
    comm_preset,
    fault_preset,
    reward_preset,
)


def test_reward_presets():
    assert reward_preset("legacy") == RewardConfig() == RewardConfig.legacy()
    v2 = reward_preset("v2")
    assert v2 == RewardConfig.v2()
    assert (v2.collision_wall_penalty, v2.collision_agent_penalty, v2.social_margin_bonus) == (-1.0, -0.35, 0.02)
    assert (v2.progress_coef, v2.individual_discovery_coef, v2.wall_hit_abort) == (0.02, 0.01, True)
    assert REWARD_PRESET_NAMES == ("legacy", "v2", "v2.1")
    assert reward_preset("legacy") is not reward_preset("legacy")  # a fresh object each time
    a = reward_preset("v2")
    a.progress_coef = 9.0
    assert reward_preset("v2").progress_coef == 0.02


def test_v2_1_differs_from_v2_only_in_the_social_margin_distance():
    v2, v21 = reward_preset("v2"), reward_preset("v2.1")
    assert v21 == RewardConfig.v2_1() == RewardConfig.v2(social_margin_dist=4.0)
    assert dataclasses.replace(v21, social_margin_dist=v2.social_margin_dist) == v2
    assert RewardConfig.v2_1(progress_coef=0.5).progress_coef == 0.5      # overrides are laid on top, as for v2


@pytest.mark.parametrize("offset,v2_bonus,v21_bonus,penalised", [
    ((3, 2), True, False, True),      # 3.6 cells: v2 pays the bonus and charges the near penalty for the same neighbour
    ((4, 2), True, True, False),      # 4.5 cells
    ((6, 3), False, False, False),    # 6.7 cells, outside social_sense_dist: neither term
])
def test_v2_1_separates_the_near_penalty_from_the_margin_bonus(offset, v2_bonus, v21_bonus, penalised):
    from sim2d import kernels

    pos = np.array([[10, 10], [10 + offset[0], 10 + offset[1]]], dtype=np.int32)   # cells, as env.step passes them
    active = np.ones(2, dtype=np.bool_)

    def terms(cfg):   # the two calls env.step makes for these terms
        prox = kernels.pairwise_proximity_penalty(pos, active, 2.0, 4.0, cfg.proximity_penalty_close, cfg.proximity_penalty_near)
        bonus = kernels.social_margin_bonus(pos, active, cfg.social_sense_dist, cfg.social_margin_dist, cfg.social_margin_bonus)
        return prox, bonus

    for cfg, expect_bonus in ((reward_preset("v2"), v2_bonus), (reward_preset("v2.1"), v21_bonus)):
        prox, bonus = terms(cfg)
        assert bool((bonus > 0).all()) is expect_bonus
        assert bool((prox < 0).all()) is penalised
    prox, bonus = terms(reward_preset("v2.1"))
    assert not ((prox < 0) & (bonus > 0)).any()                           # never both for one agent


def test_fault_presets():
    assert fault_preset("none") is None
    assert fault_preset("shutdown_light") == FaultConfig(enabled=True, shutdown_rate=5e-4)
    assert fault_preset("actuator_light") == FaultConfig(enabled=True, actuator_rate=5e-4)
    assert fault_preset("collision") == FaultConfig(enabled=True, collision_breakdown=True)
    mixed = fault_preset("mixed")
    assert mixed == FaultConfig(enabled=True, shutdown_rate=5e-4, actuator_rate=5e-4, collision_breakdown=True,
                                max_failed_fraction=0.25)
    assert FAULT_PRESET_NAMES == ("none", "shutdown_light", "actuator_light", "collision", "mixed")
    for name in FAULT_PRESET_NAMES[1:]:
        assert fault_preset(name).enabled is True
    assert fault_preset("collision").shutdown_rate == 0.0 and fault_preset("shutdown_light").collision_breakdown is False


def test_comm_presets():
    assert comm_preset("ideal") == CommConfig(enabled=False)
    assert comm_preset("mesh") == CommConfig(enabled=True, comm_range=30.0)
    assert COMM_PRESET_NAMES == ("ideal", "mesh")


@pytest.mark.parametrize("fn,names", [(reward_preset, REWARD_PRESET_NAMES), (fault_preset, FAULT_PRESET_NAMES),
                                      (comm_preset, COMM_PRESET_NAMES)])
def test_unknown_names_raise_key_error_listing_the_available_ones(fn, names):
    for bad in ("nope", "", None, 3, ["v2"]):
        with pytest.raises(KeyError) as err:
            fn(bad)
        message = str(err.value)
        assert all(n in message for n in names)
    assert fn(names[0].upper()) is not None or names[0] == "none"  # names are case-insensitive


def test_apply_overrides_replaces_fields_on_a_copy():
    base = reward_preset("legacy")
    out = apply_overrides(base, {"collision_wall_penalty": -1.5, "progress_coef": 1})
    assert out is not base and out.collision_wall_penalty == -1.5 and out.progress_coef == 1.0
    assert isinstance(out.progress_coef, float)  # a JSON integer for a float field
    assert base.collision_wall_penalty == 0.0 and base.progress_coef == 0.0  # the original is untouched
    assert apply_overrides(base, {}) == base and apply_overrides(base, None) == base
    assert apply_overrides(base, {"wall_hit_abort": True}).wall_hit_abort is True
    parsed = json.loads('{"comm_range": 20}')
    comm = apply_overrides(comm_preset("mesh"), parsed)
    assert comm.comm_range == 20.0 and isinstance(comm.comm_range, float) and comm.enabled is True
    other = dataclasses.replace(out, wall_hit_abort=True)
    assert apply_overrides(other, {"wall_hit_abort": False}).wall_hit_abort is False


def test_apply_overrides_names_unknown_keys():
    with pytest.raises(ValueError) as err:
        apply_overrides(reward_preset("v2"), {"collision_wall_penalty": -1.0, "colision_agent": 1, "bogus": 2})
    message = str(err.value)
    assert "colision_agent" in message and "bogus" in message and "collision_wall_penalty" in message.split("valid fields")[1]
    assert "RewardConfig" in message
    with pytest.raises(ValueError, match="comm_rnge"):
        apply_overrides(comm_preset("mesh"), {"comm_rnge": 3})


def test_apply_overrides_fault_schedule_lists_become_tuples():
    base = fault_preset("collision")
    out = apply_overrides(base, json.loads('{"schedule": [[10, 3, "shutdown"], [20, 1, "actuator"]], "shutdown_rate": 0}'))
    assert out.schedule == [(10, 3, AgentStatus.SHUTDOWN), (20, 1, AgentStatus.ACTUATOR_FAILED)]
    assert all(isinstance(entry, tuple) for entry in out.schedule)
    assert out.collision_breakdown is True and out.shutdown_rate == 0.0 and isinstance(out.shutdown_rate, float)
    assert base.schedule == []  # the base config is not touched
    again = apply_overrides(out, {"actuator_rate": 0.01})  # an existing schedule survives an unrelated override
    assert again.schedule == out.schedule and again.schedule is not out.schedule
    with pytest.raises(ValueError):
        apply_overrides(base, {"schedule": [[10, 3]]})
    with pytest.raises(ValueError):
        apply_overrides(base, {"schedule": 5})
    with pytest.raises(ValueError):
        apply_overrides(base, {"shutdown_rate": 2.0})  # the config's own validation still applies


def test_apply_overrides_rejects_non_dataclasses_and_non_mappings():
    with pytest.raises(TypeError):
        apply_overrides({"a": 1}, {"a": 2})
    with pytest.raises(TypeError):
        apply_overrides(RewardConfig, {})
    with pytest.raises(TypeError):
        apply_overrides(reward_preset("legacy"), [("progress_coef", 1.0)])


def test_presets_drive_a_real_environment():
    env = MultiAgentExplorationEnv(
        num_agents=6, reward_config=apply_overrides(reward_preset("v2"), {"collision_wall_penalty": -1.5}),
        fault_config=apply_overrides(fault_preset("mixed"), {"schedule": [[1, 2, "shutdown"]]}),
        comm_config=comm_preset("mesh"),
    )
    assert env.reward_config.collision_wall_penalty == -1.5
    obs, info = env.reset(seed=0)
    rng = np.random.default_rng(0)
    for _ in range(3):
        actions = [int(rng.choice(np.flatnonzero(m))) for m in info["action_mask"]]
        obs, rewards, term, trunc, info = env.step([(a % 50, a // 50) for a in actions])
    assert info["agent_status"][2] == int(AgentStatus.SHUTDOWN) and "comm" in info
    assert np.isfinite(rewards).all()
