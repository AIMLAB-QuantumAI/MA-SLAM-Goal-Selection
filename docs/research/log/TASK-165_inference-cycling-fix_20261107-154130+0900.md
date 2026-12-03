# TASK-165 기존 체크포인트의 추론 변경으로 logistics cycling 해소

## 1. 결과와 작업 신원

작업 상태는 **PASS**다. **추가 학습 없이 온도 1 softmax 샘플링으로 logistics coverage를 76.9465%에서 95.2251%로 개선했다. Decisions는 1200에서 156으로, 로봇 평균 누적 reward는 -1092.9276에서 +212.5901로 개선됐다.** 세 지도에서 난수 시드 165/166/167을 각각 실행한 9개 episode가 모두 기존 95% 성공 기준을 충족했다. Office/factory의 모든 샘플링 반복은 원래 greedy보다 decisions가 적고 reward가 높았다. 다만 factory의 최종 coverage는 기존 95.2936%보다 낮다. 난수 시드 165에서는 95.0605%, 3회 평균은 95.0857%다. 성공 기준 유지와 종료 시점 coverage의 수치 감소를 구별한다.

직접 확인한 cycling 메커니즘은 **넓고 평평한 행동 분포를 매번 하나의 argmax로 고정하고, 5셀만 이동한 뒤 목표를 다시 선택하면서 반대 방향으로 되돌아가는 결정적 폐회로**다. 방문 이력 없는 동일 입력이 주기적으로 돌아오면 출력도 정확히 반복된다. 4대 고정 로봇은 별도로 유효 마스크가 단일 행동으로 축소되어 있다. 모든 로봇이 자유로운 행동의 확률 타이에 빠진 것은 아니다.

- Task: TASK-165, Orca worker `task_617a5988d603`, dispatch `ctx_5c280e6713e4`, 작성자 Codex.
- 실험 폴더 기준 시작: 2026-11-07 15:41:30+09:00. 종료: 2026-11-07T16:00:35+09:00.
- 실제 저장소: `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`, HEAD `29dde78272edc921b7f0a7a8268b53a7b7ca40cb`.
- Orca 작업트리에는 중첩 저장소가 없어 실제 저장소에서 실행했다.
- Producer: `runs/active_exploration/iotj_training/20261105_020801_2626ae18e828`, GPU 학습 seed 7, `best_masked_ippo_frontier.pth`. 현재 `job_state.json`의 COMPLETE/exit 0과 stock producer validators를 확인했다.
- 모든 새 추론은 **CPU**에서 실행했다. GPU 학습, 추가 업데이트, optimizer 호출은 없다.
- 새 증거 루트 A: `results/active_exploration/posttraining/TASK165_inference_20261107T154130/`.
- 사용자가 지정한 단수 `docs/research/log/`에 이 보고서 하나를 primary log로 둔다. 일반 지침의 복수 `logs/`에 중복 보고서를 만들지 않는다. 색인 ID는 기존 TASK 번호와의 구별을 위해 `TASK-165-CYCLING`을 쓴다.

사용자 요청을 구체화한 작업 수락 기준은 A/`protocol.json`에 있다. 운영 코드, 노트북, 기존 runs/results 보존, 동일 checkpoint/config/map/spawn, 실제 forward 분포, 동일 고착 상태의 분기 실험, 전체 episode 개선, 두 성공 지도 재검사, 각 episode 10분 이내 종료, 보고서 및 색인 기록이다.

## 2. 재현 조건과 무결성

Stock `scripts/task154_posttraining.py::RuntimeBackend`의 verify/load/model/make_env를 그대로 사용하고, 새 하네스의 행동 선택만 바꿨다. 환경의 이동, sensing, communication, reward, mask 생성, 충돌 처리와 성공/중단 조건을 바꾸지 않았다. 정책은 observation, aux와 제공된 action mask를 받는다. 방문/목표 tabu는 자기 과거 위치 또는 자기 과거 제안 목표만 사용한다. Ground-truth 지도나 평가 coverage를 행동 선택에 사용하지 않는다.

공통 설정은 validation split, 지도 선택 seed 20000/20001/20002, 16대 로봇, local window 33, 통신 transport, 2 m 이동 한도=decision당 5셀, 센싱 6 m, coverage 0.95 성공, 최대 1200 decisions다. 지도와 spawn의 reset JSON 전체가 원래 benchmark와 일치한다(A/`map-and-spawn-crosschecks.json`). Logistics는 `synthetic_logistics__n016_b21000`, 160×240 raster, 0.4 m/cell, spawn seed 1635134918이다.

| 입력 | SHA-256 |
| --- | --- |
| best checkpoint | `0940798f53046fd3c95373cc63eac709d80e049f4bdfd59f9735ed5d1cbc0655` |
| producer training_config.json | `81c1e8c86c514b54b54ed142d92f5de0e3d008c310d1d1fc618e2eafc08a058a` |
| map_manifest.json | `a1b2b35eb5d5532c0ad11eb4ba76945732c331b5b2e226e678d4e18e59e7fade` |
| logistics map | `07660b6425066c769ab237c10ef84646a7440b7446d90947342f5209bb83b84f` |

Greedy를 reset부터 decision 174까지 재생해 TASK-164의 위치, 제안 목표, coverage와 decision별 충돌 수를 모두 정확히 재현했다. Decision 160의 실제 component 환경, 관측, info, 누적 reward와 이력을 pickle로 저장했다. 이 상태를 다시 불러와 greedy로 14 decisions 진행한 결과도 원래 trace와 정확히 일치한다. 이후 분기는 같은 snapshot에서 시작한다. 단순히 동일한 지도에서 새로 시작한 실험과 구별된다.

보호 파일 98개의 SHA-256과 기존 runs/results 파일 1203개의 존재·크기·수정시각이 모두 보존됐다. 보호 해시는 root/sim2d/scripts Python 소스, 노트북과 producer 파일을 포함한다. 기존 모든 runs/results byte를 전수 해시했다는 뜻은 아니다. 신규 폴더 A는 비교 대상에서 제외했다. Git의 기존 수정인 task index, notebooks 05/07 및 TASK-162/163/164 보고서를 보존했다. 별도 vendor runtime은 이번 실행에서 호출하지 않았다. 근거는 A/`integrity.json`, `protected-before-sha256.json`, `protected-after-sha256.json`, `existing-before-inventory.json`이다.

## 3. 고착 지점의 실제 전체 행동 분포

아래 숫자는 실제 best checkpoint의 masked forward 결과다. 좌표는 전역 셀 `(x,y)`이며 robot ID는 0부터 시작한다. 상태 decision은 해당 decision 직후의 입력이고, 선택 행동은 다음 decision에 실행된다. 확률은 T=1에서 **유효 행동 전체**에 대해 정규화한 값이다.

| 상태 decision | 로봇·현재 위치 | 유효 행동 수 | 순위 | action index | 제안 목표 | logit | 확률 % |
| ---: | --- | ---: | ---: | ---: | --- | ---: | ---: |
| 159 | 7 · (220, 87) | 326 | 1 | 632 | (209,90) | 0.742150843 | 0.761879 |
| 159 | 7 · (220, 87) | 326 | 2 | 599 | (209,89) | 0.711910605 | 0.739185 |
| 159 | 7 · (220, 87) | 326 | 3 | 797 | (209,95) | 0.684254289 | 0.719022 |
| 160 | 7 · (215, 87) | 207 | 1 | 124 | (224,74) | 0.542028308 | 1.059373 |
| 160 | 7 · (215, 87) | 207 | 2 | 125 | (225,74) | 0.494325340 | 1.010025 |
| 160 | 7 · (215, 87) | 207 | 3 | 127 | (227,74) | 0.461297303 | 0.977210 |
| 160 | 1 · (89, 90) | 215 | 1 | 599 | (78,92) | 0.173378840 | 0.701658 |
| 160 | 1 · (89, 90) | 215 | 2 | 415 | (92,86) | 0.132020012 | 0.673230 |
| 160 | 1 · (89, 90) | 215 | 3 | 578 | (90,91) | 0.124029733 | 0.667872 |
| 160 | 4 · (87, 90) | 200 | 1 | 601 | (78,92) | 0.089226678 | 0.704684 |
| 160 | 4 · (87, 90) | 200 | 2 | 580 | (90,91) | 0.083617985 | 0.700743 |
| 160 | 4 · (87, 90) | 200 | 3 | 417 | (92,86) | 0.081657693 | 0.699371 |
| 160 | 10 · (88, 90) | 208 | 1 | 416 | (92,86) | 0.154499695 | 0.697349 |
| 160 | 10 · (88, 90) | 208 | 2 | 600 | (78,92) | 0.119485080 | 0.673354 |
| 160 | 10 · (88, 90) | 208 | 3 | 449 | (92,87) | 0.108266853 | 0.665843 |
| 160 | 12 · (86, 90) | 192 | 1 | 418 | (92,86) | 0.119430244 | 0.737752 |
| 160 | 12 · (86, 90) | 192 | 2 | 223 | (95,80) | 0.089843795 | 0.716244 |
| 160 | 12 · (86, 90) | 192 | 3 | 421 | (95,86) | 0.075727433 | 0.706205 |

로봇 7이 `(220,87)`에 있을 때 1·2위 logit 차이는 0.030240238, 확률 차이는 0.0226946%p다. 1위 확률 자체가 0.761879%이고 유효 행동은 326개다. 따라서 거의 같은 두 행동에 확률이 집중된 분포로 볼 수 없다. 로봇 4의 1·2위 logit 차이는 0.005608693, 확률 차이는 0.00394131%p다. 최대 entropy 대비 실제 entropy는 로봇 7이 0.981597, 군집 로봇 1/4/10/12가 각각 0.993659/0.993239/0.994532/0.994645다. 분포가 넓고 평평하다는 근거다. 낮은 절대 확률 차이만으로 행동의 가치가 동등하다거나 수치 오차 때문에 argmax가 흔들린다고 주장하지 않는다.

고정 로봇 0/2/6/9는 이 상태에서 유효 행동이 각각 **1개**뿐이고 그 확률은 1이다. 예를 들어 로봇 0은 `(47,92)`에서 목표 `(63,92)`의 action 560만 가능하고, 로봇 6은 `(63,18)`에서 목표 `(77,34)`의 action 1086만 가능하다. 이 로봇에는 마스크를 유지한 2·3위 행동 자체가 없다. Mask의 fallback은 frontier gain 후보가 없을 때 frontier flow를 줄이는 단일 셀을 선택한다(`sim2d/kernels.py:818-847,851-884`). 제안 목표가 현재 위치와 다르더라도 첫 경로 이동이 막히면 고정이 유지될 수 있다. 주변이 바뀌기 전까지 sampling도 단일 행동을 바꿀 수 없다.

모든 1089 action의 masked logits, 확률, mask, obs, aux, critic value와 위치를 A/`diagnose-greedy-s20000-r165/forward-d{2,3,100,158,159,160,161,166,172}.npz`에 보존했다. 모든 유효 행동의 순위·좌표·확률은 A/`all-valid-action-distributions.csv`에 있다. 본문 표는 그 전체 분포의 상위 3개다.

## 4. 왜 왕복하는가: 같은 입력과 짧은 실행 구간

다음은 관측으로 확인한 사실이다.

1. **입력과 출력의 주기적 재현.** 상태 160과 172에서 16대 모두 위치, obs, action mask, aux, logits가 배열 전체에서 정확히 같다. 로봇 1/4/7/10/12 등은 158↔160, 159↔161에서도 모두 같다. 네트워크는 recurrent state나 방문 이력을 받지 않는 feed-forward actor다(`model.py:135-172`, `sim2d/component_maps.py:619-633`). 같은 입력에서 같은 argmax가 재현되는 결정적 폐회로가 성립한다. 근거: A/`state-repeat-comparison.json`.
2. **제안 목표를 완주하기 전에 반대 목표로 전환.** 동일 snapshot을 복사하고 로봇 7의 행동만 1·2·3위로 각각 바꿔 실제 한 decision을 실행했다. `(215,87)`에서 1위 목표 `(224,74)`까지 계획 경로는 37셀이고 첫 5회 이동은 오른쪽으로 향해 `(220,87)`에서 끝난다. 그 다음 상태의 1위 목표는 왼쪽 `(209,90)`, 계획 경로 15셀이다. 5회 이동 뒤 `(215,87)`로 돌아온다. 해당 목표를 계속 유지하며 완주하는 제어는 현재 greedy 평가에 없다. 한 decision은 경로 전체가 아닌 최대 5회 이동만 실행한다(`env.py:1013-1035`).
3. **상위 2·3위로의 작은 교체도 같은 실제 움직임.** 오른쪽 출발 상태의 2·3위 목표 `(225,74)/(227,74)`도 똑같이 `(220,87)`에 도달하고, 왼쪽 출발 상태의 2·3위 목표 `(209,89)/(209,95)`도 `(215,87)`에 도달한다. 여섯 실행 모두 coverage 증가 0, new_free 0이다. 로봇 7의 즉시 reward는 오른쪽 세 선택에서 -0.314/-0.310/-0.302, 왼쪽 세 선택에서 -0.226/-0.222/-0.246이다. 목표 좌표가 다르더라도 첫 실행 구간은 같을 수 있다. 근거: A/`top3-one-step-counterfactual.json`.

다음은 위 사실과 코드에 근거한 가설이며, 이번 실험으로 학습 실패 원인까지 확정한 것은 아니다.

- **학습 때의 확률적 정책을 평가 때 매번 argmax로 압축하는 차이**가 넓은 분포의 탐색 경로를 제거했을 가능성이 크다. 학습은 `Categorical(...).sample()`을 사용하고(`train.py:682-691,939`), 원래 평가 adapter는 `stochastic=False`와 argmax를 사용한다(`scripts/task154_posttraining.py:77-81`, `episode_runtime.py:140-152`). 같은 고착 state에서 sampling만 바꾸어 성공했으므로 이 readout 변경의 충분성은 직접 확인했다. 모든 지도에 대한 보편적 필요성을 증명하지는 않았다.
- **방문 이력이 actor 입력에 없고 revisit 비용도 제한된다.** 비용은 과거 방문 횟수를 6에서 잘라 -0.015를 곱하므로 최대 -0.09다(`env.py:98,869-873`). 이 비용은 reward 계산에만 쓰이며 checkpoint forward의 입력이나 추론 중 가중치를 바꾸지 않는다. 무한 반복해도 argmax가 스스로 학습해 탈출하지 않는다. 이 계수가 학습에 충분했는지, 계수 변경만으로 재학습하면 해결되는지는 실험하지 않았다.
- 이 모델은 action별 Q값 대신 logits와 상태당 value 하나를 출력한다(`model.py:170-173`). 따라서 “두 방향의 state-value가 같아서”라는 action별 가치 비교를 이 forward 결과로 주장할 수 없다. 로봇 7의 critic 값 76.3934는 해당 상태 하나의 값이지 326개 행동의 가치 추정치가 아니다.

통신 설정을 변경하지 않았으며 TASK-164의 장기 backlog 해소 관측과도 일치한다. 이번에는 이미 고착된 동일 runtime에서 action readout만 바꿔 즉시 진전이 생겼다. 지속 통신 혼잡을 바꿔야만 해결되는 고착은 아니었다. 이전 일시 지연이 원래 궤적 형성에 미친 영향은 별도 반사실 실험을 하지 않았다.

## 5. 시도한 추론 변경과 동일 state 탈출 실험

- **Softmax T=1:** 유효 mask 안에서 logits를 온도로 나누어 정규화한 categorical sampling. 별도 NumPy RNG를 사용해 환경의 RNG를 건드리지 않는다. 수치 안정성을 위해 유효 logits의 최댓값을 빼고 float64로 정규화한다.
- **epsilon=0.1:** 각 로봇·decision마다 독립적으로 90%는 기존 argmax, 10%는 기존 유효 행동 중 균등 선택한다.
- **방문 경계 셀 tabu N=12:** 자기 최근 12개 decision 경계 위치를 전역 좌표로 기억하고, 그 좌표에 해당하는 현재 유효 목표를 추가로 제외한다. 실제 모든 micro-step 방문 셀을 기록한 규칙은 아니며 경계 위치 variant다. 전부 제외되면 원래 mask로 복귀한다.
- **제안 목표 tabu N=12:** 위 variant가 무효여서, 자기 최근 12개 제안 목표 좌표를 제외하는 간단한 확장을 추가했다. 목표에 실제 도착했음을 뜻하지 않는다. 유효 후보가 전부 지워지면 원래 mask로 복귀한다. 원래 mask 바깥 행동을 추가하지 않는다.

원래 정책 네트워크 가중치, reward, 계획기 또는 checkpoint는 어떤 방법에서도 수정하지 않았다. 같은 state의 분기는 decision 160 직후 coverage 76.946511%에서 시작했다. 선택 난수 시드는 165다. 종료 시 decision은 prefix 160을 포함하고 reward는 prefix의 누적값까지 포함한다.

| 방식 | 첫 coverage 증가 decision | 종료/검사 decision | 추가 decisions | coverage % | 누적 reward | 판정 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Greedy | 없음 | 174 | 14 | 76.946511 | 15.9777 | 14 decisions exact 복원 확인 |
| Softmax T=1 | 161 | 227 | 67 | 95.067984 | 55.5885 | 95% 성공 종료 |
| epsilon=0.1 | 162 | 273 | 113 | 95.128912 | 0.5541 | 95% 성공 종료 |
| 방문 경계 셀 N=12 | 없음 | 400 | 240 | 76.946511 | -228.1964 | 240 decisions 동안 증가 0 |
| 제안 목표 N=12 | 161 | 282 | 122 | 95.048743 | -54.6498 | 95% 성공 종료 |

방문 경계 셀 variant는 분기 240 decisions 동안 실제로 제외한 유효 행동이 **0개**였다. 반복해서 도착하는 경계 셀과 원래 선택하는 먼 frontier 목표가 다르기 때문이다. 이미 알려진 경계 셀은 gain 기반 mask에서 빠져 있고, 아직 도착하지 못한 먼 목표가 반복 선택된다. 단순 방문 목표 제외만으로 이 루프를 바꾸지 못한 이유가 직접 계수로 확인된다. 제안 목표 variant는 분기에서 8,992개 후보를 제외하고 709 agent-decisions의 greedy 선택을 바꾸어 성공했다. 단일 후보 마스크 등으로 전부 지워져 원래 mask로 복귀한 agent-decisions도 485개 있었다.

## 6. Logistics 전체 episode 비교

아래는 reset부터 실행한 전체 episode다. 최초 방법 비교는 선택 RNG 165로 고정했다. 방문 경계 셀 방식은 1200 decisions를 모두 실행해 원래 greedy의 위치·목표·coverage 배열 전체 및 reward를 정확히 재현했다. 따라서 이 variant의 무효성은 240-decision 분기에만 근거한 추정이 아니다.

| 방식 | coverage % | decisions | reward | 거부된 이동 시도 | runtime invalid goals | 성공 | episode 초 |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 원래 Greedy | 76.946511 | 1200 | -1092.9276 | 27023 | 0 | 아니오 | TASK-164 315.687 |
| Softmax T=1 | 95.225115 | 156 | 212.5901 | 236 | 0 | 예 | 43.859 |
| epsilon=0.1 | 95.067984 | 222 | 140.9125 | 1493 | 0 | 예 | 88.125 |
| 방문 경계 셀 N=12 | 76.946511 | 1200 | -1092.9276 | 27023 | 0 | 아니오 | 368.640 |
| 제안 목표 N=12 | 95.051950 | 277 | 82.5952 | 2227 | 0 | 예 | 126.407 |

Softmax의 주 결과는 +18.2786%p, decisions 87.0% 감소, reward +1305.5178이다. 거부된 이동 시도는 27,023에서 236으로 감소했다. 이 값은 물리 접촉 횟수나 고유 로봇 쌍 수가 아니라 stock 환경의 micro-step 이동 거부 합계다. 새 평가는 같은 CPU에서 여러 episode를 병렬 실행했으므로 wall time을 방법별 속도 우열의 근거로 사용하지 않는다.

![[projects/MA-SLAM-Goal-Selection/results/active_exploration/posttraining/TASK165_inference_20261107T154130/logistics-coverage-comparison.png]]

## 7. Office/factory 부작용과 샘플링 반복

동일한 방법과 RNG 165를 적용한 결과다. 모든 성공 방법을 두 지도에서도 확인했다. Final coverage와 함께 steps/reward/runtime invalid goals를 분리해서 제시한다.

| 지도·seed | 방식 | coverage % | decisions | reward | runtime invalid goals |
| --- | --- | ---: | ---: | ---: | ---: |
| Office · 20001 | 원래 Greedy | 95.019814 | 267 | -55.3394 | 0 |
| Office · 20001 | Softmax T=1 | 95.049388 | 177 | 173.9485 | 2 |
| Office · 20001 | epsilon=0.1 | 95.078961 | 198 | 170.5017 | 1 |
| Office · 20001 | 제안 목표 N=12 | 95.087833 | 209 | 105.5009 | 0 |
| Factory · 20002 | 원래 Greedy | 95.293599 | 220 | 125.6387 | 0 |
| Factory · 20002 | Softmax T=1 | 95.060484 | 159 | 169.5847 | 1 |
| Factory · 20002 | epsilon=0.1 | 95.006930 | 150 | 193.7267 | 0 |
| Factory · 20002 | 제안 목표 N=12 | 95.041583 | 192 | 134.8607 | 0 |

선택 RNG 165/166/167로 sampling 변동도 확인했다. 최초 165 실행 뒤 연속된 166/167을 추가했으며 모든 결과를 보고한다. 세 지도 각각 3회다. 지도 seed와 spawn은 반복 사이에 고정했으며, 이는 새 지도 9개의 검증이 아니다.

| 지도 | 성공 | coverage 평균 % | coverage 범위 % | decisions 평균·범위 | reward 평균 | 원래 대비 coverage %p |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| Logistics | 3/3 | 95.202668 | 95.186634–95.225115 | 145.000 · 139–156 | 207.9438 | +18.256157 |
| Office | 3/3 | 95.079947 | 95.049388–95.099663 | 188.667 · 177–199 | 181.4669 | +0.060133 |
| Factory | 3/3 | 95.085685 | 95.060484–95.101436 | 168.333 · 159–179 | 177.7257 | -0.207913 |

성공 여부·decisions·reward 기준으로 확인된 세 지도에서는 저하가 없었다. 그러나 factory의 최종 coverage는 sampling 3회 모두 원래보다 낮았으며 평균 -0.207913%p다. 모든 episode가 95% 도달 즉시 종료되므로 이 차이에는 종료 decision의 threshold 초과량이 반영된다. 동일 decision 예산이나 95%를 넘어서 계속 실행했을 때의 coverage 우열은 측정하지 않았다. 수치 차이를 없다고 처리하지 않는다.

또 다른 관측 부작용은 드문 **runtime invalid goal**이다. Softmax office RNG 165에서 2건, RNG 166에서 1건, factory RNG 165에서 1건, epsilon office RNG 165에서 1건이었다. 모든 행동은 선택 시 제공된 mask를 통과했다. Office softmax RNG 165를 decision 38까지 정확히 재현하고 기존 `_decode_actions`를 반환값 변화 없이 감시했다. 로봇 4/8의 actions 204/72는 제공된 mask에서 true였으나 실행 시 내부 derived mask에서 false였고, 두 mask의 전체 차이는 272개 entry였다. 위치와 coverage는 원래 sampling trace와 정확히 같았다. 근거: A/`mask-recheck-result.json`.

코드상 `env.py:902-916`은 info를 만든 뒤 obs를 만들고, `component_maps.py:480-484`는 belief dirty이면 derived를 다시 계산한다. derived 생성은 transport 공유와 전달된 belief 반영을 포함한다(`component_maps.py:224-274,486-505`). 따라서 policy에 건넨 mask와 실행 때의 mask가 달라질 수 있는 기존 경로가 있다. Office 두 건에서는 이 불일치를 직접 확인했다. 나머지 세 건의 개별 내부 mask는 재현하지 않았으므로 같은 원인이라고 단정하지 않는다. 운영 코드 변경 금지에 따라 이 문제를 수정하지 않았다. 이 소수 invalid에도 성공과 reward 개선은 유지됐다.

초기 final 검증기는 runtime invalid 0을 “제공 mask 내 선택”과 혼동해 exit 1이었다. 실패 산출물 A/`validation-initial-failed.json`을 보존하고, 두 지표를 분리해 재검증했다. 현재 검증은 모든 선택 시 mask assertion 통과와 실제 runtime invalid 집계를 각각 기록한다. 이를 숨기거나 runtime invalid가 0이라고 바꾸지 않았다.

## 8. 재현 명령, 산출물과 수락 기준

사용 interpreter는 `C:/Users/kylhs/Miniconda3/envs/env_2dsimul/python.exe`다. CPU threads=2, interop=1, NUMBA/OMP/MKL threads=2, `python -B`, `PYTHONDONTWRITEBYTECODE=1`을 사용했고 cache는 A/`cache/`로 보냈다. 초기 탐색의 과거 `.venvs` 경로와 `config.json`은 현재 존재하지 않아 실제 TASK-164 실행 기록의 conda interpreter와 `training_config.json`을 확인해 사용했다. 일반 지침에 적힌 `005_TASK_LOG.md` 및 `002_DECISIONS.md`도 현재 경로가 없어 실제 `template/TASK_LOG.md`, `decision/DECISIONS.md`를 읽었다. 실행 실패를 경로 탐색 결과와 혼동하지 않는다.

각 experiment의 정확한 argv/cwd/env는 해당 폴더의 `command.json`, subprocess exit/timeout/전체 wall time은 `execution-result.json`, stdout/stderr는 `stdout.txt`/`stderr.txt`다. 하네스는 episode마다 590초 hard timeout을 건다. 22개 기본 experiment subprocess가 모두 exit 0이고 timeout은 없었다. 최장 wall time은 374.750초다. 추가 top3 한-step 진단과 38-decision mask 재현도 각각 exit 0이며 10분보다 짧다. 초기 `finalize.py` exit 1과 수정 후 exit 0은 위에 구별했다.

대표 명령은 다음과 같다. CWD는 실제 저장소 루트다.

```text
& 'C:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe' -B 'results\active_exploration\posttraining\TASK165_inference_20261107T154130\experiment.py' --experiment full --method softmax --temperature 1 --seed 20000
& 'C:\Users\kylhs\Miniconda3\envs\env_2dsimul\python.exe' -B 'results\active_exploration\posttraining\TASK165_inference_20261107T154130\experiment.py' --experiment branch --method softmax --resume --limit 400
```

첫 명령은 seed 20001/20002와 RNG `--rng-seed 166`/`167`로 반복했다. 대안은 `--method epsilon`, `--method tabu_cells`, `--method tabu_goals`다. 최초 diagnose 명령은 `--experiment diagnose --method greedy --limit 174`다. 이 증거 폴더의 기존 label은 덮어쓰지 않도록 하네스가 거부한다. 새 재실행은 `experiment.py`만 같은 posttraining 부모 아래 새 이름의 빈 증거 폴더에 복사한 뒤 수행한다. Snapshot 복원 검사를 추가하는 과정에서 reference 검증 분기만 보강했으며 네 행동 선택 방식은 동일하게 유지했다.

| 수락 기준 | 결과 | 근거 |
| --- | --- | --- |
| 실제 고착 forward 전체 분포 | PASS | forward NPZ 9개, 모든 유효 행동 CSV |
| 원래 greedy 및 snapshot 복원 재현 | PASS | 174-decision prefix 및 복원 후 14-decision exact 비교 |
| 같은 고착 state에서 3개 요구 방식 시험 | PASS | branch identity/trace, sampling·epsilon 성공, 방문 경계 셀 실패 |
| 전체 logistics에서 구체적 개선 | PASS | softmax 95.2251%/156, epsilon 95.0680%/222, 목표 tabu 95.0519%/277 |
| office/factory 동일 방식 및 부작용 | PASS | 모든 성공 방법 각 지도 재실행, sampling 3회씩, 작은 coverage 감소와 invalid 별도 보고 |
| 각 episode 10분 이내 | PASS | 22개 receipt, 최대 374.750초 |
| 기존 코드·노트북·runs/results 보존 | PASS | 보호 SHA 및 기존 file inventory 불변 |
| 보고서와 task index | PASS | 이 primary log와 TASK-165-CYCLING append 행 |

검토한 주요 파일은 `AGENTS.md`, `docs/research/spec/001_PROJECT_SCOPE.md`, `docs/research/decision/DECISIONS.md`, `docs/vendor/THIRD_PARTY_ENVIRONMENT.md`, `docs/research/template/TASK_LOG.md`, TASK-164 보고서와 raw evidence, `scripts/task154_posttraining.py`, `scripts/posttraining_frontier.py`, `episode_runtime.py`, `model.py`, `train.py`, `env.py`, `sim2d/{component_maps,external_maps,kernels,knn}.py`, producer config/checkpoint/state, 원래 benchmark identity/results/map reset 기록이다. 사실 근거는 현재 source와 실제 실행 산출물이며 이전 보고서의 결론을 그대로 수치로 대체하지 않았다.

새 파일은 A 아래 실험 하네스, 분석/검증 스크립트, snapshot, forward/trace/receipt/manifest/CSV/PNG와 이 보고서다. 기존 파일 변경은 task index의 신규 append 행뿐이다. Git add/commit/push, 운영 adapter 통합, 노트북 변경을 수행하지 않았다. 생성한 그래프를 직접 열어 coverage 곡선과 실패/성공 종료 구간을 확인했다.

## 9. 최종 결론과 적용 범위

권장하는 첫 변경은 **기존 best checkpoint의 유효 행동 분포에서 T=1로 sampling하는 것**이다. 실험상 기존 API의 `stochastic=True`가 표현하는 categorical readout과 같은 확률적 정책이며, 이 하네스는 재현 가능한 별도 RNG로 구현했다. 재학습이나 새 reward는 필요하지 않았다. Deterministic 실행이 필요하면 최근 제안 목표 12개 tabu도 이번 세 지도에서 성공했으나 logistics decisions/reward는 sampling보다 불리했다. 단순 방문 경계 셀 마스크는 이 사례에서 효력이 없다.

**T=1 sampling으로 logistics coverage를 76.9465%에서 95.2251%로 개선했고 1200 decisions를 156으로 줄였다. 다른 두 지도는 95% 성공, decisions와 reward가 모두 개선됐다. 수치상 저하는 factory 최종 coverage -0.2331%p이며, 소수의 runtime invalid goal도 관측됐다.** Sampling의 3회 반복 평균 logistics coverage는 95.2027%, decisions는 145다.

이는 동일 합성 validation 지도 3개와 하나의 checkpoint에서 수행한 탐색적 추론 변경 결과다. Test/OOD를 열지 않았고, 추가 지도·다른 checkpoint·물리 로봇 일반화나 통계적 성공률을 확정하지 않았다. TASK-164의 local_frontier는 logistics를 56 decisions/reward +237.2042로 성공했으므로, sampling으로 학습 정책의 고착은 해소했지만 해당 기준선보다 효율이 높다는 결과는 아니다. 운영 코드에 반영하는 작업과 드문 info/runtime mask 불일치의 수정은 이번 제약에 따라 남아 있다.
