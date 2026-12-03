# TERRA-085 2-Epoch All-Room 장기 학습 결과

## 1. 판정

- 실행 ID: `TERRA-085_LONG2_DDQN_FULL_20260826-140648KST`
- 검토 verdict: **REVISE**
- 프로토콜: train 480 episode(고정 240 scenario를 같은 순서로 2회), held-out 60 episode
- held-out 판정 지표: 최종 minimum-room coverage 평균 `0.710844`
- 사전 gate: `>=0.80`
- gate 여유: `-0.089156` — **실패**
- episode 성공: global coverage와 8개 구획 coverage가 모두 `>=0.99`
- 성공 수: train `0/480`, held-out `0/60`

실행 자체는 crash 없이 끝났고 protocol, checkpoint, manifest, held-out isolation 및 vendor
무결성은 정상이다. `PARTIAL`은 실행 장애가 아니라 사전 성능 gate 실패를 뜻한다. 더 오래
학습한 두 번째 epoch가 첫 번째 epoch보다 나빠졌으므로, 이 결과는 단순 추가 학습이 수렴을
개선했다는 증거가 아니다.

## 2. 실행 분류와 변하지 않은 계약

이 실행은 Isaac 3D scene과 RayCaster sensing을 유지하지만, 물리 wheel/PD 제어 대신 현재
shared merged belief에서 찾은 FREE-only BFS 경로를 `1.0 m/s`로 이상적으로 이동시키는
**kinematic ablation**이다. 벽/로봇 충돌 동역학을 사용하지 않으며 physical navigation
성과로 보고하면 안 된다.

모델은 기존 factorized utility를 출력하고 exact matching이 shared candidate와 각 robot의
private IDLE을 순서 독립적으로 배정한다. TERRA-085에서 바뀐 연구 변수는 8개 project-owned
구획을 동일 가중하는 reward, all-room 0.99 success, minimum-room held-out gate다. TERRA-089는
알고리즘을 바꾸지 않고 train split 순회를 1회에서 2회로만 늘렸다.

## 3. 완전성·무결성

| 항목 | 결과 |
|---|---:|
| train episode / held-out episode | `480 / 60` |
| train decision / transition | `5,077 / 5,077` |
| optimizer step / target sync | `5,062 / 158` |
| held-out decision | `691` |
| held-out optimizer/replay/transition delta | 모두 `0` |
| train manifest | 10개 artifact bytes/hash 일치 |
| validation manifest | 5개 artifact bytes/hash 일치 |
| vendor snapshot | 207 files, missing/modified/extra `0/0/0` |
| 독립 verifier | 구조·산술 검사는 통과, 성능 gate 때문에 최종 `FAILED` |

Checkpoint SHA-256은
`7b53f07e9b5af7bbe11de1f738e0155562d9332296040537b8b96db3c23e5354`이고, verifier가
확인한 checkpoint state fingerprint는
`86dbf8154e6fcf14e9f611226710304f2b746658e41584d316f3ba20b80e871f`다.

## 4. Coverage와 return

| split | global coverage 평균 | minimum-room 평균 | global >=0.99 | min-room >=0.80 | all-room success | return 평균 |
|---|---:|---:|---:|---:|---:|---:|
| train epoch 0 | 0.974289 | 0.849575 | 161/240 | 175/240 | 0/240 | 103.3423 |
| train epoch 1 | 0.957792 | 0.809970 | 136/240 | 164/240 | 0/240 | 99.7455 |
| held-out | 0.924200 | 0.710844 | 23/60 | 32/60 | 0/60 | 90.9543 |

Held-out global coverage만 보면 23/60이 0.99를 넘지만, 이는 all-room 성공이 아니다. 한
episode에서 0.99를 넘긴 구획은 평균 4.45개, 최대 6개였다. 최악 구획 coverage의 held-out
분포는 평균 `0.710844`, 중앙값 `0.868363`, 표준편차 `0.285299`, 최소 `0.053180`, 최대
`0.980676`이다.

## 5. 수렴 검토

같은 TR000..TR239를 두 epoch에서 paired 비교하면 epoch 1은 epoch 0보다 다음과 같이
악화했다.

- global coverage 평균: `-0.016496`; 개선 104 scenario, 악화 135 scenario
- minimum-room coverage 평균: `-0.039605`; 개선 92 scenario, 악화 122 scenario
- return 평균: `-3.596768`
- global 0.99: `161 -> 136`; minimum-room 0.80: `175 -> 164`

학습 처음 40 episode와 마지막 40 episode의 차이는 더 크다.

| 구간 | global coverage | minimum-room coverage | return | global 0.99 | min-room 0.80 |
|---|---:|---:|---:|---:|---:|
| 처음 40 | 0.956214 | 0.776145 | 109.9195 | 22/40 | 23/40 |
| 마지막 40 | 0.901354 | 0.656519 | 74.3898 | 15/40 | 18/40 |

따라서 2 epoch 종료 시점은 안정적인 고성능 수렴으로 볼 수 없고, **추가 epoch만 반복하는
방향은 현재 증거로 지지되지 않는다**.

## 6. 방별 병목

| 구획 | held-out 평균 | 최대 | 해당 구획이 최악인 episode |
|---|---:|---:|---:|
| West outer room | 0.958677 | 0.999795 | 2 |
| West upper inner room | 0.874867 | 0.999136 | 10 |
| West lower inner room | 0.942611 | 0.997210 | 2 |
| North circulation region | 0.984824 | 1.000000 | 0 |
| East upper inner room | 0.866876 | 0.981337 | 33 |
| East lower inner room | 0.879134 | 0.983278 | 6 |
| East outer room | 0.898570 | 0.996624 | 7 |
| South circulation region | 0.993562 | 1.000000 | 0 |

East upper/lower inner room은 train과 held-out 모두에서 관측 최대가 0.99 미만이다. 특히 east
upper inner room은 60개 중 33개에서 최악 구획이었다. 이는 이 실행의 12-decision/96-second
계약과 현재 정책 아래 지속적인 병목이라는 경험적 증거다. 이 관측만으로 목표의 수학적
불가능성을 주장하지는 않는다.

## 7. 행동, 후보와 이상 경로

| 지표 | epoch 0 | epoch 1 | held-out |
|---|---:|---:|---:|
| IDLE robot-action 비율 | 48.25% | 59.48% | 69.03% |
| all-IDLE decision 비율 | 30.38% | 42.36% | 56.30% |
| arrived / idle / timed-out option | 4,815 / 4,632 / 153 | 4,239 / 6,369 / 100 | 844 / 1,908 / 12 |
| decision당 valid real edge 평균 | 28.80 | 40.02 | 46.96 |

Held-out all-IDLE 389 decision 중 327개(84.06%)에는 valid real edge가 하나 이상 있었고,
all-IDLE 행의 valid edge 평균은 47.10이다. 따라서 held-out 정체 대부분을 후보 고갈 하나로
설명할 수 없고, 현재 Q 정책의 IDLE 선호가 핵심 진단 신호다.

Held-out 이상 경로 총 이동거리는 `7,098.400 m`, simulated travel time은 `7,098.400 s`다
(speed 1.0 m/s라 수치가 동일). UNKNOWN/OCCUPIED 경로 셀은 모두 0이다. 물리 control
interval과 nonzero wheel target은 0, ideal pose update decision은 302이다. 최대 ideal pose
이동은 `17.702542 m`, endpoint 오차는 `7.69e-7 m` 이하다.

## 8. Optimizer 진단

| 지표 | 처음 500 update | 마지막 500 update |
|---|---:|---:|
| loss 평균 | 341.7292 | 19.2025 |
| absolute TD error 평균 | 12.3310 | 2.1979 |
| predicted joint Q 평균 | 6.0690 | 37.7322 |
| raw gradient norm 평균 | 733.8626 | 923.1450 |
| post-clip norm | 약 10 | 약 10 |

epsilon은 epoch 0 중 `0.1`에 도달한 뒤 epoch 1 전체에서 `0.1`이다. 모든 `5,062/5,062`
update가 clip norm 10에 걸렸다. Loss와 TD error는 줄었지만 Q scale과 raw gradient 압력은
커졌고, 동시에 coverage와 return 및 행동 분포는 악화했다. 그러므로 optimizer loss 감소를
정책 성능 수렴으로 해석하면 안 된다.

## 9. TERRA-078 및 TERRA-088과의 관계

TERRA-088은 TERRA-078 1-epoch 실행의 epsilon 미완료, Q/raw-gradient 상승, 100% clipping을
근거로 longer all-room evidence가 필요하다고 판정했다. 이번 TERRA-085는 epsilon schedule을
끝내고 optimizer loss를 더 낮췄지만, held-out global mean은 TERRA-078의 `0.926206`보다
`0.002006` 낮고 새 minimum-room gate도 실패했다. TERRA-085 global-only 0.99는 23/60으로
TERRA-078의 1/60보다 많지만 all-room 성공은 0/60이다.

TERRA-085가 reward와 success semantics를 바꿨으므로 이 비교는 **descriptive historical
comparison**일 뿐 알고리즘 단독 비교가 아니다. 서로 다른 보상 정의의 return도 직접
비교하지 않는다.

## 10. 그래프 산출물

산출물 루트:
`results/active_exploration/isaac3d_all_room_result_visualizations/TERRA-092_TERRA-085_LONG2_20260826-152211KST/`

- `coverage_and_return_curves.png`: epoch 경계, train/held-out coverage와 return
- `held_out_room_coverage_distribution.png`: held-out 분포, ECDF, 방별 box plot, 최악 구획 빈도
- `success_action_option_summary.png`: 성공 threshold, IDLE/action, option status
- `ideal_path_motion.png`: BFS 거리, simulated time, travel/coverage 관계
- `optimizer_diagnostics.png`: loss, Q/target, TD, raw/post-clip gradient, epsilon
- `historical_convergence_comparison.png`: TERRA-078과의 제한적 역사 비교
- `summary.json`, `manifest.json`: 계산 결과와 source/output SHA-256

6개 PNG는 모두 독립 decode/hash/크기 확인과 시각 검토를 통과했다. 요청에 따라 합성
대시보드나 발표용 설명 이미지를 새로 만들지 않고 **그래프 파일만** 생성했다.

## 11. 주의사항과 다음 판단

현재 증거의 우선 진단은 (1) 유효 후보가 남아 있는데 증가하는 IDLE 선택, (2) east inner
room의 지속적 0.99 미달, (3) 100% gradient clipping과 Q scale 상승, (4) 두 번째 epoch의
coverage/return 악화다. 다음 연구 변경을 검토한다면 먼저 이 네 신호를 하나의 사전 명시된
가설로 좁혀 독립적으로 시험해야 한다. 이 검토 작업은 사용자 추가 승인 없이 알고리즘을
바꾸거나 새 학습을 시작하지 않았다.
