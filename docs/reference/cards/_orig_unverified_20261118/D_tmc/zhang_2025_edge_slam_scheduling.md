# Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM

## 서지
- 저자: Yao Zhang, Yuyi Mao, Hui Wang, Zhiwen Yu, Song Guo, Jun Zhang, Liang Wang, Bin Guo
- 제목: Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2025년 / 24권 8호 / 6901-6917쪽 / 2025년 8월
- DOI 또는 arXiv ID: 10.1109/TMC.2025.3547256 (arXiv:2502.16495v2)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM.md (원문 PDF: C:\AIMLAB\archive\papers\Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM.pdf)
- 원문 형태: arXiv 선공개본 (게재본 서지는 IEEE Transactions on Mobile Computing, Vol. 24, No. 8, pp. 6901-6917, 2025년 8월 확인)

## 문제 정의
에지 보조 시각 SLAM(Edge-assisted visual SLAM)에서 모바일 단말의 비디오 프레임을 무선 링크를 통해 에지 서버로 오프로딩할 때, 시변 무선 채널과 서버 큐잉으로 인해 종단간(E2E) 지연 시간이 급증한다. 기존 시스템은 비디오 프레임을 일괄 압축하거나 고정 설정을 사용하여 트래픽 혼잡 시 위치 추정 지연이 심화되고 SLAM 추적이 끊기는 문제가 발생한다.

## 해결 방법과 핵심 아이디어
영역별 특징 예측, DRL 기반 인코더 구성 적응, 그리고 다중 서버 태스크 스케줄링을 결합한 통합 에지 SLAM 아키텍처를 제안한다 (원문 3-8쪽, Section 3).
1. 타일 단위 특징 예측: 비디오 프레임을 9x15 타일로 분할하고 경량 CNN(LeNet 변형)을 사용하여 ORB 특징점 존재 여부를 사전 예측한다.
2. DRL 기반 구성 적응: A3C 에이전트가 각 타일의 해상도(5단계)와 H.264 양자화 파라미터(QP, 5단계)를 동적 조절하여 영상 전송량과 특징 추적 정확도를 절충한다.
3. 입력 의존 GP 기반 제약 강화학습 스케줄러: 다중 서버 환경에서 확률적 태스크 도달 및 큐잉 지연을 입력 의존 가우시안 프로세스(Input-Dependent GP) 기준선으로 모델링하고, 사용자 마감시간 제약을 만족하는 제약 강화학습(Constrained RL)으로 서브태스크를 스케줄링한다.

## 성능 기여
실측 3G/HSDPA 네트워크 트레이스 환경에서 종단간(E2E) 지연 시간을 기존 Edge-SLAM baseline 대비 47% 절감했고, 시뮬레이션 4G/5G 공존 환경에서 24.5% 절감했다 (원문 9-10쪽, Section 4.2, Fig. 4, 5).
KITTI 시각 주행기록계 벤치마크 평가에서 제안 아키텍처는 절대 포즈 오차(APE)의 분포를 Edge-SLAM 대비 훨씬 좁고 안정적으로 유지했다 (원문 9쪽, Fig. 6, 7).
다중 서버 스케줄러 평가에서 제안한 제약 RL 및 입력 의존 GP 모델은 비제약 RL 대비 마감시간 초과 서브태스크 수를 대폭 억제했다 (원문 12쪽, Fig. 13-15).

## 평가 규모와 관행
- 환경·데이터: 실제 자율주행 시각 데이터셋 KITTI (22개 시퀀스 중 일부 프레임 샘플, evo 도구로 APE 평가) 및 무선 네트워크 트레이스 2종. 1) 실제 측정 3G/HSDPA 트레이스 (9,000개 샘플, 16개 트레이스로 분할: 훈련 10, 테스트 6), 2) 시뮬레이션 4G/5G 공존 트레이스 (3,000개 샘플, 12개 트레이스로 분할: 훈련 10, 테스트 2). 다중 서버는 Chameleon Cloud 기반 Spark 시뮬레이터로 10개 이종 에지 서버 모델링 (원문 8-11쪽 Section 4.1.1, 4.3.1).
- 에이전트 수: 1개 모바일 단말(클라이언트) 및 10개 이종 에지 서버; A3C 학습 시 16개 병렬 에이전트 프로세스 활용 (원문 8쪽, 11쪽).
- 비교 기준선: 
  - SLAM 및 지연 시간: Edge-SLAM (Ali et al. 2020), ORB-SLAM2, Optical Flow (OF) 추적 (원문 9쪽).
  - 적응 비트레이트 학습: Pensieve, OnRL (원문 9-10쪽).
  - 스케줄링: Decima (클러스터 스케줄러), 비제약 RL, GP 미적용 제약 RL (원문 11-12쪽).
- 반복·시드: A3C 학습 시 16개 병렬 에이전트가 각기 다른 무작위 시드와 입력 시퀀스를 사용하여 10,000 에피소드 학습 (원문 8쪽 Section 4.1.1).
- 통계 보고: 모듈별 지연 시간 누적 막대 그래프(Fig. 4, 5), QoE 누적분포함수(CDF, Fig. 8), 10,000 에피소드 보상 및 마감시간 위반 수렴 곡선(Fig. 10-15) 보고. 오차막대/신뢰구간/유의성 검정 수치는 그래프상에 별도 표기 없음.
- 보류 또는 일반화 평가: 명확한 데이터 분할 적용. 3G 트레이스(10 훈련 / 6 테스트) 및 4G/5G 트레이스(10 훈련 / 2 테스트)로 미관측 테스트 트레이스에서 성능 검증. 비디오 프레임 역시 미관측 KITTI 시퀀스에서 일반화 평가 (원문 8-10쪽).
- 실제 장비·실측: PC 하드웨어 환경(Intel i7-11700 CPU, RTX 3060 GPU, Ubuntu 16.04)에서 실제 H.264/FFmpeg 코덱 및 ORB-SLAM2 파이프라인 구동. 네트워크는 실측 3G/HSDPA 트레이스 재생. 실제 이동 로봇은 없음(0대) (원문 8쪽).
- 쪽수와 구성: 평가한 선공개본은 16쪽, 최종 게재본은 17쪽 (6901-6917쪽). Section 1. Introduction, Section 2. Overview and Problem Formulation, Section 3. The Proposed Edge-Assisted SLAM Architecture, Section 4. Performance Evaluation, Section 5. Related Literature, Section 6. Conclusion.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 단일 클라이언트와 에지 서버 간 오프로딩에 초점이 맞춰져 있으며, 다중 로봇 간 협력 SLAM이나 분산 피어 투 피어(P2P) 지도 교환은 다루지 않았다.
원문 검토 기반 한계: 로봇의 자율 주행이나 탐색 목표 선택이 배제된 수동적 비디오 스트리밍 SLAM 파이프라인이며, 다중 로봇 상호작용 및 공간적 조율은 다루지 않는다.

## 본 연구와의 관련성 및 차별점
본 연구의 열린 질문 3번(링크 속도 저하와 지연 인지 통신)과 직결된다. TMC에서 SLAM 파이프라인을 통신 지연 제약이 있는 모바일 컴퓨팅 최적화 문제로 다루고, 실측 통신 트레이스를 활용해 엄밀한 train/test 분할 평가를 수행한 대표적 선례다.
차별점: Zhang 2025는 비디오 프레임을 에지 서버로 단방향 오프로딩하는 클라이언트-서버 구조이며 능동적인 탐색이나 로봇 군집 간 목표 조율을 다루지 않는다. 반면 본 연구는 16대의 완전 분산 지상 로봇이 P2P 무선 네트워크 상에서 능동 탐색을 수행하며 목표 선택과 지도 공유를 동시에 조율한다.