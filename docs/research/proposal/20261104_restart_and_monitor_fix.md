---
tags: [MA-SLAM, training, debugging, notebook]
date: 2026-11-04
---

# 학습 실행 복구 및 모니터링 수정 결과

## 확인한 문제와 원인 범위

그래프 깜빡임은 기존 모니터가 매 poll마다 출력 전체를 지우고, 모든 축과 선을 다시 만들고, 같은 figure를 재출력한 동작에서 발생했다. 지표가 바뀌지 않아도 이 과정을 반복했다. 새 모니터는 고정된 display ID와 기존 선 객체를 재사용하고 실제 지표가 바뀔 때만 그래프를 갱신한다. 로그·상태는 별도 고정 높이 패널로 갱신한다.

이전 학습은 71/100 updates가 기록된 채 wrapper·trainer PID가 사라졌다. 정상 종료 코드나 traceback은 남아 있지 않다. 제한된 Windows 이벤트·부팅 시각 점검에서도 특정 종료 원인을 확정하지 못했다. **역사적 중단의 직접 원인은 미확정**이며, 세션 종료나 job 객체 회수를 실제 발생 원인으로 단정하지 않는다.

코드에서는 두 가지 운영상 문제가 확인됐다. 숨김 창·새 프로세스 그룹만으로는 Windows job 상속을 끊지 않으며, 기존 상태 파일에는 자식 PID·heartbeat·상세 종료 진단이 없었다. 새 wrapper에는 job breakaway를 적용하고 자식 PID/생성 시각, heartbeat, 진행 지표, 종료 코드의 10진수·16진수, 예외와 faulthandler 정보를 기록한다. 부모 job이 breakaway를 허용하지 않으면 상속된 채 실행하는 대체 경로를 쓰지 않고 명확히 실패한다. 해당 조건에서 학습이 시작됐다고 간주하지 않는다.

## 검증된 재학습 준비본

- 새 폴더: `runs/active_exploration/iotj_training/20261104_003150_e6ab2b82d7e2`
- 설정: 16대, CPU, seed 7, 100 updates, rollout 128. 이전 실행의 학습 설정과 지도 선택을 유지했다.
- 상태: PREPARED. 학습 시작 잠금·프로세스 handle·학습 결과는 아직 없다.
- 이전 폴더: `20261103_170633_8eba8202fc90`. 18개 파일의 SHA-256과 크기가 작업 전후 동일하다.
- 모델/optimizer를 처음부터 구성하는 새 학습이다. best 파일은 update 20 모델이며 optimizer·난수·update 71 상태가 없어 정확한 이어 학습이 아니다. best 파일과 이전 로그는 보존했다.

## 노트북 실행 순서

수정된 Python 모듈이 캐시에 남지 않도록 06번 커널을 재시작한다. 이후 다음 섹션으로 진행한다.

1. **실행 환경 및 학습 설정**: 현재 기본 16대·CPU·100 update 설정을 확인한다.
2. **지도 데이터 사전 검증**: train/validation 입력을 확인한다.
3. **학습 실행 준비**: Q_EXISTING_PREPARED_RUN에 이미 새 준비본 경로가 지정되어 있다. Q_PREPARE=False를 유지하고 실행하여 READY를 확인한다. 현재 설정과 준비본이 다르면 연결을 거부한다.
4. **백그라운드 학습 실행**: Q_START_TRAINING=True로 변경해 한 번 실행한다.
5. **학습 모니터링 및 실행 재연결**: Q_WATCH=True로 변경해 관찰한다. 로그와 상태가 바뀌어도 지표가 같으면 그래프를 재전송하지 않는다.

다른 학습 설정으로 새로 준비하려면 「학습 실행 준비」에서 Q_EXISTING_PREPARED_RUN=None, Q_PREPARE=True를 선택한다. 이미 생성한 준비본으로 학습을 중복 시작하지 않는다. 관찰 중단은 프로세스 종료와 별개다. wrapper와 trainer 생존 상태를 구분하며 LOST/UNKNOWN을 정상 완료로 해석하지 않는다.

## 검증 결과와 한계

통합 테스트 48개가 통과했다. 비학습 Windows 프로세스 probe에서 부모는 job에 속하고 새 wrapper 플래그를 사용한 자식은 job 밖에서 실행됨을 확인했다. 이는 시험한 부모 환경의 결과이며 모든 외부 관리자의 종료 동작에 대한 보장은 아니다. Windows job 분리 조건은 [Microsoft 프로세스 생성 플래그](https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags)와 [job 객체 설명](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)을 따른다.

실제 env_2dsimul Jupyter 커널의 합성 3-poll 렌더 검증에서 최초 graph/status 출력은 각각 한 번, graph update는 한 번, status update는 두 번이었고 동일 display ID를 유지했다. nb-cli가 저장한 정적 출력에는 초기 display만 남으므로 마지막 화면을 저장했다고 주장하지 않으며 실제 IPython publish 메시지를 별도 기록했다. 사용자의 편집기 화면에 대한 직접 GUI 관찰은 수행하지 않았다.

06번 기본 실행은 오류 없이 새 준비본을 검증했고 학습 시작 옵션을 모두 False로 유지했다. 실제 재학습·optimizer·새 episode·GPU 연산·확증 평가는 실행하지 않았다. 이 수정은 학습 성능·수렴·forwarding 효과를 입증하지 않는다. 자세한 증거는 TASK-149/150/151/152/153 기록을 따른다.
