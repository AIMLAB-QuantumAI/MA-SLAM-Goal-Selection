"""[Gen.3.7] 무지도 대조군 계약 시험(명세 10절). 작은 실제 환경에서 돈다."""
import numpy as np

from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.transport import ProtocolConfig

SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)


def _env(share):
    return Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=share,
                   protocol=ProtocolConfig("e2e_message_arq", encoding="compact"), **SMALL)


def test_no_map_sends_no_map():
    env = _env("no_map")
    env.reset(seed=3)
    pol = FrontierBaseline("r0_nearest")
    w = env.action_width
    for _ in range(4):
        env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])
    s = env.gen3_summary()
    assert s["transport"].get("app_bytes_generated", 0) == 0 and s["share"]["messages"] == 0
    assert s["share"]["accept"] == {"merged": 0, "rejected": 0, "rejected_bytes": 0, "cap_blocked": 0,
                                    "cap_blocked_bytes": 0, "control_cap_blocked": 0, "control_cap_blocked_bytes": 0}
    for i in range(env.num_agents):            # every robot knows exactly what it sensed itself
        own = {(x, y) for x, y, _ in env._own_log[i]}
        ys, xs = np.nonzero(env.beliefs[i] != env.UNKNOWN)
        assert own == set(zip(xs.tolist(), ys.tolist()))


def test_no_map_keeps_i0():
    a, b = _env("no_map"), _env("all_pairs")
    _, ia = a.reset(seed=5)
    _, ib = b.reset(seed=5)
    assert [m.tolist() for m in a._comm_members] == [m.tolist() for m in b._comm_members]
    assert np.array_equal(a.agent_positions, b.agent_positions)
    assert ia.get("num_components") == ib.get("num_components")
