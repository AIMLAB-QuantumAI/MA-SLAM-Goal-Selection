"""방법 조립: ``assemble(method_spec, registry=None) -> MethodBundle``.

* 이름 해석: 레지스트리(기본 ``sim2d_gen2.experiment.registry``, 지연 임포트)에서 슬롯·팩토리 경로·정보 등급·
  ``requires``·``conflicts``를 읽는다. 시험은 가짜 레지스트리를 주입한다(``get_module(name)``과 선택 ``resolve(name)``만 있으면 됨).
* 정보 등급 수집: 레지스트리에 선언된 등급과 모듈 객체의 ``info_class``가 다르면 오류(표지 불일치).
* 충돌·요구 검사: ``conflicts``, ``requires``(``module:``, ``teacher``, ``teacher:``, ``slot:``, ``info:``, ``info_structure:``).
* 아무것도 켜지 않으면(빈 사전) B0: 정책 ``b0_masked_cnn``, 기본 critic, ``cell_codec``.

모듈 팩토리 호출 규약: ``factory(**entry.factory_kwargs, **method.module_options[이름])``(spec의 모듈 옵션이 레지스트리
``factory_kwargs``보다 우선). 팩토리가 ``context`` 인자를 받으면
``context={"method": ..., "link": ..., "team": ..., "train": ..., "eval": ..., "learn": ...}``(학습기 설정 사전)을 넘긴다.
정책 팩토리는 학습기가 환경 크기를 안 뒤 ``build_policy``에서 부르며 같은 규칙으로 정책 옵션을 받는다.
모듈 옵션 점검: 등록되지 않은 모듈 이름, 팩토리 서명에 없는 인자 이름은 ``AssemblyError``(가까운 후보와 허용 인자 목록).
켜지 않은 모듈의 옵션은 무시한다(설정층 ``validate()``가 R8 경고로 알린다). ``bc_runner``는 실행기 인자 키다.
"""
from __future__ import annotations

import copy
import difflib
import importlib
import inspect
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .buffer import BatchLayout
from .policies import B0Policy, SpatialPolicyV2
from .protocols import (INFO_CLASSES, ActionCodec, CriticModule, LossModule, MaskModifier, MethodBundle,
                        ObservationModule, TrainingDistribution)

LIST_SLOTS = ("observation", "losses", "mask_modifiers", "training_distribution", "comms")
SCALAR_SLOTS = ("policy", "critic", "coordination", "decoder")
UNSUPPORTED_SLOTS = ("coordination", "comms")
B0_METHOD = {"observation": [], "policy": "b0_masked_cnn", "critic": "shared_value_head", "losses": [],
             "mask_modifiers": [], "training_distribution": [], "coordination": None, "comms": [],
             "decoder": "cell_codec", "teacher": None, "module_options": {}}
#: module_options에서 레지스트리 모듈 이름이 아니어도 되는 실행기 키(설정층 ``spec.RUNNER_OPTION_KEYS``와 같다).
RUNNER_OPTION_KEYS = {"bc_runner": "bc_aux"}
#: 학습기가 정책 팩토리에 직접 넘기는 인자(모듈 옵션으로 바꿀 수 없다: 환경 크기와 조립 결과에서 정해진다).
_POLICY_RESERVED = ("map_width", "map_height", "hidden_dim", "aux_dim", "extra_channels", "critic_extra_channels",
                    "extra_aux_dim")
_EXPECTED_BASE = {"observation": ObservationModule, "critic": CriticModule, "decoder": ActionCodec,
                  "losses": LossModule, "mask_modifiers": MaskModifier, "training_distribution": TrainingDistribution}
_REQUIRED_METHODS = {"observation": ("build",), "critic": ("build",), "decoder": ("n_actions", "mask", "decode"),
                     "losses": ("__call__",), "mask_modifiers": ("__call__",), "training_distribution": ("sample",)}


class AssemblyError(ValueError):
    """조립 실패(알 수 없는 이름, 슬롯 불일치, 충돌, 요구 미충족, 표지 불일치)."""


class _Registry:
    def __init__(self, registry: Any = None) -> None:
        if registry is None:
            registry = importlib.import_module("sim2d_gen2.experiment.registry")
        self.reg = registry

    def entry(self, name: str, slot: str):
        try:
            return self.reg.get_module(name)
        except KeyError as exc:
            names = []
            if hasattr(self.reg, "modules"):
                try:
                    names = [e.name for e in self.reg.modules()]
                except Exception:  # noqa: BLE001
                    names = []
            near = difflib.get_close_matches(name, names, n=3, cutoff=0.5)
            hint = f" 가까운 후보: {', '.join(near)}." if near else ""
            raise AssemblyError(f"알 수 없는 모듈 '{name}'({slot} 슬롯). 레지스트리에 없다.{hint} ({exc})") from None

    def factory(self, name: str, entry):
        if hasattr(self.reg, "resolve"):
            return self.reg.resolve(name)
        if not entry.factory_path:
            raise AssemblyError(f"모듈 '{name}'에 factory_path가 없다(status={getattr(entry, 'status', '?')}).")
        module_name, attr = entry.factory_path.split(":")
        return getattr(importlib.import_module(module_name), attr)


def normalize_method(method_spec: Any) -> Dict[str, Any]:
    if method_spec is None:
        method_spec = {}
    if hasattr(method_spec, "to_dict") and not isinstance(method_spec, Mapping):
        method_spec = method_spec.to_dict()
    if not isinstance(method_spec, Mapping):
        raise AssemblyError(f"method_spec은 사전이어야 한다: 받은 값 {type(method_spec).__name__}")
    out = copy.deepcopy(B0_METHOD)
    for key, value in method_spec.items():
        out[key] = list(value) if isinstance(value, tuple) else copy.deepcopy(value)
    if "module_args" in out:          # 읽기용 별칭(module_options 우선)
        legacy = out.pop("module_args") or {}
        merged = {k: dict(v) for k, v in legacy.items()}
        for k, v in (out.get("module_options") or {}).items():
            merged.setdefault(k, {}).update(dict(v))
        out["module_options"] = merged
    opts = out.get("module_options") or {}
    if not isinstance(opts, Mapping) or any(not isinstance(v, Mapping) for v in opts.values()):
        raise AssemblyError("method.module_options는 {모듈 이름: {생성자 인자: 값}} 사전이어야 한다")
    out["module_options"] = {str(k): dict(v) for k, v in opts.items()}
    for slot in LIST_SLOTS:
        out[slot] = list(out.get(slot) or [])
        if isinstance(out[slot], str):
            raise AssemblyError(f"method.{slot}는 목록이어야 한다")
        if len(set(out[slot])) != len(out[slot]):
            raise AssemblyError(f"method.{slot}에 중복 이름이 있다: {out[slot]}")
    return out


def _requirement_problem(req: str, method: Mapping[str, Any], present: set, info_structure: str) -> Optional[str]:
    if req.startswith("module:"):
        need = req.split(":", 1)[1]
        return None if need in present else f"같은 방법에 '{need}'가 없다"
    if req == "teacher":
        return None if method.get("teacher") else "method.teacher가 비어 있다"
    if req.startswith("teacher:"):
        need = req.split(":", 1)[1]
        return None if method.get("teacher") == need else f"method.teacher가 '{need}'가 아니다"
    if req.startswith("info:"):
        return None
    if req.startswith("info_structure:"):
        need = req.split(":", 1)[1]
        return None if info_structure == need else f"정보 구조가 {need}가 아니다(현재 {info_structure})"
    if req.startswith("slot:"):
        slot, need = req.split(":", 1)[1].split("=")
        value = method.get(slot)
        ok = need in value if isinstance(value, (list, tuple)) else value == need
        return None if ok else f"method.{slot}이 '{need}'가 아니다"
    return f"알 수 없는 조건 형식 '{req}'"


def _signature(factory):
    try:
        return inspect.signature(factory).parameters
    except (TypeError, ValueError):
        return None


def check_option_keys(name: str, factory, options: Mapping[str, Any], reserved=("context", "name")) -> None:
    """모듈 옵션의 인자 이름이 팩토리 서명에 있는지. ``**kwargs``를 받는 팩토리는 통과."""
    if not options:
        return
    params = _signature(factory)
    if params is None or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return
    allowed = sorted(k for k, p in params.items() if k not in reserved and k != "self"
                     and p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY))
    bad = sorted(set(options) - set(allowed))
    if bad:
        near = {k: difflib.get_close_matches(k, allowed, n=2, cutoff=0.5) for k in bad}
        hint = "; ".join(f"{k} -> {', '.join(v)}" for k, v in near.items() if v)
        raise AssemblyError(f"method.module_options.{name}: 모르는 인자 {bad}. 이 모듈이 spec에서 받는 인자: {allowed}"
                            + (f". 가까운 후보: {hint}" if hint else "") + ".")


def _instantiate(factory, entry, context: Optional[Mapping[str, Any]], options: Optional[Mapping[str, Any]] = None,
                 name: str = "?"):
    kwargs = dict(getattr(entry, "factory_kwargs", {}) or {})
    options = dict(options or {})
    check_option_keys(name, factory, options)
    kwargs.update(options)                          # spec의 모듈 옵션이 레지스트리 factory_kwargs보다 우선
    params = _signature(factory) or {}
    if "context" in params:
        kwargs["context"] = context
    return factory(**kwargs)


def assemble(method_spec: Any = None, registry: Any = None, *, context: Optional[Mapping[str, Any]] = None,
             info_structure: str = "I0") -> MethodBundle:
    """``method_spec``(계획서 2절 ``method`` 구획 사전 또는 ``MethodSpec``) -> ``MethodBundle``."""
    method = normalize_method(method_spec)
    reg = _Registry(registry)
    pairs: List[Tuple[str, str]] = []
    for slot in LIST_SLOTS:
        pairs += [(slot, n) for n in method[slot]]
    for slot in SCALAR_SLOTS:
        if method.get(slot) is not None:
            pairs.append((slot, method[slot]))
    if method.get("policy") is None or method.get("decoder") is None:
        raise AssemblyError("method.policy와 method.decoder는 비울 수 없다(B0 기본값: b0_masked_cnn, cell_codec).")
    present = {n for _s, n in pairs}
    options = method["module_options"]
    for oname in options:
        if oname in RUNNER_OPTION_KEYS:
            continue
        try:
            reg.entry(oname, "module_options")
        except AssemblyError as exc:
            raise AssemblyError(f"method.module_options: {exc}") from None
    entries = {}
    for slot, name in pairs:
        e = reg.entry(name, slot)
        if e.slot != slot:
            raise AssemblyError(f"모듈 '{name}'은 {e.slot} 슬롯 모듈인데 {slot} 슬롯에 있다.")
        if e.info_class not in INFO_CLASSES:
            raise AssemblyError(f"모듈 '{name}'의 정보 등급 {e.info_class!r}이 잘못되었다.")
        entries[(slot, name)] = e
    for (slot, name), e in entries.items():
        notes = getattr(e, "notes", None) or {}
        for cname in getattr(e, "conflicts", ()):
            if cname in present:
                why = notes.get(cname)
                raise AssemblyError(f"'{name}'과 '{cname}'은 함께 쓸 수 없다(conflicts)." + (f" {why}" if why else ""))
        for req in getattr(e, "requires", ()):
            problem = _requirement_problem(req, method, present, info_structure)
            if problem:
                why = notes.get(req)
                raise AssemblyError(f"'{name}'의 필요 조건 '{req}' 미충족: {problem}" + (f". {why}" if why else ""))
    for slot in UNSUPPORTED_SLOTS:
        if method.get(slot):
            raise NotImplementedError(f"method.{slot}={method[slot]!r}: 이 슬롯은 3물결이며 학습기 코어가 아직 연결하지 않는다.")
    pol_entry = entries[("policy", method["policy"])]
    if not getattr(pol_entry, "learned", True):
        raise AssemblyError(f"정책 '{method['policy']}'은 비학습 계획기다. 학습기는 학습 정책만 조립한다(eval_suite로 평가).")
    if method.get("teacher") is not None:
        t = method["teacher"]
        te = reg.entry(t, "teacher")
        if getattr(te, "learned", True) or te.slot != "policy":
            raise AssemblyError(f"교사 '{t}'는 등록된 비학습 정책이어야 한다.")

    ctx = dict(context or {})
    ctx.setdefault("method", method)
    built: Dict[str, Any] = {}
    info_classes: Dict[str, str] = {}
    for (slot, name), e in entries.items():
        info_classes[name] = e.info_class
        if slot == "policy":
            continue
        obj = _instantiate(reg.factory(name, e), e, ctx, options.get(name), name)
        if slot in _REQUIRED_METHODS and not getattr(obj, "is_default_critic", False):
            for meth in _REQUIRED_METHODS[slot]:
                if not callable(getattr(obj, meth, None)):
                    raise AssemblyError(f"모듈 '{name}'({slot})에 {meth}()가 없다(프로토콜 {_EXPECTED_BASE[slot].__name__}).")
        declared = getattr(obj, "info_class", None)
        if declared is not None and declared != e.info_class:
            raise AssemblyError(f"모듈 '{name}'의 정보 등급 표지 불일치: 레지스트리 {e.info_class!r}, 객체 {declared!r}.")
        if getattr(obj, "name", None) in (None, "unnamed"):
            try:
                obj.name = name
            except AttributeError:
                pass
        if getattr(obj, "name", name) != name:
            raise AssemblyError(f"모듈 객체 이름 {obj.name!r}이 등록 이름 {name!r}과 다르다(배열 키 접두가 어긋난다).")
        built[(slot, name)] = obj

    def objs(slot):
        return [built[(slot, n)] for n in method[slot]]

    observation = objs("observation")
    for m in observation:
        if getattr(m, "channel_mode", "concat") not in ("concat", "extras"):
            raise AssemblyError(f"관측 모듈 '{m.name}'의 channel_mode가 잘못되었다.")
    critic_obj = built.get(("critic", method["critic"])) if method.get("critic") else None
    if critic_obj is not None and getattr(critic_obj, "is_default_critic", False):
        critic_obj = None
    policy_factory = reg.factory(method["policy"], pol_entry)
    policy_options = dict(options.get(method["policy"]) or {})
    pol_target = SpatialPolicyV2 if (policy_factory is B0Policy or method["policy"] == "b0_masked_cnn") else policy_factory
    check_option_keys(method["policy"], pol_target, policy_options, reserved=_POLICY_RESERVED + ("context", "name"))
    policy_kwargs = dict(getattr(pol_entry, "factory_kwargs", {}) or {})
    policy_kwargs.update(policy_options)          # spec의 정책 옵션이 레지스트리 factory_kwargs보다 우선
    bundle = MethodBundle(
        method=method, policy_name=method["policy"], policy_factory=policy_factory,
        policy_kwargs=policy_kwargs, observation=observation, critic=critic_obj,
        codec=built[("decoder", method["decoder"])], losses=objs("losses"), mask_modifiers=objs("mask_modifiers"),
        training_distribution=objs("training_distribution"), info_classes=info_classes, teacher=method.get("teacher"),
        names={slot: method[slot] for slot in LIST_SLOTS + SCALAR_SLOTS})
    return bundle


def batch_layout(bundle: MethodBundle) -> BatchLayout:
    concat = [f"{m.name}.channels" for m in bundle.observation
              if m.channel_mode == "concat" and int(m.extra_channels) > 0]
    aux = [f"{m.name}.aux" for m in bundle.observation if int(m.extra_aux_dim) > 0]
    critic_channels: List[str] = []
    prefix = None
    if bundle.critic is not None:
        prefix = f"{bundle.critic.name}."
        if bundle.critic_extra_channels > 0:
            critic_channels = [f"{bundle.critic.name}.critic_channels"]
    return BatchLayout(concat_keys=concat, aux_keys=aux, critic_channel_keys=critic_channels, critic_prefix=prefix)


def build_policy(bundle: MethodBundle, *, map_width: int, map_height: int, hidden_dim: int, env_aux_dim: int):
    """정책 객체. ``b0_masked_cnn``은 추가 입력이 없으면 ``B0Policy``(봉인 모델 그대로), 관측·critic 모듈이 채널이나
    보조 벡터를 더하면 같은 이름으로 ``SpatialPolicyV2``(공유 부분은 B0와 같은 초기화)를 만든다.

    보조 벡터(I1, 계약서 4.1절): 환경 ``aux``는 ``aux_dim``으로 원래 ``aux_embed``에, 관측 모듈의 보조 벡터는
    ``extra_aux_dim``으로 **0 초기화한 별도 선형층**에 들어간다(켠 직후 시작 함수가 B0와 같다, M7b). 다른 정책 팩토리는
    아래 키워드를 받는다: map_width, map_height, hidden_dim, aux_dim, extra_channels, critic_extra_channels, 그리고
    서명에 ``extra_aux_dim``이 있으면 그것(이때 ``aux_dim``은 환경 몫만), 없으면 ``aux_dim=환경+모듈``(이전 규칙).
    마지막으로 레지스트리 ``factory_kwargs``와 ``method.module_options[정책 이름]``(우선)을 더한다."""
    env_aux = int(env_aux_dim)
    extra_aux = int(bundle.extra_aux_dim)
    common = dict(map_width=int(map_width), map_height=int(map_height), hidden_dim=int(hidden_dim))
    if bundle.policy_factory is B0Policy or bundle.policy_name == "b0_masked_cnn":
        if (bundle.extra_channels == 0 and bundle.critic_extra_channels == 0 and extra_aux == 0
                and not bundle.policy_kwargs):
            return B0Policy(**common, aux_dim=env_aux)
        return SpatialPolicyV2(**common, aux_dim=env_aux, extra_aux_dim=extra_aux, extra_channels=bundle.extra_channels,
                               critic_extra_channels=bundle.critic_extra_channels, **bundle.policy_kwargs)
    params = _signature(bundle.policy_factory) or {}
    if "extra_aux_dim" in params:
        kwargs = dict(common, aux_dim=env_aux, extra_aux_dim=extra_aux)
    else:
        kwargs = dict(common, aux_dim=env_aux + extra_aux)
    kwargs.update(extra_channels=bundle.extra_channels, critic_extra_channels=bundle.critic_extra_channels)
    kwargs.update(bundle.policy_kwargs)
    policy = bundle.policy_factory(**kwargs)
    for meth in ("forward", "actor_logits"):
        if not callable(getattr(policy, meth, None)):
            raise AssemblyError(f"정책 '{bundle.policy_name}'에 {meth}()가 없다(PolicyModule 프로토콜).")
    declared = getattr(policy, "info_class", None)
    expected = bundle.info_classes.get(bundle.policy_name)
    if declared is not None and expected is not None and declared != expected:
        raise AssemblyError(f"정책 '{bundle.policy_name}'의 정보 등급 표지 불일치: 레지스트리 {expected!r}, 객체 {declared!r}.")
    return policy


__all__ = ["assemble", "build_policy", "batch_layout", "normalize_method", "AssemblyError", "B0_METHOD",
           "check_option_keys", "RUNNER_OPTION_KEYS"]
