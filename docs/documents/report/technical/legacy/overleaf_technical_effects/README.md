# Overleaf 사용 안내

`main.tex`는 편집 가능한 PGFPlots/booktabs 원본을 직접 입력하여 그림 4개·표 3개를 컴파일한다. ZIP을 Overleaf에 업로드하고 main document를 main.tex, compiler를 XeLaTeX로 선택한다. 별도 실행이나 학습은 필요하지 않다.

`fig06_*.tex`부터 `fig09_*.tex`, `tab01_*.tex`부터 `tab03_*.tex`는 각각 단독 컴파일 가능하다. parts/는 main.tex에 삽입할 조각이다. CSV는 data/에 있다. 그래프 값은 evidence.json 및 원본 SHA256으로 추적할 수 있다.

한국어 본문은 section_ko.tex와 함께 제공한다. main_ko.tex를 메인 문서로 선택하면 한국어 본문과 컴파일된 그림/표 PDF를 배치한다. 본문과 캡션은 기술의_효과_MA-SLAM-Goal-Selection.md에도 제공한다. 한글 버전은 kotex를 사용한다.

PDF는 벡터 형식이며 previews/는 Word 삽입용 PNG다. 그래프 편집 후에는 각 standalone 파일을 재컴파일하면 한국어 문서에도 반영된다. 그림/표 번호는 6~9 및 1~3의 제안 번호다.

실험 범위를 섞지 않는다. 학습/대표재생은 16대 한 실행의 best 기록, 벤치마크는 64대 세 학습 시드의 last 체크포인트다. 16대 성분지도 고장실험과 두 작업 실험은 각각 별도 환경 스냅샷이다. 그래프 9의 두 패널은 다른 실험이다.

평가 에피소드를 재실행하지 않았다. 기존 CSV/JSONL만 재집계했다. 신뢰구간은 대응 퍼센타일 bootstrap 20,000회, RNG seed 20261026으로 재계산했다. 이전 노트북 구간과 끝점이 다를 수 있다. 성공률 포화와 단일 시드 근거의 한계를 본문에 명시했다.
