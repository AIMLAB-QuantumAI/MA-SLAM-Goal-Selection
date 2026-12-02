"""[Gen.3.7] 표현 민감도 S-REP-P(명세 13.1절: 제안 묶음에 Shi-R 부호기)와 팔의 표현 대조(감사 A-I2 N5).

* ``RelayVariantPolicy(representation='shi_r')``는 같은 선택과 칸을 ``COM3`` Shi-R(표현 태그 1, 메타 태그 5)로 싣는다. 기본
  'compact'는 기존 경로 그대로다.
* ``arm.check_arm_runtime``은 실제로 실은 지도 표현을 팔의 ``representation``과 대조한다(기준선은 환경의 발행 집행 단계가,
  S-REP-P는 정책이 기록).
"""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env, map_representation_label
from sim2d_gen3.share import make_policy, validate_options
from sim2d_gen3.share_baselines.arm import arm_traits, check_arm_runtime, observed_map_representations
from sim2d_gen3.transport import COM3_REPR_SHI_R, ProtocolConfig

from .baseline_fake import BaselineFake

ROOT = Path(__file__).resolve().parents[2]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
A = [(1, 1), (2, 1), (3, 1), (7, 4)]


def _env(share, options, encoding="compact", seed=1):
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=share, share_options=options,
                  protocol=ProtocolConfig("e2e_message_arq", encoding=encoding), **SMALL)
    env.reset(seed=seed)
    return env


def _steps(env, k):
    pol = FrontierBaseline("r0_nearest")
    w = env.action_width
    for _ in range(k):
        env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])


def _ident(share, options, encoding="compact"):
    return dict(arm_traits(share, options, encoding), share=share)


def _foreign(env, i):
    own = {(int(x), int(y)) for x, y, _ in env._own_log[i]}
    ys, xs = np.nonzero(env.beliefs[i] != env.UNKNOWN)
    return set(zip(xs.tolist(), ys.tolist())) - own


def test_s_rep_p_same_cells_other_bytes():
    """같은 고정 상태에서 S-REP-P와 기본은 같은 칸을 전달하고, S-REP-P만 Shi-R 봉투(메타 태그 5)를 쓴다."""
    got = {}
    for rep in ("compact", "shi_r"):
        f = BaselineFake(2, policy="neighbor_relay_syncb", representation=rep)
        f.links([(0, 1)])
        f.sense(0, A)
        f.open()
        f.tick()
        maps = f.maps_sent()
        got[rep] = (f.known(1), maps[0][1], f.transport._sizes[f.transport._key(maps[0][0])])
    assert got["compact"][0] == got["shi_r"][0] == set(A)
    assert got["compact"][1] == {}
    kw = got["shi_r"][1]
    assert kw["representation"] == COM3_REPR_SHI_R and kw["meta"][0] == 5 and len(kw["meta"]) == 4
    assert got["compact"][2] != got["shi_r"][2]


def test_s_rep_p_real_episode_and_arm_check():
    opts = validate_options("neighbor_relay_syncb", {"representation": "shi_r"})
    env = _env("neighbor_relay_syncb", opts)
    _steps(env, 2)
    seen = observed_map_representations(env)
    assert seen.get("com3:1", 0) > 0 and set(seen) == {"com3:1"}
    assert any(_foreign(env, i) for i in range(env.num_agents))       # 받은 칸이 믿음에 들어간다
    assert env._gen3_share.options["representation"] == "shi_r"
    check_arm_runtime(env, _ident("neighbor_relay_syncb", opts))
    with pytest.raises(RuntimeError, match="map representations"):
        check_arm_runtime(env, _ident("neighbor_relay_syncb", {}))


def test_s_rep_p_needs_compact():
    with pytest.raises(ValueError, match="compact"):
        _env("neighbor_relay_syncb", {"representation": "shi_r"}, encoding="json")
    with pytest.raises(ValueError, match="compact"):
        arm_traits("neighbor_relay_syncb", {"representation": "shi_r"}, "json")
    with pytest.raises(ValueError):
        validate_options("neighbor_relay_syncb", {"representation": "raster_zlib"})


def test_s_rep_p_default_unchanged():
    default = make_policy("neighbor_relay_syncb", 3)
    explicit = make_policy("neighbor_relay_syncb", 3, representation="compact")
    assert default.options == explicit.options and "representation" not in default.options
    assert not hasattr(default, "map_representations")
    assert arm_traits("neighbor_relay_syncb", {"representation": "compact"}, "compact") == \
        arm_traits("neighbor_relay_syncb", {}, "compact") == {"representation": "compact", "direct": False}
    env = _env("neighbor_relay_syncb", {})
    _steps(env, 1)
    assert observed_map_representations(env) == {}                   # 기본 경로는 기록하지 않는다
    check_arm_runtime(env, _ident("neighbor_relay_syncb", {}))


@pytest.mark.parametrize("share,options,steps", [
    ("delta_crdt", {}, 1), ("mocha_pull", {"representation": "raster_zlib"}, 3),
    ("shi_ogm_sync", {"representation": "shi_r", "package_s": 1.0}, 2), ("marble_diff", {}, 2), ("no_map", {}, 1)])
def test_baseline_representations_match_arm(share, options, steps):
    env = _env(share, options, seed=2)
    _steps(env, steps)
    seen = observed_map_representations(env)
    declared = arm_traits(share, validate_options(share, options), "compact")["representation"]
    if share == "no_map":
        assert seen == {} and declared == "none"
    else:
        assert set(seen) == {declared} and sum(seen.values()) > 0
    check_arm_runtime(env, _ident(share, options))
    wrong = "compact" if declared != "compact" else "com3:2"
    if seen:
        with pytest.raises(RuntimeError, match="map representations"):
            check_arm_runtime(env, dict(_ident(share, options), representation=wrong))


def test_map_representation_label():
    assert map_representation_label(None, 0, "json") == "json"
    assert map_representation_label(None, 0, "compact") == "compact"
    assert map_representation_label(b"\x05\x00\x00\x01", 0, "compact") == "compact"
    assert map_representation_label(b"\x05\x00\x00\x01", 1, "compact") == "com3:1"


def test_harness_row_for_s_rep_p(tmp_path):
    spec = importlib.util.spec_from_file_location("rep_p_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    argv = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1", "--agents", "4",
            "--horizon", "3", "--link-profile", "rate1e4", "--encoding", "compact", "--share", "neighbor_relay_syncb",
            "--share-opts", "representation=shi_r", "--out", str(tmp_path / "p.jsonl")]
    row = h.run(h.make_parser().parse_args(argv))[0]
    assert row["share_options"] == {"representation": "shi_r"} and row["arm_identity"]["representation"] == "com3:1"
