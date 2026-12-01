# 실제 프로토콜 폐루프를 위한 Linux(WSL2) 실험 환경 구축 기록 (2026-12-01)

근거: 후속 조사 `docs/research/proposal/followup_20261201/00_FOLLOWUP_REPORT.md`(실제 프로토콜은 Linux 네임스페이스와 `tc netem` 폐루프로 평가한다는 권고), 결과 문서 `20261201_p1_protocol_results.md`.

## 한 줄 요약

Windows PC 안에 Ubuntu 22.04(WSL2)를 D 드라이브에 설치하고, 지연과 손실을 거는 가상 망(`netns`, `veth`, `netem`)이 동작함을 확인했다. 저장소 복제본도 만들었다. 시험 묶음(`tests/gen3`)은 Linux에서 지도 번들 줄바꿈과 `CLAUDE.md` 부재라는 환경 차이 두 가지를 맞추면 Windows 전용 시험 2건만 실패한다. 코드 결함은 확인되지 않았다.

## 환경

| 항목 | 값 |
|---|---|
| 배포판 | Ubuntu 22.04.5 LTS(ROS 2 Humble 정렬), WSL2, WSL 3.0.1.0, 커널 6.18.58.1 |
| 설치 위치 | `D:\WSL\Ubuntu-22.04`(`wsl --install -d Ubuntu-22.04 --location ... --no-launch`) |
| 자원 | 16코어, 메모리 15 GB(기본값, `.wslconfig` 없음), 가상 디스크 1 TB |
| 망 모사 | `netns`, `veth` 커널 내장. `netem`, `htb`, `tbf`, `ifb`는 모듈이며 `/etc/modules-load.d/netem.conf`로 자동 적재 |
| 망 모사 시험 | 지연 50 ms, 손실 10 %, 100 kbit/s를 건 네임스페이스 두 개 사이 ping 30회: 평균 왕복 60.2 ms, 손실 6.7 %(2/30). 설정값과 일치 |
| 계정 | `oldcast1e`(sudo 그룹), 첫 실행은 일반 PowerShell에서 해야 한다. PowerShell ISE에서는 계정 생성 단계에서 멈춘다 |
| 파이썬 | Miniforge(`~/miniforge3`), 환경 `maslam`(py3.11, numpy 2.4.6, numba 0.67.0, gymnasium 1.3.0, torch 2.13.0 CPU 등 Windows `env_2dsimul`과 같은 버전) |
| 커밋 규칙 훅 | `python scripts/governance/install_hooks.py`로 설치함. 훅 파일이 저장소에 실행 권한 없이(644) 들어 있어 `chmod +x`가 필요하다(없으면 Linux git이 훅을 건너뛴다) |

## 작업 흐름

1. 코드는 Windows 메인 폴더 `projects/MA-SLAM-Goal-Selection`에서 고치고 커밋한다(임시 폴더와 임시 worktree를 쓰지 않는다. 2026-12-01 `.tmp-gen36`, `.tmp-overnight`를 정리함).
2. Linux 복제본 `~/work/maslam`은 `/mnt/c`의 Windows 저장소를 원격으로 삼아 `git pull --ff-only`로 받는다. GitHub로는 보내지 않는다.
3. 정리 시점의 판: `2d-simul-project` `bdde030`(Gen.3.6 병합 완료, 레지스트리 revision은 Gen.3.5 유지).
4. 결과는 `~/maslam_out`(환경변수 `MA_SLAM_GEN3_OUT`)에 쓰고, 보관할 것만 `outputs/gen3/`로 옮긴다.

## 시험 결과 (Linux, `bdde030`, `tests/gen3`)

| 단계 | 결과 |
|---|---|
| 첫 실행 | 수집 오류 10건: `gymnasium` 누락(`requirements.txt`에 있으나 설치 목록에서 빠짐) |
| `gymnasium==1.3.0` 설치 후 | 82 실패, 52 오류, 783 통과 |
| 지도 번들 줄바꿈 적용 후 | 17 실패, 900 통과, 9 건너뜀(327초) |
| `CLAUDE.md` 복사 후(실패가 있던 시험 파일 7개만 재실행) | **2 실패**, 157 통과, 8 건너뜀(44초). 전체 묶음은 다시 돌리지 않았다 |
| 비교: Windows(`e1a4e1d`) | 11 실패, 906 통과 |

### 원인 1: 지도 번들 해시가 CRLF 기준 (약 130건 해소됨)

`assets/map/scale_suite_v2_20261118/bundle_manifest.json`의 파일 해시는 Windows 작업 폴더의 CRLF 줄바꿈 파일의 원시 바이트 기준이다(`catalog.json`: 기록 `9eb2c8a3…`, git 저장본은 LF라서 `c6a38c51…`). Linux에서 그대로 체크아웃하면 `bundle manifest disagreement`로 지도 번들 로딩이 막혀 52건의 오류와 다수의 실패가 났다.

해결: Linux 복제본의 `.git/info/attributes`(저장소에 커밋되지 않는 로컬 규칙)에, Windows에서 CRLF인 `assets/map` 아래 42개 파일을 `text eol=crlf`로 적고 다시 체크아웃했다. 이후 해시가 Windows와 같아졌고(`9eb2c8a3…`) 작업 폴더는 깨끗하다(변경 0). 저장소와 기록은 바꾸지 않았다. 같은 방식으로 새로 복제할 때마다 적용해야 한다.

### 원인 2: 프로젝트 루트 판정에 쓰는 `CLAUDE.md`가 git에 없음 (15건 해소됨)

노트북 도구(`sim2d_gen3/nbtools/common.py`의 `is_project_root`)는 `sim2d_gen3/__init__.py`와 `CLAUDE.md`(또는 `pyproject.toml`)가 있는 폴더를 프로젝트 루트로 판정한다. `CLAUDE.md`는 `.gitignore` 49행에 들어 있어 복제본에 없었고, 그래서 `find_root`와 노트북 점검 시험 15건이 "프로젝트 루트를 찾지 못했다"로 실패했다(`test_nbtools_common` 2건, `test_notebook_10`~`13` 8건, `test_role_notebooks` 5건).

해결: Windows 메인 폴더의 `CLAUDE.md`를 Linux 복제본으로 복사했다. 이 파일은 계속 ignore 대상이므로 `git status`는 깨끗하다. 새로 복제할 때마다 복사해야 한다.

정정: 처음에는 폴더 이름(`MA-SLAM-Goal-Selection`)과 환경 이름(`env_2dsimul`) 가정이 원인이라고 판단해 폴더와 conda 환경 이름을 Windows와 같게 바꿨다. 바꾼 뒤에도 같은 17건이 실패해서 오류 메시지를 다시 읽고 원인이 `CLAUDE.md` 부재임을 확인했다. 이름 변경이 필요했는지는 따로 검증하지 않았으며, Windows와 같은 이름이라 유지한다(루트 폴더 `~/work/MA-SLAM-Goal-Selection`, 환경 `env_2dsimul`).

### 원인 3: 환경과 무관하거나 Windows 전용인 시험 2건

- `test_map_suite::test_rebuilt_tiny_bundle_is_byte_identical_for_shared_ids`: 지도를 다시 만들면 내용 해시(`content_sha256`)와 형상 해시(`geometry_hash`)는 11개 모두 기록과 같고, 압축 파일(`prepared_sha256`)의 바이트만 11개 모두 다르다. Windows에서는 11개 모두 같다. zlib 버전은 양쪽 1.3.2로 같다. 압축 파일 머리의 운영체제 표시 필드 차이로 **추정**하며 확인하지 않았다. 지도 자체는 같으므로 평가 결과에는 영향이 없다고 본다.
- `test_nbtools_common::test_safe_join_rejects_escapes[C:/abs]`: `C:/abs` 같은 드라이브 경로를 막는 시험이라 Windows 경로 의미에서만 성립한다. Linux에서는 상대 경로로 해석되어 실패한다.

두 시험은 Linux 실험의 유효성과 무관하다. 시험 쪽을 OS별로 조건 처리할지는 정하지 않았다.

## Windows와 Linux 평가 결과 대조 (2026-12-01)

같은 평가를 양쪽에서 실행했다: `eval_suite.py --split val_v2 --policy r1_local_window --rules off --link-profile rate1e4 --protocol e2e_message_arq --encoding compact --seeds 0 --max-maps 2`. 결과 파일과 비교 스크립트는 `outputs/gen3/wsl_check/`(`check_win.jsonl`, `check_linux.jsonl`, `compare.py`, git 추적 대상 아님)에 있다.

| 지도 | D95 Windows | D95 Linux | 감사 A1 기록 |
|---|---|---|---|
| `synthetic_factory__n016_b210000` | 79 | 79 | 79 |
| `synthetic_factory__n016_b210001` | 46 | 46 | 46 |

행 전체를 필드별로 비교하면 D95, 걸음 수, 커버리지, 충돌, 통신 통계, 정보 구조가 모두 같다. 다른 필드는 3개다.

- `per_decision_inference_ms`, `policy_ms_per_decision`: 실행 시간이라 달라지는 것이 정상이다.
- `env.harness_sha256`: 평가 스크립트 `eval_suite.py`의 원시 바이트 해시다. Windows 값은 작업 폴더(CRLF) 파일의 해시와, Linux 값은 LF로 정규화한 해시와 각각 일치함을 확인했다. 줄바꿈 차이일 뿐이다.

범위: 2개 지도, 시드 1개, 규칙 정책 1개다. 다른 정책, 링크 프로필, 학습 정책에서의 동일성은 확인하지 않았다. 다만 `harness_sha256`이 OS마다 달라지므로, Windows와 Linux 결과를 한 표에 섞는 비교 도구가 이 필드로 "같은 하니스인지"를 검사한다면 줄바꿈 정규화가 필요하다(해당 도구는 확인하지 않았다).

## 아직 하지 않은 것

- 시험 묶음 전체 재실행(지금은 실패가 있던 파일 7개만 재실행했다).
- 실제 프로토콜용 가상환경(`~/venvs/realproto`: aioquic, paho-mqtt, amqtt, cyclonedds, cryptography, numpy) 구성. `eclipse-zenoh`는 설치 승인 후.
- 실제 프로토콜 폐루프 실험(CL-NSE) 설계 확정과 `.wslconfig`(메모리 한도, 스왑 위치) 결정.
- ROS 2 Humble 설치는 필요해질 때 한다.

## 알려진 함정

- `.gitignore`에 들어 있는 로컬 파일(`CLAUDE.md`, `AGENTS.md`, `docs/NOTE.md`, `assets/map/raw/` 등)은 복제본에 없다. 현재까지 시험이 요구한 것은 `CLAUDE.md`뿐이다.
- PowerShell ISE는 대화형 입력을 받지 못한다. WSL 첫 실행은 일반 PowerShell이나 Windows Terminal에서 한다.
- Windows `core.autocrlf=true`와 줄바꿈: 해시를 원시 바이트로 보는 파일(지도 번들)은 Linux에서 위 로컬 규칙이 필요하다. 소스 해시는 CRLF를 LF로 정규화해 계산하므로(`manifest.py`) 영향이 없다.
- `benchmark_p1_matrix.py`의 메모리 점검은 Windows 전용 호출을 써서 Linux에서는 건너뛴다. 병렬 실행 시 `htop`으로 직접 본다.
