# IEEE IoT-J LaTeX 템플릿 사양서 (IEEE IoT-J LaTeX Template Specification)

본 사양서는 IEEE Internet of Things Journal(IoT-J) 저널 투고용 LaTeX 소스 코드 작성 시 준수해야 하는 공식 클래스 설정, 필수 패키지, 커스텀 매크로 및 구조적 서식 템플릿을 정의한다.

AIMLAB의 기발간 IEEE Transactions 및 IoT-J 정본 소스 코드([TON_final_check.tex](file:///c:/AIMLAB/publications/TON_FINAL_Hallucination_Aware_Hierarchical_LLM_for_Autonomous_UAV_Mobility_Control__Hyojun_/TON_final_check.tex), [TVT_GRIT.tex](file:///c:/AIMLAB/publications/NM_INIT_Quantum_LLM__Emily_Jimin_Roh___due__20_Aug_2026_/TVT_GRIT.tex))의 설정을 기반으로 표준화하였다.

## 1. 문서 클래스 및 기본 프리앰블

```latex
\documentclass[journal,10pt]{IEEEtran}

% 수식 및 수학 기호
\usepackage{amsmath,amssymb,amsfonts,amsthm}
\usepackage{bm}
\usepackage{bbm}

% 도표 및 그래픽
\usepackage{graphicx}
\usepackage{subfigure}
\usepackage{booktabs}
\usepackage{tabularx}
\usepackage{multirow}

% 인용 및 서지
\usepackage{cite}

% 알고리즘 의사코드
\usepackage[ruled,vlined,linesnumbered]{algorithm2e}

% 단위 및 기호
\usepackage{siunitx}
\usepackage{pifont}
\newcommand{\cmark}{\ding{51}}
\newcommand{\xmark}{\ding{55}}

% 색상 및 텍스트 강조
\usepackage{xcolor}
\usepackage{xspace}
\usepackage{soul}
\usepackage{tcolorbox}

% 하이퍼링크 및 URL (초기 컴파일 안정성 보장)
\usepackage{url}
```

## 2. 핵심 커스텀 매크로 정의

AIMLAB 논문의 시그니처 매크로와 수학 연산자를 선언한다.

```latex
% 문단 볼드 헤더 매크로
\newcommand{\BfPara}[1]{{\noindent\bf#1.}\xspace}

% 수학 연산자
\DeclareMathOperator*{\argmax}{argmax}
\DeclareMathOperator*{\argmin}{argmin}

% 괄호 및 기댓값 표기 매크로
\newcommand{\E}{\mathbb{E}}
\newcommand{\R}{\mathbb{R}}

% 비교표용 부분 지원 마크
\newcommand{\pmark}{\raisebox{0.5pt}{\textpm}}
```

## 3. 제목, 저자 정보 및 각주 서식

저자 및 연구비 지원 각주는 IEEE 저널 공식 표준을 준수한다.

```latex
\begin{document}

\title{Cost-Aware Information Synchronization and Task Coordination for Intermittently Connected Robot Teams Under Partial Failures}

\author{
    Author~One,~\IEEEmembership{Graduate Student Member,~IEEE},
    Author~Two,~\IEEEmembership{Member,~IEEE},
    and
    Joongheon~Kim,~\IEEEmembership{Senior Member,~IEEE}
    \thanks{This research was supported by MSIT (Ministry of Science and ICT), Korea, under ITRC (Information Technology Research Center) support program (IITP-2026-RS-2024-00436887) supervised by IITP (Institute for Information \& Communications Technology Planning \& Evaluation); and also by IITP grant funded by MSIT (RS-2024-00439803, SW Star Lab). \textit{(Corresponding author: Joongheon Kim)}}
    \thanks{The authors are with the Department of Electrical and Computer Engineering, Korea University, Seoul 02841, Korea (e-mails: \{author1, author2, joongheon\}@korea.ac.kr).}
}

\maketitle
```

## 4. 초록(Abstract) 및 색인어(Keywords) 서식

- 초록은 150단어에서 250단어 사이의 단일 문단으로 구성한다.
- 초록 내부에서는 수식 번호나 문헌 인용(`\cite`)을 절대 사용하지 않는다.
- 색인어는 알파벳 순으로 4~6개의 공학 표준 용어를 지정한다.

```latex
\begin{abstract}
In autonomous multi-robot exploration and service systems, unforeseen actuator failures and intermittent wireless connectivity drastically deteriorate fleet-wide operational efficiency. This paper proposes a cost-aware information synchronization and decentralized task coordination framework designed for resource-constrained robot networks under partial hardware failures. Instead of abandoning immobilized agents, the proposed architecture retains actuator-failed robots as static communication relays and persistent data vaults, salvaging critical spatial belief within partitioned ad-hoc mesh components. Furthermore, to eliminate prohibitive detour overheads observed in classical pair-wise rendezvous schemes, we formulate a cost-aware opportunistic synchronization policy that evaluates marginal information gain against explicit transmission byte budgets, packet retransmission latency, and travel distance penalties. Comprehensive simulations across large-scale industrial floor plans demonstrate that our framework achieves superior task completion rates while significantly curbing packet collision and coordination energy compared to state-of-the-art baselines.
\end{abstract}

\begin{IEEEkeywords}
Active SLAM, Autonomous Exploration, Decentralized Coordination, Fault Tolerance, Intermittent Connectivity, Internet of Things (IoT).
\end{IEEEkeywords}
```

## 5. 선행연구 비교표 (Table 1) 템플릿

`\begin{table*}` 환경을 사용하여 상단 전폭으로 배치한다.

```latex
\begin{table*}[t]
\centering
\caption{Comparative Summary of Multi-Robot Exploration and Coordination Frameworks}
\label{tab:comparative_analysis}
\begin{tabular}{lcccccc}
\toprule
\textbf{Framework / Reference} & \textbf{Multi-Robot} & \textbf{Decentralized} & \textbf{Comm-Aware} & \textbf{Failure-Resilient} & \textbf{Cost-Aware Relay} & \textbf{Task Allocation} \\
\midrule
Burgard \textit{et al.} (2005) \cite{P01} & \cmark & \cmark & \xmark & \xmark & \xmark & \cmark \\
CARE (Song \& Gupta, 2020) \cite{P02}     & \cmark & \cmark & \xmark & \cmark & \xmark & \cmark \\
R-FAC (Guo \textit{et al.}, 2023) \cite{P03} & \cmark & \cmark & \xmark & \cmark & \xmark & \xmark \\
ACHORD (Saboia \textit{et al.}, 2022) \cite{P04} & \cmark & \cmark & \cmark & \xmark & \pmark & \xmark \\
IR2 (Vandermeulen \textit{et al.}, 2023) \cite{P05} & \cmark & \cmark & \cmark & \xmark & \xmark & \xmark \\
PRoID-Safe (Best \textit{et al.}, 2022) \cite{P06} & \cmark & \cmark & \cmark & \cmark & \cmark & \xmark \\
C2-Explorer (Yan \textit{et al.}, 2023) \cite{P08} & \cmark & \cmark & \cmark & \xmark & \xmark & \cmark \\
BiRL (Hu \textit{et al.}, 2024) \cite{P11} & \cmark & \pmark & \xmark & \xmark & \xmark & \cmark \\
\midrule
\textbf{Proposed Framework} & \cmark & \cmark & \cmark & \cmark & \cmark & \cmark \\
\bottomrule
\end{tabular}
\end{table*}
```

## 6. 알고리즘 의사코드 템플릿

`algorithm2e` 패키지를 활용하여 표준화된 수도코드를 작성한다.

```latex
\begin{algorithm}[t]
\caption{Cost-Aware Opportunistic Synchronization and Goal Selection}\label{alg:cost_aware_coordination}
\KwIn{Local belief $M_i(t)$, Task ledger $L_i(t)$, Neighbor set $\mathcal{N}_i(t)$, Budgets $(B_{\mathrm{tx}}, H)$}
\KwOut{Selected goal/task action $a_i^*(t)$}
\BlankLine
Update component-level belief via received gossip logs: $M_i(t) \leftarrow M_i(t) \cup \Delta M_{\mathrm{rx}}$\;
Generate candidate set $\mathcal{A}_i(t) = \mathcal{A}_{\mathrm{explore}} \cup \mathcal{A}_{\mathrm{task}} \cup \mathcal{A}_{\mathrm{sync}}$\;
\ForEach{candidate $a \in \mathcal{A}_i(t)$}{
    Estimate marginal mission gain: $\widehat{\Delta C_H}(a)$\;
    Calculate detour and transmission penalties: $\widehat{T}_{\mathrm{detour}}(a)$, $\widehat{B}_{\mathrm{tx}}(a)$\;
    Compute scalar utility: $V(a) = \widehat{\Delta C_H}(a) - \lambda_t \widehat{T}_{\mathrm{detour}}(a) - \lambda_b \widehat{B}_{\mathrm{tx}}(a)$\;
}
Resolve intra-component conflicts via localized matching and action masking\;
$a_i^*(t) \leftarrow \argmax_{a \in \mathcal{A}_i(t)} V(a)$\;
\Return $a_i^*(t)$\;
\end{algorithm}
```

## 7. 페이지 예산 및 규격 준수 사항

- 투고 규격: IEEE double-column 10pt format.
- 권장 분량: 기본 8페이지를 목표로 하되, 초과 페이지(최대 12페이지 이내)는 게재 확정 후 의무 초과 게재료(Mandatory Page Charge) 대상이 됨을 고려하여 본문 밀도를 최적화한다.
- 도표 비율: 본문 전체 길이의 25~30% 수준으로 도표와 텍스트의 균형을 유지한다.
