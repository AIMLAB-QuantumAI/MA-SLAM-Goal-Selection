# Related-Work boundary: Winfield와 Nembrini의 반대 근거

작성일: 2026-11-02. 이 문서는 주장 범위와 비교표 초안이며 실험 결과를 주장하지 않는다. 아래 [W], [P], [I], [K]는 `C:/AIMLAB/thesis/raw/`의 원문 추출본이며, [L], [P-note], [I-note], [F]는 프로젝트 문서다. 프로젝트 상대경로의 루트는 `C:/AIMLAB/projects/MA-SLAM-Goal-Selection/`이다.

## 일차 출처의 반대 주장과 적용 범위

Winfield & Nembrini의 “Safety in numbers: fault-tolerance in robot swarms”는 이 프로젝트의 긍정적 전제에 대한 **일차 출처의 반대 근거**다. 이 논문의 H1은 이동 구동부가 고장 나 정지하지만 무선 통신과 다른 전자 장치는 작동하는 상태다. 이런 로봇은 군집의 응집과 ad hoc network에는 계속 기여하지만, beacon taxis처럼 군집이 이동해야 할 때에는 군집을 붙잡는 **anchoring**으로 이동을 방해하거나 막는다. 반면 완전 고장 H6은 무선으로 단절되어 회피할 정적 장애물로 취급되고, 개체 상실 외에는 군집 행동을 손상하지 않는 가장 온건한 고장으로 분석된다. 이는 “통신을 유지하는 정지 고장 로봇이 완전 단절보다 유리하다”는 이 프로젝트의 예정된 긍정 주장에 필요한 순위와 반대다. 다만 이 결과는 국소 연결 상태에 반응하는 **reactive, emergent, beacon-taxis swarm** 모델의 FMEA 결과이며, 학습된 frontier-selection policy와 명시적인 component-wise map sharing의 결과가 아니다. 따라서 이 프로젝트는 “통신 가능한 고장 로봇을 남기는 것이 항상 유익하다”고 주장해서는 안 된다. 같은 위치·센싱·저장 상태에서 forwarding만 켜고 끄며, 실제 전달량과 비용을 계측한 지정 조건에서의 효과라는 좁은 주장만 검증해야 한다. 그 조건에서 양의 효과를 얻더라도 Winfield와 Nembrini의 모델에서 관찰·분석한 anchoring 위험을 부정하지 않는다. [W:186–237,402–425,492–495,520–533,723–738; L:24–30,152–160; F:38–46]

기존 문헌 노트는 이 논문을 원문 미확인으로 분류했으나, 이번에는 실제 원문 추출본의 H1 및 H6 구절을 직접 확인했다. 이 문서는 그 구절에 대한 확인 상태를 갱신하며 기존 노트를 수정하지 않는다. H1이 모든 군집 행동에 해롭다는 확대 해석도 피한다. 원문은 aggregation과 ad hoc network에 대한 기여를 명시적으로 인정한다. [L:170–174; W:405–414]

## 비교표 초안

각 셀의 대괄호는 아래 구체적 파일·행 근거를 가리킨다. 원문 또는 지정 노트에서 확인하지 못한 값은 **미확인**이다. 노트에서만 확인한 범위는 그렇게 표시하며, 특히 “학습 없음”을 논문 전체에 확대하지 않는다.

| Reference | Primary objective | Failure model | Relay mechanism | Recipient | Learning-based? | Scale |
| --- | --- | --- | --- | --- | --- | --- |
| This project's planned claim | 생존 로봇 belief union의 horizon-capped 95% 도달 결정 수 감소; 계획이며 결과 아님 [F:26–28; C:일차 endpoint와 paired 개입] | 같은 고장 위치·센싱·저장 상태에서 forwarding ON/OFF만 개입 [F:38–40] | component-wise map sharing의 정지 고장 노드 forwarding 효과를 분리 계측 [L:24–30,159–160; F:40,46] | 생존 로봇 belief union; 관제소 coverage와 구별 [F:26,44] | 학습된 frontier 목표 선택 및 비학습 frontier 대조 [L:24; C:시작 표본 예산] | 16, 64대, 두 규모 모두 통과해야 하는 계획 [C:성공·반증·불확정 판정] |
| PRoID-Safe | 임무 horizon 내 기지국에 실제 전달된 지도 coverage 최대화 [P:298–312,585–599; P-note:28–31] | 로봇 동작 영구 중단과 미전송 정보 상실; Weibull 수명과 생존확률 [P:309–314,572–578; P-note:29–30] | 생존확률로 조정한 복귀·전달 판단, 팀원에게 relay handoff [P:572–578; P-note:29] | 최종 수신자는 고정 기지국; 팀원은 중간 전달자 [P:265–292; P-note:28–29] | 지도 예측기는 학습된 inpainting network; relay 판단은 전달률 비교 규칙, 학습 정책과 구분 [P:572–589; P-note:29] | 2–5대 시뮬레이션 [P:591–595] |
| IR2 | 모든 로봇의 지도에서 99% 탐색, 최대 로봇 경로 길이 감소 [I:215; I-note:28] | 희소·간헐 연결; 별도의 로봇 고장 모델은 지정 노트상 없음, 고장 후 회수 모델과 구분 [L:43; I-note:36] | implicit rendezvous, 연결 시 지도·그래프 병합, 중간 로봇을 통한 information hopping [I:588–594; I-note:29] | 다른 팀 로봇들 [I:588–594] | SAC 기반 정책 [I:563; I-note:29] | 노트상 시뮬레이션 2–6대, 실기 3대; 이번 규모 원문 재대조는 미확인 [I-note:30] |
| Khadidos (2017), 8장 | 두 로봇의 협력 컨테이너 운반에서 고장 영향 완화; 시간·거리·에너지 평가 [K:5538–5552,5580–5588; L:109–117] | 이동 불능 고장 로봇을 남기고 잔여 에너지와 통신 장치를 활용 [K:5186–5192,5207–5214] | 고장 로봇을 communication bridge로 재사용하여 정상 로봇의 broadcast 메시지 전달 [K:5538–5541,5583–5588] | 정상 작동 로봇들 [K:5538–5541] | 지정 노트는 해당 과제를 비학습으로 분류; 논문 전체의 학습 사용 여부는 미확인 [L:117] | 12대 중 4대 또는 6대 고장, 시뮬레이션 [K:5542–5544; L:111] |
| Winfield & Nembrini | emergent 군집의 fault tolerance를 FMEA와 신뢰도 모델로 분석; beacon taxis·encapsulation 등 [W:240–250,701–715] | H1: 이동 불능·통신 유지; H6: 완전 고장·무선 단절 [W:402–425,520–533] | 단일 홉 ID·이웃 ID 방송으로 coherence 유지; explicit map-payload relay 성능은 미확인 [W:199–237] | 무선 범위 내 이웃 로봇 [W:214–219] | 반응형 coherence 및 forward/avoidance/coherence FSM; 학습 기반 frontier 정책이 아님 [W:212–237,492–495] | 이 H1/H6 비교의 고정 실험 대수는 미확인; “100 or 10,000”은 확장성 설명이지 검증 규모가 아님 [W:199–205,391–400] |

## 인용 경로와 증거 수준

- [W] `C:/AIMLAB/thesis/raw/Safety in numbers - fault-tolerance in robot swarms.md`: 국소 연결·행동 모델 186–237행, H1 402–425행, FSM 492–495행, H6 520–533행, 결론 701–738행. H1/H6는 각각 원문 PDF 5쪽과 6쪽에 해당한다.
- [P] `C:/AIMLAB/thesis/raw/PRoID - Predicted Rate of Information Delivery in Multi-Robot Exploration and Relaying.md`: 목적·고장 265–314행, 위험 조정 판단 572–578행, 학습된 예측기와 평가 규모 585–599행.
- [I] `C:/AIMLAB/thesis/raw/IR2 - Implicit Rendezvous for Robotic Exploration Teams under Sparse Intermittent Connectivity.md`: 99% 목표 215행, SAC 563행, 지도 병합·중간 로봇 정보 전달 588–594행.
- [K] `C:/AIMLAB/thesis/raw/Exogenous Fault Detection And Recovery Solutions in Swarm Robotics.md`: 이동 고장·재활용 전제 5186–5214행, 8장 통신 브리지와 실험 5538–5552행, 장애물 잔존 한계 5580–5607행. 이 확인은 관련 구절에 한정하며 204쪽 논문 전체를 재검토했다는 뜻이 아니다.
- [L] `docs/research/literature_insights/comm_limited_relay_reuse.md`: 프로젝트 설정 24–30행, PRoID·IR2 분류 39–43행, Khadidos 100–119행, 주장 제한 148–164행, Winfield의 과거 미확인 상태 170–174행. 이 문서는 원문을 검토해 작성된 2차 문헌 노트다.
- [P-note] `thesis/P06_PRoID.md:20–22,28–38`, [I-note] `thesis/P05_IR2.md:20–22,28–38`: 원문 경로와 쪽 번호를 제공하는 프로젝트의 2차 검토 노트다.
- [F] `docs/documents/review/proposal_feedback_iotj_20261022.md:26–46`: 기존 coverage, PRoID-Safe·IR2와의 차별 범위, radio-only 인과 대조와 수신자 구분이다.
- [C] `docs/research/proposal/20261102_confirmatory_protocol.md`: 이번 지시로 작성한 실험 계획이다. 성능 증거나 기존 프로젝트의 확정 결과로 인용하지 않는다.

## 원고에 유지할 경계

PRoID-Safe의 생존확률 기반 전달과 IR2의 재접속·지도 공유 자체를 신규 개념으로 주장하지 않는다. Khadidos의 고장 로봇 통신 브리지 선행도 인정한다. Winfield와 Nembrini는 다른 문제라 무시할 문헌이 아니라, 고장 후 통신 유지의 효과 부호가 정책과 임무에 달렸다는 반대 근거로 다룬다. 본 연구의 수신자, component-map 조건, forwarding만의 개입, 통신 비용 및 두 규모의 실용 효과 검증을 명시해야 이 반례와 충돌하지 않는 좁은 주장이 된다. [F:30–46; L:118–119,148–160; W:405–425,520–533; C:성공·반증·불확정 판정]

## 1차 검토 감사(2026-11-02)가 지적한 양방향 누락 — 반영

독립 감사(`docs/research/proposal/20261102_claim_consistency_audit.md`)가 이 노트의 양방향 누락 두 건을 지적했다. 원문(`thesis/raw/Safety in numbers - fault-tolerance in robot swarms.md`)을 직접 재확인해 아래처럼 반영한다.

1. **§4.2 규모-불리 신뢰도 모델(64대 arm에 직격, 우리에게 불리한 방향)**: 원문 676–700행이 식(2) `R = (1 − p1)^N − p6^N`로 로봇 N대 군집 전체의 신뢰도를 모델링한다. p6=0.1, p1=0.001일 때 최적 군집 크기가 3~4대로 나온다는 결과를 두고, 저자는 "우리가 원하는 emergent 행동을 내려면 필요한 더 큰 군집 크기에서는 신뢰도 관점에서 **최적이 아닌 규모로 운용 중**"이라고 명시하며, 이 분석이 "H1 위험을 최소화하거나 완화해야 한다는 결론을 강화한다"고 적는다(696–700행). 즉 이 식은 **로봇 수가 늘수록(우리의 64대 arm 방향으로) H1류 고장(통신은 유지하되 못 움직이는 고장)의 악영향이 신뢰도 모델상 더 커진다**는, 우리 claim에 불리한 방향의 1차 근거다. confirmatory_protocol.md의 "두 규모 모두 통과해야 전체 주장을 수용" 규칙과 함께 읽어야 한다 — 64대에서 효과가 작게 나온다면 이 신뢰도 모델이 그 방향을 선행 예측했다고 볼 수 있다. [W:676–700]
2. **taxis-pull 완화 각주(우리에게 유리한 방향)**: 원문 436–438행, H2(통신 상실 후 무작위로 떠도는 고장) 논의 바로 뒤에 붙은 각주 3번: "Simulation studies suggest that swarm taxis 'pull' can overcome the anchoring force, in some cases. This phenomenon needs further investigation." 이 각주는 H1의 anchoring(정지했지만 통신 유지) 효과가 **군집의 taxis(군집 전체가 특정 방향으로 끌리는 성향)에 의해 일부 조건에서 극복될 수 있다**는, Winfield 자신의 미검증 가설이다. 우리 설정(학습된 목표선택 정책)은 저자의 reactive taxis 모델과 다르므로 이 완화조건을 직접 원용할 수 없지만, "anchoring이 모든 조건에서 반드시 해롭다"는 단정도 원문 스스로 보류하고 있음을 보여준다. [W:436–438]

두 항목 모두 우리 claim을 직접 입증하거나 반박하지 않는다 — (1)은 64대 arm에 불리한 방향의 선행 신호, (2)는 anchoring이 보편적이지 않을 수 있다는 저자 자신의 유보다. §1의 "반응형 emergent swarm과 학습된 frontier-selection은 다른 문제" 경계는 그대로 유지하며, 이 두 항목은 그 경계 내에서 참고할 1차 출처 세부사항으로 추가한다.
