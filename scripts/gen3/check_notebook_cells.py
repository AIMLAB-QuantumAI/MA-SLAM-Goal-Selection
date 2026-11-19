"""노트북을 실행하지 않고 점검한다: JSON 유효성, 코드 셀 정적 컴파일, 가벼운 셀의 스크래치 실행.

노트북 파일은 읽기만 한다(출력을 저장하지 않는다). 가벼운 셀은 **별도 자식 프로세스**에서 셀 소스를 추출해 순서대로
실행한다. 이때

* 모든 실행 스위치(``RUN_*``, ``SAVE_*``, ``START_*``, ``WATCH_*``, ``RERUN_*``, ``SHOW_HELDOUT_*``)의 최상위 대입을
  ``False``로 바꿔 실행하고, 셀이 끝날 때마다 스위치가 모두 ``False``인지 확인한다.
* ``MPLBACKEND=Agg``, ``PYTHONDONTWRITEBYTECODE=1``, ``NUMBA_CACHE_DIR``과 ``MA_SLAM_GEN3_OUT``은 임시 폴더로 돌린다
  (점검이 끝나면 지운다). 결과 파일은 쓰지 않는다.
* 셀마다 시간 한도(기본 60초)를 넘기면 자식 프로세스를 끝내고 남은 셀은 실행하지 않은 것으로 보고한다.

셀 고르기: 코드 셀 메타데이터 ``tags``의 ``nbcheck:light``는 실행, ``nbcheck:heavy``(에피소드를 돌릴 수 있는 셀)는
``--include-heavy``일 때만 실행, ``nbcheck:skip``과 태그 없는 셀은 실행하지 않는다(정적 컴파일만).

    python scripts/gen3/check_notebook_cells.py notebooks/backup/10_gen2_experiment_design.ipynb
    python scripts/gen3/check_notebook_cells.py <노트북> --include-heavy --timeout 120 --json
    python scripts/gen3/check_notebook_cells.py --roles                  # 역할 노트북 notebooks/00~05_*.ipynb 중 있는 것 전부(차례로, 하나씩)
    python scripts/gen3/check_notebook_cells.py notebooks/00_setup.ipynb notebooks/01_train.ipynb   # 노트북 여러 개

역할 노트북(``00_setup`` 등, 조립기 ``scripts/assembly/build_role_notebooks.py``의 산출물)도 같은 방식으로 점검한다: 셀 태그 규칙은
같고(``nbcheck:light``, ``nbcheck:heavy``, ``nbcheck:skip``), 셀 id가 겹치면 실패한다. 노트북을 둘 이상 주면 한 노트북씩 차례로
자식 프로세스를 하나만 띄워 점검하고, 보고는 ``{"ok", "reports": [...]}``로 묶는다(노트북 하나면 예전 형식 그대로다).

동결 세대 절(Generation 2 등)의 원본 코드 셀은 표지 줄(``# ----- 원본 코드 시작: Generation N -----``)이 있는 셀이다. 자식 프로세스는
이런 셀이 있으면 진짜 IPython 셸(``InteractiveShell``, 커널 아님)을 하나 만들고(``IPYTHONDIR``는 임시 폴더) 모든 셀을 그 셸의 이름 공간에서 실행한다.
표지가 있는 셀은 ``shell.run_cell``로 실행해서 절 제어 셀이 건 실행 게이트(입력 변환기)가 실제로 원본 코드를 빈 줄로 바꾸는지 본다
(스위치가 꺼진 잠금 상태에서 오류 없이 끝나야 한다). 또 셀마다 **잠금 확인**을 한다: 앞머리(표지 줄까지)만 따로 스위치를 켠 채 실행해
``LegacyLocked``가 나는지 본다(원본 코드는 이 확인에서도 실행하지 않는다). 둘 중 하나라도 어긋나면 그 셀은 실패다.

종료 코드: 0 = 실패 없음, 1 = 컴파일 실패, 실행 오류, 시간 초과, 셀 id 중복 중 하나라도 있음, 2 = 사용 오류.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SWITCH_RE = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
#: 동결 세대 절의 원본 코드 셀 표지 줄(``lib_notebook_guard.legacy_marker``와 같은 형식)
LEGACY_MARKER_RE = re.compile(r"^# ----- 원본 코드 시작: Generation ([1-9][0-9]*) -----[ \t]*$", re.M)
TAG_LIGHT, TAG_HEAVY, TAG_SKIP = "nbcheck:light", "nbcheck:heavy", "nbcheck:skip"
MARK = "@@NBCHECK@@ "
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROLE_NOTEBOOK_RE = re.compile(r"^0[0-5]_(setup|train|visualize|aux|benchmark|mockup)\.ipynb$")


def role_notebooks(root: Path = PROJECT_ROOT) -> List[Path]:
    """``notebooks/`` 아래의 역할 노트북(``00_setup`` ~ ``05_mockup``) 중 있는 것(번호 순)."""
    nb_dir = Path(root) / "notebooks"
    return sorted(p for p in nb_dir.glob("*.ipynb") if ROLE_NOTEBOOK_RE.match(p.name)) if nb_dir.is_dir() else []


# ============================================================================================ 공통
def force_switches_off(source: str):
    """최상위 스위치 대입을 ``False``로 바꾼 AST와, 원래 값이 ``False`` 리터럴이 아니던 스위치 이름 목록."""
    tree = ast.parse(source)
    changed: List[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [t.id for t in targets if isinstance(t, ast.Name) and SWITCH_RE.match(t.id)]
            if names and node.value is not None:
                if not (isinstance(node.value, ast.Constant) and node.value.value is False):
                    changed += names
                node.value = ast.copy_location(ast.Constant(value=False), node.value)
    ast.fix_missing_locations(tree)
    return tree, changed


def code_cells(nb: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for i, cell in enumerate(nb.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        src = cell.get("source", "")
        src = "".join(src) if isinstance(src, list) else src
        tags = list(cell.get("metadata", {}).get("tags", []))
        row = {"index": i, "id": cell.get("id"), "source": src, "tags": tags}
        m = LEGACY_MARKER_RE.search(src)
        if m:                                           # 동결 세대 절의 원본 코드 셀: 앞머리(표지 줄까지)만 따로 잠금 확인에 쓴다
            row["gated"] = int(m.group(1))
            row["prologue"] = src[:m.end()] + "\n"
        out.append(row)
    return out


def select(cell: Dict[str, Any], include_heavy: bool) -> Optional[str]:
    tags = cell["tags"]
    if TAG_SKIP in tags:
        return "tag nbcheck:skip"
    if TAG_LIGHT in tags:
        return None
    if TAG_HEAVY in tags:
        return None if include_heavy else "heavy cell (run with --include-heavy)"
    return "untagged (static compile only)"


# ============================================================================================ 자식 프로세스
def child_main() -> int:
    """stdin으로 셀 목록을 받아 같은 이름공간에서 차례로 실행하고, 셀마다 한 줄 JSON을 stdout에 쓴다."""
    import contextlib
    import io
    import traceback
    here = Path(__file__).resolve().parent          # scripts/gen3가 셀의 임포트를 가리지 않게 뺀다
    sys.path[:] = [p for p in sys.path if not p or Path(p).resolve() != here]
    payload = json.loads(sys.stdin.read())
    proto = sys.stdout
    ns: Dict[str, Any] = {"__name__": "__main__"}
    shell = None
    if any(c.get("gated") for c in payload["cells"]):
        # 동결 세대 절의 원본 코드 셀이 있다: 진짜 IPython 셸(커널 아님)의 이름 공간에서 모든 셀을 실행한다. 절 제어 셀이 거는 실행 게이트(입력 변환기)가
        # 셸에 걸려야 표지 줄 아래 원본 코드가 스위치가 꺼진 동안 실행되지 않는다. 셸 기록은 쓰지 않는다(store_history=False, IPYTHONDIR은 임시 폴더).
        from IPython.core.interactiveshell import InteractiveShell
        shell = InteractiveShell.instance()
        ns = shell.user_ns
        ns["__name__"] = "__main__"
    for cell in payload["cells"]:
        buf = io.StringIO()
        t0 = time.perf_counter()
        status, error, changed, probe = "ok", None, [], None
        try:
            if shell is not None and cell.get("gated"):
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    res = shell.run_cell(cell["source"], store_history=False)
                err = res.error_before_exec or res.error_in_exec
                if err is not None:
                    status, error = "error", f"{type(err).__name__}: {err}"
                else:
                    # 잠금 확인: 앞머리만(원본 코드 없이) 스위치를 켠 채 실행하면 LegacyLocked가 나야 한다
                    key = f"RUN_GEN{int(cell['gated'])}_SECTION"
                    missing = object()
                    before = ns.get(key, missing)
                    ns[key] = True
                    try:
                        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                            pres = shell.run_cell(cell["prologue"], store_history=False)
                    finally:
                        if before is missing:
                            ns.pop(key, None)
                        else:
                            ns[key] = before
                    perr = pres.error_before_exec or pres.error_in_exec
                    probe = type(perr).__name__ if perr is not None else None
                    if probe != "LegacyLocked":
                        status, error = "error", f"lock probe: {key}를 켠 앞머리가 LegacyLocked를 내지 않았다({probe})"
            else:
                tree, changed = force_switches_off(cell["source"])
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    exec(compile(tree, f"<cell {cell['index']}>", "exec"), ns)
            on = [k for k in ns if SWITCH_RE.match(k) and ns[k] is not False]
            if on:
                status, error = "error", f"switches not False after cell: {on}"
        except BaseException as exc:  # noqa: BLE001 - 셀 오류를 그대로 보고한다
            status = "error"
            tb = traceback.format_exception(type(exc), exc, exc.__traceback__)
            error = "".join(tb[-3:]).strip()
        finally:
            if "matplotlib.pyplot" in sys.modules:
                sys.modules["matplotlib.pyplot"].close("all")
        out = buf.getvalue()
        proto.write(MARK + json.dumps({"index": cell["index"], "status": status, "seconds": time.perf_counter() - t0,
                                       "error": error, "forced_switches": changed, "lock_probe": probe,
                                       "stdout_tail": out[-600:]}, ensure_ascii=False) + "\n")
        proto.flush()
    return 0


# ============================================================================================ 부모
def _reader(stream, q: "queue.Queue") -> None:
    for line in iter(stream.readline, ""):
        if line.startswith(MARK):
            q.put(json.loads(line[len(MARK):]))
    q.put(None)


def run_cells(notebook: Path, cells: List[Dict[str, Any]], timeout: float, cwd: Path) -> List[Dict[str, Any]]:
    scratch = Path(tempfile.mkdtemp(prefix="nbcheck_"))
    env = dict(os.environ, MPLBACKEND="Agg", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
               NUMBA_CACHE_DIR=str(scratch / "numba_cache"), MA_SLAM_GEN3_OUT=str(scratch / "out"), IPYTHONDIR=str(scratch / "ipython"),
               NUMBA_NUM_THREADS=os.environ.get("NUMBA_NUM_THREADS", "1"),
               OMP_NUM_THREADS=os.environ.get("OMP_NUM_THREADS", "1"))
    results: List[Dict[str, Any]] = []
    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--_child"], cwd=str(cwd), env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    try:
        q: "queue.Queue" = queue.Queue()
        threading.Thread(target=_reader, args=(proc.stdout, q), daemon=True).start()
        proc.stdin.write(json.dumps({"cells": cells}))
        proc.stdin.close()
        for cell in cells:
            try:
                item = q.get(timeout=timeout)
            except queue.Empty:
                proc.kill()
                results.append({"index": cell["index"], "status": "timeout", "seconds": timeout,
                                "error": f"cell did not finish within {timeout:.0f} s", "forced_switches": []})
                break
            if item is None:
                results.append({"index": cell["index"], "status": "error", "seconds": 0.0,
                                "error": "child process ended without a result", "forced_switches": []})
                break
            results.append(item)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=30)
        shutil.rmtree(scratch, ignore_errors=True)
    done = {r["index"] for r in results}
    for cell in cells:
        if cell["index"] not in done:
            results.append({"index": cell["index"], "status": "not_run", "seconds": 0.0,
                            "error": "not run because an earlier cell timed out or the child ended", "forced_switches": []})
    return results


def check(notebook: Path, include_heavy: bool = False, timeout: float = 60.0, cwd: Optional[Path] = None,
          execute: bool = True) -> Dict[str, Any]:
    """점검 결과 사전. 노트북 파일은 읽기만 한다."""
    import nbformat
    raw = notebook.read_text(encoding="utf-8")
    nb_json = json.loads(raw)
    report: Dict[str, Any] = {"notebook": str(notebook), "valid": True, "validation_error": None}
    try:
        nbformat.validate(nbformat.reads(raw, as_version=4))
    except Exception as exc:  # noqa: BLE001
        report["valid"], report["validation_error"] = False, str(exc)[:500]
    cells = code_cells(nb_json)
    outputs = [c["index"] for c in nb_json["cells"] if c.get("cell_type") == "code"
               and (c.get("outputs") or c.get("execution_count") is not None)]
    report["cells_with_outputs"] = outputs
    ids = [c.get("id") for c in nb_json["cells"]]
    report["duplicate_ids"] = sorted({i for i in ids if i is not None and ids.count(i) > 1})
    compile_rows = []
    for c in cells:
        try:
            compile(c["source"], f"<cell {c['index']}>", "exec")
            compile_rows.append({"index": c["index"], "ok": True, "error": None})
        except SyntaxError as exc:
            compile_rows.append({"index": c["index"], "ok": False, "error": f"{exc.msg} (line {exc.lineno})"})
    report["compile"] = compile_rows
    chosen, skipped = [], []
    for c in cells:
        why = select(c, include_heavy)
        (skipped.append({"index": c["index"], "reason": why}) if why else chosen.append(c))
    report["skipped"] = skipped
    t0 = time.perf_counter()
    report["executed"] = (run_cells(notebook, chosen, timeout, cwd or notebook.parent)
                          if execute and chosen and all(r["ok"] for r in compile_rows) else [])
    report["execute_seconds"] = time.perf_counter() - t0
    failures = [r for r in report["executed"] if r["status"] != "ok"]
    report["ok"] = (report["valid"] and not outputs and not report["duplicate_ids"] and all(r["ok"] for r in compile_rows)
                    and not failures and (not execute or not chosen or bool(report["executed"])))
    return report


def _print(report: Dict[str, Any]) -> None:
    p = lambda *a: print(*a, flush=True)  # noqa: E731
    p(f"notebook: {report['notebook']}")
    p(f"json valid: {report['valid']}" + (f" ({report['validation_error']})" if report["validation_error"] else ""))
    p(f"cells with saved outputs: {report['cells_with_outputs'] or 'none'}")
    if report.get("duplicate_ids"):
        p(f"duplicate cell ids: {report['duplicate_ids']}")
    bad = [r for r in report["compile"] if not r["ok"]]
    p(f"static compile: {len(report['compile']) - len(bad)}/{len(report['compile'])} ok")
    for r in bad:
        p(f"  compile FAIL cell {r['index']}: {r['error']}")
    probed = [r for r in report["executed"] if r.get("lock_probe") is not None]
    if probed:
        p(f"legacy cells (lock probe): {sum(r['lock_probe'] == 'LegacyLocked' for r in probed)}/{len(probed)} raised LegacyLocked with the switch on")
    for r in report["executed"]:
        extra = f" forced_off={r['forced_switches']}" if r.get("forced_switches") else ""
        p(f"  cell {r['index']:>3}  {r['status']:<8} {r['seconds']:7.2f}s{extra}")
        if r["status"] != "ok":
            p("     " + str(r["error"]).replace("\n", "\n     "))
    for s in report["skipped"]:
        p(f"  cell {s['index']:>3}  skipped  ({s['reason']})")
    n_ok = sum(r["status"] == "ok" for r in report["executed"])
    p(f"executed: {n_ok}/{len(report['executed'])} ok in {report['execute_seconds']:.1f}s; "
      f"skipped {len(report['skipped'])}; overall {'PASS' if report['ok'] else 'FAIL'}")


def main(argv=None) -> int:
    if argv is None and "--_child" in sys.argv:
        return child_main()
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:  # pragma: no cover
        pass
    ap = argparse.ArgumentParser(description="check notebooks without executing them in Jupyter")
    ap.add_argument("notebooks", nargs="*", help="notebook paths (one or more)")
    ap.add_argument("--roles", action="store_true", help="also check every role notebook notebooks/00..05_*.ipynb that exists")
    ap.add_argument("--include-heavy", action="store_true", help="also run cells tagged nbcheck:heavy")
    ap.add_argument("--timeout", type=float, default=60.0, help="seconds per cell (default 60)")
    ap.add_argument("--no-exec", action="store_true", help="only validate JSON and compile cells")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    paths = [Path(n).resolve() for n in args.notebooks]
    if args.roles:
        paths += [p for p in role_notebooks() if p not in paths]
    if not paths:
        print("no notebook given (pass a path or --roles)")
        return 2
    missing = [p for p in paths if not p.is_file()]
    if missing:
        print(f"no such notebook: {missing[0]}")
        return 2
    reports = [check(nb, include_heavy=args.include_heavy, timeout=args.timeout, execute=not args.no_exec) for nb in paths]
    if len(reports) == 1:                    # 노트북 하나: 예전 형식 그대로
        if args.json:
            print(json.dumps(reports[0], ensure_ascii=True, indent=1))
        else:
            _print(reports[0])
        return 0 if reports[0]["ok"] else 1
    ok = all(r["ok"] for r in reports)
    if args.json:
        print(json.dumps({"ok": ok, "reports": reports}, ensure_ascii=True, indent=1))
    else:
        for r in reports:
            _print(r)
            print(flush=True)
        print(f"{len(reports)} notebooks: {sum(r['ok'] for r in reports)} PASS, {sum(not r['ok'] for r in reports)} FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
