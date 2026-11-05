# AIMLAB 논문 집필 표준 가이드 (AIMLAB Paper Style Guide)

본 가이드는 AIMLAB이 IEEE Internet of Things Journal(IoT-J) 및 IEEE Transactions(ToN, TVT, TWC 등)에 게재한 논문들의 작성 양식, 논리 전개 패턴, 시각화 스타일, 수식 규약을 분석하여 집대성한 정본 스타일 가이드다.

MA-SLAM-Goal-Selection 연구의 저널 논문 작성 시 모든 절(Section)과 문단은 본 가이드의 규약을 따른다.

## 1. 기본 집필 철학 및 학술적 표현 원칙

### 엄격한 인과 경계와 과장 표현 배제
- `novel`, `first`, `superior`, `state-of-the-art`, `dramatic`과 같은 과장된 수식어는 엄격히 배제한다. 정량적이고 검증 가능한 실험 데이터가 뒷받침되는 경우에 한하여 구체적 수치와 함께 서술한다.
- 성능 비교를 서술할 때는 반드시 비교 대상(Baseline), 평가 조건(Environment/Seed), 지표(Metric)를 1:1로 명시한다.
- 실패한 조건(예: 이동 짝 랑데부의 우회 이동 손실 -18.8결정)을 은폐하거나 성공으로 왜곡하지 않고, 비용-효용 한계로 솔직하게 분석하여 알고리즘 개선의 정당한 근거로 활용한다.

### 연구실 및 비공식 명칭 노출 금지
- 본문, 각주, 캡션, 감사의 글 어디에도 연구실명(AIMLAB), 비공식 연구 과제명, 내부 슬랙/깃허브 식별자를 직접 노출하지 않는다.
- 저자 소속(Affiliation)은 공식 승인된 대학·기관·학과의 영문 정식 명칭만을 사용한다.
- 연구비 지원 표기는 `\thanks{...}` 각주 내에 공식 기관(MSIT, IITP, NRF 등)과 과제 고유 번호만을 표준 양식에 맞추어 기재한다.

## 2. 섹션별 논리 전개 공식 (Section Architecture)

AIMLAB 저널 논문은 독자의 몰입과 심사위원의 신뢰를 확보하기 위해 고도로 정형화된 섹션 구조를 취한다.

### 제1절: Introduction (서론)

서론은 5단계 필수 서술 요소로 구성된다.

#### 1) Background and Motivation
- 문단 시작 시 `\BfPara{Background and Motivation}` 볼드 헤더 매크로를 사용하여 명확한 주제 의식을 제시한다.
- 다중 로봇 탐사 및 IoT 분산 센서 네트워크의 응용 분야(재난 구조, 스마트 팩토리, 자율 물류 등)와 그 중요성을 거시적으로 기술한다.

#### 2) Challenges and Research Gaps
- 기존 접근법(고전적 프런티어 탐사, 중앙 집중식 매칭, 이상적 무제한 통신 가정)의 근본적인 한계점을 지적한다.
- 특히 통신 단절(Intermittent Connectivity), 홉당 대역폭 제약, 로봇 하드웨어 고장(Actuator Failure)이 실제 현장에서 시스템 성능을 어떻게 붕괴시키는지 구체적인 기술적 병목으로 제시한다.

#### 3) Overview of Proposed Approach
- 제안하는 프레임워크(예: Cost-Aware Decentralized Exploration Framework)의 핵심 아이디어를 1문단으로 명쾌하게 요약한다.
- 고장 노드의 통신 중계 재활용, 기회적(Opportunistic) 정보 동기화, 분산 작업 재배정의 유기적 결합을 설명한다.

#### 4) Key Contributions (핵심 기여점)
- 서론의 후반부에 `\BfPara{Contributions}`를 두고 `\begin{itemize}` 환경으로 정확히 3개의 핵심 기여점을 기술한다.
- 기여점 1 (시스템/이론 모델): 부분 고장과 무선 통신 비용을 현실적으로 반영한 문제 정식화 및 지표 정의.
- 기여점 2 (알고리즘 설계): 정보 이득과 이동·전송 비용을 결합한 비용 인지 조율 및 유효 행동 마스크 기반 분산 정책.
- 기여점 3 (실험적 검증 및 수치 성과): 대규모 시뮬레이션 및 다중 시드 평가에서 기준선 대비 달성한 구체적 수치 향상률 명시(예: 에너지 절감률, 완료 시간 단축, 충돌률 감소 등).

#### 5) Organization (논문 구성 안내)
- `\BfPara{Organization}` 헤더와 함께 각 섹션의 내용을 1문단으로 간결하게 안내한다.
- 표준 문구: "The remainder of this paper is organized as follows. Sec. II surveys related work. Sec. III describes the system model and problem formulation. Sec. IV details the proposed algorithm design. Sec. V presents the performance evaluation. Finally, Sec. VI concludes the paper."

### 제2절: Related Work 및 Table 1 비교 분석

- 관련 선행연구를 2~3개의 세부 주제(예: Coordinated Multi-Robot Exploration, Communication-Constrained Robotic Teams, Resilient MARL under Node Failures)로 범주화하여 심층 고찰한다.
- 각 문헌의 장점과 한계를 객관적으로 평가하며 본 연구의 차별성을 부각한다.
- Table 1 비교 분석표 필수 수록:
  - 2단 너비 표(`\begin{table*}`)로 배치한다.
  - 행(Row)에는 주요 선행연구(Burgard et al., Song et al., Guo et al., Saboia et al., Best et al., Yan et al.)와 최하단에 볼드체 `Proposed algorithm`을 배치한다.
  - 열(Column)에는 다중 로봇 지원, 분산 실행, 통신 제약 모델링, 노드 고장 복원력, 실제 비용 인지 조율 등 5~6대 핵심 속성을 배치한다.
  - 기호는 `\cmark`(`\ding{51}`), `-`, `\pmark`를 활용하여 제안 기법만이 모든 필수 요구사항을 완벽히 충족함을 시각적으로 증명한다.

### 제3절: Modeling and Environment Design (시스템 모델 및 문제 정식화)

- 수학적 엄밀성을 극대화하여 통신, 이동, 고장 환경을 정식화한다.
- Reference Network & Workspace Model:
  - 작업 공간 집합 $\mathcal{A} \subset \mathbb{R}^2$ (또는 $\mathbb{R}^3$), 로봇 함대 집합 $\mathcal{R} = \{1, \dots, R\}$, 작업 집합 $\mathcal{J}$ 정의.
- Hardware & Failure State Formulation:
  - 각 노드의 상태 변수를 이동 $m_i$, 센싱 $s_i$, 통신 $c_i$, 저장 $d_i$의 4대 튜플로 명시적으로 분리 정식화.
- Realistic Wireless Link Model:
  - 단순 거리 디스크 모델을 지양하고, 경로 손실(Path Loss), 벽면 투과 감쇠, 섀도잉 및 대역폭 분할 수식을 완비.
- Formal Objective & Constraints:
  - 고정 시간 내 작업 완료율 $C_H$ 최대화 목적함수 및 전송 바이트 예산 $B_{\mathrm{tx}}$ 제약식을 명시.

### 제4절: Proposed Algorithm Design (제안 알고리즘 설계)

- 전체 파이프라인의 블록 다이어그램(Fig. 2 또는 Fig. 3)을 중심으로 서술한다.
- 고수준 목표 선정(Masked IPPO)과 저수준 경로 계획(A*)의 계층적 결합 구조 명시.
- 비용 인지 접촉 후보 평가 수식:
  - $V(a) = \widehat{\Delta C_H}(a) - \lambda_t \widehat{T}_{\mathrm{detour}}(a) - \lambda_b \widehat{B}_{\mathrm{tx}}(a)$와 같이 각 비용 항의 물리적 단위와 역할을 상세히 서술.
- 알고리즘 의사코드(Pseudocode) 수록:
  - `algorithm2e` 또는 `algorithmicx` 패키지를 사용하여 입력(Inputs), 출력(Outputs), 단계별 실행 로직을 표준 알고리즘 박스로 제공.

### 제5절: Performance Evaluation (성능 평가)

- Simulation Setup:
  - 시뮬레이션 파라미터(맵 크기, 로봇 수, 통신 대역폭, 센서 반경 등)를 명시한 일목요연한 요약 표를 제시.
- Baseline Comparisons:
  - 고전 프런티어 기준선, 무비용 신탁 동기화, 주기적 랑데부(IR2/PRoID 변형) 등 공정한 대조군을 설정.
- 다면적 지표 분석:
  - 1차 지표(작업 완료율 또는 커버리지 달성 시간)
  - 2차 지표(우회 이동 스텝, 전송 바이트 소모량, 패킷 손실률, 충돌 거부 횟수)
  - 통계적 신뢰도(복수 시드 평균 및 95% 신뢰구간, 부트스트랩 분포) 수록.
- 어블레이션 연구(Ablation Study):
  - 무선 중계 기능 On/Off, 조율 규칙 A/B 유무, 비용 가중치 $\lambda$ 변화에 따른 민감도 분석을 체계적으로 입증.

### 제6절: Concluding Remarks and Future Work (결론)

- 본문의 핵심 기여와 실험적 성과를 2~3문단으로 요약한다.
- 서론이나 본문에 없던 새로운 데이터나 주장을 결론에서 갑자기 추가하지 않는다.
- 향후 연구 과제(예: 물리 3D 환경으로의 확장, 이기종 로봇 플랫폼 실증 등)를 현실적이고 균형 있게 제시하며 마무리한다.

## 3. 문단 구성 및 학술 문체 규칙 (Micro-Writing Standards)

### 문단 헤더 매크로 (\BfPara)
- 모든 주요 문단 첫머리에 `\BfPara{Core Topic}`을 배치하여 문단의 핵심 논지를 한눈에 전달한다.
- 한 문단은 반드시 하나의 중심 주장(One Paragraph, One Claim)만을 다루며, 문단 길이가 지나치게 길어지지 않도록(10~15줄 내외) 유지한다.

### 약어 정의 생명주기 (Acronym Lifecycle)
- 논문 내 모든 전문 약어(예: MARL, SLAM, IPPO, SNR, RSSI 등)는 초록(Abstract)에서 최초 등장 시 한 번 풀어서 정의하고, 본문(Introduction)에서 다시 최초 등장할 때 공식 정의한다.
- 정의 이후에는 반드시 약어만을 일관되게 사용하며, 약어와 원어를 혼용하지 않는다.

## 4. 수식 및 수학적 표기 규약 (Mathematical Typography)

- 집합은 캘리그래피 대문자($\mathcal{R}, \mathcal{J}, \mathcal{E}, \mathcal{S}$), 벡터는 볼드 소문자($\mathbf{x}, \mathbf{p}$), 행렬은 볼드 대문자($\mathbf{U}, \mathbf{M}$)를 사용한다.
- 모든 디스플레이 수식(`\begin{equation}`)은 독립된 수학 식이 아니라 문장의 일부이므로, 문맥에 따라 끝에 쉼표(`,`) 또는 마침표(`.`)를 반드시 표기한다.
- 복잡한 수식의 물리적 의미를 직관적으로 전달하기 위해 `\underbrace{...}_{\text{description}}` 구문을 적극 활용한다.

## 5. 도표 및 시각화 디자인 규약 (Figure and Table Aesthetics)

### Fig. 1 아키텍처 다이어그램 원칙
- 논문의 첫인상을 좌우하는 Fig. 1은 본문 1페이지 또는 2페이지 상단에 2단 너비(`\begin{figure*}`)로 배치한다.
- 전체 시스템의 개념도, 환경 분할, 로봇 간 통신 중계, 안전 계층의 흐름이 고해상도 벡터 그래픽으로 한눈에 파악되도록 구성한다.

### 도표(Table) 작성 원칙
- `booktabs` 패키지를 사용하며, 수직 구분선(`|`)은 절대 사용하지 않는다.
- 상단선(`\toprule`), 헤더 구분선(`\midrule`), 하단선(`\bottomrule`)만을 사용해 미니멀하고 세련된 학술 표 양식을 준수한다.
- 모든 수치에는 측정 단위(m, s, dBm, Bytes 등)를 헤더에 명확히 표기한다.
