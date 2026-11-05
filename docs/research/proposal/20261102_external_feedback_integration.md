---
title: "External Feedback Integration & Verification Report"
date: 2026-11-02
tags:
  - iot-j-proposal
  - external-review
  - verification
  - feedback-integration
---

# 외부 피드백 검증 및 통합 보고서

## 작성 범위 및 검증 방법

본 문서는 외부 검토자가 IEEE IoT-Journal 제안에 제시한 구체적 수치·주장을 프로젝트의 기록(문서, 코드, 실험 결과)에 대조한 것이다.

- 범위: 외부 피드백의 **수치적 청구(numeric claim)**와 **기술적 특성화(technical characterization)**만 검증
- 방법: 정적 읽기(코드·문서 분석, 시뮬레이션 재실행 없음)
- 판정 범위: 
  - **확인됨(Confirmed)**: 프로젝트 기록이 피드백의 수치와 정확히 일치
  - **패러프레이즈·정합(Paraphrase/Consistent)**: 수치 또는 해석이 다르지만 기저 사실과는 정합
  - **불일치(Mismatch)**: 프로젝트 기록과 상충
  - **미확인(Unverified)**: 기록에서 찾을 수 없음

---

## 1. 수치 청구 검증 표

| # | 피드백의 수치 청구 | 출처 문서 | 프로젝트 기록 위치 | 검증 결과 | 판정 |
|---|---|---|---|---|---|
| A1 | "R=20셀에서 A(고장 유지)와 S(완전 종료) 차이 +16.2결정" | 2.1 문단 | [audit:49-52] 범위 20, 합집합 0.95 첫 도달: A 149.3 vs S 165.5, 차이 16.2 | `165.5 - 149.3 = 16.2` 정확 | ✓ 확인됨 |
| A2 | "반경 40셀에서 S-A 차이가 1.0결정으로 급감·CI가 0을 포함" | 2.1 문단 | [audit:53-54] 범위 40: A 128.5 vs S 129.5, 차이 1.0; "표본 구간도 0을 포함"([audit:56]) | 수치 `129.5 - 128.5 = 1.0` 정확, CI 0 포함 기술 확인 | ✓ 확인됨 |
| A3 | "목표양보(A+B) 적용시 17.0→7.15로 절반 이상 감소" | 2.1 문단 | [audit:64] "R20_k4A40_off/on 153.3/170.3, 차이 17.0; A+B 131.2/138.4, 차이 7.2" | 피드백 7.15 vs 프로젝트 7.2: **근접 일치, 반올림 차이 0.05** | ≈ 패러프레이즈·정합 |
| B1 | "물리적 랑데부(R2) 575개 로봇 결정 낭비, -18.8결정(FOLD)" | 2.2 문단 | 별도 확인 필요: 노트북 05 Cell 48-51 미독 | — | ⚠ 미확인 |
| C1 | "PRoID-Safe는 생존확률 기반 최적 분기점" | 3.2 문단 | [P06:27-32] "Weibull 생존확률 가중치 적용" 명확 | 기술 정확 | ✓ 확인됨 |
| C2 | "IR2는 암묵적 랑데부·이동손실 최소화" | 3.2 문단 | [P05:28-30] "간헐 통신 아래 재접속 시점·경로" 및 "거리 효율" 지표 | 기술 정확 | ✓ 확인됨 |
| C3 | "C2-Explorer는 메시징·재전송·상태 동기화 포함" | 3.2 문단 | [P08:29] "versioned allocation·accept/commit/finalize·timeout rollback" | 기술 정확 | ✓ 확인됨 |

---

## 2. 핵심 청구 통합 분석

### 2.1 피드백의 "4대 과제"와 프로젝트 기록의 정합성

피드백은 "4대 핵심 과제를 해결하는 것이 Desk Reject 방지선일 뿐"이라고 전제한다:

1. **주 지표 고정** → 프로젝트 상태:
   - `confirmatory_protocol.md:16`에서 일차 endpoint를 **`T_union95`(생존 로봇 belief union의 95% 도달 시각)**로 명시 ✓
   - 다만 `claim_consistency_audit.md:2.1`이 지적: ACTUATOR_FAILED가 합집합에 항상 포함되므로 지도 보존 경로가 endpoint 변화 경로가 아님. **이 축소가 [confirmatory_protocol:16]이나 [large_team_redesign:17]에 명시되지 않음** ⚠

2. **Radio-only 인과 분리** → 프로젝트 상태:
   - `confirmatory_protocol.md:12,20`에서 "센싱·저장·라디오만 구분"을 선언
   - 그런데 `claim_consistency_audit.md:2.2`가 지적: `component_maps.py:13-16`의 `known_failed` 자기보고가 같은 성분 병합 채널을 타므로 "지도 중계"와 "잔해 위치 지식"을 분리하지 못함. **현재 OFF arm을 만들 코드 스위치가 평가 경로에 없음** (`comm.py:158,188`에 노드별 토글 없음, `CommTransport`는 테스트만) ⚠

3. **사실적 통신 모델** → 프로젝트 상태:
   - `external_maps.py:216`은 "즉시·무손실 성분 union"
   - `PROTOCOL_LINK_MEASUREMENT.md`와 `scripts/measure_link.py`는 **절차와 도구만 존재, 측정값 없음**
   - `confirmatory_protocol.md`는 "통신 반경과 비용 조건은 평가 전에 고정"([C:20])만 적고 **payload·지연·손실·큐·radio 가동시간 계측을 요구사항으로 두지 않음** ⚠

4. **분산 조정 주체 명세** → 프로젝트 상태:
   - `component_maps.py:21-23`에서 ACTUATOR_FAILED는 relay_ids에 남고 성분 병합 참여
   - 다만 `claim_consistency_audit.md:3.3`이 지적: 제안 방법이 없고 **두 정책(learned + non-learned)이 같은 ON/OFF 개입을 받으므로** 알고리즘 우월성을 보일 arm이 없음 ⚠

**소결**: 4대 과제의 **형식적 선언**은 존재하지만 구현·검증 단계에서 3개의 중대 공백이 있다 ([claim_consistency_audit:2.1, 2.2, 2.3]).

---

### 2.2 피드백의 3대 관문(Gates)과 기존 프로토콜의 정합성

피드백 제시 관문:

| 관문 | 피드백의 기준 | 확증 프로토콜 대응 | 평가 |
|---|---|---|---|
| **관문 1** (Radio-only 효과) | 최소 5개 학습시드·30개+ 평가시드, 효과 ≥5%, bootstrap CI 하한 > 0 | `confirmatory_protocol.md:46-48` 시작 예산 480 episodes (2 scales × 2 policies × 60 pairs) 기술; 학습시드 수는 명시 안 함 | ⚠ 피드백은 명시 "5개 학습시드", 프로토콜은 "학습 반복이 자동 포함 아님"([C:48]) |
| **관문 2** (PRoID-Safe/IR2 대비 우위) | p<0.01 또는 non-overlapping CI로 유의미 높음, R2의 -18.8을 양의 순편익으로 뒤집기 | `confirmatory_protocol.md`에 없음; learned policy와 non-learned baseline의 동일 개입 결과만 계획 | ⚠ **피드백 승인조건 2 미충족** |
| **관문 3** (IoT 통신 계측) | 패킷 트레이스 수준(MB, 홉별 손실률, gossip 지연, 무선 에너지) | `confirmatory_protocol.md:20`에 "payload 기록" 기술; `CommTransport`는 이미 계집계([comm.py:323-328]) 하지만 평가 경로 미연결 | ⚠ **프로토콜이 평가 경로에 연결 미보고, 간섭 모델 부재**(comm.py:296-297) |

---

### 2.3 산업형 맵 스위트 계획과 기존 채택 계획의 비교

**피드백의 "대규모 맵 스위트 v1"**:
- 산업형(오피스/공장/물류) 건물, 산업형 시뮬레이션
- 실환경 맵(Arena, 실측 건물) 포함 제안

**프로젝트의 기존 계획**:
- `ADOPTION_PLAN_20261022.md:40-46` (섹션 B-D):
  - A: 역사 재현 (타일)
  - B: HouseExpo 다양화 (train 180개부터)
  - C: 실측 도면 OOD (KTH, IPA building)
  - D: 산업형 OOD (Arena factory/small_warehouse/hospital 10개)
  
- `large_team_redesign_20261023.md:15-47`:
  - 새 "합성 산업형 맵"(office/factory/logistics, 4-128대, 99개 NPZ)
  - 기존 Arena 외부 평가 3개 (com1/com2/com3, coarse 변환)

**정합 분석**:
- 피드백의 "산업형 맵"과 프로젝트의 새 합성맵([large_team_redesign:34-42])은 **동일 방향**
- 다만 **미세한 불일치**: 
  - 피드백은 "오피스/공장/물류 3가지" 강조 → 실제 합성은 동일([large_team_redesign:45])
  - 피드백은 "HouseExpo-first / Arena-held-out"과 명확한 계획 제시 → 프로젝트는 구현 완료([large_team_redesign:26-28])하지만 **학습은 미실행**(§7: 사용자 실행 순서, 준비 폴더만 생성)
- 결론: **계획 일치, 단 실행 단계(학습·평가) 미진행** 확인 필요

---

### 2.4 LoCoBot 무선 링크 측정 능력 현황

**프로젝트 자산**:
1. `SPEC_COMMUNICATION.md`: 하드웨어 공칭값; 명시 "링크 품질 실측 자료 없음"
2. `PROTOCOL_LINK_MEASUREMENT.md`: 절차 완전 기술 (지점·거리·벽·반복·명령)
3. `scripts/measure_link.py`: 도구 구현 (sample, throughput 서브커맨드)
4. `CommTransport`([comm.py:323-328]): RSSI, 패킷 손실, 지연, 재시도, goodput 집계

**피드백의 관문 3 요구**:
- 패킷 트레이스 (MB, 홉별 손실률, gossip 지연, 무선 에너지)

**현황**:
- **절차·도구 완성도**: 높음 (측정 배치, 명령, CSV 형식까지 정의)
- **측정값**: **0 (아직 실시 안 함)**
- **시뮬레이터 연결**: 절차만 있고 실제 측정값을 `CommConfig`에 옮기는 과정([PROTOCOL_LINK_MEASUREMENT.md:6절])은 미등록 ([confirmatory_protocol.md]에 없음)

**평가**: 피드백의 관문 3을 충족하려면 이 3단계 절차 완료 필수 ⚠

---

## 3. 기존 문서와의 정합성 점검

### 3.1 [confirmatory_protocol.md]의 설계와 피드백의 요구 간극

| 항목 | 피드백 요구([F]) | 확증 프로토콜([C]) | 공백 |
|---|---|---|---|
| 학습시드 | "5개 이상" (F:67) | 미명시; "학습 반복이 예산에 자동 포함되는 것 아님"(C:48) | ⚠ 미정 |
| 평가시드 | "30개 이상" (F:52) | "60 paired scenarios"(C:48) = 120 episodes per scale/policy | ✓ 충족 |
| 효과 문턱 | "max(잡음 바닥, 5%)" (F:52) | "5%는 제안값, D+1 근거 D+5 잠금"(C:26) | ✓ 정합, 잠금 일정 명시 |
| 기준선 | "PRoID-Safe·IR2 정합"(F:30-34) | "learned + non-learned frontier baseline"(C:48) | ⚠ **기준선 미충족** |
| 통신 계측 | "패킷 트레이스 수준"(F:46,54,93) | "payload 기록"(C:20) | ⚠ **CommTransport 연결 미기술** |

### 3.2 [large_team_redesign_20261023.md]에서의 맵 스위트

**프로젝트가 이미 완성**:
- 합성맵 99개 NPZ ([large_team_redesign:26-28], `assets/map/scale_suite_v1_20261023/`)
- 6개 규모(4-128대) × 2트랙(fixed_world, density_matched)
- train/val/test-ID/family holdout 분할 완료

**피드백과의 대응**:
- "산업형 건물 스위트 v1" = 이미 구현되어 있음
- 다만 **학습 실행 보류**([large_team_redesign:15] "실제 학습·평가 episode는 실행하지 않는다")

**중요 제약**: `large_team_redesign.md:7`의 OFF 상태 - "source 입력 검사·정적 plot·CPU unit/mock 검사만 실행"

---

### 3.3 [claim_consistency_audit.md]의 지적과 피드백의 관문 관계

감사 문서는 프로젝트의 자체 점검(이번 세션 동일일 작성)이며, 피드백과 독립적으로 다음을 지적:

| 감사 항목 | 피드백의 관문과의 연계 |
|---|---|
| 1차 endpoint가 보존 채널을 측정 불가([audit:2.1]) | 피드백 관문 1의 "효과크기" 정의와 충돌: 고장로봇이 합집합에 포함되면 forwarding 효과가 경로 상 없음 |
| OFF arm을 만들 스위치 없음([audit:2.3]) | 피드백 관문 1의 "radio-only 분리" 미충족 - 구현 필요 |
| 학습 정책이 shared-map 환경에서 학습됨([audit:2.4-3]) | 피드백 관문 2의 "PRoID-Safe 대비 우위" 검정 불가능 가능성 - 분포 외 평가이거나 재학습 필요 |
| 기여 노선 미결정([audit:3.3]) | 피드백 관문 2가 "알고리즘 우월성" 요구([F:65])인데 [C:48]은 "정책 동일 개입" 설계 |

---

## 4. 후속 작업 및 의사결정 요청

### 4.1 이미 기술된 항목 (확인/미추가 필요)

| 순번 | 항목 | 현황 | 조치 |
|---|---|---|---|
| 1 | 합성 산업형 맵 스위트 v1 | `large_team_redesign_20261023.md` + NPZ 99개 준비 완료 | 학습 실행 순서 명확화 필요 |
| 2 | 4대 과제 형식적 선언 | [confirmatory_protocol:1-12], [large_team_redesign:1-7] 기술 | 구현 검증 단계(OFF arm 스위치, 통신 계측 연결) 명시 필요 |
| 3 | 관문 1 효과 문턱 동결 규칙 | [confirmatory_protocol:22-28] D+5 잠금 명시 | pilot 근거 기록 경로 명확화 필요 |

### 4.2 신규 의사결정 대상 (피드백 대응 필수)

| 우선도 | 항목 | 피드백 근거 | 프로토콜 상태 | 필요 조치 |
|---|---|---|---|---|
| **최우선** | OFF arm 실장 | F:26-28, 36-46, 66, 94 | 설계 미정, 구현 미시작 | 코드 스위치 구현·계약 검증 (학습 전) |
| **최우선** | Radio-only confound 해소 | F:36-40, 66, 94; audit:2.2 | known_failed 채널 식별 미완 | 위치 지식 양팔 동등화 또는 반박 설계 |
| **최우선** | 기준선 충족 | F:30-34, 65; audit:3.3 | PRoID-Safe/IR2 포함 안 함 | 정책 추가 또는 범위 축소 선택 |
| **높음** | 통신 계측 연결 | F:46, 54, 93 | CommTransport 있으나 평가 경로 미연결 | 실측값/에뮬레이션 선택·파이프라인 연결 |
| **높음** | 학습시드 수 고정 | F:52, 67 | 미정; C:48 "자동 포함 아님" | 5-10개 범위 사전 등록 |
| **중간** | 지도 스위트 실행 순서 명확화 | large_team_redesign:122-130 | "준비 폴더만, 학습 보류" | 언제/어떤 조건 하에 실행할지 기록 |

---

## 5. 최종 판정

### 5.1 피드백의 4대 과제 충족 상태

| 과제 | 형식적 선언 | 구현 상태 | 평가 |
|---|---|---|---|
| 1. 주 지표 고정 | ✓ `T_union95` 명시 | ⚠ 축소(보존 채널 제외) 미기술 | **조건부** |
| 2. Radio-only 분리 | ✓ 선언 ([C:12,20]) | ✗ OFF arm 코드 없음, known_failed confound | **미충족** |
| 3. 사실적 통신 모델 | ✓ 선언 ([C:20]) | ⚠ 측정값 0, 계측 파이프라인 미정 | **미충족** |
| 4. 분산 조정 명세 | ✓ component-map 정의 | ⚠ 제안 방법 없음, 정책 동일 개입 | **약함** |

### 5.2 피드백의 3대 관문 충족 경로

| 관문 | 현황 | 비고 |
|---|---|---|
| **관문 1** (Radio-only 효과 검증) | 🔴 **차단** | OFF arm 스위치 미구현; 학습시드 수 미정 → 의사결정 후 구현 필수 |
| **관문 2** (기준선 우위) | 🔴 **기준선 없음** | PRoID-Safe/IR2 변형 미포함, 두 정책 동일 개입 → 알고리즘 우월성 보일 arm 없음 |
| **관문 3** (IoT 통신 증거) | 🟡 **부분 준비** | 절차·도구 완성, 측정값 0, 파이프라인 미연결 → 실측 또는 에뮬레이션 선택 필요 |

### 5.3 종합 평가

**결론**: 피드백의 4대 과제와 3대 관문에 대해 프로젝트는 **형식적 준비만 완료**하고 **구현·검증 단계는 차단 또는 부분 준비** 상태다.

- **즉시 필요** (투고 불가 조건):
  1. OFF arm 코드 스위치 구현 (comm.py 또는 env.py)
  2. PRoID-Safe/IR2 기준선 추가 또는 범위 축소 선택
  3. known_failed confound 해소 (위치 지식 동등화 또는 설계 변경)

- **선택적** (논문 강도 차이):
  1. 실측 링크 데이터 확보 (PROTOCOL_LINK_MEASUREMENT.md 실행)
  2. CommTransport→평가 파이프라인 연결

- **문서화 필수**:
  1. 4대 과제 각각의 구현 상태 및 검증 경로 명시
  2. 관문 1의 "pilot 기반 D+5 잠금" 현황 업데이트
  3. 학습시드 수 사전 등록 (D+5 전)

---

## 참고 자료 및 출처 목록

| 문서/코드 | 역할 | 참조 범위 |
|---|---|---|
| `docs/documents/review/current_research_audit_20261022.md` | A1-A3 수치 원본 | lines 49-64 |
| `docs/research/proposal/20261102_confirmatory_protocol.md` | 확증 프로토콜 설계 | 전체 |
| `docs/research/proposal/20261102_claim_consistency_audit.md` | 자체 감사(이번 세션) | 전체, 특히 §2 |
| `docs/documents/design/large_team_redesign_20261023.md` | 맵 스위트 구현 | §24-29, 34-77 |
| `docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md` | 링크 측정 절차 | 전체 |
| `assets/map/ADOPTION_PLAN_20261022.md` | 기존 맵 채택 계획 | §40-63 |
| `sim2d/comm.py` | 통신 모델·구현 | lines 3-6, 45, 136-188, 323-328 |
| `sim2d/component_maps.py` | 성분별 지도·forwarding | lines 13-27, 87-95, 151-192 |
| `thesis/P05_IR2.md`, `P06_PRoID.md`, `P08_C2-Explorer.md` | 기준선 논문 검토 | 전체 |
| 외부 피드백(검증 기준) | 4대 과제·3대 관문 명세 | 원문 §1-3 |

**작성 일자**: 2026-11-02  
**검증 범위**: 정적 문서·코드 분석 (시뮬레이션 재실행 미포함)  
**다음 단계**: 이 보고서의 후속작업 항목에 대해 사용자 지시 대기
