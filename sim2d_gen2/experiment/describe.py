"""쉬운 한국어 요약(계약 2절 ``describe``).

``describe(spec)``: 한 화면 요약표. 어떤 로봇 몇 대가, 어떤 코스에서, 어떤 링크로 학습하고, 어떤 조건에서 평가하며,
무엇을 켠 방법인지, 정보 등급과 공정성 점검 결과를 보여 준다.
``describe_matrix(matrix)``: arm 사이에서 **다른 것만** 강조한다.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from . import levels as _levels
from . import registry as _registry
from .spec import ExperimentSpec, resolve_suite_dir

_INFO_KO = {
    "self": "자기 관측만(self)",
    "heuristic_guided": "비학습 계획기 안내를 받음(heuristic_guided)",
    "train_privileged": "학습 때만 정답 정보 사용(train_privileged)",
    "heuristic_guided+train_privileged": "안내 + 학습 때 정답(heuristic_guided+train_privileged)",
}
_GRID_KO = {
    _levels.SEEN_SEEN: "본 프로필·본 규약",
    _levels.SEEN_UNSEEN_PROTOCOL: "본 프로필·새 규약",
    _levels.UNSEEN_PROFILE_SEEN_PROTOCOL: "새 프로필·본 규약",
    _levels.UNSEEN_BOTH: "새 프로필·새 규약",
}


def _module_ko(name: str) -> str:
    try:
        e = _registry.get_module(name)
    except KeyError:
        return f"{name}(등록 안 됨)"
    tag = "" if e.status == "implemented" else f", {e.status}"
    return f"{name}[{e.plan_id or '-'}{tag}]"


def _method_line(spec: ExperimentSpec) -> str:
    m = spec.method
    if m.kind == "heuristic":
        coord = f" + 조율 {_module_ko(m.coordination)}" if m.coordination else ""
        return f"학습하지 않는 기준선: 정책 {_module_ko(m.policy)}{coord}"
    parts = []
    if m.observation:
        parts.append("추가 관측 " + ", ".join(_module_ko(n) for n in m.observation))
    parts.append("정책 " + _module_ko(m.policy))
    if m.critic and m.critic != "shared_value_head":
        parts.append("critic " + _module_ko(m.critic))
    if m.losses:
        parts.append("보조 손실 " + ", ".join(_module_ko(n) for n in m.losses))
    if m.mask_modifiers:
        parts.append("마스크 " + ", ".join(_module_ko(n) for n in m.mask_modifiers))
    if m.training_distribution:
        parts.append("학습 분포 " + ", ".join(_module_ko(n) for n in m.training_distribution))
    if m.coordination:
        parts.append("조율 " + _module_ko(m.coordination))
    if m.comms:
        parts.append("통신 " + ", ".join(_module_ko(n) for n in m.comms))
    if m.teacher:
        parts.append(f"교사 {m.teacher}")
    return "; ".join(parts)


def module_options_rows(spec: ExperimentSpec) -> List[Tuple[str, Dict[str, Any], bool]]:
    """``method.module_options``를 (모듈, 인자 사전, 켠 모듈인지) 목록으로. 켠 모듈이 먼저 온다."""
    from .spec import RUNNER_OPTION_KEYS
    m = spec.method
    present = {n for _s, n in m.module_names()}
    rows = []
    for mod, kw in m.module_options.items():
        used = mod in present or (mod in RUNNER_OPTION_KEYS and RUNNER_OPTION_KEYS[mod] in present) or \
            (mod == "frontier_nodes" and "node_codec" in present)
        rows.append((mod, {k: v for k, v in kw.items()}, used))
    return sorted(rows, key=lambda r: (not r[2], r[0]))


def module_options_table(spec: ExperimentSpec, markdown: bool = True) -> str:
    """켠 모듈의 옵션 표(노트북 10). 옵션이 없으면 "모듈 옵션 없음(모든 모듈이 기본값)"."""
    rows = module_options_rows(spec)
    if not rows:
        return "모듈 옵션 없음(모든 모듈이 기본값)"
    lines = ["| 모듈 | 인자 | 값 | 켬 |", "|---|---|---|---|"] if markdown else []
    for mod, kw, used in rows:
        for k, v in (kw.items() or [("(빈 값)", "")]):
            if markdown:
                lines.append(f"| {mod} | {k} | {_short(v)} | {'예' if used else '아니오(무시됨)'} |")
            else:
                lines.append(f"{mod}.{k} = {_short(v)}{'' if used else '  [켜지 않은 모듈, 무시됨]'}")
    return "\n".join(lines)


def summary_rows(spec: ExperimentSpec, validate: bool = True) -> List[Tuple[str, str]]:
    t, c, lk, tr, ev = spec.team, spec.course, spec.link, spec.train, spec.eval
    suite, source = resolve_suite_dir(spec)
    rows: List[Tuple[str, str]] = []
    rows.append(("실험", f"{spec.label()} ({spec.method.plan_id or '계획 ID 없음'}), 해시 {spec.spec_sha256()[:12]}"))
    rows.append(("로봇", f"{t.n_robots}대, 배치 {t.spawn_mode}, 라이다 반경 {t.lidar_radius_cells}칸, "
                         f"결정당 최대 이동 {t.max_travel_per_decision}칸"))
    maps = "전부" if c.max_maps is None else f"집합마다 최대 {c.max_maps}장"
    train_maps = "전부" if c.train_max_maps is None else f"{c.train_max_maps}장"
    rows.append(("코스", f"{c.suite_name}: 학습 {c.train_set}({train_maps}), 모델 선택 {c.select_set}, "
                         f"평가 {', '.join(c.eval_sets)}({maps}). 위치 출처 {source}"))
    if spec.method.kind == "learned":
        rnd = f", 무작위화 폭 {lk.train_randomize_spread:g}" if lk.train_randomize_spread else ""
        drop = f", 지도 메시지 드롭 {lk.train_map_drop_prob:g}" if lk.train_map_drop_prob else ""
        rows.append(("학습 링크", f"프로필 {', '.join(lk.train_profiles)} x 규약 {', '.join(lk.train_protocols)}"
                                f"({lk.train_encoding}){rnd}{drop}, 정보 구조 {lk.info_structure}"
                                + (" [열화 일치 기준선]" if lk.degradation_matched_training else "")))
    try:
        grid = _levels.generalization_grid(spec)      # X4a-05: 실제 학습 분포(모듈 옵션 반영)
        cells = "; ".join(f"{_GRID_KO[k]}: {', '.join(v) or '없음'}" for k, v in grid.items())
    except (KeyError, ValueError) as exc:
        cells = f"조건 해석 실패({exc})"
    rows.append(("평가 링크", f"{len(lk.eval_conditions)}개 조건. {cells}"))
    rows.append(("방법", _method_line(spec)))
    opts = module_options_rows(spec)
    if opts:
        rows.append(("모듈 옵션", "; ".join(f"{mod}: {', '.join(f'{k}={v}' for k, v in kw.items()) or '(빈 값)'}"
                                         + ("" if used else " [켜지 않은 모듈, 무시됨]") for mod, kw, used in opts)))
    rows.append(("정보 등급", _INFO_KO.get(spec.method.info_class or "", str(spec.method.info_class))))
    if spec.method.kind == "learned":
        budget = "처리량 측정 뒤 기록" if tr.total_decisions is None else f"{tr.total_decisions:,} 결정"
        if tr.budget_factor != 1.0:
            budget += f" x{tr.budget_factor:g} [{tr.budget_factor_tag}]"
        rows.append(("학습", f"예산 {budget}, 시드 {list(tr.seeds)}, 단계 {'->'.join(tr.stages)}, "
                             f"선택 규칙 {tr.selection_rule}({tr.selection_split}에서만)"))
    rows.append(("평가", f"지평 {ev.horizon} 결정, 목표 커버리지 {ev.coverage_target:g}, 지도당 시드 {ev.seeds_per_map}, "
                         f"디코더 {ev.decoder}, 짝 {ev.pairing}"))
    rows.append(("성능 목표", f"P-min {spec.targets.p_min_rel_reduction:.0%}, P-robust {spec.targets.p_robust_rel_reduction:.0%} "
                             f"({'동결' if spec.targets.status == 'frozen' else '제안값, 미동결'})"))
    if validate:
        rep = spec.validate()
        head = "통과" if rep.ok else "실패"
        detail = "; ".join(f"{f.check_id} {f.message}" for f in rep.errors[:3])
        warn = "; ".join(f"{f.check_id} {f.message}" for f in rep.warnings[:2])
        text = f"{head}(오류 {len(rep.errors)}, 경고 {len(rep.warnings)})"
        if detail:
            text += f". 오류: {detail}"
        if warn:
            text += f". 경고: {warn}"
        rows.append(("공정성 점검", text))
    return rows


def _render(rows: List[Tuple[str, str]], markdown: bool) -> str:
    if markdown:
        lines = ["| 항목 | 내용 |", "|---|---|"]
        lines += [f"| {k} | {v.replace('|', '/')} |" for k, v in rows]
        return "\n".join(lines)
    width = max(len(k) for k, _ in rows)
    return "\n".join(f"{k.ljust(width)} : {v}" for k, v in rows)


def describe(spec: ExperimentSpec, markdown: bool = False, validate: bool = True) -> str:
    return _render(summary_rows(spec, validate=validate), markdown)


def describe_matrix(matrix, markdown: bool = True) -> str:
    """arm 사이에서 다른 필드만 보여 준다. 같은 필드는 개수만 알린다."""
    diff = [k for k in matrix.differing() if k not in ("preset_name", "description")]
    common = matrix.common()
    rep = matrix.validate()
    head = (f"arm {len(matrix)}개, 모든 arm이 같은 설정 {len(common)}개, 다른 설정 {len(diff)}개. "
            f"공정성 점검 {'통과' if rep.ok else '실패'}(오류 {len(rep.errors)}, 경고 {len(rep.warnings)}).")
    cols = ["arm", "정보 등급"] + diff
    table: List[List[str]] = []
    for label, spec in matrix.arms:
        d = spec.to_dict()
        row = [label, spec.method.info_class or "-"]
        for k in diff:
            node: Any = d
            for p in k.split("."):
                node = node.get(p) if isinstance(node, dict) else None
            row.append(_short(node))
        table.append(row)
    if markdown:
        lines = [head, "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        lines += ["| " + " | ".join(r) + " |" for r in table]
        if rep.errors:
            lines += ["", "오류:"] + [f"- {f.check_id} [{', '.join(f.arms)}] {f.message}" for f in rep.errors]
        return "\n".join(lines)
    widths = [max(len(cols[i]), *(len(r[i]) for r in table)) for i in range(len(cols))] if table else [len(c) for c in cols]
    lines = [head, " | ".join(c.ljust(w) for c, w in zip(cols, widths))]
    lines += [" | ".join(x.ljust(w) for x, w in zip(r, widths)) for r in table]
    return "\n".join(lines)


def _short(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, list):
        return "+".join(map(str, v)) or "-"
    if isinstance(v, dict):
        return ",".join(f"{k}={_short(x)}" for k, x in v.items()) or "-"
    return str(v).replace("|", "/")
