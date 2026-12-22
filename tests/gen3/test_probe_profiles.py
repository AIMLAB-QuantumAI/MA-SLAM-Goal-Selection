"""[Gen.3.10] S6 원인 분리 탐색 링크 조건(``link_profiles.PROBE_PROFILES``). 설계 초안 `20261221_s6_design_draft.md` 10절.

* 두 조건은 기준 조건에서 값 하나만 바꾼다(rate1e4_wide는 원판 반경, sub_ghz_split은 송신 세기).
* 이름은 ``get_profile``과 이름 검사가 알고, 기존 프로필·사다리 목록과 해시는 그대로다.
* rate1e4_wide는 rate1e4와 같은 legacy 규약 덮어쓰기를 쓴다.
"""
from dataclasses import replace

from sim2d_gen3.experiment.levels import LEGACY_PROFILES, check_profile, known_profiles, protocol_overrides
from sim2d_gen3.link_profiles import (LADDER_PROFILES, PROBE_PROFILES, PROBE_SPLIT_TX_DBM, PROBE_WIDE_RANGE_M, PROFILES,
                                      get_profile, profile_hash)


def test_probe_profiles_change_one_field_only():
    wide, base = get_profile("rate1e4_wide"), get_profile("rate1e4")
    assert wide.hard_range_m == PROBE_WIDE_RANGE_M > base.hard_range_m
    assert wide.provenance["legacy_range_m"] == PROBE_WIDE_RANGE_M
    assert replace(wide, name=base.name, provenance=base.provenance, hard_range_m=base.hard_range_m) == base
    assert wide.cs_range_m == 0.0                                          # 채널 공유 없음
    split, sg = get_profile("sub_ghz_split"), get_profile("sub_ghz_lowrate")
    assert split.tx_power_dbm == PROBE_SPLIT_TX_DBM < sg.tx_power_dbm
    assert replace(split, name=sg.name, provenance=sg.provenance, tx_power_dbm=sg.tx_power_dbm) == sg
    assert split.cs_range_m == sg.cs_range_m == 7000.0                     # 16대가 채널을 나눠 쓴다


def test_probe_profiles_are_known_and_distinct():
    for name in PROBE_PROFILES:
        check_profile(name)
        assert name in known_profiles() and name not in PROFILES and name not in LADDER_PROFILES
        assert get_profile(name).name == name
    names = tuple(PROFILES) + LADDER_PROFILES + PROBE_PROFILES
    assert len({profile_hash(get_profile(n)) for n in names}) == len(names)
    assert set(LADDER_PROFILES) == {"rate1e4", "rate1e5", "loss30"}
    assert "rate1e4_wide" in LEGACY_PROFILES and "sub_ghz_split" not in LEGACY_PROFILES
    for proto in ("tcp_like", "e2e_message_arq"):
        assert protocol_overrides("rate1e4_wide", proto) == protocol_overrides("rate1e4", proto)
