---
title: "MA-SLAM IoT-J 확장 연구 세션 진입 문서"
date: 2026-10-22
tags:
  - ma-slam
  - handoff
  - journal/iotj
---

# IoT-J 확장 연구 세션 진입 문서

이 문서는 2026-10-22 작성한 연구 제안서와 문헌 조사에 진입하는 정적 인덱스다. 새 세션에서는 먼저 현재 프로젝트 `AGENTS.md`와 최신 연구 결정·원시 자료를 다시 확인한다. 이 문서의 계획이 코드 변경·실험 실행의 승인이나 동결 결정의 변경을 뜻하지 않는다.

## 먼저 읽을 문서

1. [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/research_proposal_iotj_20261022|연구 제안서 초안]]에서 주 가설·범위 확장안·실패 조건을 읽는다.
2. [[projects/MA-SLAM-Goal-Selection/docs/documents/review/proposal_feedback_iotj_20261022|독립 피드백]]에서 미해결 조건을 확인한다.
3. [[projects/MA-SLAM-Goal-Selection/docs/documents/review/current_research_audit_20261022|현재 근거 감사]]와 [[projects/MA-SLAM-Goal-Selection/docs/documents/review/notebook_review_20261022|노트북 정적 검토]]로 기존 결과의 근거 수준을 구분한다.
4. [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/literature_review_iotj_20261022|문헌 서지 및 조사 범위]]와 [[projects/MA-SLAM-Goal-Selection/thesis/00_IoTJ_Literature_Hub_20261022|논문별 노트 허브]]를 읽는다.
5. [[projects/MA-SLAM-Goal-Selection/docs/documents/handoff/task_record_iotj_20261022|작업·보존 검증 기록]]에서 검사 범위와 미수행 항목을 확인한다.

## 유지할 근거 경계

- 이상적 SLAM 아래 협력 탐사이며 위치·지도 추정 정확도 향상을 입증한 연구가 아니다.
- 루트 2D IPPO, exact-matching Q, 물리 Isaac 3D, BFS 운동학 3D는 서로 다른 계보다.
- 기존 radio-retention 비교는 센싱·저장도 다를 수 있어 radio-only 인과효과가 아니다.
- 16.2결정은 10월 6일 특정 16대·반경 20셀 조건의 원시 재집계다. 10월 8일 17.0 및 A+B의 약 7.2와 태그를 섞지 않는다.
- 무비용 task sync PASS와 이동 짝 rendezvous FOLD를 함께 고려한다. 목표 신탁 FOLD는 가능한 모든 상관 전략의 상한 증명이 아니다.
- 기존 얽힘 보조 조율 제안은 보존했다. 본 고전적 IoT-J 초안이 기존 방향을 채택·철회하지 않는다.
- 논문 12편 중 P12는 학위논문의 관련 장만 읽었다. M01은 원문 미확인이다. 프리프린트와 최종 판본은 구분한다.

## 향후 참조 방식

이 파일과 논문 노트는 `C:/AIMLAB` 볼트 안의 지속 파일이며 위키링크와 Dataview로 검색·집계할 수 있다. 모든 채팅에 대한 자동 문맥 주입 설정은 만들지 않았다. 기존 루트 지침·Obsidian 설정·전역 색인은 변경하지 않았다. 향후 세션에서 이 파일 경로를 지정하면 연구 제안과 근거를 함께 복원할 수 있다.
