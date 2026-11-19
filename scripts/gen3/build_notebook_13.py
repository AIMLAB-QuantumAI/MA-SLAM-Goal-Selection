"""노트북 13(``notebooks/13_gen2_benchmark.ipynb``)을 결정적으로 생성한다(얇은 래퍼).

셀 정의는 절 모듈 ``scripts/gen3/cells_benchmark.py``에 있다. 같은 모듈이 역할 노트북 ``notebooks/04_benchmark.ipynb``의
Generation 3 절도 낸다(조립기 ``scripts/assembly/build_role_notebooks.py``). 노트북을 손으로 고쳤다면 절 모듈에 옮긴 뒤 다시 생성한다.

    python scripts/gen3/build_notebook_13.py            # 노트북을 (다시) 쓴다(출력 없음)
    python scripts/gen3/build_notebook_13.py --check    # 현재 .ipynb가 이 파일이 만드는 것과 같은지만 확인(쓰지 않음)
    python scripts/gen3/build_notebook_13.py --out <경로> # 다른 위치에 쓴다(시험용)

셀 태그(``nbcheck:light``, ``nbcheck:heavy``, ``nbcheck:skip``)는 ``scripts/gen3/check_notebook_cells.py``가 읽는다. 노트북은 실행하지 않으며
출력은 항상 비어 있다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.append(str(HERE))
import cells_benchmark as section  # noqa: E402  (절 모듈 scripts/gen3/cells_benchmark.py: 벤치마크 절의 셀 정의)

DEFAULT_OUT = ROOT / "notebooks" / "backup" / "13_gen2_benchmark.ipynb"

KERNELSPEC = {"display_name": "MA-SLAM 2D (env_2dsimul)", "language": "python", "name": "env_2dsimul"}
LANGUAGE_INFO = {"codemirror_mode": {"name": "ipython", "version": 3}, "file_extension": ".py",
                 "mimetype": "text/x-python", "name": "python", "nbconvert_exporter": "python",
                 "pygments_lexer": "ipython3", "version": "3.11.16"}

CELLS: list = section.legacy_cells()      # [(종류, id, 소스, 태그), ...]


# ============================================================================================ 생성
def build_notebook():
    import nbformat
    from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook
    cells = []
    for kind, cid, src, tags in CELLS:
        if kind == "markdown":
            c = new_markdown_cell(src)
        else:
            c = new_code_cell(src)
            c.metadata["tags"] = list(tags)
        c["id"] = cid
        cells.append(c)
    nb = new_notebook(cells=cells)
    nb.metadata = {"kernelspec": dict(KERNELSPEC), "language_info": dict(LANGUAGE_INFO),
                   "gen2_notebook": {"number": 13, "role": "benchmark (detached evaluation) and paired analysis",
                                     "generator": "scripts/gen3/build_notebook_13.py",
                                     "executed_by_agent": False,
                                     "contract": "docs/research/stage1_experiment_framework_plan_20261118.md"}}
    nb.nbformat, nb.nbformat_minor = 4, 5
    nbformat.validate(nb)
    return nb


def render() -> str:
    import nbformat
    return nbformat.writes(build_notebook()) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="build notebooks/13_gen2_benchmark.ipynb deterministically")
    ap.add_argument("--check", action="store_true", help="compare only; exit 1 if the notebook differs")
    ap.add_argument("--out", default=None, help="output path (default notebooks/13_gen2_benchmark.ipynb)")
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else DEFAULT_OUT
    text = render()
    if args.check:
        current = out.read_text(encoding="utf-8") if out.is_file() else None
        if current != text:
            print(f"DIFFERS: {out} is not what build_notebook_13.py generates (run without --check to rebuild)")
            return 1
        print(f"OK: {out} matches build_notebook_13.py ({len(CELLS)} cells)")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {out} ({len(CELLS)} cells)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
