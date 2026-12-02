"""Gen.3.7 회귀 동결(명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 15.3절, 계약 C10, 감사 A-I1 B7).

기존 공유 정책 팔이 개정 전 코드와 비트 단위로 같은지 본다. 개정 전 기준은 커밋 ``2993206^``을 ``git archive``로 시스템
임시 폴더에 푼 사본(``--make-base``)에서 ``--root``로 그 사본의 코드를 적재해 ``--record``로 남긴다. 개정 뒤 코드는 같은
표본을 ``--compare``로 다시 돌려 기준과 대조한다.

표본(15.3절): val_v2 ``map_id`` 정렬 앞 3장 x 시드 0 x 정책 {R1, R1+AB} x 팔 8개(``all_pairs`` json/compact,
``neighbor_relay``, ``_cap``, ``_dedup``, ``_prio``, ``_sync``(주기 40), ``_syncb``) x 프로필 {rate1e4, wifi5_office}
+ ``_prio`` x ``tcp_like`` x rate1e4 x 3장 x 2정책 = 102 에피소드. 예상 키 102개는 기록 파일에 함께 저장한다.

실행 기록(``meta``): 코드 루트, 커밋(루트가 git 작업 트리면 ``rev-parse HEAD``와 미커밋 변경 목록, ``git archive`` 사본이면
``--commit``으로 받은 해시), 실제로 불러온 소스 파일(루트 아래 모듈 전부)의 줄바꿈 정규화 SHA-256, 파이썬·NumPy 판, 샤드,
예상 키, 선택 키. 루트 밖에서 ``sim2d``·``sim2d_gen3`` 모듈을 불러왔으면 실패한다.

지문(에피소드마다): 조건(팔, 공유 정책과 옵션, 프로필과 프로필 해시, 규약과 규약 설정, 인코딩, 규칙, 시드, 지도 id와 파일
해시), 처음 상태(리셋 직후 환경 난수와 전송 난수), 결정마다 원정밀도 탐색률, 로봇별 이동 칸 수, 로봇별 그 결정의 신지식
(미지에서 알게 된 칸 수), 믿음과 위치의 누적 해시 앞 16자, 끝 상태(D95, 검열, 단계, 6자리 탐색률 궤적, 응용 장부 4항목,
무선 시도 바이트, 폐기 사유별 수, 재전송과 링크 재시도 수, 전송·환경 난수의 ``bit_generator.state``, 믿음 SHA-256, 누적
해시 전체). 난수 상태를 직렬화하지 못하면 실패한다(``None``으로 숨기지 않는다).

대조 판정(:func:`compare_records`): 샤드 범위 검사, 참조 파일 사이 중복 키, 예상 밖 키, 선택 키의 누락, 빈 대조, 기준과
현재의 예상 키 목록 차이, 기준 커밋(``--ref-commit``)과 다름, 같은 소스끼리의 대조(``--allow-same-source`` 없이), 조건 차이,
지문 차이를 모두 실패로 판정한다.

사용:
    python scripts/gen3/regress_gen37.py --make-base 2993206^            (임시 폴더 경로와 커밋을 출력)
    python scripts/gen3/regress_gen37.py --record PRE.json --root <BASE> --commit <HASH> [--shard i/n]
    python scripts/gen3/regress_gen37.py --compare PRE.json[,PRE2.json] --ref-commit <HASH> [--shard i/n] [--out CMP.json]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

SCRIPT_ROOT = Path(__file__).resolve().parents[2]
FORMAT = "gen37_regress_v2"
PRE_REVISION = "2993206^"
HORIZON = 1200

ARMS: List[Tuple[str, str, str, str, Dict[str, Any]]] = []      # (arm id, profile, protocol, share, options)
for _profile in ("rate1e4", "wifi5_office"):
    ARMS += [
        (f"all_pairs_json@{_profile}", _profile, "e2e_message_arq", "all_pairs", {}),
        (f"all_pairs_compact@{_profile}", _profile, "e2e_message_arq", "all_pairs", {}),
        (f"neighbor_relay@{_profile}", _profile, "e2e_message_arq", "neighbor_relay", {}),
        (f"neighbor_relay_cap@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_cap", {}),
        (f"neighbor_relay_dedup@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_dedup", {}),
        (f"neighbor_relay_prio@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_prio", {}),
        (f"neighbor_relay_sync40@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_sync", {"sync_period": 40.0}),
        (f"neighbor_relay_syncb@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_syncb", {}),
    ]
ARMS.append(("neighbor_relay_prio_tcp@rate1e4", "rate1e4", "tcp_like", "neighbor_relay_prio", {}))
RULES_SET = ("off", "ab")
N_MAPS = 3
SEED = 0
N_CASES = len(ARMS) * len(RULES_SET) * N_MAPS            # 102
#: 코드 정체에서 루트 밖 적재를 금지하는 패키지.
CODE_PACKAGES = ("sim2d", "sim2d_gen3")


class RegressError(RuntimeError):
    """회귀 실행이나 기록을 믿을 수 없다(난수 직렬화 실패, 루트 밖 적재, 샤드 범위 등)."""


# ------------------------------------------------------------------------------------------------ 표본
def cases() -> List[Tuple[Any, str, int]]:
    return [(arm, rules, m) for arm in ARMS for rules in RULES_SET for m in range(N_MAPS)]


def parse_shard(shard: str, n_cases: int = N_CASES) -> Optional[Tuple[int, int]]:
    """``i/n``(0 ≤ i < n ≤ 사례 수) 또는 빈 문자열(전체). 범위 밖이면 ``ValueError``(``102/102``의 0건 실행을 막는다)."""
    if not shard:
        return None
    parts = str(shard).split("/")
    if len(parts) != 2 or not all(p.strip().isdigit() for p in parts):
        raise ValueError(f"shard must be i/n with non-negative integers: {shard!r}")
    i, n = int(parts[0]), int(parts[1])
    if not 1 <= n <= n_cases or not 0 <= i < n:
        raise ValueError(f"shard {shard!r} out of range: need 0 <= i < n <= {n_cases}")
    return i, n


def select_cases(shard: str) -> List[Tuple[Any, str, int]]:
    all_cases = cases()
    sel = parse_shard(shard, len(all_cases))
    if sel is None:
        return all_cases
    i, n = sel
    return [c for k, c in enumerate(all_cases) if k % n == i]


def key_of(arm, rules: str, map_id: str) -> str:
    return f"{arm[0]}|{rules}|{map_id}|seed{SEED}"


def expected_keys(maps: Sequence[str]) -> List[str]:
    return [key_of(arm, rules, maps[m]) for arm, rules, m in cases()]


# ------------------------------------------------------------------------------------------------ 코드 정체
def _norm_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def loaded_sources(root: Path, *, forbid: Optional[Path] = None) -> Dict[str, str]:
    """불러온 모듈 중 ``root`` 아래 파일의 줄바꿈 정규화 SHA-256. ``sim2d``·``sim2d_gen3``를 루트 밖에서 불러왔거나 ``forbid``
    (보관본을 돌릴 때의 현재 작업 트리) 아래 모듈을 불러왔으면 오류. 이 스크립트 자신은 제외한다."""
    root = Path(root).resolve()
    me = Path(__file__).resolve()
    out: Dict[str, str] = {}
    for name, mod in sorted(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        path = Path(f).resolve()
        if path == me:
            continue
        top = name.split(".")[0]
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            inside_forbid = False
            if forbid is not None:
                try:
                    path.relative_to(Path(forbid).resolve())
                    inside_forbid = True
                except ValueError:
                    pass
            if top in CODE_PACKAGES or inside_forbid:
                raise RegressError(f"module {name} was loaded from {path}, outside the code root {root}")
            continue
        if path.suffix == ".py" and path.is_file():
            out[rel] = _norm_sha(path)
    return dict(sorted(out.items()))


def _under(p: str, base: Path) -> bool:
    try:
        Path(p or ".").resolve().relative_to(Path(base).resolve())
        return True
    except (ValueError, OSError):
        return False


def code_commit(root: Path, commit_arg: Optional[str]) -> Dict[str, Any]:
    """루트의 커밋. git 작업 트리면 ``rev-parse HEAD``와 코드 경로의 미커밋 변경, 보관본이면 ``--commit`` 값(필수)."""
    root = Path(root).resolve()
    if (root / ".git").exists():
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", "sim2d", "sim2d_gen3",
                                "scripts/gen3/eval_suite.py"], capture_output=True, text=True, check=True)
        commit = head.stdout.strip()
        if commit_arg and not commit.startswith(commit_arg):
            raise RegressError(f"--commit {commit_arg} differs from the work tree HEAD {commit}")
        return {"commit": commit, "commit_source": "git", "dirty": sorted(l for l in dirty.stdout.splitlines() if l)}
    if not commit_arg:
        raise RegressError(f"{root} is not a git work tree: pass --commit with the archived commit hash")
    return {"commit": str(commit_arg), "commit_source": "argument", "dirty": None}


def make_base(commit: str, repo: Path = SCRIPT_ROOT, dest: Optional[Path] = None) -> Tuple[Path, str]:
    """``git archive <commit>``를 시스템 임시 폴더(또는 ``dest``)에 푼다. (경로, 전체 커밋 해시)."""
    full = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", f"{commit}^{{commit}}"],
                          capture_output=True, text=True, check=True).stdout.strip()
    data = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", full], capture_output=True,
                          check=True).stdout
    out = Path(dest) if dest is not None else Path(tempfile.mkdtemp(prefix=f"gen37_base_{full[:8]}_"))
    out.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        try:
            tar.extractall(out, filter="data")
        except TypeError:                                    # Python without extraction filters
            tar.extractall(out)
    return out, full


# ------------------------------------------------------------------------------------------------ 지문
def rng_state(gen) -> Any:
    """``bit_generator.state``의 JSON 직렬화. 실패하면 :class:`RegressError`."""
    try:
        return json.loads(json.dumps(gen.bit_generator.state, default=int))
    except Exception as exc:  # noqa: BLE001
        raise RegressError(f"random state not serializable: {type(exc).__name__}: {exc}") from exc


def _harness(root: Path):
    """루트의 평가 하니스. ``sys.modules``에 등록해 :func:`loaded_sources`가 그 소스 해시를 기록하게 한다(감사 A-I2 N2)."""
    spec = importlib.util.spec_from_file_location("regress_eval_suite", Path(root) / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return mod


def _encoding(arm_id: str) -> str:
    return "json" if arm_id.startswith("all_pairs_json") else "compact"


def _jsonable(obj: Any) -> Any:
    return json.loads(json.dumps(obj, default=lambda v: v.tolist() if hasattr(v, "tolist") else str(v)))


def run_one(h, suite, map_id: str, arm, rules: str) -> Dict[str, Any]:
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.metrics import d95_with_censoring
    arm_id, profile, protocol_name, share, options = arm
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--rules", rules,
                                       "--link-profile", profile, "--protocol", protocol_name,
                                       "--encoding", _encoding(arm_id), "--seeds", str(SEED),
                                       "--max-maps", str(N_MAPS)])
    setup = h.policy_setup("r1_local_window")
    protocol = h.make_protocol(args, protocol_name, profile)
    loaded = suite.load(map_id)
    kw = h.env_kwargs(args, setup, loaded.metadata)
    kw["spawn_mode"] = "random"
    env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES[rules]), link_profile=profile,
                  protocol=protocol, link_seed_salt=h.map_salt(map_id), share_policy=share,
                  share_options=dict(options), **kw)
    policy = h.policy_runtime(setup, env)
    meta = loaded.metadata
    try:
        from dataclasses import asdict
        pconf = asdict(protocol)
        if pconf.get("queue_discipline") == "fifo":         # Gen.3.7 default field, absent before the revision
            pconf.pop("queue_discipline")
        cond = {"arm": arm_id, "share": share, "options": dict(options), "profile": profile,
                "profile_hash": str(profile_hash(get_profile(profile))), "protocol": protocol_name,
                "protocol_config": _jsonable(pconf), "encoding": _encoding(arm_id), "rules": rules,
                "seed": SEED, "map_id": map_id,
                "map_sha256": meta.get("sha256") or meta.get("prepared_sha256")}
        if not cond["map_sha256"]:
            raise RegressError(f"map {map_id} has no file hash in its metadata")
        obs, info = env.reset(seed=SEED)
        tr0 = env.__dict__.get("_transport")
        initial = {"env_rng": rng_state(env.np_random),
                   "transport_rng": rng_state(tr0._rng) if tr0 is not None else "absent"}
        unknown = env.UNKNOWN
        prev = np.array(env.beliefs, copy=True)
        rolling = hashlib.sha256()
        trace, cov_full, moves, new_known, digests = [], [], [], [], []
        for _ in range(HORIZON):
            flat = np.asarray(policy(env, obs, info), dtype=np.int64)
            w = env.action_width
            obs, _r, terminated, truncated, info = env.step([(int(v) % w, int(v) // w) for v in flat])
            cov = float(info["coverage"])
            trace.append(round(cov, 6))
            cov_full.append(cov.hex())
            moves.append([int(m) for m in info["gen2"]["travel"]["moves"]])
            now = np.asarray(env.beliefs)
            new_known.append([int(v) for v in np.count_nonzero((prev == unknown) & (now != unknown), axis=(1, 2))])
            rolling.update(np.ascontiguousarray(now).tobytes())
            rolling.update(np.ascontiguousarray(np.asarray(env.agent_positions, dtype=np.int64)).tobytes())
            digests.append(rolling.copy().hexdigest()[:16])
            prev = np.array(now, copy=True)
            if terminated or truncated:
                break
        d95, censored = d95_with_censoring(trace, HORIZON, threshold=0.95)
        tm = env.transport.metrics() if env.transport is not None else {}
        keep = ("app_bytes_generated", "app_bytes_delivered", "app_bytes_dropped", "app_bytes_in_flight",
                "bytes_attempted", "drop_reasons", "retry_count", "link_retry_count")
        tr = env.transport
        return {"condition": cond, "initial": initial, "d95": int(d95), "censored": bool(censored),
                "steps": len(trace), "coverage_trace": trace, "coverage_hex": cov_full, "moves": moves,
                "new_known": new_known, "state_digest16": digests, "state_digest": rolling.hexdigest(),
                "belief_sha256": hashlib.sha256(np.ascontiguousarray(env.beliefs).tobytes()).hexdigest(),
                "transport": _jsonable({k: tm.get(k) for k in keep}),
                "transport_rng": rng_state(tr._rng) if tr is not None else "absent",
                "env_rng": rng_state(env.np_random)}
    finally:
        env.close()


# ------------------------------------------------------------------------------------------------ 대조
def compare_records(current: Dict[str, Any], refs: Sequence[Dict[str, Any]], *, ref_commit: Optional[str] = None,
                    allow_same_source: bool = False) -> Dict[str, Any]:
    """현재 기록과 참조 기록(여러 파일)의 대조. 모든 문제를 ``problems``에 모으고 하나라도 있으면 FAIL."""
    problems: List[str] = []
    cur_meta = current.get("meta") or {}
    expected = list(cur_meta.get("expected_keys") or [])
    selected = list(cur_meta.get("selected_keys") or [])
    episodes = current.get("episodes") or {}
    if current.get("format") != FORMAT or len(expected) != N_CASES or len(set(expected)) != N_CASES:
        problems.append("current record has a wrong format or expected key list")
    if not episodes or not selected:
        problems.append("empty comparison: the current run has no episodes")
    if sorted(episodes) != sorted(selected):
        problems.append("current episodes differ from its selected keys")
    merged: Dict[str, Any] = {}
    ref_commits, ref_sources = set(), []
    for k, ref in enumerate(refs):
        meta = ref.get("meta") or {}
        if ref.get("format") != FORMAT:
            problems.append(f"reference {k}: format {ref.get('format')!r}")
            continue
        if list(meta.get("expected_keys") or []) != expected:
            problems.append(f"reference {k}: expected key list differs from the current sample")
        ref_commits.add(str(meta.get("commit")))
        ref_sources.append(meta.get("sources") or {})
        for key, v in (ref.get("episodes") or {}).items():
            if key in merged:
                problems.append(f"reference {k}: duplicate key {key}")
            elif key not in expected:
                problems.append(f"reference {k}: unexpected key {key}")
            else:
                merged[key] = v
        if sorted(ref.get("episodes") or {}) != sorted(meta.get("selected_keys") or []):
            problems.append(f"reference {k}: episodes differ from its selected keys")
    if not refs:
        problems.append("no reference record")
    if len(ref_commits) > 1 or any(s != ref_sources[0] for s in ref_sources[1:]):
        problems.append(f"references come from different code: commits {sorted(ref_commits)}")
    ref_c = next(iter(ref_commits)) if len(ref_commits) == 1 else None
    if ref_commit and (ref_c is None or not ref_c.startswith(str(ref_commit))):
        problems.append(f"reference commit {ref_c} is not the pre-revision commit {ref_commit}")
    cur_src = cur_meta.get("sources") or {}
    differing = sorted(f for f in set(cur_src) | set(ref_sources[0] if ref_sources else {})
                       if cur_src.get(f) != (ref_sources[0] if ref_sources else {}).get(f))
    if ref_sources and not differing and ref_c == cur_meta.get("commit") and not allow_same_source:
        problems.append("reference and current run loaded the same code: not a pre/post revision comparison")
    mismatches = []
    for key in selected:
        if key not in merged:
            problems.append(f"{key}: missing in the reference")
            continue
        v, r = episodes.get(key) or {}, merged[key]
        if json.dumps(v.get("condition"), sort_keys=True) != json.dumps(r.get("condition"), sort_keys=True):
            problems.append(f"{key}: run condition differs (map hash, profile, protocol or options)")
            continue
        if json.dumps(v, sort_keys=True) != json.dumps(r, sort_keys=True):
            diff = sorted(f for f in set(v) | set(r) if json.dumps(v.get(f), sort_keys=True)
                          != json.dumps(r.get(f), sort_keys=True))
            mismatches.append(key)
            problems.append(f"{key}: differs in {diff}")
    return {"state": "PASS" if not problems else "FAIL", "compared": len(selected) - len(
        [p for p in problems if p.endswith("missing in the reference")]), "mismatches": mismatches,
        "problems": problems, "reference_commit": ref_c, "current_commit": cur_meta.get("commit"),
        "differing_sources": differing}


# ------------------------------------------------------------------------------------------------ CLI
def record_run(root: Path, commit_arg: Optional[str], shard: str, suite_dir: Optional[str]) -> Dict[str, Any]:
    root = Path(root).resolve()
    selected_cases = select_cases(shard)                    # range check before any import or run
    foreign = root != SCRIPT_ROOT
    if foreign:                                             # do not let the work tree shadow the archived code
        sys.path[:] = [p for p in sys.path if not _under(p, SCRIPT_ROOT)]
    for p in (str(root / "scripts"), str(root)):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)
    h = _harness(root)
    base = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", str(N_MAPS)]
    if suite_dir:
        base += ["--suite-dir", str(suite_dir)]
    plan = h.build_plan(h.make_parser().parse_args(base))
    suite = plan["_suite"]
    maps = sorted(suite.ids)[:N_MAPS]
    episodes: Dict[str, Any] = {}
    selected = []
    for arm, rules, m in selected_cases:
        k = key_of(arm, rules, maps[m])
        if k in episodes:
            raise RegressError(f"duplicate case key {k}")
        selected.append(k)
        episodes[k] = run_one(h, suite, maps[m], arm, rules)
        print(f"{k} d95 {episodes[k]['d95']} steps {episodes[k]['steps']}", flush=True)
    meta = {"root": str(root), **code_commit(root, commit_arg),
            "sources": loaded_sources(root, forbid=SCRIPT_ROOT if foreign else None),
            "python": sys.version.split()[0], "numpy": np.__version__, "shard": shard or "",
            "suite_dir": str(suite.root) if hasattr(suite, "root") else None,
            "expected_keys": expected_keys(maps), "selected_keys": selected}
    return {"format": FORMAT, "meta": meta, "episodes": episodes}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.7 regression freeze (spec 15.3, C10)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--record", default=None, help="write fingerprints to this JSON file")
    g.add_argument("--compare", default=None, help="comma list of reference JSON files")
    g.add_argument("--make-base", default=None, metavar="COMMIT", help=f"extract git archive COMMIT (e.g. {PRE_REVISION})")
    ap.add_argument("--root", default=str(SCRIPT_ROOT), help="code root to load (an extracted base for the reference)")
    ap.add_argument("--commit", default=None, help="commit hash of --root when it is not a git work tree")
    ap.add_argument("--shard", default="", help="i/n: run every n-th case starting at i (0 <= i < n <= 102)")
    ap.add_argument("--suite-dir", default=None, help="map suite directory (default: the root's suite)")
    ap.add_argument("--ref-commit", default=None, help="the reference must come from this pre-revision commit")
    ap.add_argument("--allow-same-source", action="store_true", help="allow a sanity comparison of identical code")
    ap.add_argument("--out", default=None, help="write the comparison result here")
    args = ap.parse_args(argv)
    try:
        if args.make_base:
            path, full = make_base(args.make_base)
            print(json.dumps({"base": str(path), "commit": full}))
            return 0
        parse_shard(args.shard)
        current = record_run(Path(args.root), args.commit, args.shard, args.suite_dir)
    except (RegressError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    if args.record:
        Path(args.record).write_text(json.dumps(current, sort_keys=True), encoding="utf-8")
        print(f"recorded {len(current['episodes'])} episodes from {current['meta']['commit']} to {args.record}")
        return 0
    refs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.compare.split(",") if p]
    out = compare_records(current, refs, ref_commit=args.ref_commit, allow_same_source=args.allow_same_source)
    if args.out:
        Path(args.out).write_text(json.dumps(out, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    print(f"compared {out['compared']} episodes, mismatches {len(out['mismatches'])}, problems {len(out['problems'])}")
    for p in out["problems"][:50]:
        print("  " + p)
    print(out["state"])
    return 0 if out["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
