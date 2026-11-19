# 1단계 모듈형 실험 틀 계획서 (계약 문서, 2026-11-18, 의장)

- 상태: **초안(작업자 계약)**. 사용자 지시(2026-11-18 22:30경): "로봇 수, 시험 코스, 공정한 비교 조건, 통신 설계와 제약을 변수로 두어 실험을 설계하고, 이전에 확인한 논문들의 핵심 아이디어를 하나씩 적용하며, 모든 변수를 모듈형으로 만들어 노트북에서 구성을 바꿀 수 있게 하라. 학습·모델별 시뮬레이션·모델별 벤치마크는 노트북에서 진행한다. TMC를 목표로 문제 정의가 타당하고 성능 기여가 분명해야 한다. 결정이 필요한 것은 권장안으로 진행."
- 상위 문서: `problem_definition.md`(v2, M1~M8, 게이트 G0~G2, 기준선 R0~R3), `method_landscape_20261118.md`, `stage0_gen2_plan_20261118.md`(0단계 계약, 링크 모형·지도 스위트·기준선·환경 통합). 이 문서는 그 위에 **실험 설정층, 방법 모듈, 학습기, 노트북**을 얹는다.
- 이 문서의 모든 성능 가설은 가설이다. 이 틀은 가설을 **공정하게 시험하는 장치**이며 어느 방법도 이긴다고 가정하지 않는다.

## 1. 채택한 권장안 (사용자가 바꿀 수 있음, 바꾸면 이 표만 고치면 됨)

| 항목 | 채택 | 근거 |
|---|---|---|
| 궁극 목표 | 경로 A(학습 정책 개선). 경로 B 요소(M4~M8)는 2물결로 구현 | 사용자 지시 |
| 주 팀 크기 | N=16, 규모 확인 N in {8, 32}. 팀 크기는 설정 변수이며 노트북에서 바꾼다 | 기존 대부분 결과가 16대, 스위트 지도가 16대 프로필 |
| 시험 코스 | `scale_suite_v2_20261118`: 학습 train_v2 300, 선택 val_v2 30, 시험 test_id 100, test_family 60, test_external 32(보조) | 0단계 E 산출물 |
| 통신 | 합성 링크(프로필 5종 + 무작위화) x 규약 4종, 정보 구조 I0(이웃·의도 즉시 공유 유지)로 시작 | 0단계 AB, I2는 2물결 |
| 통신 규약 일반화 | 학습에 쓴 프로필·규약과 **보지 않은** 프로필·규약을 2x2로 나눠 평가(5.3절) | 사용자 지시 |
| 기준선 | B0(현 학습 정책), R0(최근접 frontier), R0b(비용-효용), R1(로컬 창 점수), R2(거리 이득), R3(분할), R1+AB(규칙 A·B). 모두 같은 하네스 | 문제 정의 1.6절 |
| 학습 시드 | arm당 5개(사전 지정), 필요하면 확장 | 문제 정의 3단계 |
| 학습 예산 | 환경 결정 수(`total_decisions`)로 정의. 모든 arm 같음. 실제 값은 스모크로 처리량을 잰 뒤 `pilot`, `full` 프리셋에 기록 | 처리량 미측정 |
| 평가 | 지도별 D95(상한 1,200 결정에서 검열), 제한 평균(RMST), 성공률, 90%·99% 시점, 겹침, 이동 거리, 통신 요약. 짝 단위 층화 부트스트랩 | 문제 정의 1.4절 |
| 성능 목표 | P-min 10%, P-robust 15%는 **제안값**으로 `ExperimentSpec.targets`에 기록만 하고 R0/R2 재측정 뒤 동결 | 문제 정의 6절 |
| 노트북 | 새 번호 10~13. 기존 01~09는 수정하지 않는다 | 구세대·신세대 보존 |
| 학습 실행 | 사용자가 노트북 시작 셀을 실행(독립 프로세스), 에이전트는 학습·평가를 돌리지 않음(CPU 스모크 제외) | 기존 운영 규칙 |

## 2. 실험 설정층: `ExperimentSpec` (노트북에서 바꾸는 변수)

위치: `sim2d_gen2/experiment/`. 모든 값은 JSON으로 저장·복원되고 해시(`spec_sha256`)를 갖는다. 노트북은 프리셋을 불러 **점 표기 덮어쓰기**(`spec.with_(**{"team.n_robots": 32})`)로 변경한다.

| 구획 | 필드(예) | 설명 |
|---|---|---|
| `team` | `n_robots`, `spawn_mode`, `sensor_range_m`, `comm_range_cells` 등 환경 쪽 로봇 변수 | 로봇 수와 배치 |
| `course` | `suite_dir`, `train_set`, `select_set`, `eval_sets`, `families`, `max_maps`, `map_seed_policy` | 시험 코스. 보류 집합(`test_*`)은 동결 기록 없이는 평가 목록에 넣을 수 없음 |
| `link` | `train_profiles`(이름 목록 또는 무작위화 분포), `train_protocols`, `eval_conditions`(이름 붙은 열화 수준 목록), `info_structure`(I0/I2), `degradation_matched_training`(참거짓) | 통신 설계와 제약. 열화 사다리는 `levels.py`에 이름으로 정의 |
| `method` | `name`, `observation`(모듈 이름 목록), `policy`, `critic`, `losses`, `mask_modifiers`, `training_distribution`, `coordination`, `decoder` | 방법 모듈 조립(3절) |
| `fairness` | `contract`(F1~F12 중 켜는 항목과 허용 오차) | 4절. 위반은 `validate()`가 오류 또는 경고로 보고 |
| `train` | `total_decisions`, `seeds`, `ppo`(학습률 등), `eval_interval`, `selection_rule`(검증 집합에서만), `device` | 학습 |
| `eval` | `horizon`, `seeds_per_map`, `decoder`, `bootstrap`(반복 수, 시드, 층) | 평가 |
| `targets` | 성능 목표(P-min, P-robust)와 판정 규칙의 이름 | 기록용, 동결 전 사용 금지 표시 |
| `provenance` | 생성 시각, 프로젝트 커밋, 환경 버전, 지도 스위트 해시, 링크 프로필 해시 | 재현성 |

필수 기능: `ExperimentSpec.preset(name)`, `.with_(**dotted)`, `.validate()`(오류/경고 목록), `.to_json()`/`.from_json()`, `.matrix(factors)`(요인별 곱 또는 지정 목록으로 arm 목록 생성), `.run_name()`(`run_naming.py`로만 이름 생성, 직접 만들지 않음), `.describe()`(쉬운 한국어 표).

## 3. 방법 모듈 목록 (논문 핵심 아이디어 하나당 모듈 하나)

원칙: 한 모듈은 한 아이디어만 바꾼다. 결합은 조립으로 한다. 모든 모듈은 **끄면 B0와 같다**(동치 시험). 정보 등급: `self`(자기 관측만), `heuristic_guided`(R1 같은 비학습 계획기의 출력을 입력·사전·감독으로 받음), `train_privileged`(학습 때만 정답 정보 사용, 실행 때는 없음).

| ID | 논문 핵심 아이디어(검증된 카드 기준) | 슬롯 | 구현 | 정보 등급 | 물결 |
|---|---|---|---|---|---|
| B0 | 현재 정책(원시 칸 약 251개, CNN, IPPO) | 전체 | 봉인된 `model.py`를 감싼 래퍼, 같은 손실 | self | 2 |
| M1 | 후보를 frontier 군집 노드(최대 K개, 기본 32)로 구조화하고 어텐션·포인터로 선택(ARiADNE, Cao 2024, HEADER, Kool 2019, Cai 2024, Ye 2022의 frontier 표본) | observation+policy+codec | 후보 생성기, 노드 특징(군집 크기, 경로 거리, utility, 방문 여부), `NodeAttentionPolicy`, 노드→목표 칸 코덱 | self | 2 |
| M2a | 비학습 계획기가 고른 목표와 경로를 **이진 채널**로 입력(HEADER의 전역 기준 경로 특징) | observation | R1 선택·경로 복원 후 2채널 추가, 5+2채널 공간 정책 | heuristic_guided | 2 |
| M2b | 휴리스틱 로짓에 **0 초기화 잔차**를 더함(Silver 2018의 이산 변형, 원문은 연속 행동) | policy | `ResidualLogitPolicy`(사전 = R1 선택 원핫 x 세기, 잔차 0 초기화) | heuristic_guided | 2 |
| M2c | R1 행동 복제로 초기화하고 감쇠하는 보조 손실을 PPO에 더함, DAgger식 누적(Rajeswaran 2018, Ross 2011, Tolstaya 2021) | loss | `BCAuxLoss`(감쇠 일정), R1 교사 데이터 수집기, 복제 전용 학습 모드(E1) | heuristic_guided | 2 |
| M3 | 특권 critic: 학습 때만 critic에 정답 지도 채널(Cao 2024, HEADER) | critic | actor와 critic 인코더 분리, 정답 지도는 rollout·PPO 재계산·bootstrap에 전달, **실행 actor가 정답을 보지 않는다는 검증** | train_privileged | 2 |
| M7a | 열화 강건 학습 1: 학습 중 링크 프로필·규약·손실을 무작위화, 지도 메시지 드롭(Kim 2019, Chen 2020, LAUREL) | training_distribution | `LinkRandomizer`(에피소드마다 `randomize`로 프로필 표본), 드롭 확률 | self | 2 |
| M7b | 열화 강건 학습 2: 링크 상태(연결 이웃 수, 평균 속도, 큐 길이, ACK 비율)와 지도 정보 나이를 관측 벡터로 추가(LAUREL, Chen 2020) | observation | `LinkStateFeatures`(보조 벡터 `aux`) | self | 2 |
| M5m | 영역 분할로 후보를 서로소로 제한(RACER, Hu 2020): 각 로봇의 목표 후보를 자기 분할 영역으로 한정 | mask_modifier | `VoronoiMask`(어느 정책에도 붙는 마스크 수정기), 학습 불필요 기준선은 R3(0단계) | self | 2 |
| M4 | 같은 성분 안 로봇-후보 일대일 배정, 규칙 A·B 대체(Ye 2022, Cai 2024) | coordination | 1차: 정책 점수 행렬 위 헝가리안 배정(`AssignmentCoordinator`), 2차(후속): 학습 친화도+Sinkhorn | self | 3 |
| M6 | 의도·지도 교환 설계: 정보 나이, 변화분 우선순위 큐, 최근 의도 반복 전송(Otte 2020, Chen 2020, Xue 2026, Zhang 2020) | comms | 정보 구조 I2(이웃·의도도 패킷)와 `PriorityTransport` | self | 3 |
| M8 | 손실 후 재동기화(버전 벡터류, 카드 근거 없음) | comms | 재동기화 메시지 | self | 3 |
| R0, R0b, R1, R2, R3 | 비학습 기준선 | policy(비학습) | 0단계 `baselines.py`, R1은 `scripts/posttraining_frontier.py` 규칙 그대로 | self | 0 |

**귀속 주의(문제 정의 3.1절 재확인).** `heuristic_guided` arm(M2a, M2b, M2c)이 R1에 가까워지는 것은 안내 신호의 이득일 수 있다. 결과표는 정보 등급별로 구분해 보고하고, `self` 등급 arm(M1, M3, M7)의 이득과 섞지 않는다.

**HEADER 절제의 시사.** 행동 복제만(E1), 보상 형성만으로는 개선이 없었다는 보고가 있다. 그래서 M2c는 복제 단계(E1)와 PPO 미세조정 단계(E2)의 D95를 따로 기록하고, 결합 arm(M1+M2a+M3 등)을 요인 설계에 포함한다.

**arm 행렬(1단계 기본, 문제 정의 4절 S1-0~S1-8과 일치).** S1-0 B0, S1-1 M2c의 E1(복제만), S1-2 M2a, S1-3 M2b, S1-4 M3, S1-5 M1(+M2a), S1-6 결합(M1+M2a+M3), S1-7 학습량 5배, S1-8 학습 지도 수, 그리고 통신 쪽 S1-9 M7a(B0에 열화 무작위 학습), S1-10 M7b, S1-11 B0에 M7a를 준 **열화 일치 기준선**(공정성 F8). 행렬은 노트북에서 요인 목록을 골라 `matrix()`로 만든다.

## 4. 공정한 비교 계약 (F1~F12, 설정 검증기가 점검)

| ID | 조건 | 위반 시 |
|---|---|---|
| F1 | 모든 arm이 같은 학습 지도 집합·같은 학습 시드 목록을 쓴다. (2026-11-19 F2 보완) 집합 이름뿐 아니라 해석된 지도 스위트 **내용**(카탈로그·번들 해시, 집합별 지도 id와 파일 해시)이 같아야 한다 | 오류 |
| F2 | 학습 예산은 환경 **결정 수**로 같다(업데이트 수가 아니라). arm의 연산량·메모리·시간은 별도 기록. (2026-11-19 F2 보완) 비교 값은 **올림 뒤 실제 사용 결정 수**이며 기본 예산 방식 `train.budget_accounting="total_including_bc"`에서는 BC 단계(M2c E1의 교사 롤아웃과 DAgger) 결정 수를 포함한 총합이다. 계산은 `experiment/budget.py`의 `effective_decisions`를 학습기와 공유한다 | 오류(S1-7 학습량 요인과 복제만 하는 `bc_only` arm은 의도적 예외, 표시. `ppo_only` 방식은 경고) |
| F3 | 평가 지도·평가 시드·지평·링크 조건·규약이 arm 사이에 같고, 같은 (지도, 배치, 링크) 시드를 짝으로 쓴다. (2026-11-19 F2 보완) 평가 지도 스위트 내용과 해석된 조건 정의도 같아야 한다(`experiment/manifest.py`) | 오류 |
| F4 | 평가 디코더(argmax 또는 고정 온도 표집)를 arm마다 사전 지정하고 같은 종류끼리만 비교, 다르면 표에 표시 | 경고 |
| F5 | 정보 등급(self / heuristic_guided / train_privileged)을 모든 결과표에 병기 | 오류 |
| F6 | 용량 기록: 학습 가능 파라미터 수, 결정당 추론 시간, 결정당 호출한 비학습 계획기 비용. 파라미터 수가 B0와 2배 넘게 다르면 경고(새 구조 비교 전 용량 맞추기) | 경고 |
| F7 | 하이퍼파라미터 조정 노력 같음: 모든 arm이 같은 소규모 격자 또는 같은 고정 기본값 | 경고 |
| F8 | 열화 강건 학습(M7)을 주는 arm이 있으면 **비교 기준선에도 같은 열화 학습**을 준 arm이 있어야 한다 | 오류 |
| F9 | 비학습 기준선 R0~R3, R1+AB는 같은 하네스·같은 링크·같은 규약·같은 지평에서 평가된다 | 오류 |
| F10 | 보류 집합(`test_*`)은 사전등록 동결 기록(`FROZEN`) 없이 평가하지 않는다. 선택·조기 종료는 검증 집합에서만 | 오류 |
| F11 | 모델 선택 규칙(최고 체크포인트)은 학습 전에 정하고 검증 집합 한 곳에서만 쓴다. 사후 선택 금지 | 오류 |
| F12 | 통계: 지도별 짝 비, 학습 시드와 지도를 층으로 한 부트스트랩, 검열 비율과 RMST, 개선 확률을 함께 보고. 점추정만 보고 금지 | 경고 |

## 5. 열화 사다리와 통신 규약 일반화

### 5.1 `levels.py`: 이름 붙은 평가 조건
- 명목: `nominal`(wifi5_office, e2e_message_arq), `legacy_rate100`(원본 설정 대비 속도 1/100과 동등한 `rate1e4`), `legacy_loss30`(`loss30`), `office24`(wifi24_office), `cluttered`(cluttered_degraded), `subghz`(sub_ghz_lowrate).
- 규약 변형: `e2e_message_arq`, `fragment_selective_repeat`, `hop_arq_only`, `unreliable`, 인코딩 `json`/`compact`.
- 각 조건은 (프로필, 규약, 인코딩, 정보 구조)의 튜플이며 노트북에서 새 조건을 이름과 함께 추가할 수 있다.

### 5.2 학습 분포(M7a)
무작위화는 프로필 이름 집합에서 고른 뒤 `randomize(profile, rng, spread)`를 적용한다. 학습 분포에 포함된 프로필·규약은 `link.train_*`에 명시하고 평가 목록의 "본 조건 / 미본 조건" 표지의 근거가 된다.

### 5.3 일반화 2x2
| | 학습에 쓴 규약 | 학습에 쓰지 않은 규약 |
|---|---|---|
| **학습에 쓴 프로필** | 분포 내 | 규약 일반화 |
| **학습에 쓰지 않은 프로필** | 링크 일반화 | 둘 다 |

기본 배정(권장안, 변경 가능): 학습 프로필 {wifi5_office, wifi24_office}와 그 무작위화, 학습 규약 {e2e_message_arq, fragment_selective_repeat}. 평가에서만 쓰는 프로필 {cluttered_degraded, sub_ghz_lowrate}, 규약 {hop_arq_only, unreliable}. 이 배정은 **학습 전에 동결**하고 결과를 본 뒤 바꾸지 않는다.

**한계 표기(필수).** 링크는 표준 모형 기반 합성이며 측정으로 보정되지 않았다. "실제와 비슷하게 설계한 합성 링크"로만 서술하고 실측 일반화를 주장하지 않는다.

## 6. 학습기 계약 (`sim2d_gen2/learn/`)

봉인된 `train.py`, `model.py`는 수정하지 않는다. 학습기는 새로 만들되 재사용 가능한 부분(`PPOConfig` 값, GAE 식, PPO 갱신 식)은 **같은 수식을 같은 결과로** 재현한다.

### 6.1 모듈 프로토콜 (`learn/protocols.py`, 작업 T가 소유, 다른 작업자는 이 이름으로 맞춘다)
```python
@dataclass
class StepContext:            # 매 결정 시점에 환경이 만든 것
    env: Gen2Env; obs: np.ndarray   # [A,5,H,W]
    mask: np.ndarray                # bool [A,1089]
    aux: np.ndarray | None; info: dict; rng: np.random.Generator

class ObservationModule:      # 입력 확장
    name: str; info_class: str      # "self" | "heuristic_guided" | "train_privileged"
    extra_channels: int = 0; extra_aux_dim: int = 0
    def build(self, ctx: StepContext) -> dict[str, np.ndarray]   # 버퍼에 저장할 배열들(키는 모듈 이름 접두)
class PolicyModule(nn.Module):    # (obs[B,5+k,H,W], mask, aux, extras) -> logits[B, n_actions], value[B]
    n_actions: int
    def forward(self, batch: dict[str, Tensor]) -> tuple[Tensor, Tensor]
class ActionCodec:            # 정책 행동 번호 <-> 환경 목표 칸
    def decode(self, actions: np.ndarray, ctx: StepContext) -> np.ndarray   # int64 [A] 평면 칸 번호
    def n_actions(self, ctx) -> int; def mask(self, ctx) -> np.ndarray      # bool [A, n_actions]
class LossModule:             # 보조 손실
    def __call__(self, model, batch: dict[str, Tensor], step: int) -> tuple[Tensor, dict[str, float]]
class MaskModifier:           # 행동 마스크 수정(분할 등)
    def __call__(self, mask: np.ndarray, ctx: StepContext) -> np.ndarray
class TrainingDistribution:   # 에피소드 조건 표본(링크, 규약, 지도)
    def sample(self, rng, episode_index: int) -> EpisodeConditions
```
- 모든 모듈은 `MethodBundle`로 조립된다. 모듈 이름은 레지스트리(`experiment/registry.py`)에 `이름 -> "패키지.모듈:클래스"` 문자열로 올라가고 **지연 임포트**한다(실험 설정층은 모듈 구현에 의존하지 않는다).
- **동치 시험:** 어떤 모듈 조합이든 "아무것도 켜지 않으면" B0 래퍼와 같은 로짓·값을 낸다(같은 시드, 같은 입력). B0 래퍼는 봉인된 `MARLActorCriticMasked`와 파라미터 이름·형상·초기화가 같다.
- **PPO 동치 시험:** 같은 배치에서 gen2 `ppo_update`가 봉인된 `train.ppo_update`와 같은 손실·기울기 단계를 낸다(허용 오차 명시).

### 6.2 학습기 기능
- `train_gen2(spec) -> run_dir`: 환경 `Gen2Env`(작업 C), 지도 스위트 로더, 모듈 조립, 롤아웃 버퍼(모듈 배열을 담는 사전형), GAE, PPO, 보조 손실, 특권 critic 입력 경로, 에피소드 조건 표본(링크·규약·지도), 검증 집합에서만 선택, 체크포인트에 `spec.json`과 모듈 상태 저장.
- 로그: 기존 `train.log` 형식과 호환되는 줄(`Train | Upd ...`, `Eval | Upd ...`)과 구조화 `metrics.jsonl`, 결정당 처리량(초), 파라미터 수, 결정당 추론 시간.
- 실행기: `python -m sim2d_gen2.learn.run --spec <spec.json>`(독립 프로세스용). 중간 저장과 재개, 같은 `run_name`의 중복 시작 방지(잠금 파일).
- 평가기: `evaluate_policy(spec, checkpoint, condition, split, ...)`가 **하네스와 같은 결과 행 형식**을 낸다(`scripts/gen2/eval_suite.py` 호환). 학습된 정책과 비학습 기준선이 같은 평가 경로를 지난다.
- 장치: 기본 GPU가 있으면 사용, 없으면 CPU. 다른 프로젝트 GPU 학습과 병렬 금지(노트북 시작 셀에 GPU 점유 확인).

## 7. 노트북 계약 (새 번호, 기존 01~09 무수정)

공통 규칙: 모든 실행 스위치(`RUN_TRAIN`, `RUN_EVAL`, `RUN_PLAYBACK`)의 기본값은 False, 저장된 결과가 있으면 재실행 대신 그것을 읽어 출력(캐시 우선), 학습은 독립 프로세스 시작 셀 + 상태 추종 셀(기존 06 노트북 방식을 읽고 따른다). **에이전트는 `.ipynb` 파일을 실행하지 않고 출력을 저장하지 않는다.** 점검은 (1) 노트북 JSON 유효성, (2) 모든 코드 셀 정적 컴파일, (3) 가벼운 읽기 전용 셀의 **소스를 추출해 별도 스크래치 프로세스에서 실행하는 점검 도구**(실행 스위치는 모두 False, matplotlib Agg, 학습·에피소드 실행 셀 제외, 결과를 노트북에 쓰지 않음)로 한다.

| 번호 | 파일 | 내용 |
|---|---|---|
| 10 | `10_gen2_experiment_design.ipynb` | 변수 선택(팀, 코스, 링크·규약, 방법 조립, 공정성 계약), `validate()` 결과표, arm 행렬 생성과 저장, 지도·링크·규약 미리보기(통계표, 지도 갤러리, 거리-속도 곡선, 규약 비교 시나리오), 사전등록 초안 내보내기(동결은 사용자) |
| 11 | `11_gen2_train.ipynb` | arm별 학습 시작 셀과 감시 셀, 처리량·곡선, 중단·재개, 지도 갤러리 없이 로그 중심 |
| 12 | `12_gen2_simulate.ipynb` | arm(모델)별 에피소드 재생(GIF, 경로·링크 연결선·정보 보유 지도), 같은 (지도, 배치, 링크) 시드에서 arm끼리 나란히 비교 |
| 13 | `13_gen2_benchmark.ipynb` | arm별 벤치마크 표와 짝 비교(비, 차이, 층화 부트스트랩 구간, 개선 확률), 열화 사다리와 2x2 일반화, 정보 등급별 구분, 용량표, 성공 판정은 사전등록 규칙에 따른 자동 표(동결 전에는 "미동결" 표시) |

## 8. 작업 물결

| 물결 | 작업 | 담당(제안) | 선행 |
|---|---|---|---|
| 0 | 기준선·링크·전송·지도(완료), 환경 통합 C, 1물결 감사 X3 | 진행 중 | |
| 2a | **P** 실험 설정층, **T** 학습기 코어와 B0·PPO 동치, **N0** 노트북 10(설정) | Claude opus x3 | C 완료 (P는 즉시 가능) |
| 2b | **L1** M1(노드·어텐션), **L2** M2a·M2b·M2c, **L3** M3·M7a·M7b·M5m | Claude opus x3 | T의 프로토콜·학습기 |
| 2c | **N1** 노트북 11~13, 통합 시험(모든 모듈 조립 스모크), 독립 감사 X4(Codex) | | 2b |
| 3 | M4(배정), M6+I2(의도 패킷화, 우선순위 큐), M8(재동기화) | 2물결 감사와 사용자 결정 뒤 | 1단계 결과 방향 |

동시에 도는 작업자는 3개 이하(커밋 한도 점검: 사용 중 약 72/85 GB, 작업자당 약 1.3 GB).

## 9. 금지와 주의

- 봉인 소스 수정 금지(`env.py`, `train.py`, `model.py`, `episode_runtime.py`, `sim2d/*`, `controllers/`, `planners/`, `safety/`, 기존 `scripts/*`, 기존 노트북 01~09). 새 코드는 `sim2d_gen2/`, `scripts/gen2/`, `tests/gen2/`, `notebooks/1x_*.ipynb`에만.
- 학습·장시간 평가·GPU·백그라운드 실행 금지(CPU 스모크 1분 이내 제외). 노트북 실행 금지.
- 하이퍼파라미터, 임계값, 일정은 결과를 보기 전에 `spec`에 기록하고 사후 변경은 새 `spec`(새 해시)로만 한다.
- 경로 하드코딩 금지: 지도 스위트·결과 위치는 설정 또는 환경변수(`MA_SLAM_LARGE_MAP_ROOT` 등 기존 규약, 새 변수는 `MA_SLAM_GEN2_*`)로 주입하고 `__file__` 기준 상대 경로를 기본값으로 쓴다.
- 확인하지 못한 것을 지어내지 않는다. 합성 링크를 실측처럼 쓰지 않는다. 논문 수치는 카드(`docs/reference/cards/G_method_20261118/`)에서만 가져오고 원문 확인이 필요하면 표시한다.
