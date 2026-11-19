# Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing

## 서지
- 저자: Qi Xie, Xiaobo Zhou, Tianyu Hong, Wenkai Hu, Wenyu Qu, Tie Qiu (원문 1쪽 저자 줄과 일치)
- 제목: Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing
- venue(학술지·학회 전체 이름): IEEE Transactions on Mobile Computing
- 연도 / 권(호) / 쪽 / 월: 2025 / 24(4) / 2551--2563 / 4월 (원문 쪽 머리글 "VOL. 24, NO. 4, APRIL 2025", 첫 쪽 번호 2551, 마지막 쪽 번호 2563. Crossref 값과 일치)
- DOI 또는 arXiv ID: 10.1109/TMC.2024.3496856 (원문 1쪽 Digital Object Identifier와 일치)
- 확인 수준: 원문 확인
- 확인한 파일 또는 URL: `C:\AIMLAB\thesis\raw\Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing.md`, `C:\AIMLAB\archive\papers\Towards Communication-Efficient Cooperative Perception via Planning-Oriented Feature Sharing.pdf` (Table II~VI, Fig. 5, 6은 PDF 쪽을 이미지로 렌더링해 확인)
- 원문 형태: 게재본. 증거: 1쪽 머리글 "IEEE TRANSACTIONS ON MOBILE COMPUTING, VOL. 24, NO. 4, APRIL 2025"와 쪽 번호 2551, 각주 "Received 15 August 2024; revised 10 October 2024; accepted 5 November 2024. Date of publication 13 November 2024; date of current version 6 March 2025", 저작권 문구 "1536-1233 (c) 2024 IEEE".

## 문제 정의
연결 자율주행 차량(CAV)의 협력 인지에서 대역폭은 제한되는데, 기존 방법은 물체 탐지 정확도를 최대화하는 방향으로 특징을 골라 보낸다(탐지 지향). 저자들은 탐지 정확도가 높다고 계획이 안전해지는 것은 아니므로 계획에 필요 없는 먼 물체의 특징까지 보내는 것은 통신 낭비이고, 현재 물체가 없는 영역도 계획에는 영향을 줄 수 있다고 주장한다(2551~2552쪽, Fig. 1). 이를 자기 차량(ego)의 후보 궤적 주변 특징만 공유하는 계획 지향 공유로 바꾼다.

## 해결 방법과 핵심 아이디어
Plan2comm(Section III, Fig. 2)은 네 구성요소로 이루어진다.
- 특징 인코더와 후보 궤적(III-A, 2553~2554쪽): 차량별 LiDAR 점군을 PointPillar 기반 인코더로 특징 맵 F_i로 변환하고, ego가 후보 궤적 집합 P(M개, 각 T 시점 위치)를 만든다(식 1, 2). 자세가 정확하고 메시지가 동기화되었다고 가정(2554쪽).
- 계획 지향 통신(III-B, 2554~2555쪽, Algorithm 1): 각 차량이 점유 흐름(occupancy flow)을 예측해 방송하고(식 3, 4), ego가 후보 궤적과 점유로 비용 지도(costmap, 부호 거리장 SDF 사용)를 만들어 방송(식 5, 6)하면, 협력 차량이 공간 가치 지도 V = norm(lambda * C * O)를 계산(식 7)한다. 여러 협력 차량 사이의 중복과 보완을 맞추는 균형기(식 8~11)가 차량별 최대 가치 지도 G와의 비율 L에 임계값 theta_red, theta_com을 적용해 전송 마스크를 정한다.
- 불확실성 인식 시공간 융합(III-C, 2556쪽, Algorithm 2): 과거 프레임을 주의 가중으로 합치는 시간 집계(식 13~15, 피라미드 LSTM)와, 점유 예측의 샤넌 엔트로피 불확실성으로 협력 차량 특징에 가중하는 공간 집계(식 16, 17).
- 디코더와 손실(III-D, 2557쪽): 탐지와 움직임 예측용 디코더, 손실 L = L_task + eta * L_occ(식 18).
- 통신 모형: 대역폭을 메시지 크기(KB, 로그 눈금)로 계산하는 수준이며 무선 채널, 지연, 손실 모형은 없다. 구현 항목에 "no additional data, feature, or model compression"이라 적고 메시지 크기만 비교(2558쪽). 결론에서 선택과 전송이 이상적 조건이라는 가정을 명시한다(2562쪽).

## 성능 기여
OPV2V 데이터셋에서 보고된 수치(2558쪽 Table II, 2559쪽 Fig. 5, 6, Table III, 2560쪽 Table IV~VI).
- 비교 조건: 기준선 5개(No Cooperation, F-Cooper, V2X-ViT, Where2comm, How2comm). 표기는 Table II 기준 "Howe2comm"이며 본문 목록에서는 How2comm이다(원문 표기 불일치).
- Table II (움직임 예측 minADE, minFDE는 낮을수록, VPQ, AP는 높을수록 좋음): Plan2comm minADE 2.80, minFDE 3.43, VPQ 24.25, AP 78.72. 가장 낮은 기준선 minADE 6.23(V2X-ViT), minFDE 7.92(How2comm), 가장 높은 기준선 VPQ 7.73(Where2comm), AP 52.65(V2X-ViT). 본문은 이를 minADE 55.1%, minFDE 56.7% 감소, VPQ 213.7%, AP 49.5% 향상으로 서술(2558쪽).
- 3D 탐지(Table II AP@0.5/0.7): Plan2comm 91.42/88.30, V2X-ViT 95.92/91.97, Where2comm 93.99/91.68. 탐지에서는 V2X-ViT와 Where2comm보다 낮다는 점을 저자도 서술(2558쪽).
- 통신량 대비 성능(Fig. 5, 6, 2559쪽): 움직임 예측에서는 Plan2comm 곡선이 비교 방법보다 적은 통신량에서도 더 좋다고 서술. 탐지에서는 F-Cooper, How2comm보다 적은 통신으로 앞서고 Where2comm, V2X-ViT에는 못 미친다고 서술. 그림은 점과 곡선 그래프이며 오차막대 없음.
- 불일치 참고: 같은 설정(후보 궤적 5개, 길이 5프레임, 예측 2초)인데 Table II의 VPQ 24.25, AP 78.72와 Table III~VI의 VPQ 25.01, AP 76.77이 다르다. 본문에서 이 차이를 설명하는 문장은 찾지 못함. 이 카드의 수치 인용은 표별로 구분해서 적는다.
- 소거 실험: 후보 궤적 수 3, 5, 10일 때 minADE 3.13, 2.80, 2.68 m, 통신량 14.40, 16.32, 18.24 KB(Table III). 궤적 길이 3, 5, 10 프레임 AP 72.34, 76.77, 77.56(Table IV). 융합 모듈(Table V): 기본형 minADE 7.13, 시간 집계 추가 6.61, 공간 집계 추가 5.32, 둘 다 2.80. 예측 길이 1, 2, 4초 minADE 1.92, 2.80, 7.22 m(Table VI).

## 평가 규모와 관행
- 환경·데이터: OPV2V(합성, CARLA와 SUMO를 잇는 OpenCDA 공동 시뮬레이션). 시나리오 73개, 평균 길이 약 25(단위는 원문에 "25 duration"으로만 적혀 단위 확인하지 못함), 장면당 자율차량 2~7대, 64채널 LiDAR. 학습 6764프레임, 검증 1981프레임, 시험 2170프레임(CARLA Towns)과 추가 594프레임(Culver City)(2557쪽, IV-A). 움직임 예측 라벨은 OPV2V 원 라벨을 가공해 직접 만들었다고 서술.
- 에이전트 수: 장면당 차량 2~7대. 차량 수별 성능 분리 보고는 원문에서 찾지 못함.
- 비교 기준선: 5개(No Cooperation, F-Cooper, V2X-ViT, Where2comm, How2comm). 모두 학습 기반 인지 모델이고 비학습 휴리스틱 경로 계획과의 비교는 아님.
- 반복·시드: 학습 시드 수와 반복 횟수는 원문에서 찾지 못함. 단일 결과표로 보임(추정). 학습 환경은 RTX A6000 GPU 한 장, Adam 학습률 0.001, 10 에폭마다 0.1배, 배치 4(2558쪽).
- 통계 보고: 오차막대, 신뢰구간, 유의성 검정 모두 원문에서 찾지 못함(Fig. 5, 6, Table II~VI를 열어 확인함). 본문에 "significantly"가 쓰이나 검정은 없다.
- 보류 또는 일반화 평가: 시험 분할에 Culver City 594프레임이 별도로 있어 학습 장소와 다른 지도 평가가 일부 포함된 것으로 보이나(추정), 이 분할을 별도 결과로 분리해 보고하지 않는다.
- 실제 장비·실측: 없음. 시뮬레이션 데이터만 사용(저자도 위치 오차와 시간 동기 문제는 향후 과제로 명시, 2562쪽).
- 쪽수와 구성: 2551--2563으로 13쪽(참고문헌 포함). 절 구성: I Introduction, II Related Works, III Methodology, IV Experimental Evaluation, V Conclusion.

## 한계 및 후속 연구 과제
- 저자가 밝힌 것: 특징 선택과 전송이 이상적 조건이라는 가정이며 위치 오차와 시간 동기 문제를 향후 고려한다고 함(2562쪽). 탐지 정확도는 일부 기준선보다 낮음(2558쪽).
- 읽고 판단한 것(추정 포함): 통신 모형이 메시지 크기 수준이라 채널 손실이나 지연의 영향은 검증되지 않았다. 점유 예측과 비용 지도를 방송하는 제어 트래픽의 크기가 통신량 계산에 포함되는지는 원문에서 확인하지 못함. 표 사이 수치 불일치가 있다.

## 본 연구와의 관련성 및 차별점
- 관련 열린 질문: 3(통신 제약)과 일부 1(조율). 다만 학습 정책 대 비학습 기준(질문 2)에 대한 직접 증거는 없음.
- (a) 목표 양보·재선택: 해당 규칙 없음. 이 논문의 선택은 "무엇을 보낼지"에 대한 것이고 목표 칸이나 경로를 협상하지 않는다.
- (b) 통로·다음 칸 예약: 해당 규칙 없음. 후보 궤적 주변이 중요하다는 아이디어는 있으나 궤적 충돌 회피나 예약이 아니라 정보 요청의 우선순위화다.
- (c) 통신 가정: 유한 대역폭 예산 수준. 보낼 특징의 양을 줄이는 것이 목표이며 대역폭 한계는 메시지 크기로만 표현되고 손실, 지연, 재전송은 모형화하지 않는다(통신 모형 수준 이름: 유한 대역폭 예산, 이상적 전송).
- 같은 점과 다른 점(추정): 수신자(ego)의 계획이 필요로 하는 정보를 요청하는 요청-응답 구조는 지연이나 손실이 있는 공유 지도 상황에서 무엇을 먼저 보낼지의 우선순위 문제와 개념적으로 닿는다. 그러나 대상은 3D 점군 특징과 움직임 예측이며 본 연구의 2D 격자 목표 선택과 다르고, 직접 비교할 수치는 없다.
- 읽지 못한 절: 참고문헌 목록 뒷부분([40] 이후)과 Fig. 7, 8(정성 시각화)은 설명문만 읽었고 이미지 내용은 평가하지 않음.
