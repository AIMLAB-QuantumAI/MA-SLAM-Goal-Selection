# AIMLAB 참고문헌 및 BibTeX 검증 규약 (BibTeX Curation Rules)

본 문서는 AIMLAB의 학술 논문 출판 표준([publications/rules.md](file:///c:/AIMLAB/publications/rules.md))에 근거하여, MA-SLAM-Goal-Selection 연구의 IEEE IoT-J 논문 작성 시 사용되는 모든 참고문헌(`ref.bib`)의 작성, 관리 및 무결성 검증 규칙을 정의한다.

## 1. 필수 서지 항목 완비 규칙

### 1) 저널 논문 (article) 필수 필드
모든 `@article` 항목은 다음 필드가 단 하나도 누락되지 않고 완벽하게 채워져 있어야 한다.
- `author`: 모든 저자의 공식 영문 성명을 온전히 표기한다. 저자 생략(et al.)은 절대 허용하지 않는다.
- `title`: 논문의 정확한 정식 제목.
- `journal`: 저널의 공식 명칭 (예: `IEEE Internet of Things Journal`, `IEEE Transactions on Robotics`).
- `year`: 공식 출판 연도.
- `volume`: 정식 발간 권수(Volume). 비워둘 수 없다.
- `number`: 정식 발간 호수(Issue/Number). 비워둘 수 없다.
- `pages`: 시작 페이지부터 종료 페이지(예: `1234--1245`).

### 2) 논문 번호(Article Number)를 사용하는 오픈액세스 저널
- IEEE Access, Nature Communications, Scientific Reports, MDPI 등 페이지 범위 대신 Article Number(예: `Art. no. 102345`)를 부여하는 저널의 경우에도 공식 표기를 확인하여 `pages = {102345}` 또는 `pages = {1--12}`와 같이 반드시 `pages` 필드에 입력한다.
- `note = {Art. no. 102345}`와 같이 `note` 필드로 대체하는 것은 허용되지 않는다.

### 3) 학술대회 논문 (inproceedings) 필수 필드
- `author`, `title`, `booktitle`, `year`, `pages`가 반드시 포함되어야 한다.

## 2. 엄격한 금지 및 정리 규약

### 1) DOI 필드 삭제 의무
- `ref.bib` 내의 모든 항목에서 `doi = {...}` 필드는 무조건 삭제한다.
- 사유: IEEEtran 및 저널 최종 조판 스타일에서 DOI가 중복 출력되거나 여백 및 하이퍼링크 줄바꿈 오류를 유발하는 것을 방지하기 위함이다.

### 2) 자동 생성 BibTeX 무검증 사용 금지
- Google Scholar나 arXiv 등에서 원클릭으로 추출한 BibTeX를 검증 없이 그대로 붙여넣지 않는다.
- 자동 생성된 항목에는 `volume`, `number`, `pages`가 누락되거나 저자 성명이 약어로 축약된 경우가 빈번하므로, 반드시 IEEE Xplore나 출판사 정식 웹페이지를 통해 3대 핵심 수치(`volume`, `number`, `pages`)를 전수 확인한다.

### 3) 미출판 아카이브(arXiv) 인용의 정식 판본 전환
- 프리프린트(arXiv)로 인용했던 논문이 이후 정식 저널이나 학술대회에 게재 승인된 경우, 반드시 최종 정식 판본(Final Publication)의 서지 정보로 전면 교체한다.

## 3. 인용 키(BibTeX Key) 명명 규칙

- 인용 키는 일관된 가독성을 위해 `첫번째저자성+연도+핵심키워드` 소문자 결합 방식을 표준으로 권장한다.
- 표준 예시:
  - `burgard2005coordinated` (Burgard et al., IEEE T-RO 2005)
  - `yamauchi1997frontier` (Yamauchi, CIRA 1997)
  - `song2020care` (Song & Gupta, Autonomous Robots 2020)
  - `best2022proid` (Best et al., IEEE T-RO 2022)
  - `hu2024birl` (Hu et al., IEEE IoT-J 2024)

## 4. 본문 인용 서식

- 본문에서 문헌을 인용할 때는 줄바꿈에 의해 대괄호 인용 부호가 분리되지 않도록 반드시 non-breaking space 틸드(`~`)를 결합하여 사용한다.
  - 올바른 예: `...as demonstrated by Burgard \textit{et al.}~\cite{burgard2005coordinated}.`
  - 잘못된 예: `...as demonstrated by Burgard et al. \cite{burgard2005coordinated}.`
- 문맥에 따라 저자명이 문장의 주어로 쓰이는 경우 `Burgard \textit{et al.}~\cite{...}` 형식을 쓰고, 내용 중심 인용인 경우 `...in multi-robot systems~\cite{P01, P02}.` 형식을 따른다.

## 5. 최종 컴파일 및 출력 검증 체크리스트

1. 컴파일 에러 및 경고 중 `LaTeX Warning: Citation ... undefined`가 0개인지 확인한다.
2. 컴파일 후 생성된 `*.bbl` 및 최종 PDF의 Reference 목록에서 모든 저널 문헌에 `vol.`, `no.`, `pp.`가 정상적으로 인쇄되는지 전수 확인한다.
3. 물음표(`?`) 또는 누락된 필드로 인한 빈칸이 존재하지 않는지 시각적으로 최종 검증한다.
