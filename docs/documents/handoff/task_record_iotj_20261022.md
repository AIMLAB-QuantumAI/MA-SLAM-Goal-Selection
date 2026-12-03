---
title: "IoT-J 확장 연구 조사·문서화 작업 기록"
date: 2026-10-22
tags:
  - ma-slam
  - task-record
  - source-preservation
status: draft-delivered-with-explicit-limits
---

# 조사·문서화 작업 기록

## 목적과 산출물

대상은 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection`의 IoT-J 확장 연구 제안과 피드백, 문헌 원문·분석·Obsidian 연결이다. 핵심 결과는 [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/research_proposal_iotj_20261022|제안서]], [[projects/MA-SLAM-Goal-Selection/docs/documents/review/proposal_feedback_iotj_20261022|독립 피드백]], [[projects/MA-SLAM-Goal-Selection/docs/documents/review/current_research_audit_20261022|현재 연구 감사]], [[projects/MA-SLAM-Goal-Selection/docs/documents/review/notebook_review_20261022|노트북 리뷰]], [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/literature_review_iotj_20261022|서지와 조사 범위]], [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/iotj_official_check_20261022|공식 규정 대조]]다. 전체 파일 목록은 [[projects/MA-SLAM-Goal-Selection/docs/documents/evidence_package/deliverables_manifest_20261022.json|산출물 manifest]]에 기록한다.

사용자가 지정한 세 출력 경로인 `docs/documents`, `archive/papers`, `thesis` 내부에만 새 파일을 저장했다. 루트 규칙의 중앙 PDF 검색을 먼저 수행했고, 수집 사본은 이번 명시적 다운로드 위치를 따랐다. 전역 색인·Obsidian 설정·기존 결정 로그·실험 기록은 고치지 않았다. 프로젝트 AGENTS의 일반 task log/index 위치는 이번 요청의 출력 위치 제한과 충돌하므로 이 문서를 지정 경로의 작업 기록으로 남겼다.

## 실제 검사 범위

프로젝트 기존 파일 44,405개의 경로·크기·수정시각 인벤토리를 만들었다. 이 중 35,595개는 `.venvs` 하위 설치 의존성이다. 주요 소스·문서 및 지정 노트북을 읽고, 관련 JSONL의 headline 조건을 재집계했다. **44,405개 전체를 의미 단위로 정독한 것은 아니다.** 제3자 배포 코드·바이너리 체크포인트·전체 동영상·모든 과거 원시 결과와 로그는 전수 정독·재실행 범위에 포함하지 않았다. 세부 미검토 항목은 현재 연구 감사에 적었다.

네 지정 노트북의 모든 셀 소스와 저장 텍스트 출력을 정적 사본으로 추출했다. 설치된 신뢰 가능한 `nb` CLI가 없어 이번에는 기존 `nbformat` 라이브러리로 읽었다. 원본을 쓰거나 셀을 실행하지 않았다. 35/57/91/53개 셀과 저장 실행 수 16/23/18/13, 저장 error output 0/0/0/0을 확인했다. 저장 오류가 없다는 것이 현재 재실행 성공을 뜻하지 않는다.

원본의 image/png 저장 출력 63개를 근거 폴더에 추출했다. 대표 시각 점검은 01 cell29 output2, 02 cell40 output0, 04 cell74 output0, 05 cell47 output0을 대상으로 했다. 01 지도 축의 과밀한 눈금, 02 에이전트 라벨의 겹침, 04의 평가 시드 불확실성 표시, 05의 단일 시드와 20시드 평균이 다른 방향일 수 있는 그림을 확인했다. 모든 이미지·동영상 프레임을 렌더 검토한 것은 아니다. 그림 정리는 향후 원고 제작 작업이다.

## 문헌 및 하위 에이전트

중앙 archive에서 11편의 PDF를 복사하고 공개 PolyU 저장소에서 P11 한 편을 새로 수집했다. PDF 12편의 수집 대장에 출처·쪽수·byte·SHA-256을 남겼다. 11편은 전문 텍스트를, 204쪽 P12 학위논문은 표제·기여·8장·결론을 검토했다. M01은 기관 서지정보만 확인하고 다운로드 HTTP 403을 기록했다. 유료벽인지 서버 정책인지는 확인하지 못했다. 접근 제한 우회나 유료 구매를 하지 않았다.

사용자가 요청한 `gpt-6-luna` 하위 에이전트가 논문별 노트를 작성했다. `papers_fault_coordination`은 P01/P02/P03/P04/P09/P11/P12를, `papers_communication`은 P05/P06/P07/P08/P10과 독립 제안서 검토를 담당했다. `current_evidence_audit`는 같은 모델로 현재 근거와 노트북 검토를 담당했다. 최종 취합 단계에서 논문 서지 출처·판본·링크·실험 주장 범위를 교차 확인했다. 외부 사용자·이메일·다른 채팅으로 메시지를 보내지 않았다.

## 명령 및 접근 기록

실행 Python은 `C:/Users/kylhs/Miniconda3/envs/aimlab/python.exe -B`이며 프로젝트 모듈을 import하지 않았다. 표준 JSON·파일 처리와 기존 PDF/노트북 라이브러리를 사용했다. 주요 단계와 결과는 다음과 같다.

| 명령·단계 | 종료 상태와 근거 |
|---|---|
| `archive/scripts/find_paper.py 'multi robot exploration communication failure' --limit 20 --json` | exit 0; 중앙 색인 후보를 먼저 확인 |
| `prepare_iotj_evidence_20261022.py inventory`, 최초 | 범용 파일 해시가 오래 걸려 자체 프로세스 중단, exit 1; 실험 실행이 아니다 |
| 같은 inventory, 범위 제한 후 | exit 0; 기존 파일 44,405개 인벤토리와 1,096개 텍스트 해시, 지정 노트북 사본 생성 |
| `prepare_iotj_evidence_20261022.py collect` | exit 0; 중앙 원문 10편 사본 및 텍스트 추출 |
| `prepare_iotj_evidence_20261022.py download_iotj`, sandbox | exit 1; 네트워크 연결 WinError 10013, 다운로드 쓰기 전 실패 |
| 같은 download, 승인된 네트워크 실행 | 부분 수집 후 exit 1; P11 6,056,598 bytes/15쪽 성공, M01 기관 요청 HTTP 403 실패 |
| `prepare_iotj_evidence_20261022.py closest_prior` | exit 0; P12 204쪽/25,956,854 bytes 복사 및 텍스트 추출 |
| `build_iotj_registry_20261022.py` | exit 0; 원문 12편·메타데이터 1편 서지 대장과 Obsidian 허브 생성 |
| `verify_iotj_package_20261022.py`, 최초 | exit 1; PDF 12/12 정상, 원본 해시·메타데이터 변화 0; 링크 3개를 수정할 항목으로 검출 |
| 같은 verify, 최종 | 최신 결과와 종료 판정은 아래 검증 JSON을 근거로 한다 |

진단 script와 수집 script는 재현 가능한 문서 준비용이며 실험 runner가 아니다. `download_iotj`는 서버 접근성에 따라 부분 실패할 수 있으므로 일괄 성공했다고 기록하지 않는다. 이번 검증은 코드 기능·학습 성능·시뮬레이션을 시험한 테스트가 아니다.

## 보존 검증과 미완료 범위

[[projects/MA-SLAM-Goal-Selection/docs/documents/evidence_package/evidence_20261022/package_verification.json|검증 JSON]]에는 기존 텍스트 1,096개 SHA-256, 지정 노트북 4개 SHA-256, 기존 44,405개 파일의 크기·수정시각 대조, PDF 유효성, 문서 스키마·위키링크 결과를 남긴다. 이 검사는 측정한 파일의 변화 여부를 확인하며 모든 바이너리를 처음부터 끝까지 해시한 검증은 아니다.

최종 정적 검사 명령은 exit 0으로 끝났다. 기존 텍스트 해시 변화 0, 기존 파일 크기·수정시각 변화 0, 지정 노트북 해시 변화 0, PDF 12/12 유효, 작성 Markdown 21개·위키링크 96개 검사 오류 0을 확인했다. 첫 검사에서 발견한 링크는 실제 볼트 경로와 생성된 작업 기록·manifest를 가리키도록 수정했다.

전체 파일 전수 정독, 모든 과거 수치의 재집계, M01 원문 확보, 모든 최신 최종 출판 판본 대조, 실제 Obsidian UI·Dataview 렌더 확인, 모든 채팅에 대한 자동 문맥 주입은 수행하지 않았다. Obsidian은 기존 볼트 안 직접 저장과 링크·Dataview 쿼리로 연결했고 이후 세션용 [[projects/MA-SLAM-Goal-Selection/docs/documents/handoff/SESSION_CONTEXT_IOTJ_20261022|진입 문서]]를 제공했다.

## 후속 작업

독립 피드백의 초기 REVISE 및 2차 검토를 함께 읽고 제안 단계에서 보완된 항목과 구현·실험 전 필요한 항목을 구분한다. 작업 완료 임무·고정 수신자 확장안의 채택, radio-only 대조와 비용 ledger 구현, PRoID-Safe/IR2의 공정한 변형, non-saturated horizon 및 반복 수 pilot, 물리 3D/실제 무선망 검증과 외부 자산 권리 확인이 남아 있다. 새 학습이나 시뮬레이션은 실행하지 않았다.
