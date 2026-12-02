# Gen.3.7 정식 회귀 기록 (2026-12-02)

근거: 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 15.3절(회귀 동결), 계약 C10, 도구 `scripts/gen3/regress_gen37.py`(커밋 71d423e).

## 한 줄 요약

기존 공유 정책 102개 에피소드를 개정 전 코드(96e920d)와 현재 코드(71d423e)로 각각 돌려 지문을 대조한 결과, 102쌍 모두 일치했다(불일치 0, 검사 문제 0). 두 코드는 `sim2d_gen3/env.py`, `sim2d_gen3/experiment/levels.py`, `sim2d_gen3/share.py`, `sim2d_gen3/transport.py` 네 파일이 다르다.

## 표본

- 지도: val_v2 `map_id` 정렬 앞 3장
- 시드: 0
- 정책: R1, R1+AB
- 팔 8개: `all_pairs` json/compact, `neighbor_relay`, `_cap`, `_dedup`, `_prio`, `_sync`(주기 40), `_syncb`
- 프로필: rate1e4, wifi5_office
- 추가 표본: `_prio` x `tcp_like` x rate1e4

합계 102 에피소드다.

## 지문

에피소드마다 다음을 비교했다.

- 조건
- 처음 난수 상태
- 결정마다 원정밀도 탐색률
- 로봇별 이동 칸 수와 신지식
- 믿음과 위치의 누적 해시
- 끝 상태: D95, 검열, 단계, 응용 장부, 무선 시도 바이트, 폐기 사유, 재전송 수, 전송·환경 난수 상태, 믿음 해시

## 실행

| 항목 | 값 |
|---|---|
| 기준 | `git archive 2993206^`(= 96e920d190de26a7a076a826e34242d800038f21)를 시스템 임시 폴더에 풀어 `--root`로 적재, `--record`를 8조각으로 실행(12:06:50 종료) |
| 현재 | `git archive 71d423e`를 시스템 임시 폴더에 풀어 `--root`로 적재. 메인 폴더의 미커밋 변경을 배제하려는 것이다. `--compare`를 8조각으로 실행 |
| 실행 환경 | Windows, `env_2dsimul`, `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1` |
| 결과 | 8조각 모두 PASS. 비교 102, 불일치 0, 문제 0 |
| 원본 | `outputs/gen3/gen37_regress_20261202/`(`pre_*.json`, `cmp_*.json`, 로그. git 추적 대상 아님) |

## 참고

- 첫 비교 실행은 기준 파일 목록을 쉼표로 이어 넘길 때 Git Bash가 첫 경로만 Windows 형식으로 바꿔 파일을 찾지 못했다(코드 결과와 무관한 실행 오류). 경로를 `C:/` 형식으로 넘겨 다시 실행했다.
- S3 하이브리드 구현이 `share.py`, `transport.py`, `env.py`를 다시 바꾸므로, 그 뒤 같은 기준(`pre_*.json`)으로 `--compare`만 다시 돌려 불변을 확인한다.
