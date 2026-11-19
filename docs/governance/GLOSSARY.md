# 용어집(누적, 초안)

작성 2026-11-19, 작업 GOV0. **상태: 초안. 표준 용어 선택은 근거를 붙인 제안이며 사용자 확정 전이다.** 확정되면 각 행의
"상태"를 `확정`으로 바꾸고 날짜를 적는다. 이 문서는 누적 문서다(행을 지우지 않고, 바뀐 행은 "상태"에 이력을 남긴다).

## 사용 원칙

1. 새 문서·노트북·그림은 표준 용어를 쓴다. 처음 나올 때 원래 이름을 괄호로 붙인다. 예: "팀 결정 수(원래 이름: decision, 결정 수)".
2. 이미 만든 산출물(Generation 1·2 노트북, 옛 결과 파일, 커밋된 문서, 코드 식별자) 안의 이름은 바꾸지 않는다.
3. 코드 식별자는 영어 열을 따른다. 이미 있는 식별자를 바꾸는 일은 해당 세대 개정(Gen.N.R)으로만 한다.
4. 의견이 갈리는 항목은 맨 아래 "결정 필요"에 모았다.

## 조사 범위와 방법

노트북 01~13의 마크다운과 코드, `docs/VERSION.md`, `docs/research/**`, `scripts/**`·`sim2d/**`·`sim2d_gen3/**`의 식별자를 읽기 전용으로
훑어 용어별 출현 횟수를 셌다(정규식 집계, 2026-11-19 작업 트리). 출처 열의 "nbNN"은 노트북 번호, "docs"는 `docs/research/**`,
"code"는 세 코드 묶음이다. 숫자는 문자열 출현 횟수이며 의미가 같은지는 문맥 표본으로 확인했다(전수 확인은 하지 못함).

## 1. 세대

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Generation 1 | `gen1` | 구세대(nb04 23회, docs 70회, code 27회), 원본 2D 시뮬, 01~05 | 공식 문장은 Generation 1, 구어 Gen 1 | 노트북 04 5절, `docs/research/**` | 초안 |
| Generation 2 | `gen2` | 신세대(docs 53회), IoTJ 흐름, 06~08(TMC 대상) | 위와 같음. 경로 토큰 `gen2`는 현재 Generation 3 코드명과 겹친다 | `docs/research/**`, 메모 | 초안 |
| Generation 3 | `gen3` | 옛 코드명 gen2(code 143회·docs 70회 단독 출현), `sim2d_gen2`, `Gen2Env`, 노트북 10~13 | 코드는 `gen3`(Gen.3.1에서 변경). 옛 문서의 "코드명 gen2"는 이 세대를 가리킨다 | `sim2d_gen3/**`, 노트북 10~13 | 초안 |
| 세대 개정 | `Gen.N.R` | v1~v3(문서 판번호, 노트북 04의 v2 69회는 대부분 "보상 프리셋 v2.1"·"스위트 v2") | v 표기는 판본·프리셋·스위트 이름에만 남기고 세대에는 쓰지 않는다 | nb04, docs | 초안 |

## 2. 팀과 규모

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 로봇 | `robot` | 에이전트(nb02 93회, nb04 95회, docs 611회), agent(code 381회), 로봇(nb05 125회, nb08 123회, docs 1,426회) | 물리적 개체는 "로봇". 학습 주체(정책의 입력 단위)를 강조할 때만 "에이전트" | nb01~13, docs, code | 초안 |
| 팀 크기 | `n_robots` | `num_agents`(code 267회, Generation 1·2), `n_agents`(code 64회), `n_robots`(Generation 3, code 106회), "N대"(docs 1,229회) | 문장은 "16대 팀", 표 머리는 "팀 크기 N" | `env.py`, `sim2d_gen2/experiment/spec.py` | 초안 |

## 3. 통신 모형

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 즉시 공유 | `instant` | 즉시 공유(docs 43회), instant(code 25회), `delivery_mode="instant"`, shared(일부) | 연결된 로봇끼리 같은 단계에서 지도를 전부 합치는 이상 모형 | `sim2d/component_maps.py` 79행 `DELIVERY_MODES` | 초안 |
| 성분 지도 공유 | `component` | 성분(nb05 43회, nb08 55회), component(code 152회), 연결 성분 | 통신 그래프의 연결 성분 단위로 지도를 공유하는 방식. 전달 방식(즉시, 패킷 전송)과 따로 말한다 | `sim2d/component_maps.py`, nb05·nb08 | 초안 |
| 패킷 전송 | `transport` | transport(code 206회, docs 344회), 저장 후 전달 FIFO, `CommTransport` | Generation 2의 패킷 큐 전송(종단 ACK). Generation 3의 전송 계층과 구분해 "Generation 2 패킷 전송"이라 쓴다 | `sim2d/comm.py` 372행, `sim2d/component_maps.py` | 초안 |
| 합성 링크 | `synthetic_link` | 합성 링크(nb10~13, docs 30회), link model, link profile | 문헌 모형(경로 손실, 벽 감쇠, 그늘 페이딩, SNR 속도 선택)으로 만든 링크. "측정으로 보정되지 않음"을 처음 나올 때 함께 적는다 | `sim2d_gen2/link_model.py`, nb10 0절 | 초안 |
| 속도 1/100 열화 | `rate_div100` | Rate/100(docs 50회, nb13), `rate1e4`(code 13회, 링크 프로필 이름), `legacy_rate100`(평가 조건 이름), 1/100 | 문장은 "속도 1/100 열화", 식별자는 기존 이름 그대로(프로필 `rate1e4`, 조건 `legacy_rate100`)를 쓴다. 셋은 같은 조건의 다른 층 이름이다 | `sim2d_gen2/experiment/levels.py` 142행, `link_profiles.py` 138행 | 결정 필요 D-3 |

## 4. 정보 구조

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 정보 구조 I0 | `I0` | 현재 환경(지도 칸만 패킷, 위치·의도 무료) | 처음 나올 때 괄호 정의 필수 | `docs/research/problem_definition.md` 35행, `levels.py` 21행 | 초안 |
| 정보 구조 I2 | `I2` | 상태 다이제스트 방송(위치·상태·목표 의도 메시지) | 구현 전 설계. 결과 문장에 쓰지 않는다 | `docs/research/proposal/20261119_i2_design.md` | 초안 |

## 5. 지도

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 타일 합성 지도 | `tile_maps` | 타일 지도(docs 29회, nb05·06), `sim2d/maps.py` 생성 지도 | Generation 1의 학습 지도 | `sim2d/maps.py` | 초안 |
| 산업 지도 스위트 v1 | `suite_v1` | 산업 지도(nb06 19회, docs 53회), 외부 지도(nb06·08, docs 87회), `external_maps`, 대규모 스위트 | Generation 2의 지도 묶음. "외부 지도"는 출처(공개 데이터)를, "스위트 v1"은 묶음을 가리킨다 | `sim2d/external_maps.py`, `sim2d/scale_suite.py` | 결정 필요 D-4 |
| 지도 스위트 v2 | `suite_v2` | 스위트 v2, `suite_v2`, `train_v2`·`val_v2`·`test_id`·`test_family` | Generation 3의 지도 묶음 | `sim2d_gen2/map_suite.py`, `assets/map/scale_suite_v2_20261118` | 초안 |
| 산업 시뮬레이션 OOD 집합 | `test_industrial_sim` | Arena(docs 180회), Arena 산업 OOD, `test_arena`(스위트 이름) | 결과 표 이름은 `test_industrial_sim`, 출처 설명에서만 Arena | `sim2d_gen2/experiment/manifest.py` `V1_SPLIT` | 초안 |

## 6. 기준선과 방법

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 로컬 창 frontier 휴리스틱(R1) | `r1_local_window` | local_frontier(nb07 15회, nb08 16회, docs 139회), R1, "가장 강한 휴리스틱" | 결과 표는 R1, 처음 나올 때 "로컬 창 점수, nearest frontier 아님" | `sim2d_gen2/experiment/registry.py` 413행, `scripts/posttraining_frontier.py` | 초안 |
| 최근접 frontier(R0) | `r0_nearest` | R0 | Yamauchi형 | `registry.py` 401행 | 초안 |
| 비용-효용 frontier(R0b) | `r0b_cost_utility` | R0b | Burgard형 | `registry.py` 404행 | 초안 |
| distance-advantage(R2), Voronoi 분할(R3) | `r2_distance_advantage`, `r3_voronoi` | R2, R3 | 계약 3절의 ID 그대로 | `registry.py` 416~421행 | 초안 |
| 규칙 A·B를 붙인 R1 | `R1+AB` | R1AB(`scripts/comm_stress_eval.py`), rules A+B, R1+AB | 표기는 `R1+AB` 하나로. 규칙 A=목표 양보, B=통로 우선권 | `registry.py` 423행 | 초안 |
| 원본 학습 정책(B0) | `b0_masked_cnn` | B0, 원본 IPPO, Masked IPPO | B0는 봉인 `model.py` 그대로의 정책 | `sim2d_gen2/learn/policies.py` | 초안 |
| 규칙·탐색 보너스 구성(P) | `P` | P, P/R1 | Generation 2 관문 3의 구성. Generation 3 결과 표에는 쓰지 않는다 | `docs/research/problem_definition.md` 77행 | 초안 |

## 7. 지표

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| D95 | `d95_mean`, `d95_rmst` | D95(docs 216회), 95 % 도달 시점 | "팀이 자유 공간의 95 %를 아는 시점(팀 결정 수)". 검열을 함께 보고 | `problem_definition.md` 11행·47행 | 초안 |
| 합집합 95 % 도달 결정 수 | `t_union` | T_union(nb05 17회, nb08 17회) | Generation 1·2 노트북의 측정. D95와 정의(분모, 지도 범위)가 같은지 확인하지 못함 | nb05, nb08 | 결정 필요 D-5 |
| 탐색률 | `coverage` | coverage(code 296회), 커버리지(nb04 131회), 탐색률(nb07 52회), 탐사율(docs 17회) | 한국어는 "탐색률" 하나로. "탐사율"과 "커버리지"는 쓰지 않는다 | nb02·04·07, docs | 결정 필요 D-6 |
| 에피소드 길이 | `steps` | steps, 스텝, 결정 수(일부) | 한 에피소드의 팀 결정 수. 마이크로스텝과 구분 | nb04, code | 초안 |
| 제한 평균 생존 시간 | `d95_rmst` | RMST | 지평까지 적분한 D95 생존 곡선 아래 넓이 | `problem_definition.md` 47행 | 초안 |
| 검열 | `censored` | 검열(docs 242회), censor(code 107회), 미도달 | 지평 안에 95 %에 도달하지 못한 에피소드. 검열률을 반드시 함께 보고 | nb13, docs | 초안 |
| 지평 | `horizon` | 지평, 공통 지평 1,200, max steps | 검열 기준 결정 수 | `problem_definition.md` 47행 | 초안 |

## 8. 학습 용어

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| PPO 갱신 | `update` | update(nb04 151회, code 548회), 업데이트(nb06·07), 갱신(docs 286회), 2000upd(실행 이름) | 문장은 "갱신", 식별자는 `update`. "업데이트"는 쓰지 않는다 | nb04, nb06, run 이름 | 결정 필요 D-7 |
| 롤아웃 | `rollout` | rollout, rollout_steps | 한 갱신에 모으는 팀 결정 구간 | `train.py` `PPOConfig` | 초안 |
| 팀 결정 수 | `team_decisions` | decision(code 207회), 결정 수(docs 206회), total_decisions | 학습·평가의 시간 단위. 마이크로스텝, 갱신과 구분 | `sim2d_gen2/experiment/budget.py` | 초안 |

## 9. 실행 산출물

| 표준 용어 | 영어 식별자 | 세대별 원래 이름(별칭) | 사용 규칙 | 출처 | 상태 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 실행 이름 | `run_name` | `<YYYYMMDD>_<HHMMSS>_<WxH>_<N>agents[_<run>]`(run_naming) | `run_naming.py`로만 짓는다. 세대 토큰은 이름이 아니라 폴더(`outputs/<세대>/`)가 나타낸다 | `run_naming.py`, 저장소 메모 | 초안 |
| 학습 기록 | `logs/` | logs/, runs/ | Generation 1·2 위치. 옮기지 않는다 | 저장소 루트 | 초안 |
| 체크포인트 | `model/` | model/, checkpoints/ | 위와 같음 | 저장소 루트 | 초안 |
| 결과 요약 | `outputs/<세대>/<역할>/<run>/summary.json` | outputs/<run>/training/summary.json(Generation 1), results/active_exploration/**(Generation 2), outputs/gen2/**(Generation 3) | 새 실행은 공통 요약 형식(`RESULTS_SCHEMA.md`) | `RESULTS_SCHEMA.md` 부록 | 초안 |

## 결정 필요(7건)

| 번호 | 항목 | 선택지 | 제안과 근거 |
| :--- | :--- | :--- | :--- |
| D-1 | "로봇"과 "에이전트" | (a) 로봇 하나 (b) 로봇(물리)·에이전트(학습 주체) 구분 | (b). 논문 용어(multi-robot exploration, MARL agent)와 맞고, 출현 수도 docs에서 로봇이 많다 |
| D-2 | 팀 크기 식별자 | `n_robots`(Generation 3) 또는 `num_agents`(Generation 1·2) | `n_robots`. 새 코드가 이미 쓰며, 옛 식별자는 바꾸지 않는다 |
| D-3 | 속도 1/100 열화의 이름 | Rate/100, rate1e4, legacy_rate100 중 문장 표기 | 문장 "속도 1/100 열화(Rate/100)", 식별자는 기존 그대로 |
| D-4 | Generation 2 지도 묶음 | 산업 지도, 외부 지도, 스위트 v1 | "산업 지도 스위트 v1". 스위트 v2와 짝이 맞는다 |
| D-5 | T_union과 D95의 관계 | 같은 지표로 묶기 또는 따로 두기 | 따로 둔다(정의 일치를 확인하지 못함) |
| D-6 | coverage의 한국어 | 탐색률, 커버리지, 탐사율 | 탐색률(Generation 2·3 노트북이 이미 씀) |
| D-7 | update의 한국어 | 갱신, 업데이트 | 갱신(docs 다수, 업데이트는 소프트웨어 갱신과 헷갈림) |
