# S3-IMPL 보고: 하이브리드 공유 규약 hybrid_rah 구현 (Gen.3.7, 2026-12-02)

## 1. 커밋 (가지 2d-simul-project, push와 태그 없음)

| 커밋 | 내용 |
|---|---|
| `ad773ad` | feat(share): `HybridRahPolicy`, `transport.abandon`과 `rtt_estimate`, 콜백 차단과 지문 보강, `levels` 가드, 시험 1~26번(`tests/gen3/test_share_hybrid.py`), 기존 시험 두 곳 보강 |
| `f6b484e` | perf(share): 중계 모드에서 후보를 한 번만 훑고 창 묶음을 정렬 순서대로 자름, 관문 (b) 크기 인코딩 생략 조건. 메시지·칸·순서 불변 |
| `0d1935e` | feat(gen3): `benchmark_s3_tune.py`, `benchmark_s3_queue.py`, `analysis/g3_decide.py`, `arm.all_pairs_identity_of_row`, `run_benchmark.py`의 `--checkpoints` 전달, 시험 27~38번(`tests/gen3/test_s3_decide.py`), 실제 행 고정 입력 `tests/gen3/fixtures/s3_real_rows.jsonl` |
| `995a36a` | docs(governance): Gen.3.7 선언 문서에 S3 범위와 새 스크립트 경로 추가 |

- 세대 검사기 D1(한 커밋 한 세대) 때문에 선언 문서를 따로 커밋했다. 그래서 `0d1935e` 메시지 끝 문장("record the S3 scope in the Gen.3.7 declaration")은 실제로는 다음 커밋 `995a36a`의 내용이다.
- 최종 HEAD 트리 `29410598`은 회귀와 시험을 돌린 트리와 같다.
- `docs/governance/VERSIONS.md` 행은 추가하지 않았다(선언 문서 "마무리" 절대로 태그 시점).

## 2. 구현 규모

- 구현 추가 2,383행, 삭제 9행(주석·설명 포함). 명세 추정 약 1,280행보다 크다. 실행기에 2단계 동결 기록과 실효 설정 기대값 계산, 판정기에 보고 항목(검열 민감도, 6단계 표시, 제거 비교, 보조 팔)이 들어갔기 때문이다.
  - `sim2d_gen3/share.py` +652(하이브리드 정책, 순수 함수, 스키마와 교차 검사), `transport.py` +39, `env.py` +12, `levels.py` +12, `share_baselines/arm.py` +28
  - `scripts/gen3/benchmark_s3_tune.py` 502, `benchmark_s3_queue.py` 579, `analysis/g3_decide.py` 566, `run_benchmark.py` +2
- 시험 추가 1,654행.

## 3. 명세 시험 38개

- 38개 모두 명세의 이름 그대로 구현했고 모두 통과했다.
  - `test_share_hybrid.py`: 1~26번(매개변수화 포함 36건) + 18번 보조 `test_transport_abandon_tcp_waiting_and_inflight`
  - `test_s3_decide.py`: 27~38번(12건) + 28번 보조 `test_g3_fail_injection_statistics`(통계 사유 5개를 하나씩 주입)
- 기존 시험 보강: `test_default_policies_are_not_guarded`(제안 정책은 집행 경로를 탄다), `test_app_ledgers_balance`(명세 C3 행대로 하이브리드 에피소드 추가).
- 최종 트리 사본(`git archive`)에서 공유·S3·실행기·전송 시험 199개 통과.
- `tests/gen3` 전체(도구 커밋 트리 사본, 최적화 전 share.py): 1,341 통과, 22 실패, 12 건너뜀. 22건(노트북 10~13, 역할 노트북, 지도 스위트 통계, 아레나 목록, `find_root`)은 변경 전 커밋 `107da0a` 사본에서도 똑같이 22건 실패한다. 임시 폴더 사본이라는 실행 위치에 의존하는 기존 실패이며 이번 변경과 무관하다.

## 4. 102쌍 회귀

- 절차대로 `git archive`를 시스템 임시 폴더에 풀어 `--root`, `--ref-commit 96e920d190de26a7a076a826e34242d800038f21`, 8조각, 스레드 1로 실행했다.
- `cmp3_0~7.json`: 핵심 커밋 `ad773ad`와 같은 트리(`b851af3`, 커밋 전에 같은 트리로 만든 임시 커밋 객체 `452a828`로 실행). 8/8 PASS, 비교 102, 불일치 0, 문제 0.
- `cmp4_0~7.json`: 최적화와 도구까지 넣은 최종 트리(`2941059`). 8/8 PASS, 비교 102, 불일치 0, 문제 0.
- 위치: `outputs/gen3/gen37_regress_20261202/`(실행 기록 `cmp3_run.log`).

## 5. 스모크 (train_v2 지도 1장, 시드 0, R1, 지평 1200, 조건마다 1 에피소드, 판정에 쓰지 않음)

| 조건 | 중계 모드 로봇-초 비율 | 시운전 값 | ρ̂ 최댓값 | 정지 포기 | 생성 응용 바이트 | 벽시계(초) |
|---|---|---|---|---|---|---|
| rate1e4 | 1.000 | 0.981 | 1.728 | 74 | 2.18 MB | 28.4(최적화 뒤 21.7) |
| rate1e5 | 0 | 0 | 0.187 | 1,979 | 2.40 MB | 27.0 |
| loss30 | 0 | 0 | 0.017 | 4,089 | 2.63 MB | 31.0 |
| `sub_ghz_lowrate` | 1.000 | 1.000 | 3.84 | 15,920 | 15.68 MB | 515.3(최적화 전) |
| `cluttered_degraded` | 0 | 0 | 0.077 | 0 | 1.80 MB | 23.0 |
| `wifi24_office` | 0 | 0 | 0.097 | 0 | 3.14 MB | 39.9 |
| `wifi5_office` | 0 | 0 | 0.097 | 0 | 2.33 MB | 28.0 |

- 모드 비율은 사전 산술과 맞는다(rate1e4는 시작 때 고립 로봇이 없어 1.000).
- 판정에 쓰지 않는 관찰 두 가지(조정 전에 확인을 권한다):
  1. `sub_ghz_lowrate`에서 정지 포기 15,920회, 중복 칸 비율 0.93, 평균 지연 28.8초, 생성 바이트 15.7 MB였다. 명세 2.2절 표의 현행 평균 5.08 MB와 비교하면 약 3배라 G3 (c)가 위험하다. 한 채널을 16대가 나누는 혼잡에서 지연이 T_hi(30초)를 넘는 메시지가 많아 포기와 재발행이 겹치는 모습이다(명세 15절 위험 5). 기본값(T_lo 5, κ 4, W 3)의 결과이며, 격자의 W 1, T_lo 10이 덜할 수 있다. 에피소드 시간도 사전등록 추정 64.9초보다 길다(최적화 뒤 미측정).
  2. 직접 모드 요약: 성분 구성이 자주 바뀌는 조건에서 "새 구성원이면 즉시" 규칙 때문에 요약이 많다. wifi5 짧은 실행(56결정)에서 요약 5,082개, 0.53 MB(생성 2.33 MB 중). 명세대로 구현했다.

## 6. 조정과 평가를 돌릴 명령 (Ubuntu 복제본, 감사와 팔 소스 동결 뒤의 커밋에서)

```
export MA_SLAM_GEN3_OUT=~/maslam_out/s3_tune_<YYYYMMDD>
python scripts/gen3/benchmark_s3_queue.py freeze --stage tune    # phase2_freeze에 조정 계획, 기대값, 하네스·소스·팔 소스 해시 기록 -> 커밋
python scripts/gen3/benchmark_s3_queue.py plan --stage tune
python scripts/gen3/benchmark_s3_queue.py run --stage tune        # 40조각(CUR 1 + H 12 + TCP 12 + DDS 6 + E2E 9), 동시 10개
python scripts/gen3/benchmark_s3_tune.py select --write           # phase2_freeze.selected 기록 -> 커밋
python scripts/gen3/benchmark_s3_queue.py freeze --stage eval     # 평가 계획과 기대값, phase 2 -> 커밋
export MA_SLAM_GEN3_OUT=~/maslam_out/s3_eval_<YYYYMMDD>
python scripts/gen3/benchmark_s3_queue.py plan --stage eval
python scripts/gen3/benchmark_s3_queue.py run --stage eval        # 필수 280조각, 조건부 최대 70조각씩, 선택 14조각
python scripts/gen3/benchmark_s3_queue.py analyze --stage eval    # G3 보고(<출력>/analysis/g3_report.json)
```

- `status --stage ...`로 진행을 본다. `STOP_QUEUE` 파일로 멈춘다. 자식 실행기는 `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1`로 뜨고 표준 출력을 버린다.
- 판정기는 대기열 종료 기록(`queue_state.json`의 `ended`)이 있어야 계산한다. 조정 선택기도 같다.

## 7. 명세 해석이 필요했던 지점

1. 창 W: 한 마이크로스텝에 같은 쌍으로 관문을 통과하는 동안 최대 W개 묶음을 만든다(A1 출력 "서로 겹치지 않는 칸 묶음 최대 W개"). 한 스텝 한 개로 읽을 수도 있다.
2. 관문 (c)에서 r̂_i가 정의되지 않으면(이웃 없음) 막는다. T_stall은 속도를 모르면 T_hi.
3. n̂_dom: 지도 대각선은 자기 믿음의 모양 x 칸 크기. S-I0(`i0_positions=False`)이면 위치를 읽지 않고 F̂ + 1(명세 5.2절 상한).
4. 첫 enqueue의 전환 시각 s_i는 그 호출의 t(환경에서는 0).
5. 직접 모드 선택은 대기 목록을 앞에서부터 훑다가 상한(400칸)을 채우면 멈춘다. 영구 삭제(has에 있는 칸)는 훑은 부분에만 적용되고 나머지는 다음 선택에서 지운다(보내는 칸은 같다).
6. 관문 (b)에 걸린 요약은 표시해 두고 다음 마이크로스텝에 주기와 무관하게 다시 본다.
7. `abandon`이 대기열의 메시지를 지우면 연결 대기열을 다시 방출한다(머리가 빠진 경우에만 실제로 바뀐다). "출발지가 아닌 키"는 모르는 키로 처리했다(재확인 유의 사항 3과 같음).
8. `run_benchmark.py`는 계획에 `checkpoints` 키가 있을 때만 `--checkpoints`를 넘긴다(기존 계획 불변). S3 계획에만 넣는다.
9. 2단계 동결 형식: `phase2_freeze.plans`와 `s3_expect`는 단계별 사전(`tune`, `eval`). 하네스·소스 묶음·팔 소스 해시는 조정 동결 때 쓰고, 평가 동결 때 같은지 대조한다(다르면 거부). 소스 묶음은 S1 v3 범위에 `sim2d_gen3/share_baselines/*.py`를 더했다(하이브리드가 `OptionSpec`과 `can_send_map`을 쓴다).
10. 조정의 "재실행 뒤에도 실패"는 대기열의 최종 실패 조각(`failed_final`)으로 본다(조각 = 후보 하나).
11. 사전등록 5.5절 "공통 선택식"은 네 방법(H, TCP, DDS, E2E)에 같은 식을 쓴다는 뜻으로 읽고 `benchmark_s3_tune.selection_rule`로 구현했다. 행 검사(D95와 검열, 25결정 바이트)는 `tune_select`의 `check_d95_censor`와 `_episode_of`를 그대로 쓴다.
12. 판정기에서 동결·값 규칙으로 걸러진 우선순위 1 행은 결측(FAIL-DATA)으로 다시 세지 않는다(시험 28번 "그 코드만 나옴").
13. 판정 통계: 동결·조정·키·결측·값 사유가 있으면 통계를 계산하지 않고 그 사유만 낸다.

## 8. 재확인(A-S3b) 비차단 유의 사항 5건 처리

| 번호 | 처리 |
|---|---|
| 1 | 처리. 조정 후보와 판정 팔을 (조건, `arm_id`, `protocol_params`)로 찾는다. CUR과 E2E00처럼 실효 설정이 같은 경우는 `protocol_params` 유무와 값으로 가르고, 조건 안 `arm_id` 유일성을 강제하지 않는다. 판정기는 단위 소속(계획의 조건 -> 팔)으로 팔을 정한다. 실제 행 고정 입력(CUR, E2E00 같은 `arm_id`)으로 시험한다. |
| 2 | 처리. `gen2.protocol_config`를 `arm.protocol_record_of_config`로 `transport.protocol_record` 형으로 정규화한 뒤 `arm.arm_identity`를 계산하고(`arm.all_pairs_identity_of_row`), `gen2.share.policy == "all_pairs"`와 기본 요약 키도 확인한다. |
| 3 | 처리. `_transport_mark`는 `_drops.get("abandoned", 0)`로 키를 만들지 않는다. `abandon`은 모르는 키와 `pending`이 아닌 키에서 False, 상태 불변(시험 18, 19번). |
| 4 | 처리. 조정 선택기와 판정기가 `tune_select.check_d95_censor`(지평 1200, 짧은 궤적 검열 거부)를 그대로 쓴다(시험 34번 "short censored"). |
| 5 | 미처리(범위 밖). 2단계 동결 커밋에서 사전등록 5.4절 또는 5.5절에 교환 완료율 0.50 필터 메모 1줄을 덧붙인다. 조정 선택기는 교환 완료율을 읽지 않으므로(네 방법 모두 미정의) 영향이 없다. |

## 9. 남은 일

- 독립 감사(구현), Gen.3.7 팔 소스 동결 기록(선언 문서 "동결 기록" 절), 그 뒤 6절의 조정 동결과 실행.
- 5절 관찰 1(sub_ghz 포기 폭증과 바이트, 시간)을 조정 전에 볼지 결정.
- 05 노트북 6절 시연 셀(총괄 배정 예정), `VERSIONS.md` 행(태그 시점).
