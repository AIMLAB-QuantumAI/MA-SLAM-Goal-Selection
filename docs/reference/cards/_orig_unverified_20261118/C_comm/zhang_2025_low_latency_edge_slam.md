# Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM

## 서지
- 저자: Yao Zhang, Yuyi Mao, Hui Wang, Zhiwen Yu, Song Guo, Jun Zhang, Liang Wang, Bin Guo
- 제목: Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2025년 / 24권 8호 / 6901--6917쪽 / 8월
- DOI 또는 arXiv ID: DOI 10.1109/TMC.2025.3547256 (arXiv:2502.16495v2)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM.md (PDF: archive/papers/Orchestrating Joint Offloading and Scheduling for Low-Latency Edge SLAM.pdf)
- 원문 형태: arXiv 선공개본 (게재본 서지는 Crossref DOI 대조 확인)

## 문제 정의
모바일 로봇의 연산 자원 제약을 극복하기 위해 시각 SLAM의 연산 일부를 에지 서버로 오프로딩하는 에지 보조 SLAM 시스템을 다룬다. 하지만 로봇의 이동과 환경 변화로 인해 무선 채널 대역폭이 확률적이고 시변적으로 변동하며, 입력 영상 프레임의 특성과 클라이언트의 요구사항이 동적으로 변함에 따라 데이터 업로드 지연과 큐 적체가 발생하여 실시간 SLAM 추적과 지도 작성의 종단간(E2E) 지연 시간이 급증하는 문제를 해결하고자 한다.

## 해결 방법과 핵심 아이디어
영역별 특징 예측과 심층 강화학습 기반의 공동 오프로딩 및 큐 스케줄링 아키텍처를 제안한다 (원문 1~8쪽 Section 3 및 4).
1. 영역 특징 예측(Regional Feature Prediction): 로봇 단말에서 전체 프레임을 전송하는 대신 영상 타일별 중요도를 경량 신경망으로 사전 예측하여 전송 대상 특징점 크기 $Q(a_t)$를 적응적으로 줄인다 (Section 3.1).
2. A3C 기반 동적 설정 적응(Configuration Adaptation): 시변 대역폭 $B_t$와 특징 예측 정확도 $P_t$의 트레이드오프를 체감 품질(QoE) 목적함수로 정식화하고, 비동기 어드밴티지 액터-크리틱(A3C)을 통해 무선 네트워크 상태에 맞게 오프로딩 파라미터를 실시간 제어한다 (Section 3.2, 식 (1)-(2)).
3. 확률적 우선순위 인지 큐 스케줄링: 에지 서버와 로봇 간 전송 버퍼의 지연 한도를 보장하기 위해 리아프노프(Lyapunov) 최적화 기법을 적용하여 큐의 안정성을 유지하고 종단간 지연을 최소화한다 (Section 4).

## 성능 기여
실제 실측 3G/HSDPA 네트워크 트레이스(9,000개 샘플, 16개 트레이스) 및 4G/5G 공존 시뮬레이션 환경, KITTI 데이터셋을 기반으로 기존 에지 보조 SLAM(edge-SLAM)과 비교 평가했다 (원문 8~11쪽 Section 5).
1. 종단간(E2E) 지연 시간 대폭 단축(원문 9~10쪽 Fig. 4, 5): 실제 네트워크 혼잡이 심한 3G/HSDPA 실측 데이터셋에서 제안 아키텍처는 기존 edge-SLAM 대비 E2E 지연 시간을 약 47% 단축시켰으며, 4G/5G 공존 시뮬레이션 데이터셋에서는 약 24.5% 단축시켰다.
2. 위치추정 정확도(원문 9~10쪽 Fig. 6, 7): KITTI 데이터셋 기반 절대 포즈 오차(APE) 평가에서, E2E 지연 단축을 통해 실시간 특징 매칭 성공률을 높임으로써 기존 edge-SLAM 대비 APE 오차 분포가 훨씬 좁고 안정적인 궤적 추적 정확도를 달성했다.

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 단일 에지 서버와 클라이언트 간의 일대일 또는 국소 오프로딩에 주로 집중되어 있으며, 다수 로봇 간의 상호 P2P 지도 교환이나 에지 서버 부재 시의 분산 협력 체계는 다루지 않는다.
원문 검토 기반 한계: 대역폭 변동과 전송 큐 적체를 다루었으나, 패킷 단위의 물리적 손실(packet drop) 발생 시 재전송 타이밍(RTO)이나 무선 패킷 손실에 대응하는 복구 프로토콜은 명시적으로 모델링하지 않았다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 3번(링크 속도 저하와 지연 하의 다중 로봇 탐색 설계)과 밀접하게 연관된다.
(a) 통신 모형 수준: 시변 무선 채널(3G/HSDPA 실측 및 4G/5G 시뮬레이션) 기반의 대역폭 $B_t$ 변동, 전송 지연(transmission latency), 인코딩/디코딩 지연 모형이다. 패킷 큐 스케줄링을 포함하지만 ARQ 재전송은 배제되어 있다.
(b) 강건성 획득 계층: 통신 전송 및 오프로딩 스케줄링 계층이다. A3C 강화학습 기반 설정 적응과 Lyapunov 우선순위 큐 제어를 결합하여 채널 지연 변동에 강건성을 얻는다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 심각한 지연과 대역폭 병목을 갖는 3G/HSDPA 트레이스와 고속 4G/5G 환경을 교차 비교하여 통신 채널 열화에 따른 E2E 지연 단축 효과를 명시적으로 평가했다 (Fig. 4, 5).
본 연구와의 차별점: Zhang et al.은 비주얼 SLAM의 연산 오프로딩 지연 최소화를 다루는 반면, 본 연구는 다중 로봇 능동 SLAM에서의 목표 선택과 패킷 수준(단편화, 큐, ACK, 재전송) P2P 지도 교환을 다룬다. 채널 상태에 따른 통신 부하 동적 조절 논리는 본 연구의 링크 속도 인지 결정 정책에 유용한 시사점을 준다.