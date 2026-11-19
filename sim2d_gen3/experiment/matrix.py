"""arm 행렬(계약 2절 ``matrix(factors)``, 3절 1단계 행렬).

요인 형식: ``{"method.preset": ["m1_nodes", ...], "team.n_robots": [8, 16, 32], "link.train_profiles": [[...], ...]}``.

- ``method.preset``은 프리셋 이름이다. 그 프리셋이 기본 설정에서 바꾼 필드만 기준 spec 위에 덮는다
  (기준 spec에서 바꾼 팀·코스·평가 설정은 그대로 유지된다). 다른 요인보다 먼저 적용한다.
- ``mode``: ``one_at_a_time``(기준 + 요인 하나씩), ``full_factorial``(모든 조합), ``explicit``(덮어쓰기 사전 목록).
- 내용이 같은 arm(해시 같음)은 하나만 남긴다.
"""
from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple, Union

from .spec import ExperimentSpec, ValidationReport

PRESET_KEY = "method.preset"
MODES = ("one_at_a_time", "full_factorial", "explicit")


def _leaf_changes(spec: ExperimentSpec, reference: ExperimentSpec) -> Dict[str, Any]:
    """``spec``이 ``reference``와 다른 ``구획.필드`` 값(프로비넌스 제외)."""
    a, b = spec.to_dict(), reference.to_dict()
    out: Dict[str, Any] = {}
    for key, value in a.items():
        if key == "provenance":
            continue
        if isinstance(value, dict) and isinstance(b.get(key), dict):
            for sub, v in value.items():
                if json.dumps(v, sort_keys=True) != json.dumps(b[key].get(sub), sort_keys=True):
                    out[f"{key}.{sub}"] = v
        elif json.dumps(value, sort_keys=True) != json.dumps(b.get(key), sort_keys=True):
            out[key] = value
    return out


def apply_preset(base: ExperimentSpec, name: str) -> ExperimentSpec:
    """프리셋이 기본값에서 바꾼 필드만 ``base`` 위에 덮는다."""
    from .presets import get_preset
    changes = _leaf_changes(get_preset(name), ExperimentSpec())
    changes["preset_name"] = name
    return base.with_(changes)


def _apply(base: ExperimentSpec, assignment: Mapping[str, Any]) -> ExperimentSpec:
    spec = base
    if PRESET_KEY in assignment:
        spec = apply_preset(spec, assignment[PRESET_KEY])
    rest = {k: v for k, v in assignment.items() if k != PRESET_KEY}
    return spec.with_(rest) if rest else spec


def _fmt(v: Any) -> str:
    if isinstance(v, (list, tuple)):
        return "[" + "+".join(map(str, v)) + "]"
    return str(v)


def _label(assignment: Mapping[str, Any]) -> str:
    if not assignment:
        return "base"
    parts = []
    for k, v in assignment.items():
        parts.append(str(v) if k == PRESET_KEY else f"{k.split('.')[-1]}={_fmt(v)}")
    return ",".join(parts)


@dataclass
class ArmMatrix:
    arms: List[Tuple[str, ExperimentSpec]]
    factors: Any = None
    mode: str = "explicit"
    dropped_duplicates: List[Tuple[str, str]] = field(default_factory=list)   # (버린 이름, 남긴 이름)

    def __len__(self) -> int:
        return len(self.arms)

    def __iter__(self) -> Iterator[Tuple[str, ExperimentSpec]]:
        return iter(self.arms)

    @property
    def labels(self) -> List[str]:
        return [l for l, _s in self.arms]

    @property
    def specs(self) -> List[ExperimentSpec]:
        return [s for _l, s in self.arms]

    def spec(self, label: str) -> ExperimentSpec:
        return dict(self.arms)[label]

    def sha_list(self) -> List[str]:
        return [s.spec_sha256() for _l, s in self.arms]

    def common(self) -> Dict[str, Any]:
        """모든 arm에서 같은 ``구획.필드`` 값(프로비넌스 제외)."""
        if not self.arms:
            return {}
        diffs = set(self.differing())
        flat: Dict[str, Any] = {}
        for key, value in self.arms[0][1].to_dict().items():
            if key == "provenance":
                continue
            if isinstance(value, dict):
                flat.update({f"{key}.{k}": v for k, v in value.items()})
            else:
                flat[key] = value
        return {k: v for k, v in flat.items() if k not in diffs}

    def differing(self) -> List[str]:
        if len(self.arms) < 2:
            return []
        first = self.arms[0][1]
        keys: List[str] = []
        for _l, s in self.arms[1:]:
            for k in list(_leaf_changes(s, first)) + list(_leaf_changes(first, s)):
                if k not in keys and not k.startswith("provenance"):
                    keys.append(k)
        return keys

    def validate(self, *, check_files: bool = False, capacity_record=None) -> ValidationReport:
        from .fairness import validate
        return validate(self, check_files=check_files, capacity_record=capacity_record)

    def rows(self) -> List[Dict[str, Any]]:
        out = []
        for label, s in self.arms:
            m = s.method
            out.append({"arm": label, "plan_id": m.plan_id, "kind": m.kind, "info_class": m.info_class,
                        "policy": m.policy, "observation": "+".join(m.observation) or "-",
                        "critic": m.critic or "-", "losses": "+".join(m.losses) or "-",
                        "training_distribution": "+".join(m.training_distribution) or "-",
                        "teacher": m.teacher or "-", "n_robots": s.team.n_robots,
                        "train_profiles": "+".join(s.link.train_profiles),
                        "budget": s.train.total_decisions, "budget_x": s.train.budget_factor,
                        "seeds": len(s.train.seeds), "spec_sha256": s.spec_sha256()[:12]})
        return out

    def to_table(self, as_pandas: Optional[bool] = None):
        rows = self.rows()
        if as_pandas is not False:
            try:
                import pandas as pd
                return pd.DataFrame(rows)
            except ImportError:
                if as_pandas:
                    raise
        if not rows:
            return "(arm 없음)"
        cols = list(rows[0])
        widths = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in cols}
        line = " | ".join(c.ljust(widths[c]) for c in cols)
        sep = "-+-".join("-" * widths[c] for c in cols)
        body = [" | ".join(str(r[c]).ljust(widths[c]) for c in cols) for r in rows]
        return "\n".join([line, sep, *body])

    # ---------------------------------------------------------------- 저장
    def to_dict(self) -> Dict[str, Any]:
        return {"mode": self.mode, "factors": self.factors, "dropped_duplicates": self.dropped_duplicates,
                "arms": [{"label": l, "spec_sha256": s.spec_sha256(), "spec": s.to_dict()} for l, s in self.arms]}

    def to_json(self, indent: Optional[int] = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArmMatrix":
        arms = []
        for a in data["arms"]:
            spec = ExperimentSpec.from_dict(a["spec"])
            if a.get("spec_sha256") and a["spec_sha256"] != spec.spec_sha256():
                raise ValueError(f"arm {a['label']}의 저장된 해시와 다시 계산한 해시가 다르다.")
            arms.append((a["label"], spec))
        return cls(arms=arms, factors=data.get("factors"), mode=data.get("mode", "explicit"),
                   dropped_duplicates=[tuple(x) for x in data.get("dropped_duplicates", [])])

    @classmethod
    def from_json(cls, text: str) -> "ArmMatrix":
        return cls.from_dict(json.loads(text))

    def save(self, out_dir) -> Path:
        """``out_dir/matrix.json``과 arm별 ``out_dir/arms/<이름>_<해시8>.json``을 쓴다. 다른 곳에는 쓰지 않는다."""
        out = Path(out_dir)
        (out / "arms").mkdir(parents=True, exist_ok=True)
        (out / "matrix.json").write_text(self.to_json() + "\n", encoding="utf-8")
        for label, spec in self.arms:
            slug = re.sub(r"[^A-Za-z0-9_.=+-]+", "_", label)[:80]
            spec.save(out / "arms" / f"{slug}_{spec.spec_sha256()[:8]}.json")
        return out / "matrix.json"

    @classmethod
    def load(cls, path) -> "ArmMatrix":
        p = Path(path)
        if p.is_dir():
            p = p / "matrix.json"
        return cls.from_json(p.read_text(encoding="utf-8"))

    def describe(self, markdown: bool = True) -> str:
        from .describe import describe_matrix
        return describe_matrix(self, markdown=markdown)


def build_matrix(base: ExperimentSpec, factors: Union[Mapping[str, Sequence[Any]], Sequence[Mapping[str, Any]]],
                 mode: str = "one_at_a_time") -> ArmMatrix:
    if mode not in MODES:
        raise ValueError(f"mode는 {MODES} 중 하나다: 받은 값 {mode!r}")
    assignments: List[Dict[str, Any]] = []
    if mode == "explicit":
        if isinstance(factors, Mapping):
            raise TypeError("explicit 모드의 factors는 덮어쓰기 사전의 목록이다.")
        assignments = [dict(a) for a in factors]
    else:
        if not isinstance(factors, Mapping):
            raise TypeError(f"{mode} 모드의 factors는 {{경로: [값, ...]}} 사전이다.")
        for k, v in factors.items():
            if isinstance(v, (str, bytes)) or not isinstance(v, Sequence):
                raise TypeError(f"요인 {k!r}의 값은 목록이어야 한다.")
            if not v:
                raise ValueError(f"요인 {k!r}의 값 목록이 비어 있다.")
        keys = sorted(factors, key=lambda k: (k != PRESET_KEY, list(factors).index(k)))
        if mode == "one_at_a_time":
            assignments.append({})
            for k in keys:
                for v in factors[k]:
                    assignments.append({k: v})
        else:
            for combo in itertools.product(*(factors[k] for k in keys)):
                assignments.append(dict(zip(keys, combo)))
    arms: List[Tuple[str, ExperimentSpec]] = []
    seen: Dict[str, str] = {}
    dropped: List[Tuple[str, str]] = []
    for a in assignments:
        label = a.pop("_label", None) if mode == "explicit" else None
        spec = _apply(base, a)
        label = label or _label(a)
        h = spec.spec_sha256()
        if h in seen:
            dropped.append((label, seen[h]))
            continue
        if label in dict(arms):
            label = f"{label}#{len(arms)}"
        seen[h] = label
        arms.append((label, spec))
    return ArmMatrix(arms=arms, factors=factors if isinstance(factors, Mapping) else list(factors), mode=mode,
                     dropped_duplicates=dropped)


def stage1_matrix(base: Optional[ExperimentSpec] = None, include_baselines: bool = True) -> ArmMatrix:
    """계약 3절의 1단계 기본 행렬(학습 arm + 비학습 기준선)."""
    from .presets import STAGE1_BASELINES, STAGE1_DEFAULT_ARMS
    names = list(STAGE1_DEFAULT_ARMS) + (list(STAGE1_BASELINES) if include_baselines else [])
    return build_matrix(base or ExperimentSpec(), [{PRESET_KEY: n, "_label": n} for n in names], mode="explicit")
