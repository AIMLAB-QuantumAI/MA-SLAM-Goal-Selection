---
title: "Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration"
authors: "Alysson Ribeiro da Silva, Luiz Chaimowicz"
year: 2025
venue: "arXiv:2511.12237"
archive_path: "C:/AIMLAB/archive/papers/Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.pdf"
raw_path: "C:/AIMLAB/thesis/raw/Intermittent Rendezvous Plans with Mixed Integer Linear Program for Large-Scale Multi-Robot Exploration.md"
---

# 혼합 정수 선형 계획법 기반 간헐적 랑데부 탐색 연구 분석

## 핵심 아이디어 및 방법 요약
본 논문은 광역 미지의 환경에서 통신 제약이 존재하는 다중로봇 탐색을 위해 혼합 정수 선형 계획법(MILP) 기반의 간헐적 랑데부 계획을 수립하는 MRE-CCIC(Multi-Robot Exploration with Communication Constraints and Intermittent Connectivity) 프레임워크를 제안한다. 사전 지도 정보가 부재한 상황에서 로봇들이 프론티어 탐색과 랑데부 일정 준수를 동시에 달성할 수 있도록 실시간 여유 시간 추적 기법인 RTUS(Rendezvous Tracking in Unknown Scenarios)를 설계한다. 각 로봇은 프론티어를 탐색하면서 다음 랑데부까지의 잔여 시간과 A* 알고리즘으로 계산된 랑데부 지점 복귀 소요 시간의 차이인 여유 시간 마진(H = Delta_T_window - T_path)을 실시간으로 감시하며, H가 0 이하로 떨어지는 즉시 탐색을 중단하고 랑데부 지점으로 복귀한다. Gazebo ROS 시뮬레이터 상의 약 65,000 m2 대규모 환경에서 3대의 Pioneer 로봇(100 m 탐지 거리의 LiDAR 및 4개 RGB 카메라 장착)을 배치하고 30분 임무 동안 5회의 랑데부를 수행한 실험을 통해 검증을 수행한다. 실험 결과, 제안된 MRE-CCIC는 기존 Silva2024 기준선이 1분 이상의 대기 시간을 초래하거나 타임아웃으로 만남에 실패한 것과 달리 수 초 이내의 대기 시간만으로 정밀하게 랑데부를 완수하면서 탐색 면적을 유지함을 입증한다.

## MA-SLAM-Goal-Selection 연구 적용 및 기여 방안
첫째, RTUS의 잔여 시간 마진(H <= 0) 기반 복귀 메커니즘을 협력 능동 SLAM의 간헐적 연결성(intermittent connectivity) 및 동기화 모드 전환 규칙으로 차용할 수 있다. 16대 로봇이 통신 범위를 벗어나 독립적으로 프론티어를 탐색하다가, 주기적 지도 병합이나 기지국 보고 기한에 맞춰 통신 가능 영역 또는 고정 중계(relay) 노드로 복귀하는 임무 모드 전환 플래그의 수학적 근거로 활용 가능하다.
둘째, 정적 랑데부 지점 기반의 스케줄링 접근법은 MA-SLAM-Goal-Selection의 중계 정책(relay policy) 비교군 설계를 위한 중요한 학술적 기준선(baseline)을 제공한다. 사전에 지정된 물리적 좌표에서 만나는 방식과, 고장 난 로봇 또는 건강한 로봇이 형성하는 동적 연결 지배 집합(Connected Dominating Set, Greedy CDS) 기반의 기회주의적 중계 방식을 대조 분석하는 논리적 축을 구축할 수 있다.
셋째, Gazebo 기반의 센서 잡음 및 실시간 이동 지연 환경에서 랑데부 스케줄링을 추적하는 구조는 시뮬레이션 환경(sim2d) 내에서 로봇 간 통신 패킷 교환 타이밍을 이산화하고 동기화 윈도우를 정의하는 데 이론적 참조점을 제공한다.

## 한계점 및 본 연구의 차별화 공백
저자가 논문 제VII절에서 명시한 바와 같이, 제안된 MILP 기반 랑데부 최적화는 로봇 팀 규모가 커질수록 계산 복잡도가 급격히 증가하여 확장성이 낮으며(infeasible for larger teams, 3대 로봇만 평가됨), 배터리나 에너지 제약을 다루지 않고 센서 잡음에도 불구하고 완벽한 오도메트리(perfect odometry)를 가정하였다. 또한 임무 도중 이상 상황이 발생하지 않는 정상 작동(nothing abnormal happens, 예: 제어기 고장 부재) 환경만을 전제하여, 구동기 고장 등으로 특정 로봇이 랑데부 지점에 도착하지 못할 경우 전체 팀의 만남과 정보 동기화가 마비될 위험이 존재한다.
이러한 한계는 16대에 달하는 대규모 로봇 군집과 불시의 구동기 하드웨어 고장(actuator failure)을 핵심 연구 축으로 삼는 MA-SLAM-Goal-Selection의 필요성과 기여도를 극명하게 부각한다. 중앙화된 MILP 스케줄링이 불가능한 16대 로봇 환경에서 탈중앙화된 강화학습/휴리스틱 목표 선택을 적용하고, 움직이지 못하는 고장 로봇을 단순 이탈자가 아닌 영구 정적 릴레이(static relay)로 전환하여 랑데부 파탄 문제를 구조적으로 극복하는 우리 연구의 차별성을 강력하게 뒷받침한다.
