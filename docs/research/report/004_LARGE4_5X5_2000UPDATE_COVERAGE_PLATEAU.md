# large_4 프리셋 246x146 맵 2000-update 학습 결과와 정체 진단

## 1. 목적과 결론

`notebooks/01_train_2d_ippo.ipynb` 12절(단일 런)에서 `SCALE_PRESET = 'large_4'`로 2026-09-29
14:45:34~15:51:48(약 66분)에 2000 update를 정상 완주한 실행(에러·경고 0건)의 결과를 기록하고,
같은 조건으로 다시 시뮬레이션·재현할 수 있도록 체크포인트·설정·로그 위치를 남긴다.

**결론**: 이 실행은 대규모 환경(246x146, local+KNN+aux 관측, 보상 v2)과 실제 GPU 2000-update
학습 파이프라인 전체가 처음부터 끝까지 에러 없이 작동함을 확인시켜준 유의미한 실행이다. 다만
`best_eval_coverage`가 update 800(0.4632)에서 마지막으로 갱신된 뒤 나머지 1200 update(전체의
60%) 동안 전혀 개선되지 않았고, 목표 커버리지(0.95)에 도달해 종료된 에피소드가 평가 80회
중 단 한 번도 없었다. 4대라는 에이전트 수가 이 맵 크기(기본 타일의 25배 면적) 대비 근본적으로
부족했을 가능성이 가장 유력한 설명이며(6절), `value_loss`가 학습 내내 계속 커지는 것은 스케일
문제와 별개로 짚어볼 잠재 이슈다.

## 2. 실행 설정

| 항목 | 값 |
|---|---|
| 프리셋 | `large_4`(`scripts/nb_settings.py::SCALE_PRESETS`) |
| 에이전트 수 | 4 |
| 맵 | 5x5 타일 = **246x146**(`map_tiles_x=5, map_tiles_y=5`) |
| 관측 | `obs_mode=local`(33x33 크롭) + `neighbor_obs=knn`(`knn_k=8`) + `aux_obs=True` |
| 보상 | `reward_preset=v2` |
| 장애·통신·릴레이 | `fault_preset=none` / `comm_preset=ideal` / `relay_policy=none` |
| 실행 백엔드 | `execution_mode=grid` |
| PPO | `total_updates=2000, rollout_steps=128, ppo_epochs=4, minibatch_size=512, hidden_dim=96` |
| 시드 | 7 |
| 커밋 | `2a0a765`(이 문서를 쓴 시점의 HEAD, 브랜치 정리 후 `061521e` — 006 7절 대응표) |

전체 설정은 `model/20260929_144534_246x146_4agents/config.json`에 그대로 보존돼 있다
(아래 5절).

### 재현 방법

**노트북(권장 — 이 프로젝트는 학습을 백그라운드 셸이 아니라 노트북에서 직접 실행하는 것을
기본으로 한다)**: `notebooks/01_train_2d_ippo.ipynb`에서 3절 `SCALE_PRESET = 'large_4'`, 5절 `SEED = 7`,
`TOTAL_UPDATES = 2000`으로 설정을 확정한 뒤 12절 `nb.start_training(settings, dry_run=False)`.

**명령줄(동등)**:

```powershell
python train.py --num-agents 4 --map-tiles 5x5 --obs-mode local --local-window 33 \
  --neighbor-obs knn --knn-k 8 --aux-obs --reward-preset v2 \
  --total-updates 2000 --rollout-steps 128 --ppo-epochs 4 --minibatch-size 512 \
  --hidden-dim 96 --eval-interval 25 --num-eval-episodes 5 --seed 7
```

같은 시드·같은 커밋이면 `env.py`/`train.py`의 결정론적 규칙(3.4·4절 GUIDE.md 참고)에 따라 동일한
학습 곡선이 재현되어야 한다 — 별도로 재실행해 확인하지는 않았다(미확인).

**[2026-09-30 추가] 재현 확인됨.** 같은 설정으로 `notebooks/01_train_2d_ippo.ipynb` 12절을 다시 돌린
run `masked_ippo_frontier_20260929_162719`(16:27 시작, 커밋 `30c29b9` — `2a0a765` 이후 `train.py`·`env.py`·
`sim2d/`·`episode_runtime.py` 변경 없음)이 이 run과 **비트 단위로 같았다**: `best`/`last` 체크포인트 sha256
일치(`448b5ade…`, `72b368c0…`), `metrics.csv` 바이트 일치, 로그 본문(타임스탬프 제외) 일치. 같은 GPU(CUDA)에서
같은 시드·설정이면 학습 전체가 결정론적으로 재현된다는 뜻이다(다른 GPU·드라이버에서의 재현은 미확인). 이
재실행은 `model/20260929_162719_246x146_4agents/`로 따로 보관했다(내용은 이 run 보관본과 같다).

## 3. 결과

| 지표 | 값 |
|---|---:|
| `best_eval_coverage` | 0.4632(update 800에서 마지막 갱신, 이후 무개선) |
| 최종(update 2000) coverage | 0.4064 |
| 마지막 500 update(평가 20회) 평균 | coverage 0.4057 ± 0.027(표준편차), reward 458.8 ± 35.6 |
| `invalid_goals` | 전 구간 0.00 |
| 평가 종료 방식 | 80회 평가 전부 `steps=120.0`(=`max_episode_steps`) — 커버리지 목표 달성으로 끝난 에피소드 없음 |
| 로그 상 에러·경고 | 0건 |

`best_eval_coverage`가 새로 갱신된 평가(80회 중 18회, 그 외 평가는 이전 최고값 이하):

| update | 평가 coverage(새 최고) | 평가 reward |
|---:|---:|---:|
| 25 | 0.1189 | 103.89 |
| 50 | 0.1248 | 123.74 |
| 75 | 0.1427 | 143.57 |
| 100 | 0.1588 | 159.50 |
| 125 | 0.1632 | 171.88 |
| 150 | 0.1722 | 178.44 |
| 250 | 0.1917 | 203.88 |
| 325 | 0.2223 | 239.25 |
| 350 | 0.2437 | 270.31 |
| 375 | 0.2515 | 258.56 |
| 400 | 0.2946 | 266.89 |
| 425 | 0.3381 | 379.50 |
| 450 | 0.3532 | 381.07 |
| 475 | 0.3663 | 402.47 |
| 700 | 0.4151 | 473.45 |
| 750 | 0.4463 | 512.23 |
| 775 | 0.4521 | 519.02 |
| **800** | **0.4632** | **532.66** |

update 800 이후 2000까지(1200 update) 이 값을 넘어선 평가가 없다.

**[2026-09-30 정정]** 처음 판본은 이 표를 7행으로 요약하면서 update 번호를 모두 한 평가 간격(25)씩 늦게
적었고(예: 800→825), "그 외 구간은 무개선"이라고 잘못 썼다. `metrics.csv`의 각 평가 행에 있는
`best_eval_coverage` 열은 **그 평가 직전까지**의 최고값인데, 이를 그 행의 update에 붙여 읽은 탓이다. 로그
(`Eval | Upd 800 | ... coverage 0.463` 직후 `Best model saved`)와 `metrics.csv`의 평가 `coverage` 열로 다시
만들었다. 결론(정체 시점 이후 60% 구간 무개선)은 바뀌지 않는다.

`value_loss`(train 모드 행, 200 update 간격 샘플):

| update | policy_loss | value_loss | entropy | approx_kl | lr |
|---:|---:|---:|---:|---:|---:|
| 1 | -0.00045 | 54.0 | 5.205 | 0.00001 | 3.00e-4 |
| 401 | 0.00043 | 432.3 | 3.549 | 0.00023 | 2.40e-4 |
| 1001 | 0.00227 | 899.7 | 2.548 | 0.00134 | 1.50e-4 |
| 1401 | -0.00004 | 1340.6 | 2.276 | 0.00042 | 9.00e-5 |
| 2000 | -0.00063 | 1019.4 | 2.553 | 0.00005 | 3.00e-5 |

## 4. 관찰된 패턴

1. **update 425까지 빠르게 학습(coverage 12%→34%)한 뒤 update 800에서 사실상 정체.** `approx_kl`도
   이 구간부터 대체로 0에 가까워, 정책이 더 이상 유의미하게 갱신되지 않는 것으로 보인다.
2. **`value_loss`가 학습 내내 계속 커진다**(update 1: 54 → update 1400: 1341 → update 2000: 1019,
   진동하며 대체로 상승). `policy_loss`는 거의 0 근처에 머무는데 가치 손실만 세 자릿수~네 자릿수로
   치솟는 것은, 가치망이 리턴의 큰 분산을 제대로 못 맞추고 있다는 신호다.
3. **충돌 횟수는 0~245 사이에서 크게 요동**치고 커버리지와 약하게만 관련된다(낮은 충돌 5개 평가의
   평균 커버리지가 조금 더 높긴 하지만 정체의 주된 원인으로 보기엔 근거가 약하다).

## 5. 산출물 위치

| 위치 | 내용 |
|---|---|
| `model/20260929_144534_246x146_4agents/` | `best_masked_ippo_frontier.pth`, `last_masked_ippo_frontier.pth`, 이 실행의 `config.json` 원본, `manifest.json`(git 커밋, sha256, 원본 `runs/`·`logs/` 경로) — `scripts/archive_run.py --run masked_ippo_frontier_20260929_144534`로 생성(처음 이름은 `large4_5x5_local_v2_seed7_2000upd_2a0a765`, 2026-09-30 공용 이름 규칙으로 변경) |
| `logs/20260929_144534_246x146_4agents/train.log` | `train.py`가 항상 자동으로 남기는 사람이 읽는 로그(96,681 bytes, 에러 0건; 처음 경로는 `logs/masked_ippo_frontier_20260929_144534.log`) |
| `runs/masked_ippo_frontier_20260929_144534/` | `config.json`, `metrics.csv`/`metrics.jsonl`(update 2000개 train 행 + 80개 eval 행) |
| `checkpoints/{best,last}_masked_ippo_frontier.pth` | **고정 경로 — 다음 학습이 시작되면 덮어써진다.** 이 결과를 다시 보려면 위 `model/` 경로를 쓴다 |

체크포인트를 다시 불러와 에피소드를 재생하려면(`visualize_episode.py`가 `--num-agents`/`--map-tiles`
등을 따로 주지 않아도 체크포인트에 저장된 학습 당시 설정을 그대로 복원한다 — `load_checkpoint`가
체크포인트의 `config`를 읽어 `cfg_from_dict`로 재구성):

```powershell
python visualize_episode.py --policy trained \
  --checkpoint model\20260929_144534_246x146_4agents\best_masked_ippo_frontier.pth \
  --gif --out-dir visualizations\large4_replay
```

## 6. 다음 단계

**[2026-09-29 추가]** 이 정체에 기여했을 수 있는 구체적 메커니즘 하나(에이전트 2대가 탐사 영역의 약
4분의 1을 서로 중복해서 도는 "경로 shadowing" 현상)를
[005_LARGE4_AGENT_PATH_SHADOWING_ANALYSIS.md](005_LARGE4_AGENT_PATH_SHADOWING_ANALYSIS.md)에서 별도로
분석했다.

**[2026-09-30 추가]** 아래 권고대로 `large_64`(및 조건 4개) 학습을 무인 큐로 예약했다 — 조건·일정·운영 방법은
[006_LARGE64_TRAINING_QUEUE_PLAN.md](006_LARGE64_TRAINING_QUEUE_PLAN.md).

이 프리셋(`large_4`)은 `notebooks/README.md`가 이미 "대규모 환경을 4대로 빠르게 점검하는
스모크/디버깅용"이라고 명시한 설정이다 — 246x146 칸(기본 타일의 25배 면적)을 로봇 4대가 120스텝
안에 95% 덮는 것은 애초에 무리한 목표였을 가능성이 높다. 다음 실행은 **에이전트 수를 맵 크기에
맞춘다**: `large_16`/`large_64`/`large_128` 중 하나로 같은 246x146 맵을 재학습한다(진행 상황은
이 폴더에 `005_...` 번호로 이어서 기록한다).

권장 시작점은 `large_64`다: 4대에서 coverage가 약 0.41(마지막 500 update 평균)에 머문 것을 단순
선형 추정하면(로봇이 늘어난 만큼 훑는 면적이 비례해서 늘어난다는, 혼잡·충돌 비용 증가를 무시한
거친 근사) 목표 0.95에 도달하려면 대략 4 × (0.95/0.41) ≈ 9.3배, 즉 최소 37대 이상이 필요하다는
계산이 나온다. `large_16`(16대, 4배)은 이 추정 아래이므로 여전히 부족할 가능성이 높고, `large_64`
(64대, 16배)가 추정치를 넉넉히 넘는 첫 프리셋이다. 다만 이 추정은 로봇 밀도가 올라갈수록 커지는
충돌·혼잡 비용을 전혀 반영하지 않으므로 실제로는 더 많이 필요하거나(밀도 페널티가 크면), 반대로
지역별 분업 효율이 좋으면 더 적게 필요할 수도 있다 — 직접 돌려서 확인해야 한다. `large_128`은
`large_64` 결과를 본 뒤 필요하면 다음 단계로 시도한다.

이와 별개로, `value_loss`가 계속 불안정하게 커지는 문제는 스케일(에이전트 수) 문제와 독립적으로
남아 있다 — 보상 정규화나 `value_loss_coef`/`value_clip_coef` 조정 여지가 있는지는 이번 로그만으로는
결론 내릴 수 없어 별도 확인이 필요하다(미확인).
