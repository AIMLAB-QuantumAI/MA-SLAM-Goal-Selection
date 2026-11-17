# TASK-166 신뢰도 적응형 하이브리드 추론의 전체 episode 검증

작업 상태는 **PASS**다. 이는 고정한 실험과 무결성 검증을 완료했다는 뜻이다. 세 모듈의 보편적 효과나 학습 정책의 local_frontier 우위를 인정하는 판정이 아니다. Logistics의 주 비교(RNG 165)는 **156→150 decisions**, 최종 coverage **95.084017%**, 로봇 평균 누적 reward **214.9418**, 거부 이동 **173건**이다. local_frontier의 56 decisions 대비 격차는 **6.000%** 줄었다. **Logistics 세 반복 평균은 T=1 145.000에서 하이브리드 149.333 decisions로 바뀌었다. 반복 평균의 격차 축소는 확인되지 않았다.** 반복과 지도별 부작용은 아래에 모든 값을 보고한다.

## 1. 작업 신원, 범위와 사전 상태

- Task: TASK-166-HYBRID, Orca worker task_0a240c070066, dispatch ctx_14a973d02107, 작성자 Codex.
- 시작: 2026-11-07T16:52:00+09:00. 종료: 2026-11-07T17:12:04+09:00.
- 실제 저장소: C:/AIMLAB/projects/MA-SLAM-Goal-Selection. 시작 HEAD 29dde78272edc921b7f0a7a8268b53a7b7ca40cb.
- Orca 작업트리에 중첩 프로젝트가 없어 실제 저장소를 확인한 뒤 거기에서 작업했다. 기존 index, notebooks 05/07 수정과 TASK-162/163/164/165 및 docs/reference의 미추적 상태를 보존했다.
- Producer: runs/active_exploration/iotj_training/20261105_020801_2626ae18e828, best_masked_ippo_frontier.pth. 현재 job_state COMPLETE/exit 0과 stock 두 validator, GPU-first effective-config 검증 경로를 통과했다.
- 새 증거 루트 A: `results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/`. 모든 새 실험 하네스, 캐시, trace, 명령, receipt, 표와 그림은 A 아래에만 썼다.
- 운영 Python 소스, env.py, scripts/task154_posttraining.py, scripts/posttraining_frontier.py, 노트북과 기존 runs/results를 수정하지 않았다. 모든 forward는 CPU/eval/no-grad이며 재학습, optimizer, GPU 실행, git add/commit/push는 없었다.
- 사용자 지정 단수 docs/research/log에 이 보고서 하나를 primary log로 둔다. 일반 복수 logs 및 raw 경로 규칙 대신 사용자가 지정한 A와 보고서 경로를 따른다. 기존 번호와 구별하는 TASK-166-HYBRID 색인 행만 append한다.

## 2. 사전 계획과 재현 조건

`protocol.json`에 실행 전 임계치와 수락 기준을 고정했다. 순서는 실제 입력 및 소스 확인 → 행동 선택기와 행동 검사 → T=1 대조군의 완전 궤적 재현 → 세 지도 전체 하이브리드 및 H1/H2/H3 단독 ablation → RNG 166/167 반복 → 원본 무결성 및 보고다. 결과를 보고 임계치를 탐색하거나 좋은 seed만 선택하지 않았다.

같은 validation 지도 seed 20000/20001/20002, 16대, local crop 33, 기존 transport·센싱·reward·종료 규칙, 95% 성공 기준, 최대 1200 decisions를 그대로 사용했다. 각 episode의 reset JSON 전체(지도와 spawn 포함)를 원래 greedy benchmark의 해당 seed 기록과 비교해 정확히 일치함을 assert했다. Logistics는 synthetic_logistics__n016_b21000, raster 160×240, 0.4 m/cell, spawn seed 1635134918이다. Office/factory의 실제 지도·spawn은 각 map_episodes.jsonl에 있다. 모든 source_map 전체도 TASK-165가 보존한 원래 greedy 행과 일치한다.

| 입력 | SHA-256 |
| --- | --- |
| best checkpoint | `0940798f53046fd3c95373cc63eac709d80e049f4bdfd59f9735ed5d1cbc0655` |
| training_config.json | `81c1e8c86c514b54b54ed142d92f5de0e3d008c310d1d1fc618e2eafc08a058a` |
| map_manifest.json | `a1b2b35eb5d5532c0ad11eb4ba76945732c331b5b2e226e678d4e18e59e7fade` |
| logistics map | `07660b6425066c769ab237c10ef84646a7440b7446d90947342f5209bb83b84f` |

RuntimeBackend의 verify/load/model/make_env를 재사용하고, model의 logits를 받는 action readout만 별도로 구현했다. 환경은 매 decision 최대 **5셀**만 이동한다. 긴 구간을 1 decision으로 다시 세지 않았다. 매 step 로봇별 경계 위치의 Manhattan 이동이 5셀 이하인지 검사했다. 이 경계 이동량은 실제 굴곡 경로 총길이의 상한이나 실주행 거리 측정이 아니다.

## 3. 세 가설의 실제 구현

구현은 A/selector.py의 HybridSelector, 실행은 A/experiment.py다. selector의 입력은 logits, 해당 로봇의 관측, 원래 제공 mask와 자기 좌표뿐이다. env, 전역 지도, 평가 coverage, reward, planner나 다른 로봇의 전역 좌표를 선택 입력으로 받지 않는다. 제안 문헌의 명칭은 참조 문서의 연구 가설이며, 해당 논문의 재현이나 이론적 보장을 구현했다는 주장은 하지 않는다.

H1: 유효 행동만 T=1 softmax로 정규화한 Shannon entropy를 유효 행동 수의 로그로 나눈다. 유효 후보가 2개 이상일 때 0.8 이하는 낮음, 0.95 초과는 높음, 중간은 argmax다. 높으면 현재의 짧은 5셀 구간에서 T=1 sampling한다. 낮으면 선택한 전역 목표를 최대 4개의 stock decisions, 관측 가능한 누적 경계 Manhattan 이동 20셀 동안 유지한다. 목표 도착, 원래 mask 제외, crop 밖 이탈, 고엔트로피 전환이나 예산 소진이면 해제한다. 목표 유지 때문에 mask 밖 행동을 만들지 않는다. 한 후보만 있는 행은 강제 선택으로 분리하며 entropy=0을 정책의 확신으로 해석하지 않는다. 20셀 주행 완주를 보장하지 않으며, 원래 mask가 계속 허용하는 범위의 목표 유지 가설을 시험한 것이다.

H2: 로봇별 최근 **12 decisions의 실제 선택한 제안 목표 전역 좌표**와 다음 경계의 local free-cell gain을 ring buffer로 저장한다. 최근 제안 후 gain이 0이었던 좌표가 현재 유효 후보에 다시 나오면 로짓에서 **4**를 한 번 뺀다. 같은 좌표가 이력에 여러 번 있어도 페널티를 누적하지 않는다. 원래 mask를 지우거나 mask 밖 행동을 추가하지 않는다. 목표에 도착했거나 그 목표가 본질적으로 무가치하다는 판정은 아니다. 5셀 뒤의 즉시 진전이 없다는 근사 지표이므로 먼 목표까지의 유익한 이동도 페널티를 받을 수 있다.

Local gain은 각 로봇의 관측 channel 1에 보이는 free 셀을 자기 좌표로 전역 좌표에 사상한 뒤, 그 로봇이 지금까지 관측 crop에서 본 free 좌표 집합에 새로 추가된 수다. reset에서 집합을 초기화한다. 실제 ground-truth coverage 증가를 선택기에 전달하지 않는다. 통신으로 알게 된 셀과 과거 crop 밖에 있다가 처음 보인 이미 알려진 셀도 gain에 포함될 수 있다. 따라서 전체 coverage 또는 직접 센싱 기여도와 같지 않다.

H3: 원래 logits의 entropy가 0.95 초과이며 최근 2 decisions의 local gain이 모두 0이고, 현재 원래 top-3 목표 중에 실패한 최근 선택 기록과 일치하는 기록이 2개 이상이면 해당 로봇을 위임한다. 위임은 최대 **4 decisions**이며 local gain이 생기면 해제한다. 위임 시 원래 mask 그대로 해당 로봇의 obs 행만 unmodified scripts/posttraining_frontier.py::select_actions에 넘긴다. H2의 페널티를 heuristic에 적용하지 않는다. 이 기준은 정확한 좌표 반복에 의존하므로 인접 목표 사이클이나 긴 주기를 놓칠 수 있다. 우선순위는 위임 → 유효한 목표 유지 → entropy sampling/argmax이며, 각 모듈을 h1/h2/h3/hybrid로 켜고 끌 수 있다. 단독 ablation은 나머지 모듈을 꺼서 원래 greedy 위에 해당 모듈만 추가한 것이다. 모듈을 하나씩 뺀 leave-one-out 비교는 아니다.

## 4. 세 지도 전체 결과 비교

기존 세 방식은 원래 benchmark/TASK-165 raw 행의 값이다. 새 T=1 및 local_frontier 대조군도 세 지도에서 각각 전체 episode를 다시 실행했다. T=1은 TASK-165의 모든 위치·목표·coverage 배열과 agent reward 합계를 정확히 재현했고, local_frontier는 steps/coverage/reward/거부 이동/invalid/종료 flags가 원래 행과 정확히 일치했다. 근거는 baseline-control-checks.json과 각 대조군 identity.json이다. 아래 reward는 16대 누적 reward의 산술평균이며, 거부 이동은 stock collisions의 micro-step 합계다. 물리 접촉, 고유 충돌 쌍이나 충돌이 난 decisions 수가 아니다.

| 지도·selection seed | 방식 | coverage % | decisions | reward | 거부 이동 | runtime invalid goals | 결과 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Logistics · 20000 | 기존 greedy | 76.946511 | 1200 | -1092.9276 | 27023 | 0 | 실패/상한 |
| Logistics · 20000 | 기존 T=1 (RNG 165) | 95.225115 | 156 | 212.5901 | 236 | 0 | 성공 |
| Logistics · 20000 | 기존 local_frontier | 95.177014 | 56 | 237.2042 | 55 | 0 | 성공 |
| Logistics · 20000 | 새 하이브리드 (RNG 165) | 95.084017 | 150 | 214.9418 | 173 | 0 | 성공 |
| Office · 20001 | 기존 greedy | 95.019814 | 267 | -55.3394 | 6088 | 0 | 성공 |
| Office · 20001 | 기존 T=1 (RNG 165) | 95.049388 | 177 | 173.9485 | 1858 | 2 | 성공 |
| Office · 20001 | 기존 local_frontier | 95.457503 | 47 | 260.1240 | 18 | 0 | 성공 |
| Office · 20001 | 새 하이브리드 (RNG 165) | 95.025729 | 183 | 223.7388 | 281 | 0 | 성공 |
| Factory · 20002 | 기존 greedy | 95.293599 | 220 | 125.6387 | 2338 | 0 | 성공 |
| Factory · 20002 | 기존 T=1 (RNG 165) | 95.060484 | 159 | 169.5847 | 1926 | 1 | 성공 |
| Factory · 20002 | 기존 local_frontier | 95.378654 | 50 | 241.5278 | 185 | 0 | 성공 |
| Factory · 20002 | 새 하이브리드 (RNG 165) | 95.227445 | 168 | 199.8779 | 553 | 0 | 성공 |

기존 greedy 및 local_frontier raw 출처는 각각 results/active_exploration/posttraining/20261105T130047_ab84cbf877154e23bcd3910d2e092cff/results.jsonl과 20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb/results.jsonl이다. Sampling 출처는 TASK165_inference_20261107T154130/full-softmax-s20000/20001/20002-r165/identity.json이다. 파일 경로와 SHA는 baseline-sources.json에 있다. 요약 전사만을 새 측정으로 둔갑시키지 않는다.

## 5. 단독 모듈 ablation과 실제 활성 범위

| 지도·selection seed | 방식 | coverage % | decisions | reward | 거부 이동 | runtime invalid goals | 결과 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Logistics · 20000 | H1만 | 95.087224 | 156 | 179.5539 | 1258 | 0 | 성공 |
| Logistics · 20000 | H2만 | 95.029502 | 347 | -122.1140 | 8735 | 5 | 성공 |
| Logistics · 20000 | H3만 | 95.067984 | 176 | 117.5935 | 2540 | 0 | 성공 |
| Logistics · 20000 | H1+H2+H3 | 95.084017 | 150 | 214.9418 | 173 | 0 | 성공 |
| Office · 20001 | H1만 | 95.049388 | 215 | 150.0872 | 2509 | 2 | 성공 |
| Office · 20001 | H2만 | 93.736322 | 1200 | -2772.2804 | 67970 | 2 | 실패/상한 |
| Office · 20001 | H3만 | 95.235701 | 232 | 108.5889 | 2860 | 0 | 성공 |
| Office · 20001 | H1+H2+H3 | 95.025729 | 183 | 223.7388 | 281 | 0 | 성공 |
| Factory · 20002 | H1만 | 95.044733 | 169 | 199.4807 | 701 | 3 | 성공 |
| Factory · 20002 | H2만 | 95.243196 | 169 | 186.1213 | 913 | 0 | 성공 |
| Factory · 20002 | H3만 | 95.136089 | 195 | 151.5042 | 1649 | 3 | 성공 |
| Factory · 20002 | H1+H2+H3 | 95.227445 | 168 | 199.8779 | 553 | 0 | 성공 |

H2만 켠 office는 1200 decisions 상한에서 coverage 93.736322%, reward −2772.2804, 거부 이동 67,970건으로 실패했다. 원래 greedy의 267 decisions 성공보다 크게 나빠졌다. 이 실패는 그대로 포함했으며, 전체 하이브리드의 성능과 섞어 성공으로 처리하지 않는다. 정확한 좌표 페널티가 유사한 방향의 다른 후보들을 거쳐 다시 반복하는 것을 막지 못할 수 있고, 즉시 gain 기준은 유익한 중간 이동에도 페널티를 줄 수 있다. 이 둘이 해당 실패의 충분한 원인이라는 별도 반사실 검증은 하지 않았다.

다음은 RNG 165 전체 episode의 agent-decision 계수다. 페널티 수는 시간에 걸친 후보 처리 합계이며 고유 목표 수가 아니다. 위임 트리거는 시작 횟수, 위임 행은 실제 heuristic 선택 횟수다.

| 지도 | 방식 | entropy≤0.8 다중 후보 행 | 목표 유지 시작 / 유지 행 | 페널티 후보 수 | 위임 트리거 / 위임 행 | 강제 단일 후보 행 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Logistics | h1 | 0 | 0 / 0 | 0 | 0 / 0 | 610 |
| Logistics | h2 | 0 | 0 / 0 | 17310 | 0 / 0 | 1246 |
| Logistics | h3 | 0 | 0 / 0 | 0 | 42 / 64 | 521 |
| Logistics | hybrid | 0 | 0 / 0 | 2055 | 0 / 0 | 306 |
| Office | h1 | 0 | 0 / 0 | 0 | 0 / 0 | 1234 |
| Office | h2 | 0 | 0 / 0 | 139288 | 0 / 0 | 4798 |
| Office | h3 | 0 | 0 / 0 | 0 | 64 / 98 | 679 |
| Office | hybrid | 0 | 0 / 0 | 2238 | 4 / 13 | 663 |
| Factory | h1 | 0 | 0 / 0 | 0 | 0 / 0 | 565 |
| Factory | h2 | 0 | 0 / 0 | 1994 | 0 / 0 | 595 |
| Factory | h3 | 0 | 0 / 0 | 0 | 38 / 80 | 630 |
| Factory | hybrid | 0 | 0 / 0 | 2097 | 3 / 6 | 672 |

이 활성 계수가 모듈 효과 해석의 한계다. 저엔트로피 다중 후보가 관측되지 않으면 긴 주행 유지의 실효성을 episode 결과로 입증할 수 없다. 하이브리드에서 위임이 없으면 세 모듈의 시너지나 local_frontier의 장점을 흡수했다고 말할 수 없다. 실제 활성 여부를 selector-validation.json의 인공 상태 검사와 구별해야 한다. 인공 상태에서는 낮은 entropy 목표 유지, mask 무효화 해제, 고엔트로피 sampling, 실패 목표 페널티, 생산적 목표 무페널티, 실제 stock heuristic 위임과 진전 해제, 강제 단일 후보 처리, 관측 free 좌표 증가의 8개 검사가 통과했다.

RNG 소비도 다르다. TASK-165의 T=1 대조군은 강제 단일 후보에도 categorical RNG draw를 소비하지만 H1은 고엔트로피 다중 후보에서만 sampling한다. 따라서 같은 숫자 seed가 같은 agent-decision의 난수까지 짝지었다는 뜻은 아니다. H1에 낮은 entropy 행이 없다면 H1과 T=1 결과 차이를 적응적 신뢰도 효과로 해석할 수 없다. H2는 sampling 확률도 바꾸고, H3는 행동 경로를 바꾸므로 세 반복 역시 엄밀한 common-random-number 인과 분석은 아니다.

## 6. 반복 결과, 격차와 부작용

지도와 spawn을 고정하고 RNG 165/166/167로 하이브리드를 각각 실행했다. 기존 T=1 반복 세 개와 모두 비교하며, 아래는 서로 다른 지도 9개의 검증이 아니다.

| 지도 | 방식 | 성공 | decisions 평균 (범위) | coverage 평균 % | reward 평균 | 거부 이동 평균 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Logistics | 기존 T=1 | 3/3 | 145.000 (139–156) | 95.202668 | 207.9438 | 428.333 |
| Logistics | 새 하이브리드 | 3/3 | 149.333 (146–152) | 95.084017 | 206.5434 | 408.333 |
| Office | 기존 T=1 | 3/3 | 188.667 (177–199) | 95.079947 | 181.4669 | 1556.333 |
| Office | 새 하이브리드 | 3/3 | 180.333 (179–183) | 95.048402 | 214.8778 | 455.667 |
| Factory | 기존 T=1 | 3/3 | 168.333 (159–179) | 95.085685 | 177.7257 | 1564.667 |
| Factory | 새 하이브리드 | 3/3 | 165.333 (163–168) | 95.089886 | 184.3734 | 1090.333 |

| 지도 | RNG | 기존 T=1 decisions | 새 하이브리드 decisions | 새 coverage % | 새 reward | 새 거부 이동 | 새 invalid goals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistics | 165 | 156 | 150 | 95.084017 | 214.9418 | 173 | 0 |
| Logistics | 166 | 140 | 152 | 95.106465 | 196.4037 | 789 | 0 |
| Logistics | 167 | 139 | 146 | 95.061570 | 208.2849 | 263 | 0 |
| Office | 165 | 177 | 183 | 95.025729 | 223.7388 | 281 | 0 |
| Office | 166 | 199 | 179 | 95.016857 | 215.1035 | 304 | 2 |
| Office | 167 | 190 | 179 | 95.102620 | 205.7909 | 782 | 0 |
| Factory | 165 | 159 | 168 | 95.227445 | 199.8779 | 553 | 0 |
| Factory | 166 | 167 | 165 | 95.006930 | 167.7743 | 1751 | 0 |
| Factory | 167 | 179 | 163 | 95.035282 | 185.4681 | 967 | 0 |

주 비교의 절감은 6 decisions, T=1 대비 3.846%다. local_frontier와의 원래 차이 156−56=100 decisions가 150−56=94 decisions로 바뀌어 차이의 6.000%를 줄였다. 새 방식은 local_frontier 대비 2.679배의 decisions를 쓴다. 반복 평균으로는 기존 T=1 145.000와 새 하이브리드 149.333를 비교해야 하며, 56 기준 차이 축소율은 -4.869%다. 한 seed의 156과 새 세 반복 평균을 섞어 개선율을 계산하지 않는다.

Office RNG 165: T=1 대비 decisions +6, reward +49.7903, 거부 이동 -1577, 최종 coverage -0.023659%p다. 원래 greedy 대비 decisions 차이는 -84다. Factory RNG 165: T=1 대비 decisions +9, reward +30.2932, 거부 이동 -1373, 최종 coverage +0.166961%p다. 원래 greedy 대비 decisions 차이는 -52다. 성공 임계치가 95%이고 도달 즉시 종료되므로 최종 coverage의 작은 차이는 threshold 초과량을 포함한다. 동일 decision 예산에서의 coverage 우위를 따로 측정하지 않았다. 성공 유지, decisions/reward 개선, 최종 coverage 감소와 runtime invalid를 각각 보고한다.

![세 지도 coverage 추이](../../../results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/coverage-comparison.png)

## 7. 실행 명령, 시간 및 무결성

실제 interpreter는 C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe다. 각 episode CPU threads=2, interop=1, NUMBA/OMP/MKL threads=2, PYTHONDONTWRITEBYTECODE=1, python -B, CUDA_VISIBLE_DEVICES 빈 값으로 실행했다. NUMBA_CACHE_DIR과 MPLCONFIGDIR는 A/cache 아래다. 두 episode까지만 병렬 실행했으므로 wall time을 방법별 추론 효율 순위로 해석하지 않는다.

대표 명령의 cwd는 실제 프로젝트 루트다. 각 episode command.json에 정확한 argv/cwd/env/590초 timeout, execution-result.json에 subprocess exit/timeout/wall time, stdout.txt와 stderr.txt에 해당 출력을 보존했다.

```text
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/check_selector.py'
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/experiment.py' --snapshot
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/experiment.py' --method softmax --seed 20000
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/experiment.py' --method hybrid --seed 20000
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/suite.py'
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/analyze.py'
& 'C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe' -B 'results/active_exploration/posttraining/TASK166_hybrid_20261107T165200/experiment.py' --integrity
```

신규 24 episode subprocess가 모두 exit 0이며, timeout은 0건, 최대 subprocess wall time은 387.453초다. 각 episode는 10분 안에 끝났다. 방법이 1200 decisions 상한에 도달한 경우는 성공으로 바꾸지 않고 표의 실패/상한으로 기록했다. Suite의 고정 실행 행렬과 개별 receipt는 suite-plan.json, suite-receipts.json에 있다. 전처리 경로 탐색에서 현재 저장소에 없는 rules/lab_agents.md를 읽으려던 오류는 C:/AIMLAB/rules/lab_agents.md로 바로잡았다. PowerShell의 Python -c 인용부호 소실로 baseline 요약 명령 한 번이 SyntaxError였고 ConvertFrom-Json으로 수정했다. 이는 episode나 검증의 실패가 아니며 수치를 누락한 재실험은 없다.

Map episode 로그의 모든 이벤트를 reset으로 가정한 보조 요약에서 selection_seed KeyError도 한 번 발생했다. Reset 이벤트만 필터링해 수정했고, 실제 episode 시작 때의 reset/spawn 동일성 assert에는 영향이 없었다. 탐색 오류와 수정 내역은 setup-diagnostics.json에 남겼다. 최종 분석은 trace 길이·마지막 coverage·agent reward 평균·decision reward 합·거부 이동 합·invalid 합 및 5셀 경계 이동을 raw trace와 decision 행에서 다시 계산해 identity 값과 비교했다.

보호 파일 98개의 SHA-256과 기존 runs/results 파일 1483개의 존재·크기·수정시각은 모두 동일하다. changed_protected, changed_existing, unexpected_new_existing_paths가 모두 빈 배열이다. root/sim2d/scripts Python, notebooks, producer 전체, 존재하는 vendor tree를 SHA 보호 대상으로 삼았다. 기존 results 전체의 모든 byte를 해시했다는 뜻은 아니다. 새 A는 inventory 비교에서 제외했다. 근거는 protected-before/after-sha256.json, existing-before-inventory.json, integrity.json, git-before.json과 최종 delivery-verification.json이다. 원래 task index byte prefix를 보존한 append만 허용했다.

## 8. 수락 기준, 산출물과 한계

| 기준 | 결과 | 근거 |
| --- | --- | --- |
| 동일 completed producer/best/config/map/spawn | PASS | stock validators, 각 identity/reset assert, checkpoint SHA |
| 운영 코드 변경 없는 독립 세 모듈 하네스 | PASS | selector.py, experiment.py, 보호 SHA |
| 세 지도 전체 하이브리드 및 단독 ablation | PASS | all-results.csv/json, 전체 trace와 종료 flags |
| 기존 세 방법과 나란히 비교 및 대조 재현 | PASS | baseline-control-checks.json, 기존 raw 해시 |
| coverage/decisions/reward/거부 이동/invalid 보고 | PASS | 각 identity/decisions.json, 비교표 |
| 각 episode 10분 이내 | PASS | 24 receipts, 최대 387.453초 |
| CPU 추론만, 원래 mask/5셀 이동/종료 유지 | PASS | 코드와 runtime assertions, protected SHA |
| 기존 소스/노트북/runs/results 보존 | PASS | integrity.json, append-only index verification |
| 보고서와 task index | PASS | 이 primary report, TASK-166-HYBRID 신규 행 |

읽은 주요 자료는 프로젝트 및 AIMLAB AGENTS.md, rules/lab_agents.md, 프로젝트 scope/decision/vendor/template/단일 변경 skill, TASK-164/165 보고서, summary_confidence_adaptive_selection.md, 기존 experiment.py와 raw 결과, scripts/task154_posttraining.py, scripts/posttraining_frontier.py, env.py, sim2d/component_maps.py 및 producer state/config/manifest/checkpoint다. 사실 근거는 현재 소스와 실제 forward/episode 산출물이다. 과거 메모의 실행 경로나 run 상태로 현재 검증을 대체하지 않았다.

추가 파일은 A의 하네스·protocol·검사·실행 행렬·raw trace/receipts·분석/CSV/PNG·manifest와 이 보고서다. 기존 파일의 변경은 task index의 신규 행뿐이다. 별도 운영 통합, 노트북 변경이나 Git publication은 없다.

가설 검증의 범위는 한 checkpoint와 이미 알려진 합성 validation 지도 3개다. Test/OOD, 새 건물, 실제 로봇, fault/통신 설정 변경, 학습 안정성, 통계적 우월성은 시험하지 않았다. 목표 유지와 위임의 episode 활성 여부를 보지 않고 세 단계가 모두 효율 개선에 기여했다고 결론내릴 수 없다. Entropy는 보정된 성공 확률이 아니며, 강제 단일 후보를 제외한 점만으로 confidence calibration이 성립하지 않는다. 정확한 목표 좌표와 즉시 local gain 규칙은 주기·공간 해상도 및 센싱/통신 조건에 민감하다. 3회 RNG 반복은 신뢰구간이나 유의성을 보장하지 않는다. Local_frontier가 모든 주 비교 지도에서 더 효율적인지 여부는 표의 실제 decisions로 판단해야 하며 하이브리드가 이를 넘었다고 가정하지 않는다.

최종 산출물 경로는 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection/docs/research/log/TASK-166_confidence-hybrid-inference_20261107-165200+0900.md`다. 다음 결론의 156→수치는 RNG 165 단일 주 비교이며, 반복 평균과 부작용까지 함께 해석해야 한다.

**하이브리드로도 격차를 좁히지 못했다 - 이유: logistics 3회 반복 평균이 T=1의 145.000에서 149.333 decisions로 늘어 local_frontier 대비 평균 격차가 4.869% 커졌다(RNG 165 한 번은 156→150, 격차 6.0% 축소).**
