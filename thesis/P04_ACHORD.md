---
title: "ACHORD: Communication-Aware Multi-Robot Coordination with Intermittent Connectivity"
date: 2026-10-22
tags:
  - multi-robot-communication
  - intermittent-connectivity
  - subterranean-robotics
paper_id: P04
status: primary-source-reviewed
---

# ACHORD: Communication-Aware Multi-Robot Coordination with Intermittent Connectivity

## 서지 정보

- 저자: Maira Saboia, Lillian Clark, Vivek Thangavelu, Jeffrey A. Edlund, Kyohei Otsu, Gustavo J. Correa, Vivek Shankar Varadharajan, Angel Santamaria-Navarro, Thomas Touma, Amanda Bouman, Hovhannes Melikyan, Torkom Pailevanian, Sung-Kyun Kim, Avak Archanian, Tiago Stegun Vaquero, Giovanni Beltrame, Nils Napp, Gustavo Pessin, Ali-akbar Agha-mohammadi (PDF 1쪽)
- 연도·식별자: 2022, arXiv:2206.02245v1, PDF 1쪽에 2022년 6월 5일 업로드 표기
- 게재처: PDF에서 미확인. PDF 8쪽에 RSS 논문이 참고문헌으로 등장하지만, 그것만으로 본 논문의 게재처를 확인할 수 없다.
- DOI: 미확인
- 원문: [[projects/MA-SLAM-Goal-Selection/archive/papers/ACHORD - Communication-Aware Multi-Robot Coordination with Intermittent Connectivity.pdf|PDF 원문]]
- 출처 URL: https://arxiv.org/pdf/2206.02245.pdf
- 검토 근거: PDF 전문 페이지 1–8.

## 연구 내용

| 항목 | 논문에서 확인한 내용 |
|---|---|
| 연구 목표 | 지하 환경에서 네트워크 연결이 끊겼다 회복되는 상황에 대응해, 데이터 우선순위 전송과 중계 무선기 배치로 팀-기지국 연결 및 협조 탐색을 지원한다 (PDF 1–3쪽). |
| 방법 | ACHORD는 데이터 중요도별 전송 프로토콜, queue·처리율·추정 전송시간 등 네트워크 지표의 상위 계층 노출, 신호 세기 예측 지도, 자율 중계 노드 배치를 통합한다. 실제 시스템은 Silvus mesh radio와 드롭형 중계기를 사용한다 (PDF 3–6쪽). |
| 데이터·평가 환경 | 지하 실험 환경에서 팀 규모 최대 6대까지 실증했으며, Kentucky Underground의 지하철역 유사·광산 유사·동굴 유사 공간과 DARPA SubT Finals 환경을 포함한다 (PDF 1, 6–7쪽). |
| 지표 | 탐색 시간, 로봇 수, 배치한 무선 중계기 수, 최대 통신 지연, 유효 통신 범위, 기지국 연결 가동 시간, peak data rate 등을 기록한다 (PDF 6쪽). |
| 결과 | 표의 네 field-test 열에서 탐색 시간은 60·30·30·60분, 팀 규모는 6·6·4·6대, 배치 중계기는 13·1·6·7대, 최대 지연은 813·49·1058·98초, 유효 통신 범위는 173·70·86·68m였다. 연구진은 네트워크 상태와 무선 환경을 의사결정에 반영하고 중계기를 자율 배치하는 것이 연결 범위·신호 품질을 높이고 지연·단절을 줄였다고 해석한다 (PDF 6–7쪽). |

## 한계와 본 연구와의 관계

ACHORD의 주된 기여는 통신 시스템과 네트워크 운영이며, 고장으로 분리된 지도 구성요소의 복구 가능한 정보량이나 탐색 coverage 손실을 정량화하지 않는다. 네트워크 상태 노출, 데이터 우선순위, 중계 배치는 이미 존재하므로 단순한 communication-aware resilience 주장은 새로움이 아니다. IoTJ 연구에서는 통신 상태를 실험 조건이나 시스템 입력으로 다루면서, 제한 통신 아래 고장 후 지도·탐색 성능이 어떻게 보존·복구되는지를 독립 지표로 보여야 한다. 본문은 실험 기반 시스템을 보여주지만 중계기 수·지연·가동시간이 환경 규모와 현장 조건에 따라 달라 직접 성능 일반화는 제한된다.
