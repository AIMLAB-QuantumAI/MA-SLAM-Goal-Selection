# 이름 변경 계획: 코드명 gen2 → gen3 (Gen.3.1 개정, 실행하지 않음)

작성 2026-11-19, 작업 GOV0. **이 문서는 계획이다. 이 작업에서는 아무 이름도 바꾸지 않았다.**

## 1. 목적

Generation 3의 코드명 `gen2`가 공식 번호의 Generation 2(노트북 06~09)와 겹친다. 코드명을 `gen3`로 바꿔 경로·식별자·문서가
공식 번호와 같아지게 한다.

## 2. 실행 시점(조건 모두 충족)

1. 실제 규모 평가와 파일럿(`outputs/gen2/real_scale_20261119/`의 학습·평가)이 끝났다.
2. 재감사 X7이 통과했다(X7은 지금 경로를 읽는다).
3. 돌고 있는 학습·평가 프로세스가 없다(이름이 바뀌면 실행 중인 import와 재개 경로가 깨진다).
4. 직전 상태가 커밋되어 있고 백업 브랜치 `backup/<날짜>-rename-gen3`를 만들었다.
5. Gen.3.1 개정 선언(`generations/revisions/Gen.3.1.md`)이 승인되었다.

## 3. 영향 범위(2026-11-19 읽기 전용 집계, .py·.ipynb·.md·.json, `__pycache__` 제외)

| 대상 | 정의 위치 | 참조 파일 수(참조 수) |
| :--- | :--- | :--- |
| 패키지 `sim2d_gen2` | `sim2d_gen2/`(파이썬 53개) | `sim2d_gen2` 30(198), `scripts/gen2` 9(72), `tests/gen2` 46(315), 노트북 4(30), docs 39(341) |
| 디렉터리 `scripts/gen2` | 10개 | `sim2d_gen2` 9(15), `scripts/gen2` 9(36), `tests/gen2` 2(2), 노트북 4(11), docs 32(101) |
| 디렉터리 `tests/gen2` | 47개 | `sim2d_gen2` 5(5), `scripts/gen2` 1(1), 노트북 1(1), docs 33(163) |
| 클래스 `Gen2Env` | `sim2d_gen2/env.py` | `sim2d_gen2` 12(29), `scripts/gen2` 4(6), `tests/gen2` 6(33), 노트북 3(3), docs 18(54) |
| 결과 루트 `outputs/gen2` | `sim2d_gen2/nbtools/common.py` 305행 | `sim2d_gen2` 2(4), `scripts/gen2` 4(4), `tests/gen2` 4(6), 노트북 4(4), docs 18(65) |
| 환경변수 `MA_SLAM_GEN2_*` | `manifest.py` 56~57행 등 | `sim2d_gen2` 9(25), `scripts/gen2` 6(23), `tests/gen2` 5(9), 노트북 4(19), docs 15(29) |
| 식별자·이름 조각 `_gen2_` | 실행 이름 태그(`..._gen2_b0_nominal_...`), 함수 이름 | `sim2d_gen2` 7(153), `scripts/gen2` 7(29), `tests/gen2` 10(24), 노트북 3(9), docs 28(72) |
| 형식 이름 `gen2_run_manifest_v1`, `gen2_eval_condition_v1` | `manifest.py` | 1(2). **바꾸지 않는다**(기록된 형식 이름) |
| 노트북 파일 이름 `10_gen2_*`~`13_gen2_*` | 생성기 `scripts/gen2/build_notebook_1x.py` | 역할 노트북 조립 때 함께 처리(이 개정에서 노트북 파일 이름은 그대로 둘 수 있음) |

봉인 공유(`sim2d/`, 루트 원본)와 Generation 1·2 코드에는 `sim2d_gen2`·`scripts/gen2` 참조가 없다(정적 임포트 조사). 따라서 이 개정은
Generation 3 소유 파일만 바꾸면 된다(규칙 D·E·F와 충돌 없음).

## 4. manifest와 옛 기록의 처리(가장 큰 위험)

`sim2d_gen2/experiment/manifest.py`의 소스 정체성은 `SOURCE_FILES`(파일 경로 목록)의 **(경로, 정규화 해시) 쌍을 정렬해 해시**한다
(`source_identity_normalized`, 259~263행). `EVAL_CONDITION_SOURCE_FILES`도 같다. 경로가 바뀌면 내용이 같아도 `files_sha256`과
`eval_condition_sha256`이 달라져, 옛 체크포인트의 재개와 옛 결과 행과의 평가 조건 비교가 모두 "불일치"가 된다.

제안(택일, 결정 필요 G-2):

| 안 | 방법 | 장점 | 단점 |
| :--- | :--- | :--- | :--- |
| A. 논리 경로 고정 | 해시 계산에 쓰는 경로 키를 옛 이름(`sim2d_gen2/...`)으로 고정하는 대응표를 두고, 실제 파일은 새 경로에서 읽는다. 해시 방식 이름은 그대로 | 옛 기록과 값이 같아 비교가 그대로 된다 | 대응표를 영구히 유지해야 한다 |
| B. 새 해시 방식 | `SOURCE_HASH_SCHEME = "lf-normalized-v2-pathmap"`을 만들고 결과 행에 방식을 적는다. 옛 행은 옛 방식으로, 새 행은 새 방식으로 비교하고 둘 사이는 경로 대응표로 다시 계산해 대조 | 새 기록이 실제 경로를 반영 | 비교 코드가 두 갈래가 된다 |
| C. 정체성에서 경로 제거 | 내용 해시만 정렬해 쓴다 | 이름 변경에 강하다 | 파일 역할이 바뀌어도 모를 수 있고, 옛 기록과 다시 계산해야 한다 |

권장: **A**(이미 `lf-normalized-v1`으로 옮긴 직후라 방식을 또 늘리지 않는다). 옛 체크포인트·결과 행은 고치지 않는다.

## 5. 호환 안내 모듈 설계

```
sim2d_gen3/                  실제 패키지(옛 sim2d_gen2의 내용을 git mv로 옮김, 이력 보존)
sim2d_gen2/__init__.py       호환 안내: 경고를 한 번 내고 sim2d_gen3를 재노출
```

`sim2d_gen2/__init__.py`는 `warnings.warn("sim2d_gen2는 sim2d_gen3의 옛 이름이다(Gen.3.1)", DeprecationWarning, stacklevel=2)` 뒤
`sys.modules`에 하위 모듈 별칭을 건다(`importlib.import_module("sim2d_gen3.<x>")`를 `sim2d_gen2.<x>`로 등록하는 메타 경로 찾기
또는 하위 모듈마다 얇은 재노출 파일). 피클로 저장된 객체(체크포인트 안의 클래스 경로)가 있으면 옛 경로가 반드시 풀려야 하므로
메타 경로 찾기 방식을 쓴다. `Gen2Env`는 `Gen3Env`의 별칭으로 남긴다. 환경변수는 `MA_SLAM_GEN3_*`를 먼저, 없으면 `MA_SLAM_GEN2_*`를 읽는다.
호환 모듈은 Gen.3.2 이후 한 개정 동안 유지하고 제거는 별도 개정으로 한다.

## 6. 순서(Gen.3.1 한 커밋 묶음, 커밋은 의장)

1. 백업 브랜치, `checkpoint_status.py`로 미커밋 0 확인.
2. `git mv sim2d_gen2 sim2d_gen3`, `git mv scripts/gen2 scripts/gen3`, `git mv tests/gen2 tests/gen3`(이력 보존).
3. 코드 안 참조 일괄 치환(위 3절 대상, 형식 이름 제외), `Gen2Env` 별칭, 환경변수 이중 읽기, 결과 루트 기본값을 `outputs/gen3`로.
4. manifest 4절 안 A 구현과 시험(옛 manifest 하나를 고정 자료로 두고 같은 값이 나오는지).
5. 호환 모듈 `sim2d_gen2/` 추가.
6. 노트북 생성기 갱신 뒤 노트북 10~13 재생성(출력 비움, 내용 차이가 이름뿐인지 diff로 확인).
7. 레지스트리: Generation 3 `code` glob을 `sim2d_gen3/**`, `scripts/gen3/**`, `tests/gen3/**`로, 호환 모듈은 Generation 3 소유로 남김.
   `naming.json` 전환 예외에서 `scripts/gen2/**`, `tests/gen2/**` 제거.
8. 시험: `tests/gen3/` 전체(이 개정은 Generation 3 시험만 돌린다), 거버넌스 시험, 검사기 `--staged`.
9. 문서: 새 문서만 새 이름. 기존 문서(감사·노트)는 고치지 않고 `GLOSSARY.md`의 별칭으로 대응.
10. `VERSIONS.md` 행 추가, 감사 PASS 뒤 태그 `Gen.3.1`.

## 7. 위험과 되돌리는 법

| 위험 | 대응 |
| :--- | :--- |
| 실행 중 프로세스의 import·재개 경로가 깨짐 | 2절 조건 3. 시작 전 프로세스 목록 확인 |
| 옛 체크포인트 재개·평가가 manifest 불일치로 거부 | 4절 안 A. 고정 자료 시험 |
| 피클된 클래스 경로를 못 찾음 | 메타 경로 찾기 호환 모듈 |
| 노트북·문서의 경로 문구가 어긋남 | 생성기 재생성, 문서는 별칭표로 대응 |
| autocrlf로 이동 파일의 줄바꿈이 바뀜 | 정규화 해시(`lf-normalized-v1`)로 비교, `git diff --stat`으로 내용 차이 확인 |

되돌리기: 개정 커밋 하나를 `git revert`하거나 백업 브랜치로 돌아간다(커밋 전이면 `git mv`를 반대로). 결과 파일은 옮기지 않으므로
결과 쪽 되돌림은 필요 없다.

## 8. 실행 기록(2026-11-19, Gen.3.1)

이 계획은 2026-11-19에 실행했다. 실제로 한 일과 계획에서 달라진 점은 다음과 같다.

- 실행 전 조건: 평가·학습 프로세스 없음, 직전 상태 커밋(`c726106`), 백업 브랜치 `backup/20261119-rename-gen3`, 변경 전 `tests/gen2` 719개 통과.
- `git mv`로 `sim2d_gen2` -> `sim2d_gen3`, `scripts/gen2` -> `scripts/gen3`, `tests/gen2` -> `tests/gen3`(이력 보존). 코드 98개 파일의 이름을 일괄 치환했다.
- **바꾸지 않은 이름(기록된 형식 이름).** 결과 행·manifest·체크포인트·노트북 메타데이터에 적히는 `gen2_*_v1` 형식 이름, 결과 행의 `gen2` 키와
  `gen2_episode` 키, `gen2:` 정책 접두사, `gen2_checkpoint` 종류, `gen2_eval_suite` 하네스 이름, `gen2_notebook` 메타데이터, 로거 접두사 `gen2_learn.`,
  노트북 파일 이름 `10_gen2_*`~`13_gen2_*`. 이것들을 바꾸면 이미 저장된 결과를 읽지 못한다. 남은 `gen2` 문자열은 모두 이 범주이고(따옴표로 묶인 키 94곳 포함)
  `tests/gen3/test_rename_compat.py`가 형식 이름을 고정한다.
- **4절 manifest 안 A(논리 경로 고정)는 쓰지 않았다.** 이유: 이름 변경으로 소스 파일의 내용(import 줄, 클래스 이름)이 바뀌어 내용 해시가 어차피 달라진다.
  경로 키만 옛 이름으로 고정해도 옛 기록의 해시가 다시 나오지 않으므로 대응표를 영구히 유지할 이득이 없다. 새 코드는 실제 경로(`sim2d_gen3/...`)로 소스 정체성을 계산한다.
  결과: 이름 변경 이전에 만든 결과 행과 체크포인트(J1d 평가 행, B0 파일럿 포함)는 이름 변경 이후 코드가 만든 행과 `eval_condition_sha256`이 달라 짝 비교가 거부된다.
  확증 평가는 이름 변경 이후 코드로 기준선과 모델을 함께 새로 돌려야 한다.
- 환경변수는 `sim2d_gen3/__init__.py`가 `MA_SLAM_GEN2_*`를 `MA_SLAM_GEN3_*`로 복사해 읽는다(새 이름이 이미 있으면 덮지 않는다). 노트북 첫 셀은 두 이름을 모두 본다.
- 호환: `sim2d_gen2/__init__.py`(경고 한 번, 하위 모듈 별칭), `Gen2Env`, `train_gen2` 별칭. 피클에 옛 모듈 경로가 있어도 새 클래스로 풀린다.
- 기본 결과 루트는 `outputs/gen3`로 바꿨다. 기존 결과 `outputs/gen2/real_scale_20261119/`는 옮기지 않았다(기록된 절대 경로가 있음). 노트북에서 보려면 `MA_SLAM_GEN3_OUT`을 그 폴더로 지정한다.
- 노트북 10~13은 생성기로 다시 만들었고 변경 줄은 이름 치환 67줄과 옛 환경변수 대체 4줄이다.
- 레지스트리(Generation 3의 `code`·`tests`·`revision`)와 `naming.json`(전환 예외를 새 폴더로)을 갱신했다. 파일 이름의 역할 접두사 정리는 하지 않았다(역할 노트북 조립 때).
