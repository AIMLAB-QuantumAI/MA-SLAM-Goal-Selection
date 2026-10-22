# 통신 제한 탐색과 고장 로봇의 중계 재활용 관련 문헌 정리

- 상태: 2026-10-06. 주제 후보 "통신 범위가 제한된 미지 지도 탐색에서, 움직이지 못하게 된 로봇을 통신 중계로 남겨 쓰는 것"에 차별점이
  남는지 확인하려고 읽은 문헌의 기록이다.
- 결론을 먼저 적으면: **"고장 로봇을 통신 중계로 다시 쓴다"는 생각 자체는 새롭지 않다**(4.1절). 남는 것은 그 생각을 통신 성분 단위 지도
  공유·학습된 목표 선택·16~64대 규모에 놓고 효과를 따로 떼어 잰 결과가 아직 없다는 좁은 빈틈이다(5절). 그 빈틈이 연구 가치가 있는지는
  효과의 크기에 달려 있고, 그 측정은 이 문서를 쓰는 시점에 아직 끝나지 않았다(7절).

## 0. 확인 방법과 범위

- 원문은 모두 `archive/papers/`의 PDF다. PyMuPDF로 전체 텍스트를 뽑아 본문·실험·한계·결론·참고문헌까지 읽었다. 초록이나 검색 요약만
  보고 적은 항목은 없고, 그런 수준으로만 아는 논문은 6절에 "미확인"으로 따로 모았다.
- 읽은 양: 논문 34편은 전문을 읽었다(1차 17편, 그 참고문헌과 빈 곳을 따라간 2차 17편). 박사논문 1편(Khadidos 2017, 204쪽)은 기여 서술
  (인쇄 쪽 7)과 8장(인쇄 쪽 103~113)만 읽었다.
- 인용문 대조: 정리에 쓴 영어 인용문 376개를 추출 텍스트와 기계적으로 맞춰 보았고 355개가 그대로 있었다. 맞지 않은 21개 가운데 이
  문서의 결론이 기대는 것(R-FAC의 정지 센서 문장, CARE의 고장 원인, Cesare의 지도 공유, CSIRO의 통신 노드, Lai의 고장 정의 등)은 원문에서
  직접 찾아 줄바꿈·수식 기호 차이임을 확인했다. 21개 전부를 손으로 확인하지는 않았다.
- 게재지는 PDF에 인쇄된 대로 적었다. PDF에 arXiv 표기만 있으면 게재지는 "미확인"이다. 쪽 번호는 PDF 쪽이다(Khadidos는 인쇄 쪽을 병기).
- 논문 자신의 결과가 아니라 다른 논문을 인용한 문장으로만 아는 내용은 "(2차 서술)"로 표시했다.
- "찾지 못했다"는 "없다"가 아니다. 무선·메시 네트워크 학회 쪽과 2025년 중반 이후 문헌은 얕게만 찾았다(6.3절).

## 1. 비교 기준

우리 설정: 2D 격자 미지 지도 탐색, 파라미터 공유 Masked IPPO가 로봇마다 frontier 목표 칸을 고른다(4·16·64대). 고장은 두 가지다.
SHUTDOWN은 그 자리에서 장애물이 되고 통신에서 빠진다. ACTUATOR_FAILED는 움직이지 못하지만 감지와 통신은 계속한다
(`sim2d/faults.py`, `sim2d/comm.py`). 주제 후보는 통신 범위가 제한되어 지도가 연결 성분 안에서만 공유될 때, 후자를 정지 중계 노드로
두는 것이 얼마나 도움이 되는가다.

문헌을 볼 때 물은 것은 네 가지다. (가) 지도 공유가 통신 연결에 달려 있는가. (나) 로봇 고장을 다루는가, 고장 로봇이 무엇을 잃고 무엇을
유지하는가. (다) 움직이지 못하는 로봇이 중계·센서로 쓰이는가, 계획된 것인가 고장의 결과인가. (라) 학습 기반인가, 몇 대인가.

## 2. 한눈에 보기

### 2.1 탐색·통신·고장을 직접 다루는 논문

| 논문 | 지도 공유와 통신 | 고장 로봇 | 중계 | 정지·고장 로봇 재사용 | 학습 | 규모 |
|---|---|---|---|---|---|---|
| R-FAC (Guo 외, IEEE T-RO 2025) | 통신 모델 없음 | 학습·평가 모두, 알리지 않고 팀에서 이탈 | 없음 | 아니오(정지 센서는 저자의 향후 과제, p.15) | VDN 계열 | 3~15 |
| PRoID (Kim 외, arXiv 2604.10433) | 쌍별, 거리 10 m, 기지국 | 평가만, 모든 동작 영구 정지·미전송 정보 소실 | 이동형 | 아니오 | 지도 예측기만 | 2~5 |
| EA-SCR (Ishat-E-Rabban 외, arXiv 2404.03834) | 지도 없음, k-연결만 | 동기로만, 그래프에서 제거 | 이동 재배치 | 아니오 | 비학습 | 8~512 |
| Swarm Relays (Varadharajan 외, RA-L 2020) | 기지까지 사슬 | 평가, 통신·검출 불능 | 이동형 | 아니오 | 비학습 | ~100 |
| Failure-Tolerant Connectivity Maintenance (Varadharajan 외, arXiv 1905.04771) | 연결 강제, 지도 없음 | 평가, 통신 능력 제거 | 이동형 | 아니오 | 비학습 | 40~100 |
| IR2 (Tan 외, arXiv 2409.04730) | 범위 안 다중 홉 | 없음 | 부수적 | 아니오 | SAC | 2~6 |
| MADE-Net (Tan 외, RA-L 2023) | 쌍별 근접 + 시야선 | 없음(통신 두절만 학습에 주입) | 없음 | 아니오 | DDRQN | 2~6 |
| Calzolari 외 (arXiv 2412.20049, 2412.20075) | 다중 홉 연결 성분 안에서 지도 합집합 | 없음 | 없음(자발적 정지) | 아니오 | HAPPO | 4 |
| C2-Explorer (Yan 외, arXiv 2603.07699) | 통신 가능한 무리 안에서 임시 호스트 | 없음 | 없음 | 아니오 | 비학습 | 2~4 |
| Meeting-Merging-Mission (Gao 외, arXiv 2109.07764) | 약속한 랑데부에서만 | 없음 | 없음 | 아니오 | 비학습 | ~4 |
| de Hoog 외 2009 | 쌍별, 중계 로봇이 운반 | 한계로 언급만 | 이동형, 고정 역할 | 아니오(정지 센서 노드는 확장안) | 비학습 | 2~4 |
| CARE (Song·Gupta, arXiv 1905.12191) | 완전 통신 가정 | 평가, 완전 정지 | 없음 | 아니오(작업 재할당) | 비학습 | ~10 |
| AACFT (Shi 외, arXiv 2412.00534) | 범위 통신, 지도 없음 | 학습·평가, 이동·통신·감지 모두 상실 | 살아 있는 로봇이 암묵적으로 | 아니오 | MADDPG | 3 |
| Cesare 외 2015 | 간헐, 쌍별 만남 | 고장 모델 없음 | 착륙한 UAV가 임시 정지 중계 | 계획된 것(배터리 보존), 만난 뒤 복귀 | 비학습 | 2~8 |
| **Khadidos 2017 (박사논문)** | 지도 없음(컨테이너 운반) | 정지, 통신 장치는 동작 | 고장 로봇이 방송을 다시 전달 | **예(고장의 결과, 제안·시뮬레이션)** | 비학습 | 12 |

### 2.2 주변 문헌(고장 로봇을 없애거나 장애물로 다루는 쪽, 계획된 정지 노드)

| 논문 | 고장 로봇이 유지하는 것 | 정지 로봇의 역할 | 비고 |
|---|---|---|---|
| O'Keeffe 외 2018, 2023, 2025 (군집 고장 진단) | 유형별. 복구 못 하면 정지시켜 장애물 | 없음 | 움직이지 못해도 통신은 남는 부분 고장을 인정된 고장 양식으로 다루되 군집에 해로운 것으로 본다 |
| Aina 외 2025 (arXiv 2505.15036) | 전원이 꺼진 물체 | 없음(밀어내야 할 장애물) | 비학습 |
| Minelli 외 2018 (arXiv 1809.07123) | 그래프에서 제거 | 없음 | 연결 유지 |
| Varadharajan 외 2019 (AAMAS 확장 초록) | 통신 상실 | 없음 | 위 Failure-Tolerant의 단축판 |
| Schack 외 2024 (The Sound of Silence) | 고장 = 통신 불능 | 없음 | 통신이 없다는 사실을 정보로 쓴다 |
| iHERO (Tian 외, arXiv 2405.12571) | 침묵 = 고장 = 순환에서 제외 | 없음(정지 중계는 향후 과제) | 비학습 |
| WiSER-X (arXiv 2412.19876) | 핑 소실 = 완전 고장 | 없음 | 잃은 구역을 다시 탐색 |
| MAGEC (arXiv 2403.13093) | 시뮬레이션에서 제거 | 없음 | MAPPO, 순찰 |
| Lai 외 2026 (arXiv 2602.10029) | 이동·송신 모두 정지, 조정에서 제외 | 없음 | MAPPO, UAV 기지국망 |
| Li 외 2025 (arXiv 2508.02529) | 감지 또는 통신을 잃고 이동은 유지 | 없음 | 표적 추적 |
| Cordie 외 2024 | 단일 로봇의 구동부 고장 | 없음 | 이동성을 되살리는 쪽. 다중 로봇·통신 없음 |
| ACHORD (Saboia 외, arXiv 2206.02245) | 고장 모델 없음 | 떨어뜨린 통신 노드(계획된 것) | SubT 현장 시스템 |
| Hudson 외 2021 (CSIRO Data61, arXiv 2104.09053) | 고장 모델 없음 | 떨어뜨린 통신 노드(계획된 것) | SubT 현장 시스템 |
| Younis 외 2014 (무선 센서망 서베이) | 고장 = 노드 정지(fail-stop) | 새로 넣는 정지 중계(계획 배치) | 고장 노드를 다시 쓰는 분류는 없다 |
| Wang 외 2025 (탐색 서베이, arXiv 2503.07278) | 일반 언급 | 이동·정지 중계 정리 | 통신 제한 탐색의 분류 |
| Psomiadis 외, Dong 외 | - | - | 상시 연결 가정이라 배경으로만 |

## 3. 문헌이 이미 확립한 것

1. **통신 성분 안에서 지도를 합치는 학습형 탐색은 있다.** Calzolari 외 두 편은 통신을 택한 로봇들이 사슬로 이어진 성분 안에서 지도의
   합집합을 만들어 각자 지도를 바꾼다(2412.20049 p.3, 2412.20075 p.6). IR2는 범위 안에서 지도·그래프·위치를 주고받고 중간 로봇을 거친
   전달을 허용한다(p.2, p.5). 성분 단위 지도 공유 자체는 기여가 될 수 없다.
2. **고장을 학습에 넣는 것도 있다.** R-FAC은 로봇별 고장 확률을 학습 단계에 반영하고(p.5, p.7), AACFT는 고장을 무작위 로봇·무작위
   시점에 주입해 학습한다(p.1, p.4). AACFT에서 고장 없이 학습한 MADDPG는 한 로봇이 5스텝에 고장 나면 완료율이 0.872에서 0.382로
   떨어진다(p.8). 이 논문은 주의 마스킹과 표본 재가중이 함께 있어야 효과가 났다고 보고한다(p.11: 재가중 없는 변형은 순찰 과제에서
   유효한 전략을 배우지 못함). 우리 16대 실험에서 고장 주입 학습이 나아지지 않은 것([009](../report/009_LARGE64_COMMON_BENCHMARK_AND_LARGE16_FAULT_TRAINING.md))과
   모순은 아니지만, "단순 주입이 안 통했다"는 관찰은 구조·표본 설계 탓일 수 있다는 설명이 이미 있는 셈이다.
3. **통신 제한 탐색에서 고장은 크게 해로울 수 있다.** PRoID의 Table I(p.6)에서 로봇 3대일 때 지표가 고장 없이 68.4, 고장 조건
   (λ=900)에서 42.0이고, 고장 확률을 고려한 변형(PRoID-Safe)은 같은 조건에서 44.1이다. (세 값이 표에 있음은 추출 텍스트로 확인했고,
   어느 행·열인지는 PDF의 표를 읽은 정리를 따랐다.) 다만 그 고장은 모든 동작이 영구 정지하고 넘기지 못한 정보가 사라지는 모델이다
   (p.3). 우리 가정(정보가 사라지지 않음)에서는 사정이 다를 수 있다.
4. **통신 범위 자체의 비용도 재어진 바 있다.** C2-Explorer는 UAV 4대에서 통신 범위 5, 10, 15 m일 때 탐색 시간이 43.0, 36.2, 31.8초라고
   보고한다(Fig. 5, p.8).
5. **고장 로봇을 살아 있는 로봇이 돌아가거나 대신한다**는 대응이 주류다. Swarm Relays와 Failure-Tolerant Connectivity Maintenance는
   이웃 로봇이 움직여 사슬의 빈자리를 메우고, EA-SCR은 남은 로봇을 재배치해 k-연결을 되살리고, CARE는 작업을 재할당한다.
6. **계획된 정지 통신 노드는 현장 시스템에 있다.** ACHORD와 CSIRO의 SubT 시스템은 로봇이 통신 노드를 떨어뜨린다. CSIRO는 초기
   메시망에서 홉마다 대역폭이 반으로 줄고 메시가 불안정했다고 적고(arXiv 2104.09053, p.12), 한 대회에서는 "only a few nodes were
   actually dropped, and most data traversed though the nodes on the robots themselves"라고 보고한다(p.13). 정지 노드가 늘 도움이 된다는
   보장은 없다는 근거다.

## 4. 가장 가까운 선행 연구

### 4.1 Khadidos 2017: 고장 로봇을 통신 브리지로

Adil Khadidos, "Exogenous Fault Detection And Recovery Solutions in Swarm Robotics", University of Southampton 박사논문, 2017
(`archive/papers/Exogenous Fault Detection And Recovery Solutions in Swarm Robotics.pdf`). 기여 서술과 8장만 읽었다.

- 기여로 내세운 문장(인쇄 쪽 7, PDF 쪽 27): "Another main contribution of this thesis is the proposed communication relays, as a recovery
  procedure, among swarm robots. … The failed swarm robots are able to reuse the remain energy power to operate the communication device
  … To the best of the our knowledge, none of the previously designed swarm robotics has ever used the failed robots as a communication
  relays concept in order to increase the swarm robotics performance."
- 방법(8장, 인쇄 쪽 103~109): 고장 로봇을 끄지 않고 제자리에서 통신 장치만 계속 돌려 "work as a communication bridge to transfer
  broadcasted signals from one faraway robot to another one". Webots의 E-Puck 시뮬레이션, 장애물 없는 경기장에서 두 대가 협력해 컨테이너를
  옮기는 과제, 12대 중 4대 또는 6대 고장, 조건마다 10회 반복. 비교 대상은 고장 없음, 대응 없음, 고장 로봇을 끄고 가장자리로 밀어내기,
  그리고 움직이는 로봇 수와 같은 크기의 군집이다.
- 결과 서술(인쇄 쪽 113): 시간·이동거리·에너지가 나아졌다고 쓰되, 스스로 단서를 단다. "the proposed mitigation procedure in this chapter
  may not be quite as good as the proposed mitigation in Section 7.4" — 밀어내는 방식과 달리 고장 로봇이 경기장 한가운데 장애물로 남기
  때문이다. 그리고 "it could be assumed that the more the robots failed and becoming communication bridges the more the operational robots
  cooperates over long distances and so finishing the task faster"는 **저자의 가정**이지 측정 결과가 아니다.
- 우리 주제와 다른 점: 탐색·지도·지도 공유가 없다(방송 메시지를 다시 전달해 협력 상대를 찾는 과제). 학습이 없다. 12대다.
- 함의: "고장 로봇을 통신 중계로 다시 쓴 연구는 없다"고 쓸 수 없다. 이 논문이 같은 문장을 먼저 썼다. 비교 설계(같은 수의 정상 로봇
  군집과 비교, 밀어내기와 비교)도 우리가 하려던 것과 같다.

### 4.2 Cesare 외 2015: 착륙한 UAV의 임시 중계

"Multi-UAV exploration with limited communication and battery"(PDF에 학회명 인쇄 없음, 미확인; 6쪽 전체를 읽음).

- 미지 환경의 frontier 탐색, 통신은 간헐적("limited by obstacles or range", p.2), 최대 8대 시뮬레이션과 2대 실기.
- "Once the robot has nearly exhausted its battery, it may land to act as a communication relay."(p.1) 중계 역할 로봇은 기지로 돌아갈
  만큼만 배터리가 남으면 착륙해 기다리다가, 상대를 만나면 기지로 돌아간다(p.3). 고장이 아니라 계획된 행동이고, 영구 정지 노드가 아니다.
- 전체 알고리즘의 개선은 "ranges from 5% to 18%"(p.3)이고, 착륙 중계만 켜고 끈 비교는 없다.

### 4.3 R-FAC 2025: 정지 센서는 저자의 향후 과제

고장 로봇은 팀에서 빠질 뿐이고 통신 모델이 없다. 결론에서 다음을 향후 과제로 든다(p.15): "when the individual robot malfunctions,
instead of quitting the team, it remains at the current node and acts as a stationary sensor with the target detection ability".
정지 **센서** 쪽은 이 저자들의 후속과 겹칠 수 있다. 후속이 이미 나왔는지는 찾지 못했다(미확인).

덧붙여 우리 환경에서는 정지 센서의 값이 거의 없다. 지도가 변하지 않으므로 멈춘 로봇은 주변을 이미 한 번 밝혔고, 그 뒤 새로 볼 것이 없다.
움직이는 표적을 찾는 R-FAC의 과제와 다른 점이다. 남는 값은 통신 쪽(중계와, 넘기지 못한 지도의 보존)이다. 이것은 논리적 추론이고
따로 재지 않았다.

### 4.4 PRoID 2026, Swarm Relays 2020

통신 제한·고장·중계를 함께 다루는 가장 가까운 탐색 논문은 PRoID다. 고장을 평가에 넣고 고장 확률로 중계 결정을 조정한다. 그러나 고장
로봇은 "permanently ceasing all operation"(p.3)이고, 2~5대, 비학습이다. Swarm Relays는 고장을 "a robot's inability to communicate or to
be detected by its neighbors"(p.1)로 정의하고 이웃이 움직여 메운다. 둘 다 고장 로봇을 버린다.

## 5. 남는 빈틈과 더는 할 수 없는 주장

**더는 할 수 없는 주장**

- "고장 로봇을 통신 중계로 다시 쓰는 생각이 새롭다." Khadidos 2017이 제안하고 시뮬레이션했다.
- "정지 중계라는 개념이 없다." Cesare 2015, SubT의 통신 노드, 무선 센서망의 중계 배치가 있다.
- "모든 선행 연구가 고장 로봇을 통신 불능으로 본다." 탐색 문헌 대부분이 그렇다고 한정해야 한다. 군집 문헌은 움직이지 못해도 통신이
  남는 부분 고장을 알려진 고장 양식으로 다룬다(O'Keeffe 2023 p.1, 2025 p.2).
- "남겨 두면 이득이다"를 전제로 한 서술. 군집 문헌은 멈춘 로봇을 방해물로 재고(O'Keeffe 2025 p.12, Aina 2025 p.7), Khadidos도 장애물이
  되는 점을 약점으로 적는다. 부호는 미리 정해져 있지 않다.

**읽은 범위 안에서 찾지 못한 것(좁게 남는 빈틈)**

> 통신 범위가 제한되어 지도가 연결 성분 안에서만 합쳐지는 미지 지도 탐색에서, 움직이지 못하지만 감지·통신은 되는 로봇을 정지 노드로
> 남겼을 때의 효과를, 학습된 목표 선택 정책의 16~64대 팀에서, 고장 로봇을 없애거나 장애물로 둔 경우와 떼어 내어 잰 결과.

새로움은 생각이 아니라 이 조합과 측정에 있다. 그래서 효과가 작으면 남는 것이 없다. 또 이 빈틈은 "구동부만 고장 나고 감지·통신은
멀쩡하다"는 고장 정의 한 줄에 기대고 있다. 그 고장이 현실에서 얼마나 흔한지 뒷받침하는 자료는 찾지 못했다(Cordie 2024가 화성 탐사차
Spirit이 "bogged down … operating as a static science platform"이었다고 한 문장 적은 정도, p.2).

## 6. 원문을 구하지 못해 확인하지 못한 것

### 6.1 결론을 바꿀 수 있는 것(우선순위 순)

| 논문 | 왜 중요한가 | 상태 |
|---|---|---|
| Winfield, Nembrini, "Safety in numbers: fault-tolerance in robot swarms", Int. J. Modelling, Identification and Control, 2006 (DOI 10.1504/IJMIC.2006.008645) | 무선으로 연결된 군집의 고장 양식 분석. 구동부만 고장 난 로봇이 군집을 붙잡아 해롭다는 주장의 출처로 인용된다(2차 서술, O'Keeffe 2018 경유). 부호에 대한 직접 반대 근거일 수 있다 | 미확인. 출판사·EPFL 저장소가 자동 내려받기를 막는다. 브라우저로 직접 받아야 한다 |
| Bjerknes, Winfield, "On Fault Tolerance and Scalability of Swarm Robotic Systems", DARS 2010 (Springer 2013, DOI 10.1007/978-3-642-32723-0_31) | 부분 고장 로봇이 있을 때 군집 크기가 커질수록 신뢰도가 떨어진다는 결과로 인용된다(2차 서술) | 미확인. UWE 저장소(https://uwe-repository.worktribe.com/output/936851)에 저자 최종본이 있으나 자동 내려받기가 막혀 있다 |
| Khadidos 2017의 나머지 장, 같은 저자의 후속 논문 | 8장 밖에 탐색·지도 과제가 있는지, 실기 실험이 있는지 | 8장과 기여 서술만 읽음 |
| Panerati 외, "Robust connectivity maintenance for fallible robots", Autonomous Robots 43(3), 2019 | 고장 가능한 로봇의 연결 유지. 고장 로봇이 노드로 남는지 | 미확인(유료, 공개본 못 찾음) |
| Minelli 외 2020 (RAS), Ghedini 외 2017 (Networks) | 같은 계열 | 미확인. 학회판(arXiv 1809.07123)만 읽음 |
| R-FAC 저자의 후속 | 정지 센서 확장이 이미 나왔는지 | 찾지 못함 |

### 6.2 그 밖에 존재만 확인한 것

PC-Explorer(RA-L 2025), CHORD(RA-L 2021), MR-TopoMap(RA-L 2022), NeBula/CoSTAR(arXiv 2103.11470), CTU-CRAS-NORLAB(arXiv 2110.05911),
Abbasi·Younis·Akkaya(IEEE TPDS 2009), Lee·Hauert 2025, PhyGAIL(arXiv 2604.15762), arXiv 2407.20203. 모두 제목·초록 수준이고 본문은
읽지 않았다.

### 6.3 찾기가 얕았던 영역

- 무선·메시·UAV 네트워크 학회(INFOCOM, TMC, TWC, TVT, IoT-J)에서 노드 고장 뒤 정지 중계로 다시 쓰는 연구. 서베이 한 편(Younis 2014)과
  2026년 논문 한 편(Lai)만 읽었다. 통신 연구실의 주제로 삼으려면 이쪽을 먼저 메워야 한다.
- 2025년 5월 이후의 학습형 탐색·고장 문헌.
- Cesare 2015와 Khadidos 2017을 인용한 논문들.

## 7. 이 주제로 가려면 문헌이 요구하는 것

효과의 크기가 먼저다. 이 문서를 쓰는 시점에 그 측정은 끝나지 않았고, 결과를 적을 보고서(`docs/research/report/`의 010)도 아직 없다.

1. **고장 로봇 취급을 나눈 비교**: 없어짐·장애물 / 정지 노드로 남김. Khadidos의 비교(같은 수의 정상 로봇 팀, 밀어내기)를 포함한다.
2. **통신 조건 비교**: 통신 범위를 바꿔 가며, 통신이 완전한 조건과 견준다(C2-Explorer 방식). 성분 수와 가장 큰 성분의 크기를 함께 적는다.
3. **다른 대응과의 비교**: 살아 있는 로봇이 움직여 연결을 되살리는 방식(Swarm Relays, EA-SCR 계열), 같은 수의 통신 노드를 미리
   떨어뜨리는 방식(ACHORD 계열), 규칙 기반 중계(Cesare, Khadidos), 고장을 알도록 학습한 정책(AACFT, R-FAC 계열). 프로젝트에는 정상
   로봇을 중계로 추가 배정하는 `GreedyCDSPolicy`(`sim2d/relay_policy.py`)가 이미 있어 첫 번째의 출발점이 된다.
4. **학습이 필요한지**: 정지 노드는 그대로 두되 규칙 정책을 쓴 경우와 비교한다. 고장 로봇은 어차피 제자리에 있으므로, 그래프에 남기기만
   해도 이득의 대부분이 나온다면 학습의 몫이 없다.
5. **고장 정의의 근거와 대조**: 통신까지 잃는 고장에서도 평가해 두 고장 모델의 차이를 표로 낸다. 구동부만 고장 나는 경우의 현실 근거를
   찾는다.
6. **통계**: 여러 지도·여러 평가 시드·여러 학습 시드, 구간과 함께. 읽은 논문 다수가 이 점에서 약하다(IR2 3회, CARE 1회).

## 8. 읽은 논문 목록

원문은 모두 `archive/papers/`에 제목으로 저장돼 있다(콜론은 " - "로 바뀜).

1차: R-FAC; PRoID; Fast k-connectivity Restoration in Multi-Robot Systems for Robust Communication Maintenance(EA-SCR); Swarm Relays;
Failure-Tolerant Connectivity Maintenance for Robot Swarms; IR2; Deep Reinforcement Learning for Decentralized Multi-Robot Exploration
With Macro Actions(MADE-Net); Reinforcement Learning Driven Multi-Robot Exploration via Explicit Communication and Density-Based Frontier
Search; Investigating the Impact of Communication-Induced Action Space on Exploration of Unknown Environments with Decentralized
Multi-Agent Reinforcement Learning; C2-Explorer; Meeting-Merging-Mission; Role-Based Autonomous Multi-Robot Exploration; CARE; Towards
Fault Tolerance in Multi-Agent Reinforcement Learning(AACFT); Multi-agent Task-Driven Exploration via Intelligent Map Compression and
Sharing; Fast and Communication-Efficient Multi-UAV Exploration Via Voronoi Partition on Dynamic Topological Graph; Multi-Robot System for
Cooperative Exploration in Unknown Environments - A Survey.

2차: Multi-UAV exploration with limited communication and battery; Enabling robustness to failure with modular field robots;
Failure-Aware Multi-Robot Coordination for Resilient and Adaptive Target Tracking; Adaptive Online Fault Diagnosis in Autonomous Robot
Swarms; Predictive Fault Tolerance for Autonomous Robot Swarms; Detecting and Diagnosing Faults in Autonomous Robot Swarms with an
Artificial Antibody Population Dynamics Model; Stop, Think, and Roll - Online Gain Optimization for Resilient Multi-robot Topologies; The
Unbroken Telephone Game - Keeping Swarms Connected; The Sound of Silence - Exploiting Information from the Lack of Communication; iHERO;
ACHORD; Heterogeneous Ground and Air Platforms, Homogeneous Sensing - Team CSIRO Data61's Approach to the DARPA Subterranean Challenge;
Topology management techniques for tolerating node failures in wireless sensor networks - A survey; Resilient Topology-Aware Coordination
for Dynamic 3D UAV Networks under Node Failure; Graph Neural Network-based Multi-agent Reinforcement Learning for Resilient Distributed
Coordination of Multi-Robot Systems(MAGEC); WiSER-X; Fault-Tolerant Multi-Robot Coordination with Limited Sensing within Confined
Environments.

일부만 읽음: Exogenous Fault Detection And Recovery Solutions in Swarm Robotics(Khadidos 2017, 기여 서술과 8장).
