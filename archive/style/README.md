# AIMLAB 논문 스타일 자산 저장소 (AIMLAB Style Assets)

본 디렉터리는 MA-SLAM-Goal-Selection 연구의 IEEE Internet of Things Journal(IoT-J) 저널 논문 작성을 위해 AIMLAB의 공식 논문 집필 표준, 레이아웃 규약, 수식 및 도표 양식, 참고문헌 검증 규칙을 자산화하여 보관한다.

## 1. 레퍼런스 문헌 점검 및 자산화 출처

### archive/reference 보관 문헌 점검 결과
[projects/MA-SLAM-Goal-Selection/archive/reference](file:///c:/AIMLAB/projects/MA-SLAM-Goal-Selection/archive/reference)에 수록된 35편의 논문 PDF 전체를 전수 조사한 결과, 모두 해외 유수 연구진(Brian Yamauchi, Wolfram Burgard, Shalabh Gupta, Graeme Best, Ali Agha, Stefano Savazzi 등)의 외부 선행연구 및 벤치마크 문헌이다. 해당 폴더 내부에는 연구실(AIMLAB) 소속 저자가 직접 출판한 논문이 포함되어 있지 않음을 확인하였다.

### 스타일 종합 출처
본 스타일 자산은 연구실 중앙 논문 저장소(`thesis/raw/`) 및 오피스 출판 워크스페이스(`publications/`)에 등록된 AIMLAB의 정본 논문들을 종합 분석하여 구축하였다.
- AIMLAB IEEE Internet of Things Journal(IoT-J) 게재 논문 18편: 위성·UAV 지능형 라우팅, 탄소 인지 엣지 컴퓨팅, 멀티에이전트 강화학습(MADDPG) 연합학습, IoT 기기 동적 스케줄링 등
- AIMLAB 최신 IEEE Transactions 출판 패키지: [TON_final_check.tex](file:///c:/AIMLAB/publications/TON_FINAL_Hallucination_Aware_Hierarchical_LLM_for_Autonomous_UAV_Mobility_Control__Hyojun_/TON_final_check.tex), [TVT_GRIT.tex](file:///c:/AIMLAB/publications/NM_INIT_Quantum_LLM__Emily_Jimin_Roh___due__20_Aug_2026_/TVT_GRIT.tex)
- AIMLAB 연구실 공통 출판 규칙: [publications/rules.md](file:///c:/AIMLAB/publications/rules.md)

## 2. 자산 문서 구성

### [AIMLAB_PAPER_STYLE_GUIDE.md](file:///c:/AIMLAB/projects/MA-SLAM-Goal-Selection/archive/style/AIMLAB_PAPER_STYLE_GUIDE.md)
AIMLAB 논문의 논리 구조, 섹션별 전개 공식, 문단 헤더(`\BfPara`), 선행연구 비교표(Table 1) 구성법, 학술적 어조 및 인과 표현 경계를 집대성한 통합 스타일 가이드.

### [IEEE_IOTJ_LATEX_TEMPLATE_SPEC.md](file:///c:/AIMLAB/projects/MA-SLAM-Goal-Selection/archive/style/IEEE_IOTJ_LATEX_TEMPLATE_SPEC.md)
IEEE IoT-J 공식 2단(Double-column) 템플릿과 완전히 호환되는 LaTeX 프리앰블, 필수 패키지 목록, 핵심 커스텀 매크로, 수식·알고리즘·도표 레이아웃 사양서.

### [BIBTEX_CURATION_RULES.md](file:///c:/AIMLAB/projects/MA-SLAM-Goal-Selection/archive/style/BIBTEX_CURATION_RULES.md)
AIMLAB 논문에서 필수적으로 적용되는 엄격한 BibTeX 서지 검증 규칙(`doi` 삭제 의무, `volume`/`number`/`pages` 필수 완비, 허위 인용 방지 원칙 등).
