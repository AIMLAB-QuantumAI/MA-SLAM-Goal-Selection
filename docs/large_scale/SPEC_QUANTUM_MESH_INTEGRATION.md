# 양자 대응 메쉬 역할 배정 설계

이 문서는 기술 설계 명세다.

## 배경과 방향 전환

2026-09-22 랩미팅에서 "메쉬 문제를 양자 네트워크로 해석"하는 발표를 했고, 이어서 논문 제출 가능성을 냉정하게 평가했다. 4개 독립 문헌 조사(로컬 아카이브 1건 + 외부 3건, 원문·초록 다수 확인) 결과, **고전 절반(고장 시 릴레이 재배정)과 양자 절반(QUBO/QAOA로 연결성 문제를 풂) 모두 이미 밀집된 선행연구가 있고, 2026년 1월과 9월에 "고장 후 동적 재구성"을 QUBO+어닐링으로 다룬 논문이 몇 달 간격으로 나올 만큼 이 틈새가 빠르게 닫히고 있다**는 결론이 나왔다. 자세한 근거는 `C:\AIMLAB\projects\QuantumRelayReassignment\docs\02_evidence\01_related_work_2026-09-22.md`(별도 저장소, 아래 "문헌 근거" 절 참고).

처음에는 이 평가에서 나온 체크리스트("QUBO를 실제 구현해 소규모에서 고전 솔버와 비교")를 별도 프로젝트(`Quantum` 계열 저장소의 `QuantumRelayReassignment` 브랜치)에서 진행하기로 했으나, **방향을 바꿨다**: 별도 그래프 전용 실험 대신, **이 저장소(`MA-SLAM-Goal-Selection`)의 기존 멀티에이전트 시뮬레이션·학습 소스를 그대로 활용해 연구를 확장**한다. 요구사항 두 가지:

1. **다중 에이전트의 시뮬레이션 및 학습이 계속 가능해야 한다** — 기존 IPPO 학습 파이프라인과 하위호환(동결 골든 기록 재현)이 깨지면 안 된다.
2. **메쉬 네트워크 영역에서 양자를 도입할 수 있도록 설계한다** — 지금 당장 양자 알고리즘을 완성하는 게 아니라, 나중에 QUBO/QAOA 기반 정책을 끼워 넣을 수 있는 자리를 지금 만든다.

`QuantumRelayReassignment` 브랜치는 폐기하지 않는다. 문헌·수식 근거 보관용으로 남기고, 코드 구현은 전부 이 저장소에서 한다.

## 현재 구조 (확장 지점 파악)

`sim2d/faults.py`의 `AgentStatus`(ACTIVE/ACTUATOR_FAILED/SHUTDOWN)는 **하드웨어 고장 상태**다. `ACTUATOR_FAILED` 로봇은 그 자체로 릴레이 취급을 받는다 — `sim2d/comm.py::comm_graph()`가 `relay_ids = 상태가 ACTUATOR_FAILED인 로봇`으로 그대로 계산한다(`sim2d/comm.py:182`), `sim2d/knn.py`의 `is_relay` 특징도 같은 값을 쓴다. **"릴레이가 될지"를 독립적으로 결정하는 계층이 지금은 없다** — 고장이 곧 역할이다.

`comm_state`는 `env.py`의 매 결정 스텝 관측·마스크 계산 경로(`env.py:1360` 부근, `comm_on or need_knn`일 때)에서 한 번 계산된다. **이 지점이 역할 배정 정책을 끼워 넣을 자연스러운 자리다.**

## 제안 설계: `AgentRole`을 `AgentStatus`와 분리

**핵심 아이디어**: "고장났는가"(`AgentStatus`, 하드웨어 사실)와 "릴레이 역할을 맡았는가"(새 개념 `AgentRole`, 정책이 내리는 결정)를 분리한다. `ACTUATOR_FAILED` 로봇은 여전히 자동으로 릴레이가 된다(현재 규칙 유지, 하위호환). 그 위에 **정상(ACTIVE) 로봇 중 일부를 추가로 릴레이 역할에 배정**할 수 있는 자리를 만든다 — 이게 나중에 양자 최적화가 들어갈 자리다.

```
sim2d/relay_policy.py   (신규)

class RelayAssignmentPolicy(Protocol):
    def assign(self, comm_state: CommState, positions, statuses, agent_ids) -> np.ndarray[bool]:
        """ACTIVE 로봇 중 이번 결정 스텝에 릴레이 역할을 맡을 로봇(bool[N])을 돌려준다.
        이미 ACTUATOR_FAILED인 로봇은 이 배열과 무관하게 항상 릴레이다(변하지 않는 사실)."""

class NoOpRelayPolicy:      # 기본값. 아무도 추가 배정하지 않는다 — 지금 동작과 완전히 같다.
class GreedyCDSPolicy:      # 고전 휴리스틱 기준선 (연결 지배집합 그리디 선택)
class QuantumRelayPolicy:   # 자리만 만든다. 실제 QUBO/QAOA 구현은 QuantumRelayReassignment의 근거를
                             # 이식해서 이 클래스 안에 채운다(2단계 이후).
```

`env.py`는 생성자에 `relay_policy: Optional[RelayAssignmentPolicy] = None`을 받는다(기본값 `None` → 내부적으로 `NoOpRelayPolicy()`로 취급, **기존 동작·골든 기록과 바이트 단위로 같아야 한다**). `comm_state`를 계산한 직후 정책을 호출해 `d.assigned_relay: bool[N]`을 만들고, `info["agent_role"]`(또는 유사한 키)로 노출한다.

### 단계별 계획 (각 단계가 끝나도 학습은 항상 돈다)

**1단계 — 관측만, 행동/보상 불변** (가장 낮은 위험, 먼저 할 것)
- `RelayAssignmentPolicy` 인터페이스와 `NoOpRelayPolicy`, `GreedyCDSPolicy`를 구현한다.
- `info["agent_role"]`에 배정 결과만 기록한다. **행동 마스크도, 보상도 건드리지 않는다.**
- 목적: 정책이 "무엇을 골랐을지"를 관측·기록하고, 기존 학습 골든 테스트(`tests/test_env_legacy_equivalence.py`)가 여전히 통과하는지 확인하는 것. `relay_policy=None`(기본값)일 때 모든 기존 테스트가 그대로 통과해야 한다.
- `GreedyCDSPolicy`를 여기서 넣는 이유: 나중에 양자 버전과 비교할 고전 기준선이 필요하고, 이 정도 배정 로직은 위험 없이 먼저 검증할 수 있다.

**2단계 — 행동에 반영(옵션으로만)**
- `RewardConfig`나 `FaultConfig`처럼, `relay_policy`가 `None`이 아닐 때만 배정된 로봇의 마스크를 "제자리 유지 우선"으로 바꾸거나 작은 보상 항을 추가한다. **기본 인자 경로는 절대 건드리지 않는다** — 새 옵션을 켰을 때만 동작이 달라진다.
- 이 단계에서 처음으로 "역할이 학습에 영향을 준다."

**3단계 — 양자 정책**
- `QuantumRelayReassignment`(`C:\AIMLAB\projects\QuantumRelayReassignment`)에서 확정한 QUBO 인코딩(연결 지배집합 기반, ICOIN 2021 원문 근거)을 `QuantumRelayPolicy`로 이식한다. PennyLane(QAOA 시뮬레이션, 이미 `aimlab` conda 환경에 있음) 또는 `dimod`+`neal`(클래식 시뮬레이션 어닐링, 별도 설치 필요)을 쓴다.
- 양자 관련 의존성(`pennylane`, `dimod`, `neal` 등)은 `requirements.txt`(핵심 시뮬레이터)에 넣지 않는다. **`requirements-quantum.txt`를 새로 만들어 선택 설치로 둔다** — 기존 테스트·CI·환경(`.venvs`, `env_2dsimul`)이 양자 패키지 없이도 그대로 돌아야 하기 때문이다(`QuantumRelayPolicy`를 쓰지 않는 모든 테스트는 이 패키지들을 import하지 않아야 한다).
- 소규모(10~30노드) 벤치마크는 `GreedyCDSPolicy`와 정확해(브루트포스 또는 ILP) 대비로 하고, **양자 우위를 주장하지 않는다.**

**하지 않을 것(스코프 경계, D1/D2 결정 그대로)**: 실기(D-Wave/IBM) 실행, 논문 작성 — 결과가 나오면 재검토.

## 인코딩 확정 절차 (3단계 착수 전 먼저 할 일)

이 문서에는 QUBO 수식을 적지 않았다(원문 확인 없이 인용하지 않는다는 규칙). 3단계를 시작하기 전에:
1. `archive/papers/Proper Cost Hamiltonian Design for Combinatorial Optimization Problems A Boolean Function Approach.pdf`(우리 랩, ICOIN 2021)를 원문으로 읽고 Boolean NOR 기반 MDS 코스트 해밀토니안을 확인한다.
2. Lucas, "Ising formulations of many NP problems"(arXiv:1302.5843, 2014)의 Dominating Set/연결성 항과 대조한다. 로컬에 없으면 원문을 내려받는다.
3. 1의 MDS 항에 "선택된 로봇들이 서로 연결돼야 한다"는 제약을 더해 연결 지배집합(CDS)으로 확장한다 — 이 확장은 새로 설계해야 한다.

## 그래프 소스

`sim2d.comm.comm_graph()`가 실제 시뮬레이션에서 만드는 그래프를 그대로 쓸 수 있다(별도 그래프 생성기가 필요 없다 — 이게 별도 프로젝트 대신 이 저장소에서 하는 이점이다). 소규모(10~30노드) 벤치마크가 필요하면 `map_tiles`와 `num_agents`를 줄인 설정으로 `MultiAgentExplorationEnv`를 굴려 `comm_state`를 뽑아 쓴다.

## 고장 시나리오 (동적 재구성이라는 차별점)

정적 배치 논문(Vandelli 2026 등)과 구분되려면 최소 두 시나리오를 벤치마크에 넣는다: (a) 무작위 로봇 SHUTDOWN, (b) 절단점(articulation point) 로봇 SHUTDOWN(그래프를 실제로 쪼개는 경우 — 랩미팅 슬라이드 7번의 실측 장면과 같은 종류). `FaultConfig.schedule`로 특정 스텝에 특정 로봇을 고장 내면 재현 가능하다.

## 문헌 근거

전체 조사 결과(11편 문헌 분석, 실기/시뮬레이션 비율, 등급별 출판 최소 기준, 가장 구체적인 비판, 우리 랩 자산 목록, 참고문헌 목록)는 `QuantumRelayReassignment` 저장소에 있다:
- `C:\AIMLAB\projects\QuantumRelayReassignment\docs\02_evidence\01_related_work_2026-09-22.md`
- `C:\AIMLAB\projects\QuantumRelayReassignment\docs\00_handoff\02_decision_log.md`(D1, D2)

그 문서를 옮기지 않고 참조만 하는 이유: `Quantum` 계열 저장소는 별도 git 저장소라 이 저장소에서 직접 링크할 수 없다. 필요하면 해당 문서를 읽고 이 문서에 요약을 추가한다.

## 도구·환경

| 역할 | 도구 | 상태(2026-09-22) |
|---|---|---|
| 그래프 | networkx | `aimlab`·`env_2dsimul` 환경 모두 있음. 이 저장소 `requirements.txt`에는 없음(필요하면 추가 검토) |
| QAOA 시뮬레이션 | PennyLane(`qml.qaoa`) | `aimlab` conda 환경에 0.45.1 설치됨. **이 저장소의 `.venvs`에는 없음** |
| QUBO 클래식 시뮬레이션 | dimod + neal | 미설치(실기 불필요) |
| 고전 정확해 | 브루트포스(n≤20) 또는 `pulp`(ILP) | 미설치 |
| 고전 휴리스틱 | 그리디 CDS(직접 구현), 참고: 랩의 중계소 배치 DP(KICS 2023, 로컬 원문 있음) | — |

이 저장소의 기본 테스트·학습 환경(`.venvs/MA-SLAM-Goal-Selection`, `env_2dsimul`)에는 양자 패키지를 넣지 않는다(위 3단계 참고). 양자 실험은 `aimlab` conda 환경(`C:\Users\kylhs\Miniconda3\envs\aimlab\python.exe`)에서 돌리거나, 이 저장소 전용 `requirements-quantum.txt`를 새로 만들어 선택 설치한다.

## 체크리스트

1. [x] `sim2d/relay_policy.py`: `RelayAssignmentPolicy` 인터페이스, `NoOpRelayPolicy`, `GreedyCDSPolicy` 구현 + 단위 테스트(`tests/test_relay_policy.py`, 10개).
2. [x] `env.py`에 `relay_policy` 옵션 인자 추가(기본 `None`). `info["agent_role"]` 노출. **`tests/test_env_legacy_equivalence.py`가 그대로 통과함을 확인**(23/23, 기본 인자 경로 불변) + `tests/test_env_features.py`에 통합 테스트 3개 추가(마스크가 정책에 영향받지 않음을 직접 확인).
3. [ ] 고장 시나리오(무작위/절단점) 벤치마크 스크립트로 `NoOpRelayPolicy` vs `GreedyCDSPolicy`의 연결 유지율·전환 비용 비교(`scripts/`).
4. [ ] (2단계) `relay_policy`가 마스크/보상에 반영되는 옵션 추가, 옵션 꺼짐 상태에서 기존 테스트 불변 재확인.
5. [ ] ICOIN 2021 원문 + Lucas 2014에서 정확한 QUBO 항 확정, 이 문서에 절을 추가해 기록.
6. [ ] `QuantumRelayPolicy` 구현(PennyLane 또는 dimod+neal), `requirements-quantum.txt` 분리.
7. [ ] 10~30노드(실제 env에서 뽑은 그래프 또는 소규모 설정) 벤치마크: `GreedyCDSPolicy` vs `QuantumRelayPolicy` vs 정확해, 두 고장 시나리오. 양자 우위 주장 안 함.
8. [ ] `docs/VERSION.md`에 항목 추가, 결과를 정직하게 기록(양자가 못 이겨도 그대로). 다음 단계(실기? 행동 반영 확대? 여기서 멈출까?) 재논의.

## 지켜야 할 규칙

- 기본 인자 경로(모든 신규 옵션이 꺼진 상태)는 **항상** 동결 골든 기록과 바이트 단위로 같아야 한다. 새 기능은 옵트인으로만 동작이 달라진다.
- 문헌은 `archive/papers/` 먼저 확인, 원문 확인 없이 수치 인용 금지(미확인이면 미확인 표시).
- 결과가 기대만큼 안 나와도 사전에 합의한 스코프(양자 우위 주장 안 함)를 사후에 바꾸지 않는다.
