"""표준 모형 기반 실제형 합성 링크. 측정으로 보정되지 않았다. 파라미터 시트 3절의 혼합 근거를 따른다.

legacy 동작(원본 ``sim2d.comm`` 대조용)은 프로필 이름 문자열이 아니라 두 명시 필드로 켠다(F1, X302·X3b-04).

* ``hard_range_m``: None이면 없음. 값이 있으면 거리(미터)가 이 값보다 큰 쌍은 속도 0(단절)이다. 원본
  ``comm_graph``의 원판 반경(``dx*dx+dy*dy <= r*r``, 칸)과 같은 규칙을 미터로 적은 것이다.
* ``fixed_frame_loss``: None이면 없음(전송 계층은 기준 길이 ``per_ref_bytes``로 보정한 프레임 오류율을 쓴다).
  값이 있으면 연결된 모든 쌍의 프레임 손실 확률이 프레임 크기와 무관하게 이 값이다. 원본
  ``CommTransport``의 ``loss_probability``(모든 프레임에 같은 확률)와 같은 규칙이다.

이름을 바꾼 사본(``replace(p, name=...)``)이나 ``randomize``한 프로필도 두 필드를 그대로 가지므로 같은 동작을 한다.
``provenance``의 ``legacy_range_m``·``legacy_per_ref``는 설명용 거울 값일 뿐이며, 있으면 필드와 같아야 한다(다르면
생성자가 거부한다. 예전에 provenance를 고쳐 반경을 바꾸던 호출자가 조용히 무시되지 않게 하기 위함).
"""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import math
from typing import Optional
import numpy as np


@dataclass(frozen=True)
class LinkProfile:
    name: str
    provenance: dict
    cell_size_m: float = 0.4
    micro_step_s: float = 1.0
    carrier_ghz: float = 5.18
    bandwidth_mhz: float = 20.0
    tx_power_dbm: float = 15.0
    noise_figure_db: float = 7.0
    pl0_db: float = 46.3
    ref_dist_m: float = 1.0
    exponent: float = 2.0
    wall_loss_db: float = 14.0
    shadow_sigma_db: float = 12.0
    shadow_rho: float = 0.915   # 그늘 상관: 두 끝점 이동 거리 합 1칸당(시트 70·96행). link_model 모듈 설명 참고
    rate_table: tuple = ((12., 6.5e6), (15., 13e6), (17., 19.5e6), (20., 26e6), (24., 39e6), (28., 52e6), (29., 58.5e6), (30., 65e6))
    per_slope_db: float = 1/1.5  # dB width, reciprocal of sheet slope (1/dB)
    per_ref_bytes: int = 1500
    cs_range_m: float = 343.0
    mac_efficiency: float = 0.55
    max_link_retries: int = 7
    backoff_slot_s: float = 9e-6
    hard_range_m: Optional[float] = None       # [F1 추가] 원판 반경 차단(미터), None이면 없음
    fixed_frame_loss: Optional[float] = None   # [F1 추가] 프레임 크기 무관 고정 손실, None이면 길이 보정 PER

    def __post_init__(self):
        for key in ('cell_size_m', 'micro_step_s', 'carrier_ghz', 'bandwidth_mhz',
                    'ref_dist_m', 'per_slope_db', 'per_ref_bytes', 'mac_efficiency'):
            if not math.isfinite(getattr(self, key)) or getattr(self, key) <= 0:
                raise ValueError(key)
        # [F1, X303] 부호 제약이 없는 물리 스칼라도 nan·inf를 거부한다.
        for key in ('tx_power_dbm', 'noise_figure_db', 'pl0_db', 'shadow_rho'):
            if not math.isfinite(getattr(self, key)):
                raise ValueError(key)
        if not 0 <= self.shadow_rho < 1 or self.mac_efficiency > 1:
            raise ValueError('rho or efficiency')
        for key in ('exponent', 'wall_loss_db', 'shadow_sigma_db', 'cs_range_m', 'backoff_slot_s'):
            if not math.isfinite(getattr(self, key)) or getattr(self, key) < 0:
                raise ValueError(key)
        if not isinstance(self.max_link_retries, int) or self.max_link_retries < 0:
            raise ValueError('max_link_retries')
        if not isinstance(self.per_ref_bytes, (int, np.integer)):
            raise ValueError('per_ref_bytes')
        if not self.rate_table or any(not math.isfinite(t) or not math.isfinite(r) or r <= 0
                                      for t, r in self.rate_table):
            raise ValueError('rate_table')
        if any(a[0] >= b[0] or a[1] > b[1] for a, b in zip(self.rate_table, self.rate_table[1:])):
            raise ValueError('rate_table order')
        if self.hard_range_m is not None and (not math.isfinite(self.hard_range_m) or self.hard_range_m < 0):
            raise ValueError('hard_range_m')
        if self.fixed_frame_loss is not None and (not math.isfinite(self.fixed_frame_loss)
                                                  or not 0 <= self.fixed_frame_loss <= 1):
            raise ValueError('fixed_frame_loss')
        prov = self.provenance if isinstance(self.provenance, dict) else {}
        for key, field in (('legacy_range_m', 'hard_range_m'), ('legacy_per_ref', 'fixed_frame_loss')):
            if key in prov and prov[key] != getattr(self, field):
                raise ValueError(f'provenance[{key!r}] is a descriptive mirror of {field}; set the field instead')


def profile_params(profile: LinkProfile) -> dict:
    """동작을 정하는 모든 파라미터(이름·provenance 제외). JSON으로 직렬화 가능한 사전."""
    d = asdict(profile)
    d.pop('name')
    d.pop('provenance')
    d['rate_table'] = [[float(t), float(r)] for t, r in profile.rate_table]
    return d


def profile_hash(profile: LinkProfile) -> str:
    """``profile_params``의 정규 JSON SHA-256(앞 16자리). 이름만 다른 두 프로필은 같은 값이다."""
    blob = json.dumps(profile_params(profile), sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(blob.encode('utf-8')).hexdigest()[:16]


# Values copied from the local parameter sheet, not independently literature-verified here.
# Overall basis stays arbitrary: wall/MAC/CS/backoff/PER choices are not measured.
_BASE = LinkProfile('wifi5_office', {
    'source': 'docs/research/proposal/20261118_link_model_parameter_sheet.md sections 2-3',
    'measured': False, 'value_basis': 'arbitrary',
    'literature_fields_per_sheet': ['exponent', 'shadow_sigma_db', 'bandwidth_mhz', 'rate_table'],
    'arbitrary_fields': ['wall_loss_db', 'noise_figure_db', 'cs_range_m', 'mac_efficiency',
                         'max_link_retries', 'backoff_slot_s', 'per_ref_bytes', 'per_slope_db'],
    'notes': '주파수 차용과 임의 선택 혼합, 1500 바이트 기준, 후퇴 9 us 임의값. '
             'rho는 시트 정의대로 이동 거리 상관이다: 시각이 증가한 update마다 쌍의 상관은 '
             'rho**(두 끝점의 직전 그늘 갱신 이후 변위 합, 칸)이다(F1, X304). 정지하면 그늘이 변하지 않는다.',
    'model_limits': ['시간에 따른 빠른 페이딩 없음', '움직이는 장애물(사람·다른 로봇 몸체)에 의한 그늘 변화 없음',
                     '그늘은 쌍마다 독립이며 공간 상관 지도(위치 기반 그늘장)가 아니다',
                     '전파 지연 없음(원본 TransportConfig.propagation_delay 미지원, 현재 연구 설정은 0)'],
})
_LEGACY = replace(_BASE, name='legacy_equivalent',
                  provenance={**_BASE.provenance, 'legacy_range_m': 20., 'legacy_per_ref': 0.,
                              'legacy_basis': 'sim2d.comm 원판 반경 20 m(0.4 m/칸에서 50칸), 고정 프레임 손실 0, '
                                              '속도 1e6 bit/s 상수 근사. RF 보정 아님'},
                  exponent=0., wall_loss_db=0.,
                  shadow_sigma_db=0., rate_table=((-100., 1e6),), mac_efficiency=1.,
                  max_link_retries=0, cs_range_m=0., hard_range_m=20., fixed_frame_loss=0.)
PROFILES = {
    'wifi5_office': _BASE,
    'wifi24_office': replace(_BASE, name='wifi24_office', carrier_ghz=2.437, pl0_db=39.7,
                            wall_loss_db=10., shadow_sigma_db=10., cs_range_m=730.),
    'sub_ghz_lowrate': replace(_BASE, name='sub_ghz_lowrate', carrier_ghz=.868,
                              bandwidth_mhz=1., tx_power_dbm=10., noise_figure_db=5.,
                              pl0_db=30.8, wall_loss_db=7., shadow_sigma_db=10.,
                              rate_table=((11., .15e6), (14., .30e6)),
                              mac_efficiency=.60, cs_range_m=7000.),
    'cluttered_degraded': replace(_BASE, name='cluttered_degraded', carrier_ghz=2.437,
                                  tx_power_dbm=10., noise_figure_db=10., pl0_db=39.7,
                                  exponent=3., wall_loss_db=18., shadow_sigma_db=12.,
                                  per_slope_db=1., mac_efficiency=.45, cs_range_m=55.),
    # Constant loss-free rate approximation; range is 20 m (50 cells), not RF calibrated.
    'legacy_equivalent': _LEGACY,
}

#: legacy 사다리 이름(``get_profile``만 아는 이름). 이름이 ``profile.name``에 그대로 남는다(F1, X309).
LADDER_PROFILES = ('rate1e4', 'rate1e5', 'loss30')
_LADDER_RATE_BPS = {'rate1e4': 1e4, 'rate1e5': 1e5, 'loss30': 1e6}

#: [Gen.3.10] S6 원인 분리 탐색 조건(``get_profile``만 아는 이름, 설계 초안 10절). 기존 프로필과 사다리는 바꾸지 않는다.
#: 두 조건은 "팀이 나뉘었는가"와 "채널을 나눠 쓰는가"를 따로 움직인다(기존 두 목표 조건에서는 함께 움직인다).
#:
#: * ``rate1e4_wide``: rate1e4와 같고 원판 반경만 넓힌다. 팀이 한 성분이고 채널 공유가 없다(반송파 감지 범위 0).
#: * ``sub_ghz_split``: sub_ghz_lowrate와 같고 송신 세기만 낮춘다. 성분이 나뉘고, 반송파 감지 범위 7 km라 16대가 채널을
#:   나눠 쓴다.
#:
#: 값은 조정 지도(train_v2 b110000~b110002) 시드 0의 보정 탐색에서 골랐다(2026-12-22, 판정 아님). 반경은 격자
#: {20, 25, ..., 50, 60, 80, 120} m 중 세 지도의 모든 결정에서 한 성분이 된 가장 작은 값(35 m는 결정의 78~95%), 송신 세기는
#: 격자 {10, -10, -20, -25, ..., -55} dBm 중 환경이 잰 평균 성분 수가 rate1e4(S5 조정 행 4.39)에 가장 가까운 값(세 지도 평균
#: 4.25, -30 dBm은 약 3)이다.
PROBE_PROFILES = ('rate1e4_wide', 'sub_ghz_split')
PROBE_WIDE_RANGE_M = 40.
PROBE_SPLIT_TX_DBM = -35.


def get_profile(name: str) -> LinkProfile:
    if name in PROBE_PROFILES:
        if name == 'rate1e4_wide':
            p = get_profile('rate1e4')
            return replace(p, name=name, hard_range_m=PROBE_WIDE_RANGE_M,
                           provenance={**p.provenance, 'legacy_range_m': PROBE_WIDE_RANGE_M, 'ladder': name,
                                       'probe': 'S6 cause separation: rate1e4 with a wider disc (one component)'})
        p = get_profile('sub_ghz_lowrate')
        return replace(p, name=name, tx_power_dbm=PROBE_SPLIT_TX_DBM,
                       provenance={**p.provenance,
                                   'probe': 'S6 cause separation: sub_ghz_lowrate with lower transmit power (split)'})
    if name in LADDER_PROFILES:
        p = get_profile('legacy_equivalent')
        loss = .3 if name == 'loss30' else 0.
        return replace(p, name=name, rate_table=((-100., _LADDER_RATE_BPS[name]),),
                       fixed_frame_loss=loss,
                       provenance={**p.provenance, 'legacy_per_ref': loss, 'ladder': name})
    p = PROFILES[name]
    return replace(p, provenance=dict(p.provenance))


def randomize(profile: LinkProfile, rng: np.random.Generator, spread: float = 0.2) -> LinkProfile:
    """지수, 벽 감쇠, 그늘 표준편차, 속도표 배율을 각각 U[1-spread,1+spread]로 곱한다.

    속도표에는 하나의 공통 배율을 써 순서를 보존한다. 나머지 값(``hard_range_m``, ``fixed_frame_loss`` 포함)은 유지한다.
    """
    if not 0 <= spread < 1:
        raise ValueError('spread must be in [0, 1)')
    a, b, c, d = rng.uniform(1-spread, 1+spread, 4)
    return replace(profile, exponent=profile.exponent*a, wall_loss_db=profile.wall_loss_db*b,
                   shadow_sigma_db=profile.shadow_sigma_db*c,
                   rate_table=tuple((t, r*d) for t, r in profile.rate_table),
                   provenance={**profile.provenance, 'randomization_spread': spread})
