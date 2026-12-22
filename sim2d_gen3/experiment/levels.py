"""열화 사다리: 이름 붙은 평가 조건과 통신 규약 일반화 2x2(계약 5절).

각 조건은 (프로필, 규약, 인코딩, 정보 구조) 튜플이다. 프로필 이름은 ``sim2d_gen3.link_profiles``의
``PROFILES``/``get_profile``(``rate1e4``, ``loss30`` 포함)에서, 규약은 ``sim2d_gen3.transport.ProtocolConfig``에서
실제로 존재하는지 대조한다(읽기만 한다).

- 프로필 대조는 ``link_profiles``(numpy만 사용)를 임포트해 모듈을 불러올 때 바로 한다.
- 규약 대조는 ``transport``가 ``sim2d.comm``(numba)을 불러오므로 **지연**한다. ``register_condition``과
  ``verify_levels(deep=True)``가 ``ProtocolConfig``를 실제로 만들어 확인한다. 가벼운 대조는 ``PROTOCOL_NAMES``로 한다.

한계 표기(계약 5.3절): 링크는 표준 모형 기반 합성이며 측정으로 보정되지 않았다.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

PROTOCOL_NAMES = ("e2e_message_arq", "fragment_selective_repeat", "hop_arq_only", "unreliable",
                  "tcp_like", "dds_reliable_like")
ENCODINGS = ("json", "compact")
from sim2d_gen3.share import DEFAULT_SHARE, SHARE_POLICIES   # noqa: E402  (numpy만 불러온다)
INFO_STRUCTURES = ("I0", "I2")
LADDER_ONLY_PROFILES = ("rate1e4", "rate1e5", "loss30")   # get_profile만 아는 이름

#: [F1, X302] legacy 사다리 규약. 원본 ``sim2d.comm.TransportConfig.ack_timeout`` 기본값 10과 연구 설정
#: ``sim2d/iotj_training.py``의 10초에 맞춘다(새 ``ProtocolConfig`` 기본값 2초와 다르다). legacy 프로필
#: (``LEGACY_PROFILES``)을 쓰는 모든 조건에 적용한다. 경로 비용은 기본 'etx'(기대 공기시간)를 유지하며, legacy 링크는
#: 속도·손실이 모든 쌍에서 같으므로 최단 경로 집합은 홉 수 기준과 같다(동점 경로의 선택 순서는 원본 BFS와 다를 수 있다).
#: [Gen.3.10] S6 원인 분리 탐색 조건 중 legacy 원판 모형인 것(``link_profiles.PROBE_PROFILES``). rate1e4와 같은 규약 덮어쓰기를 쓴다.
PROBE_LEGACY_PROFILES = ("rate1e4_wide",)
LEGACY_PROFILES = ("legacy_equivalent",) + LADDER_ONLY_PROFILES + PROBE_LEGACY_PROFILES
LEGACY_PROTOCOL_OVERRIDES: Mapping[str, float] = {"ack_timeout_s": 10.0}
#: Gen.3.6 산업형 기준선은 고정 확인 응답 대기 시간이 없다(tcp_like는 RTO, dds_reliable_like는 하트비트). legacy 프로필의
#: ACK 10초에 맞춰 tcp_like의 초기 RTO와 dds_reliable_like의 하트비트 주기를 10초로 둔다(임의 선택, 근거 미확인).
LEGACY_LIKE_OVERRIDES: Mapping[str, Mapping[str, float]] = {
    "tcp_like": {"tcp_initial_rto_s": 10.0},
    "dds_reliable_like": {"heartbeat_s": 10.0},
}


def protocol_overrides(condition, protocol: Optional[str] = None) -> Dict[str, float]:
    """조건(또는 프로필 이름)에 적용할 ``ProtocolConfig`` 덮어쓰기. legacy 프로필이면 ACK 10초, 아니면 빈 사전.
    ``protocol``(또는 조건의 규약)이 tcp_like나 dds_reliable_like이면 ACK 10초 대신 ``LEGACY_LIKE_OVERRIDES``를 쓴다."""
    profile = condition if isinstance(condition, str) else condition.profile
    if protocol is None and not isinstance(condition, str):
        protocol = condition.protocol
    if profile not in LEGACY_PROFILES:
        return {}
    if protocol in LEGACY_LIKE_OVERRIDES:
        return dict(LEGACY_LIKE_OVERRIDES[protocol])
    return dict(LEGACY_PROTOCOL_OVERRIDES)


#: [Gen.3.6] 조건의 ``protocol_params``에 쓸 수 있는 ``ProtocolConfig`` 필드(규약 상수). 이름, 인코딩, 경로 비용, MTU, 큐 크기는
#: 조건의 다른 필드나 프로필이 정하므로 넣을 수 없다. ``transport.LIKE_FIELDS``와 같은 집합에 e2e류의 확인 응답 시간과 재시도 횟수를 더한 것이다.
PROTOCOL_PARAM_KEYS = ("ack_timeout_s", "max_retries", "tcp_initial_rto_s", "tcp_min_rto_s", "tcp_max_rto_s",
                       "tcp_clock_granularity_s", "tcp_mss_bytes", "tcp_initial_cwnd_mss", "tcp_give_up_s", "durability",
                       "heartbeat_s", "nack_response_delay_s", "history_depth", "lifespan_s", "replay_depth")
#: [Gen.3.7] 규약 상수가 아닌 전송 설정 중 조건에 쓸 수 있는 것(명세 C7, 우선 큐). 기본 'fifo'는 기록에 나타나지 않는다.
TRANSPORT_PARAM_KEYS = ("queue_discipline",)


def normalize_protocol_params(params) -> Tuple[Tuple[str, object], ...]:
    """``protocol_params``(사전 또는 쌍의 나열)를 키 순서로 정렬한 쌍의 튜플로 바꾼다. 모르는 키나 JSON 스칼라가 아닌 값은 오류다.
    없거나 비어 있으면 빈 튜플(기본 조건)이다."""
    if not params:
        return ()
    items = dict(params)
    allowed = PROTOCOL_PARAM_KEYS + TRANSPORT_PARAM_KEYS
    bad = sorted(k for k in items if k not in allowed)
    if bad:
        raise ValueError(f"protocol_params의 알 수 없는 키 {bad}.{_close(bad[0], allowed)}")
    for k, v in items.items():
        if v is not None and not isinstance(v, (bool, int, float, str)):
            raise ValueError(f"protocol_params[{k!r}]는 숫자, 문자열, None만 받는다: {v!r}")
    return tuple(sorted(items.items()))


def protocol_params_key(pairs) -> str:
    """조건 키와 행에서 쓰는 ``protocol_params``의 정규 문자열(키 순서 고정 JSON)."""
    import json
    return "params:" + json.dumps(dict(pairs), sort_keys=True, separators=(",", ":"))


def normalize_share_options(share: str, options) -> Tuple[Tuple[str, object], ...]:
    """[Gen.3.7] 공유 정책 옵션(사전 또는 쌍의 나열)을 정책 옵션 스키마(``share.validate_options``)로 정규화한 정렬 쌍의 튜플.
    없거나 비어 있으면 빈 튜플. 모르는 키, 형이나 범위가 틀린 값은 ``ValueError``."""
    if not options:
        return ()
    from sim2d_gen3.share import check_share, validate_options
    return tuple(sorted(validate_options(check_share(str(share)), dict(options)).items()))


def share_options_key(pairs) -> str:
    """[Gen.3.7] 조건 키에서 쓰는 공유 옵션의 정규 문자열(키 순서 고정 JSON)."""
    import json
    return "share_opts:" + json.dumps(dict(pairs), sort_keys=True, separators=(",", ":"))


def protocol_config(condition, routing: Optional[str] = None):
    """조건이 뜻하는 ``ProtocolConfig``(규약 이름, 인코딩, legacy 덮어쓰기)를 만든다. 하네스·학습기는 규약을
    이름만으로 만들지 말고 이 함수를 쓴다(F1 요청 목록 참고)."""
    from sim2d_gen3.transport import ProtocolConfig
    kw: Dict[str, object] = dict(protocol_overrides(condition))
    kw.update(dict(getattr(condition, "protocol_params", ()) or ()))      # [Gen.3.6] 조건 매개변수가 legacy 덮어쓰기보다 우선한다
    if routing is not None:
        kw["routing"] = routing
    return ProtocolConfig(condition.protocol, encoding=condition.encoding, **kw)


def legacy_protocol_config(name: str = "e2e_message_arq", encoding: str = "json"):
    """legacy 사다리 규약: ``ProtocolConfig(name, encoding=..., ack_timeout_s=10.0)``."""
    from sim2d_gen3.transport import ProtocolConfig
    return ProtocolConfig(name, encoding=encoding, **LEGACY_PROTOCOL_OVERRIDES)

SEEN_SEEN = "seen_seen"
SEEN_UNSEEN_PROTOCOL = "seen_unseen_protocol"
UNSEEN_PROFILE_SEEN_PROTOCOL = "unseen_profile_seen_protocol"
UNSEEN_BOTH = "unseen_both"

#: 2x2 칸 이름과 뜻(계약 5.3절).
GENERALIZATION_GRID: Mapping[str, str] = {
    SEEN_SEEN: "분포 내(학습에 쓴 프로필, 학습에 쓴 규약)",
    SEEN_UNSEEN_PROTOCOL: "규약 일반화(학습에 쓴 프로필, 쓰지 않은 규약)",
    UNSEEN_PROFILE_SEEN_PROTOCOL: "링크 일반화(쓰지 않은 프로필, 학습에 쓴 규약)",
    UNSEEN_BOTH: "둘 다 미본(쓰지 않은 프로필, 쓰지 않은 규약)",
}


@dataclass(frozen=True)
class LinkCondition:
    name: str
    profile: str
    protocol: str
    encoding: str = "json"
    info_structure: str = "I0"
    notes: str = ""
    #: [Gen.3.6] 지도 변화분 공유 정책(``sim2d_gen3.share``). 기본값이면 직렬화, 키, 단위 해시에 나타나지 않는다.
    share: str = DEFAULT_SHARE
    #: [Gen.3.6] 규약 상수 덮어쓰기(``PROTOCOL_PARAM_KEYS``). 기본(비어 있음)이면 직렬화, 키, 단위 해시에 나타나지 않는다.
    #: legacy 프로필의 ``protocol_overrides``와 겹치면 이 값이 이긴다. 내부에는 정렬된 쌍의 튜플로 보관한다.
    protocol_params: Tuple[Tuple[str, object], ...] = ()
    #: [Gen.3.7] 공유 정책 옵션(정책 옵션 스키마 ``share.validate_options``로 정규화한 값, 정렬된 쌍의 튜플). 비어 있으면
    #: 직렬화, 키, 단위 해시에 나타나지 않는다(기존 조건과 단위 키 보존). 기본 공유 정책은 옵션을 받지 않는다.
    share_options: Tuple[Tuple[str, object], ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "protocol_params", normalize_protocol_params(self.protocol_params))
        object.__setattr__(self, "share_options", normalize_share_options(self.share, self.share_options))

    def as_dict(self) -> Dict[str, str]:
        out = {"name": self.name, "profile": self.profile, "protocol": self.protocol, "encoding": self.encoding,
               "info_structure": self.info_structure, "notes": self.notes}
        if self.share != DEFAULT_SHARE:
            out["share"] = self.share
        if self.share_options:
            out["share_options"] = dict(self.share_options)
        if self.protocol_params:
            out["protocol_params"] = dict(self.protocol_params)
        return out

    def key(self) -> Tuple[str, ...]:
        base = (self.profile, self.protocol, self.encoding, self.info_structure)
        key = base if self.share == DEFAULT_SHARE else base + (self.share,)
        if self.share_options:                                   # [Gen.3.7] 옵션이 있을 때만(기존 키 불변)
            key = key + (share_options_key(self.share_options),)
        return key + (protocol_params_key(self.protocol_params),) if self.protocol_params else key


def _close(word: str, choices) -> str:
    near = difflib.get_close_matches(word, list(choices), n=3, cutoff=0.5)
    return f" 가까운 후보: {', '.join(near)}." if near else f" 가능한 값: {', '.join(sorted(choices))}."


def known_profiles() -> Tuple[str, ...]:
    from sim2d_gen3 import link_profiles as lp
    return tuple(lp.PROFILES) + LADDER_ONLY_PROFILES + tuple(lp.PROBE_PROFILES)


def check_profile(name: str) -> None:
    """``get_profile``로 실제로 만들어 본다. 없으면 ValueError."""
    from sim2d_gen3 import link_profiles as lp
    try:
        lp.get_profile(name)
    except KeyError:
        raise ValueError(f"링크 프로필 {name!r}은 sim2d_gen3.link_profiles에 없다.{_close(name, known_profiles())}") from None


def check_protocol(name: str, encoding: str = "json", deep: bool = False) -> None:
    """규약·인코딩 이름 대조. ``deep=True``면 ``ProtocolConfig``를 실제로 만든다(transport 임포트)."""
    if name not in PROTOCOL_NAMES:
        raise ValueError(f"규약 {name!r}은 없다.{_close(name, PROTOCOL_NAMES)}")
    if encoding not in ENCODINGS:
        raise ValueError(f"인코딩 {encoding!r}은 없다.{_close(encoding, ENCODINGS)}")
    if deep:
        from sim2d_gen3.transport import ProtocolConfig
        try:
            ProtocolConfig(name=name, encoding=encoding)
        except ValueError as exc:
            raise ValueError(f"transport.ProtocolConfig가 규약 {name!r}/{encoding!r}을 거부했다: {exc}") from None


def check_share_protocol(share: str, protocol: str, encoding: str) -> None:
    """[Gen.3.7] 공유 정책과 규약·인코딩의 조합 가드(명세 C2). ``_validate``와 평가 하니스의 CLI 경로가 이 함수 하나를 쓴다.

    * 기본 공유 정책이 아니면 ``dds_reliable_like``와 함께 쓸 수 없다([Gen.3.6 감사 A1] 이웃 단위 전파는 종단 확인 응답을
      ``message_state``로 읽는다. TCP형은 e2e와 같은 장부에 남아 허용하지만 DDS형은 확인을 내부 상태로 처리한다).
    * 기준선 정책(``BASELINE_SHARE_POLICIES``)은 지도 메타데이터(``COM3``)를 싣기 때문에 compact 인코딩이 필요하다.
    * [S3] 하이브리드(``hybrid_rah``)는 종단 확인이 있는 규약(``ACKED_PROTOCOLS``)만 받는다(확인이 없으면 장부가 무의미하다).
      국소 부하 비의 메시지 크기와 직접 모드의 1프레임 맞춤이 ``encode_compact``를 전제하므로 compact 인코딩만 받는다
      (S3 명세 4절).
    * [S5] 하이브리드의 하위 클래스인 새 기준선(``kang_fallback``, ``kang_timer``, ``iknap_dist``)도 같은 조건을 미리 검사한다
      (실행 중 ``enqueue``의 거부보다 앞서 계획 단계에서 막는다)."""
    from sim2d_gen3.share import ACKED_PROTOCOLS, BASELINE_SHARE_POLICIES, PROPOSAL_SHARE_POLICIES
    if share != DEFAULT_SHARE and protocol == "dds_reliable_like":
        raise ValueError(f"공유 정책 {share!r}은 규약 {protocol!r}과 함께 쓸 수 없다(검증 범위: e2e_message_arq, fragment_selective_repeat, tcp_like).")
    if share in BASELINE_SHARE_POLICIES and encoding != "compact":
        raise ValueError(f"기준선 공유 정책 {share!r}은 compact 인코딩이 필요하다(지도 메타데이터 COM3, 명세 C5): {encoding!r}")
    if share in PROPOSAL_SHARE_POLICIES:
        if protocol not in ACKED_PROTOCOLS:
            raise ValueError(f"공유 정책 {share!r}은 종단 확인 규약({', '.join(ACKED_PROTOCOLS)})만 쓸 수 있다: {protocol!r}")
        if encoding != "compact":
            raise ValueError(f"공유 정책 {share!r}은 compact 인코딩이 필요하다(S3 명세 4절): {encoding!r}")


def _validate(cond: LinkCondition, deep: bool) -> None:
    check_profile(cond.profile)
    check_protocol(cond.protocol, cond.encoding, deep=deep)
    if cond.info_structure not in INFO_STRUCTURES:
        raise ValueError(f"정보 구조 {cond.info_structure!r}은 없다.{_close(cond.info_structure, INFO_STRUCTURES)}")
    if cond.share not in SHARE_POLICIES:
        raise ValueError(f"공유 정책 {cond.share!r}은 없다.{_close(cond.share, SHARE_POLICIES)}")
    check_share_protocol(cond.share, cond.protocol, cond.encoding)
    if cond.protocol_params and deep:
        protocol_config(cond)        # 값까지 ProtocolConfig가 받아들이는지 확인한다


LEVELS: Dict[str, LinkCondition] = {}


def register_condition(name: str, profile: str, protocol: str, encoding: str = "json", info_structure: str = "I0",
                       notes: str = "", *, replace: bool = False, deep: bool = True,
                       share: str = DEFAULT_SHARE, protocol_params=None, share_options=None) -> LinkCondition:
    """새 평가 조건을 등록한다(노트북용). 같은 이름을 다른 내용으로 다시 쓰려면 ``replace=True``."""
    cond = LinkCondition(name, profile, protocol, encoding, info_structure, notes, share, protocol_params or (),
                         share_options or ())
    _validate(cond, deep=deep)
    old = LEVELS.get(name)
    if old is not None and old.key() != cond.key() and not replace:
        raise ValueError(f"조건 {name!r}은 이미 {old.key()}로 등록되어 있다(replace=True로 덮어쓴다).")
    LEVELS[name] = cond
    return cond


def _register_defaults() -> None:
    reg = register_condition
    reg("nominal", "wifi5_office", "e2e_message_arq", notes="명목 조건", deep=False)
    reg("legacy_rate100", "rate1e4", "e2e_message_arq",
        notes="원본 설정 대비 속도 1/100과 동등한 rate1e4(legacy_equivalent 기반, 20 m 범위 상수 근사). "
              "규약은 protocol_config()로 만들면 ACK 10초", deep=False)
    reg("legacy_rate1e5", "rate1e5", "e2e_message_arq",
        notes="속도 1e5 bit/s 중간 사다리(rate1e4와 같은 legacy_equivalent 기반, 속도만 다름). "
              "규약은 protocol_config()로 만들면 ACK 10초", deep=False)
    reg("legacy_loss30", "loss30", "e2e_message_arq",
        notes="원본 손실 0.3 사다리(legacy_equivalent 기반, 프레임 크기 무관 고정 손실 0.3). "
              "규약은 protocol_config()로 만들면 ACK 10초", deep=False)
    reg("office24", "wifi24_office", "e2e_message_arq", deep=False)
    reg("cluttered", "cluttered_degraded", "e2e_message_arq", deep=False)
    reg("subghz", "sub_ghz_lowrate", "e2e_message_arq", deep=False)
    for proto in PROTOCOL_NAMES:
        reg(f"proto_{proto}", "wifi5_office", proto, notes="규약 변형 x 명목 프로필", deep=False)
    reg("nominal_compact", "wifi5_office", "e2e_message_arq", encoding="compact", notes="인코딩 변형", deep=False)
    # 2x2의 "둘 다 미본" 칸(계약 5.3절 기본 배정에서 평가 전용 프로필 x 평가 전용 규약)
    reg("cluttered_hop_arq_only", "cluttered_degraded", "hop_arq_only", notes="미본 프로필 x 미본 규약", deep=False)
    reg("subghz_unreliable", "sub_ghz_lowrate", "unreliable", notes="미본 프로필 x 미본 규약", deep=False)


_register_defaults()


def get_condition(name: str, custom: Optional[Mapping[str, Mapping]] = None) -> LinkCondition:
    """``custom``(spec.link.custom_conditions)을 먼저, 그다음 ``LEVELS``에서 찾는다."""
    if custom and name in custom:
        c = dict(custom[name])
        cond = LinkCondition(name, c.get("profile", ""), c.get("protocol", ""), c.get("encoding", "json"),
                             c.get("info_structure", "I0"), c.get("notes", ""), c.get("share", DEFAULT_SHARE),
                             c.get("protocol_params") or (), c.get("share_options") or ())
        _validate(cond, deep=False)
        return cond
    if name not in LEVELS:
        choices = list(LEVELS) + list(custom or {})
        raise KeyError(f"평가 조건 {name!r}이 없다.{_close(name, choices)} 새 조건은 register_condition 또는 "
                       f"link.custom_conditions로 추가한다.")
    return LEVELS[name]


def resolve_conditions(link_spec) -> List[LinkCondition]:
    return [get_condition(n, link_spec.custom_conditions) for n in link_spec.eval_conditions]


def verify_levels(deep: bool = True) -> List[str]:
    """등록된 모든 조건을 다시 대조한다. ``deep=True``면 ``ProtocolConfig``가 ``PROTOCOL_NAMES``와 일치하는지도 본다."""
    for cond in LEVELS.values():
        _validate(cond, deep=deep)
    if deep:
        from sim2d_gen3.transport import ProtocolConfig
        try:
            ProtocolConfig(name="__no_such_protocol__")
        except ValueError:
            pass
        else:  # pragma: no cover - transport 계약이 바뀐 경우
            raise ValueError("ProtocolConfig가 없는 규약 이름을 받아들였다. PROTOCOL_NAMES를 다시 대조해야 한다.")
    return sorted(LEVELS)


def _get(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, Mapping) else getattr(obj, key, default)


def training_distribution_of(spec) -> Dict[str, object]:
    """실제 학습 링크 분포(X4a-05 수정, 2026-11-19): 모듈 옵션까지 반영해 정규화한 프로필·규약 집합.

    ``spec``: ``ExperimentSpec``, 사전 spec(``method``와 ``link`` 구획), ``LearnConfig``, 생성된 ``LinkRandomizer``(또는
    ``describe_training_distribution()``이 있는 객체), 조립 결과(``MethodBundle``). 규칙: 학습 분포 모듈 ``link_randomizer``가
    있으면 그 모듈이 에피소드 프로필·규약을 고르므로 ``method.module_options.link_randomizer``의 ``profiles``·``protocols``
    (없으면 ``link.train_profiles``·``link.train_protocols``)를 쓴다. 없으면 코어 기본 분포(``link.train_*``)다."""
    if hasattr(spec, "training_distribution") and not hasattr(spec, "link") and not isinstance(spec, Mapping):
        mods = [m for m in spec.training_distribution if hasattr(m, "describe_training_distribution")
                and "profiles" in m.describe_training_distribution()]
        if not mods:                                      # 조립 결과(MethodBundle)에는 링크 구획이 없다
            raise ValueError("조립 결과에 link_randomizer가 없어 학습 분포를 알 수 없다. spec(또는 LearnConfig)을 준다.")
        spec = mods[0]
    if hasattr(spec, "describe_training_distribution"):
        d = spec.describe_training_distribution()
        return {"profiles": tuple(d["profiles"]), "protocols": tuple(d["protocols"]),
                "encoding": d.get("encoding"), "source": "module"}
    link, method = _get(spec, "link") or {}, _get(spec, "method") or {}
    profiles = tuple(_get(link, "train_profiles") or ())
    protocols = tuple(_get(link, "train_protocols") or ())
    encoding = _get(link, "train_encoding")
    source = "link.train_*"
    if "link_randomizer" in tuple(_get(method, "training_distribution") or ()):
        opts: Dict[str, object] = {}
        for key in ("module_args", "module_options"):
            opts.update(dict((_get(method, key) or {}).get("link_randomizer") or {}))
        profiles = tuple(opts.get("profiles") or profiles)
        protocols = tuple(opts.get("protocols") or protocols)
        encoding = opts.get("encoding") or encoding
        source = "method.module_options.link_randomizer" if opts else "link_randomizer(link.train_*)"
    return {"profiles": profiles, "protocols": protocols, "encoding": encoding, "source": source}


def classify_condition(link_spec, condition, *, distribution=None) -> str:
    """2x2 칸을 자동 도출한다. 기본은 학습 목록(``link.train_profiles``, ``link.train_protocols``).

    (X4a-05) ``link_spec`` 자리에 링크 구획 대신 spec 전체(``method``와 ``link``가 있는 객체·사전)를 주거나 ``distribution``
    (``training_distribution_of``의 결과, ``LinkRandomizer``, 조립 결과)을 주면 모듈 옵션까지 반영한 **실제 학습 분포**로
    분류한다. 링크 구획만 주는 기존 호출의 결과는 그대로다(그 경우 모듈 옵션은 반영되지 않는다)."""
    whole = _get(link_spec, "method") is not None and _get(link_spec, "link") is not None
    link = _get(link_spec, "link") if whole else link_spec
    if distribution is None and whole:
        distribution = link_spec
    if distribution is not None:
        dist = distribution if isinstance(distribution, Mapping) and "profiles" in distribution \
            and "link" not in distribution else training_distribution_of(distribution)
        profiles, protocols = tuple(dist["profiles"]), tuple(dist["protocols"])
    else:
        profiles, protocols = tuple(_get(link, "train_profiles") or ()), tuple(_get(link, "train_protocols") or ())
    custom = _get(link, "custom_conditions")
    cond = condition if isinstance(condition, LinkCondition) else get_condition(condition, custom)
    p_seen = cond.profile in profiles
    q_seen = cond.protocol in protocols
    if p_seen and q_seen:
        return SEEN_SEEN
    if p_seen:
        return SEEN_UNSEEN_PROTOCOL
    if q_seen:
        return UNSEEN_PROFILE_SEEN_PROTOCOL
    return UNSEEN_BOTH


def generalization_grid(link_spec, conditions: Optional[Iterable] = None, *, distribution=None) -> Dict[str, List[str]]:
    """평가 조건을 2x2 칸별로 나눈다. 빈 칸도 키로 남긴다. ``link_spec``에 spec 전체를 주거나 ``distribution``을 주면
    실제 학습 분포로 분류한다(``classify_condition`` 참고)."""
    grid: Dict[str, List[str]] = {k: [] for k in GENERALIZATION_GRID}
    whole = _get(link_spec, "method") is not None and _get(link_spec, "link") is not None
    link = _get(link_spec, "link") if whole else link_spec
    custom = _get(link, "custom_conditions")
    conds = [get_condition(n, custom) for n in _get(link, "eval_conditions")] if conditions is None else [
        c if isinstance(c, LinkCondition) else get_condition(c, custom) for c in conditions]
    for c in conds:
        grid[classify_condition(link_spec, c, distribution=distribution)].append(c.name)
    return grid
