# Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation

## 서지
- 저자: Rui Ge, Huanghuang Liang, Zheng Gong, Chuang Hu, Xiaobo Zhou, Dazhao Cheng
- 제목: Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2025년 / 24권 8호 / 7554--7567쪽 / 8월
- DOI 또는 arXiv ID: DOI 10.1109/TMC.2025.3549367
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: C:\AIMLAB\thesis\raw\Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation.md (PDF: archive/papers/Streamlining Data Transfer in Collaborative SLAM Through Bandwidth-Aware Map Distillation.pdf)
- 원문 형태: 게재본

## 문제 정의
대규모 환경에서 다중 로봇이 협력하여 환경을 인지하고 국소 지도를 에지 서버로 업로드하는 에지 보조 협력 SLAM(C-SLAM) 시스템을 다룬다. 무선 통신 자원이 제한되고 동적으로 변하는 환경에서 여러 로봇이 동시에 데이터를 업로드하면 네트워크 혼잡, 데이터 패킷 충돌, 중요 정보 손실 및 전송 지연이 발생해 전역 지도의 불일치가 초래된다. 이 논문은 통신 대역폭 제약 아래서 지도 정확도를 유지하면서 데이터 전송량을 최소화하는 대역폭 인지 지도 증류 기법을 해결하고자 한다.

## 해결 방법과 핵심 아이디어
에지 보조 협력 지도 작성 시스템인 Hermes를 제안한다 (원문 1~3쪽, 4~8쪽 Section IV).
1. 키프레임 및 랜드마크 중요도 정량화: 포즈 추정 시의 정보 엔트로피 이득을 기반으로 필수 키프레임(KF)을 선별하고 랜드마크(LM)의 중요도를 평가한다 (Section IV-B, IV-C).
2. 대역폭 코디네이터(Bandwidth Coordinator, BC): 실시간 대역폭 평가 및 MQTT 프로토콜 전송 성공 여부를 감시하여 랜드마크 희소화 계수와 키프레임 트리밍 비율을 동적으로 적응 제어한다 (Section IV-D).
3. 혼잡 상황 적응 모듈(Congestion-Situation Adaptation, CSA): 심각한 채널 혼잡으로 데이터 유실이 발생할 때 루프 결합(loop closure) 검출을 보장하기 위한 초기화 동기화 및 적응형 전송을 수행한다 (Section IV-E).
4. 전송 계층 구현: 선택된 키프레임과 지도 점들을 Cereal 라이브러리로 바이너리 스트림 직렬화한 후 4G IoT 라우터를 통해 MQTT 프로토콜의 Exactly Once 모드로 전송한다 (Section V, 9쪽).

## 성능 기여
실제 지상 로봇(UGV 4대) 및 드론(MAV 3대)과 에지 서버(Intel Ultra7-155H, 32GB RAM), 공공 데이터셋(EuRoC, ICL-NUIM, S3E) 및 캠퍼스 Gazebo 시뮬레이션을 통해 평가했다 (원문 9~12쪽 Section VI).
1. 대역폭 절감률: S3E 데이터셋의 College 및 Square 시퀀스에서 Hermes는 SwarmMap 대비 약 50%의 대역폭만을 소비하면서 동등한 궤적 정확도를 달성했다 (원문 1쪽 Abstract, 10쪽 Fig. 12).
2. 대역폭 제한 하 궤적 오차(ATE): 대역폭이 30 Mbps로 제한될 때 COVINS-G는 패킷 순서 역전과 루프 검출 실패로 정확도가 급감했으나, Hermes는 10 Mbps까지 대역폭이 축소된 극심한 제약 환경에서도 전역 지도 병합을 유일하게 성공시키며 COVINS-G 대비 절대 궤적 오차(ATE)를 65% 이상 개선했다 (원문 1쪽 Abstract, 10쪽 Fig. 13).
3. 대역폭 코디네이터(BC) 절제 효과: 5대 에이전트 EuRoC 환경에서 가용 대역폭이 30 Mbps 이하로 감소할 때 고정 희소화율 방식(w/o BC)은 전송 지연이 폭증해 실시간 메시지 전송이 중단된 반면, Hermes(w/ BC)는 동적 희소화를 통해 낮은 ATE를 안정적으로 유지했다 (원문 11쪽 Fig. 16).

## 한계 및 후속 연구 과제
저자가 밝힌 한계: 에지 서버 중심의 중앙 집중식 지도 병합 구조에 의존하므로 에지 서버와의 완전한 통신 단절이 장시간 지속되는 완전 분산 환경이나 단절 시나리오에서의 로봇 간 직접 협력에는 한계가 있다.
원문 검토 기반 한계: 탐색 목표 선택(능동 SLAM의 frontier 선택) 자체를 최적화하는 정책이 아니라, 이미 수집된 센서 궤적과 키프레임을 어떻게 압축·증류하여 전송할 것인가에 집중되어 있다. 탐색 경로 계획이나 패킷 손실 시 재전송에 따른 대기 시간 지연이 이동 의사결정에 미치는 상호작용은 다루지 않는다.

## 본 연구와의 관련성 및 차별점
공통 지침 2절의 열린 질문 3번(링크 속도 저하와 패킷 손실에 강건한 다중 로봇 탐색 설계)과 직접 관련된 최신 핵심 선행 연구다.
(a) 통신 모형 수준: 4G IoT 무선 라우터 기반 실제 무선 채널 모형이며, MQTT 프로토콜의 Exactly Once 전송 모드와 시변 대역폭/지연 변동을 반영한다. 다만 패킷 단편화 큐잉이나 RTO 기반 재전송 계층을 자체 모델링하기보다는 MQTT/TCP 스택의 완결성에 의존한다.
(b) 강건성 획득 계층: 통신 및 데이터 표현 계층이다. 엔트로피 기반 랜드마크 희소화, 키프레임 트리밍, 대역폭 적응 코디네이터를 통해 대역폭이 급감해도 전송 병목을 방지한다.
(c) 링크 속도·손실의 단계적 열화 평가 여부: 명시적으로 수행했다. 대역폭 무제한 조건부터 30 Mbps, 15 Mbps, 10 Mbps로 단계적으로 축소시키며 궤적 오차와 지도 병합 성공 여부를 측정했다 (Fig. 13, Fig. 16).
본 연구와의 차별점: Hermes는 에지 보조 C-SLAM에서의 상향 링크 데이터 압축에 집중하는 반면, 본 연구는 에지 서버가 없는 동등 분산 P2P 통신망에서 16~64대 로봇이 직접 패킷을 교환하며 탐색 목표를 선택하는 능동 SLAM 문제다. Hermes의 엔트로피 기반 지도 증류 논리는 본 연구의 지도 묶음 패킷 압축 및 우선순위화에 직접적인 설계 근거를 제공한다.