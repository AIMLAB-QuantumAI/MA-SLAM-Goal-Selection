"""방법 모듈 레지스트리(계약 3절, 6.1절).

모듈 이름 -> ``"패키지.모듈:속성"`` 문자열을 등록한다. **지연 임포트**: 이 파일은 구현 모듈을 임포트하지 않는다.
``resolve(name)``이나 ``check_registry(import_modules=True)``를 부를 때만 임포트한다.

``status``: ``implemented``(구현 있음), ``planned``(계획, 구현 작업자가 ``implemented``로 바꾼다), ``stub``(빈 껍데기).
학습 모듈 경로는 ``sim2d_gen3.learn.modules.<소문자 이름>:<클래스>`` 규칙으로 **제안**한 것이다(작업 T·L1~L3가 확정).

``paper_refs``는 카드 이름만 적는다. 카드 파일은 ``docs/reference/cards/G_method_20261118/``에서 실제로 있는 것만
경로로 연결하고 없으면 ``None``이다(``card_path``가 실행 시점에 존재를 확인한다).

``requires`` 문법: ``"module:<이름>"``(같은 방법에 그 모듈이 있어야 함), ``"teacher"``(교사 지정 필요),
``"teacher:<이름>"``(그 교사), ``"info:<등급>"``(공정성 계약이 그 정보 등급을 허용), ``"info_structure:<I0|I2>"``,
``"slot:<슬롯>=<이름>"``(그 슬롯이 그 이름). ``conflicts``는 같은 방법에 함께 둘 수 없는 모듈 이름 목록이다.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from .spec import INFO_CLASSES, PROJECT_ROOT, Finding

SLOTS = ("observation", "policy", "critic", "losses", "mask_modifiers", "training_distribution",
         "coordination", "comms", "decoder")
STATUSES = ("implemented", "planned", "stub")
CARD_DIR = Path("docs") / "reference" / "cards" / "G_method_20261118"

#: 카드 이름 -> 카드 파일 이름(2026-11-18 디렉터리 목록에서 확인). 목록에 없는 이름은 None.
CARD_FILES: Mapping[str, str] = {
    "ARiADNE": "cao_2023_ariadne.md",
    "HEADER": "cao_2025_header.md",
    "Cao 2024": "cao_2024_large_scale_drl_exploration.md",
    "Kool 2019": "kool_2019_attention_model_routing.md",
    "Cai 2024": "cai_2024_enhanced_hierarchical_multirobot.md",
    "Ye 2022": "ye_2022_neuralcomapping.md",
    "Silver 2018": "silver_2018_residual_policy_learning.md",
    "Rajeswaran 2018": "rajeswaran_2018_dapg_dexterous_demos.md",
    "Ross 2011": "ross_2011_dagger_no_regret_imitation.md",
    "Tolstaya 2021": "tolstaya_2021_spatial_gnn_coverage_exploration.md",
    "Kim 2019": "kim_2019_message_dropout.md",
    "Chen 2020": "chen_2020_delay_aware_marl.md",
    "LAUREL": "hu_2022_laurel_practical_communication.md",
    "RACER": "zhou_2023_racer_multi_uav.md",
    "Hu 2020": "hu_2020_voronoi_multirobot_exploration_drl.md",
    "Otte 2020": "otte_2020_auctions_comm_limited.md",
    "Zhang 2020": "zhang_2020_temporal_message_control.md",
    "Xue 2026": "xue_2026_task_oriented_3d_semantics.md",
    "Ericson 2025": "ericson_2025_information_gain_not_all_you_need.md",
    "Simmons 2000": "simmons_2000_coordination_exploration_mapping.md",
}

#: F8에서 "열화 노출"로 보는 학습 분포 계열과 "열화 강건 방법" 계열.
DEGRADATION_EXPOSURE_FAMILY = "link_randomizer"
DEGRADATION_METHOD_FAMILY = "message_dropout"


@dataclass(frozen=True)
class ModuleEntry:
    name: str
    slot: str
    factory_path: Optional[str]
    info_class: str
    description: str
    paper_refs: Tuple[str, ...] = ()
    requires: Tuple[str, ...] = ()
    conflicts: Tuple[str, ...] = ()
    status: str = "planned"
    plan_id: Optional[str] = None
    family: Optional[str] = None
    learned: bool = True
    wave: Optional[int] = None
    factory_kwargs: Mapping[str, Any] = field(default_factory=dict)
    #: (F2) 필요 조건·충돌의 이유(조건 문자열 또는 충돌 모듈 이름 -> 한국어 설명). 오류 메시지에 붙는다.
    notes: Mapping[str, str] = field(default_factory=dict)

    def card_paths(self) -> Dict[str, Optional[str]]:
        return {ref: card_path(ref) for ref in self.paper_refs}


_REGISTRY: Dict[str, ModuleEntry] = {}


def card_path(ref: str) -> Optional[str]:
    """카드가 실제로 있으면 프로젝트 기준 상대 경로, 없으면 None."""
    fname = CARD_FILES.get(ref)
    if fname is None:
        return None
    rel = CARD_DIR / fname
    return rel.as_posix() if (PROJECT_ROOT / rel).is_file() else None


def register_module(slot: str, name: str, factory_path: Optional[str], info_class: str, description: str,
                    paper_refs: Iterable[str] = (), requires: Iterable[str] = (), conflicts: Iterable[str] = (),
                    status: str = "planned", *, plan_id: Optional[str] = None, family: Optional[str] = None,
                    learned: bool = True, wave: Optional[int] = None, factory_kwargs: Optional[Mapping[str, Any]] = None,
                    replace: bool = False, notes: Optional[Mapping[str, str]] = None) -> ModuleEntry:
    """모듈 이름을 등록한다. 구현 모듈은 임포트하지 않는다."""
    if slot not in SLOTS:
        raise ValueError(f"슬롯 {slot!r}은 없다. 가능한 슬롯: {', '.join(SLOTS)}")
    if status not in STATUSES:
        raise ValueError(f"status {status!r}은 없다. 가능한 값: {', '.join(STATUSES)}")
    if info_class not in INFO_CLASSES:
        raise ValueError(f"정보 등급 {info_class!r}은 없다. 가능한 값: {', '.join(INFO_CLASSES)}")
    if factory_path is not None and (":" not in factory_path or factory_path.count(":") != 1):
        raise ValueError(f"factory_path는 '패키지.모듈:속성' 형식이어야 한다: {factory_path!r}")
    if status == "implemented" and factory_path is None:
        raise ValueError(f"{name}: implemented 모듈은 factory_path가 필요하다.")
    if name in _REGISTRY and not replace:
        raise ValueError(f"모듈 {name!r}은 이미 등록되어 있다(replace=True로 덮어쓴다).")
    entry = ModuleEntry(name=name, slot=slot, factory_path=factory_path, info_class=info_class,
                        description=description, paper_refs=tuple(paper_refs), requires=tuple(requires),
                        conflicts=tuple(conflicts), status=status, plan_id=plan_id, family=family, learned=learned,
                        wave=wave, factory_kwargs=dict(factory_kwargs or {}), notes=dict(notes or {}))
    _REGISTRY[name] = entry
    return entry


def set_status(name: str, status: str, factory_path: Optional[str] = None) -> ModuleEntry:
    """구현 작업자가 상태를 바꿀 때 쓴다(실행 중 객체만 바꾼다. 영구 변경은 이 파일의 등록 줄을 고친다)."""
    old = get_module(name)
    return register_module(old.slot, old.name, factory_path or old.factory_path, old.info_class, old.description,
                           old.paper_refs, old.requires, old.conflicts, status, plan_id=old.plan_id,
                           family=old.family, learned=old.learned, wave=old.wave,
                           factory_kwargs=old.factory_kwargs, replace=True, notes=old.notes)


def get_module(name: str) -> ModuleEntry:
    if name not in _REGISTRY:
        import difflib
        near = difflib.get_close_matches(name, list(_REGISTRY), n=3, cutoff=0.5)
        hint = f" 가까운 후보: {', '.join(near)}." if near else ""
        raise KeyError(f"등록되지 않은 모듈 {name!r}.{hint}")
    return _REGISTRY[name]


def modules(slot: Optional[str] = None) -> List[ModuleEntry]:
    return [e for e in _REGISTRY.values() if slot is None or e.slot == slot]


def by_plan_id(plan_id: str) -> List[ModuleEntry]:
    return [e for e in _REGISTRY.values() if e.plan_id == plan_id]


def plan_ids() -> List[str]:
    seen: List[str] = []
    for e in _REGISTRY.values():
        if e.plan_id and e.plan_id not in seen:
            seen.append(e.plan_id)
    return seen


def resolve(name: str) -> Any:
    """실제로 임포트해 팩토리 객체를 돌려준다. 학습 모듈은 구현 작업 뒤에만 성공한다."""
    entry = get_module(name)
    if entry.factory_path is None:
        raise ImportError(f"{name}: factory_path가 없다(status={entry.status}).")
    module_name, attr = entry.factory_path.split(":")
    module = importlib.import_module(module_name)
    return getattr(module, attr)


def status_table() -> List[Dict[str, Any]]:
    return [{"plan_id": e.plan_id, "name": e.name, "slot": e.slot, "status": e.status, "info_class": e.info_class,
             "factory_path": e.factory_path, "paper_refs": ", ".join(e.paper_refs)} for e in _REGISTRY.values()]


# ---------------------------------------------------------------------------------------------------- 정보 등급 도출
def derive_info_class(method) -> str:
    """방법에 쓰인 모듈들의 정보 등급을 합친다. 교사가 있으면 heuristic_guided."""
    classes = set()
    for _slot, name in method.module_names():
        if name in _REGISTRY:
            classes.add(_REGISTRY[name].info_class)
    if method.teacher is not None:
        classes.add("heuristic_guided")
    hg, tp = "heuristic_guided" in classes, "train_privileged" in classes
    if hg and tp:
        return "heuristic_guided+train_privileged"
    if hg:
        return "heuristic_guided"
    if tp:
        return "train_privileged"
    return "self"


def degradation_modules(method) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """(열화 노출 모듈, 열화 강건 방법 모듈)."""
    exposure, robust = [], []
    for name in method.training_distribution:
        fam = _REGISTRY[name].family if name in _REGISTRY else None
        if fam == DEGRADATION_EXPOSURE_FAMILY or name.startswith(DEGRADATION_EXPOSURE_FAMILY):
            exposure.append(name)
        elif fam == DEGRADATION_METHOD_FAMILY:
            robust.append(name)
    return tuple(exposure), tuple(robust)


# ---------------------------------------------------------------------------------------------------- 방법 점검
def check_method(spec) -> List[Finding]:
    """방법 조립의 계약 점검: 등록 여부, 슬롯, 종류, requires, conflicts, 상태."""
    m = spec.method
    out: List[Finding] = []
    names = m.module_names()
    present = {n for _s, n in names}
    for slot, name in names:
        if name not in _REGISTRY:
            out.append(Finding("R1", "error", f"등록되지 않은 모듈 '{name}'({slot} 슬롯).", (f"method.{slot}",),
                               "registry.modules()로 이름을 확인하거나 register_module로 등록한다."))
            continue
        e = _REGISTRY[name]
        if e.slot != slot:
            out.append(Finding("R2", "error", f"모듈 '{name}'은 {e.slot} 슬롯 모듈인데 {slot} 슬롯에 있다.",
                               (f"method.{slot}",), f"method.{e.slot}로 옮긴다."))
        for cname in e.conflicts:
            if cname in present:
                why = e.notes.get(cname)
                out.append(Finding("R4", "error", f"'{name}'과 '{cname}'은 함께 쓸 수 없다." + (f" {why}" if why else ""),
                                   (f"method.{slot}",), f"둘 중 하나를 뺀다({name}의 conflicts)."))
        for req in e.requires:
            msg = _requirement_problem(req, spec, present)
            if msg:
                why = e.notes.get(req)
                out.append(Finding("R3", "error", f"'{name}'의 필요 조건 '{req}' 미충족: {msg}" + (f". {why}" if why else ""),
                                   (f"method.{slot}",),
                                   "필요한 모듈·교사·설정을 함께 켠다."))
        if e.status == "planned":
            out.append(Finding("R5", "info", f"'{name}'은 아직 계획 단계(status=planned)라 학습·평가를 실행할 수 없다.",
                               (f"method.{slot}",), "구현 작업 뒤 status를 implemented로 바꾼다."))
        elif e.status == "stub":
            out.append(Finding("R5", "warning", f"'{name}'은 빈 껍데기(stub)다.", (f"method.{slot}",), "구현을 채운다."))
    if m.kind == "heuristic":
        if m.policy in _REGISTRY and _REGISTRY[m.policy].learned:
            out.append(Finding("R6", "error", f"비학습(heuristic) 방법의 정책 '{m.policy}'이 학습 모듈이다.",
                               ("method.kind", "method.policy"), "kind를 learned로 바꾸거나 비학습 정책을 고른다."))
        if m.losses or m.training_distribution or m.critic:
            out.append(Finding("R6", "error", "비학습 방법에 critic·손실·학습 분포 모듈이 있다.",
                               ("method.critic", "method.losses", "method.training_distribution"),
                               "비학습 기준선 프리셋에서는 비운다."))
    elif m.policy in _REGISTRY and not _REGISTRY[m.policy].learned:
        out.append(Finding("R6", "error", f"학습(learned) 방법의 정책 '{m.policy}'이 비학습 계획기다.",
                           ("method.kind", "method.policy"), "kind='heuristic'으로 바꾼다."))
    if m.teacher is not None:
        if m.teacher not in _REGISTRY or _REGISTRY[m.teacher].learned or _REGISTRY[m.teacher].slot != "policy":
            out.append(Finding("R7", "error", f"교사 '{m.teacher}'는 등록된 비학습 정책이어야 한다.", ("method.teacher",),
                               "예: r1_local_window."))
    out += check_module_options(m, present)
    return out


def check_module_options(m, present=None) -> List[Finding]:
    """R8: ``method.module_options``의 모듈 이름 점검. 등록되지 않은 이름은 오류, 켜지 않은 모듈의 옵션은 경고(무시된다).
    인자 이름(생성자 키워드)은 구현을 임포트해야 알 수 있으므로 여기서는 보지 않는다(학습기 조립이 오류로 알린다)."""
    from .spec import RUNNER_OPTION_KEYS
    present = {n for _s, n in m.module_names()} if present is None else set(present)
    out: List[Finding] = []
    for name, kw in m.module_options.items():
        field_path = (f"method.module_options.{name}",)
        if name in RUNNER_OPTION_KEYS:
            need = RUNNER_OPTION_KEYS[name]
            if need not in present:
                out.append(Finding("R8", "warning", f"실행기 옵션 '{name}'은 '{need}' 모듈이 있을 때만 쓰인다(지금은 무시된다).",
                                   field_path, f"'{need}'를 켜거나 이 옵션을 뺀다."))
            continue
        if name not in _REGISTRY:
            import difflib
            near = difflib.get_close_matches(name, list(_REGISTRY), n=3, cutoff=0.5)
            hint = f" 가까운 후보: {', '.join(near)}." if near else ""
            out.append(Finding("R8", "error", f"module_options의 '{name}'은 등록되지 않은 모듈 이름이다.{hint}", field_path,
                               "registry.modules()의 이름을 쓴다."))
            continue
        shared = name == "frontier_nodes" and "node_codec" in present       # 노드 코덱은 frontier_nodes 옵션을 함께 읽는다
        if name not in present and not shared:
            out.append(Finding("R8", "warning", f"module_options에 '{name}'의 옵션이 있지만 이 방법은 그 모듈을 켜지 않았다"
                               "(무시된다).", field_path, "모듈을 켜거나 옵션을 뺀다."))
    return out


def _requirement_problem(req: str, spec, present) -> Optional[str]:
    m = spec.method
    if req.startswith("module:"):
        need = req.split(":", 1)[1]
        return None if need in present else f"같은 방법에 '{need}'가 없다"
    if req == "teacher":
        return None if m.teacher else "method.teacher가 비어 있다"
    if req.startswith("teacher:"):
        need = req.split(":", 1)[1]
        return None if m.teacher == need else f"method.teacher가 '{need}'가 아니다(현재 {m.teacher!r})"
    if req.startswith("info:"):
        return None  # 정보 등급 허용은 F5 표기와 함께 보고(설정 차단 대신 표시). 아래 check_info_requirements 참고
    if req.startswith("info_structure:"):
        need = req.split(":", 1)[1]
        return None if spec.link.info_structure == need else f"link.info_structure가 {need}가 아니다"
    if req.startswith("slot:"):
        slot, need = req.split(":", 1)[1].split("=")
        value = getattr(m, slot)
        ok = need in value if isinstance(value, tuple) else value == need
        return None if ok else f"method.{slot}이 '{need}'가 아니다"
    return f"알 수 없는 조건 형식 '{req}'"


# ---------------------------------------------------------------------------------------------------- 레지스트리 자체 점검
def check_registry(import_modules: bool = False) -> List[Finding]:
    """등록 내용 점검. ``import_modules=True``일 때만 실제 임포트로 status와 대조한다."""
    out: List[Finding] = []
    for e in _REGISTRY.values():
        for req in e.requires:
            if req.startswith("module:") and req.split(":", 1)[1] not in _REGISTRY:
                out.append(Finding("REG", "error", f"{e.name}: requires의 '{req}'가 등록되지 않았다.", (), "등록하거나 고친다."))
            if req.startswith("teacher:") and req.split(":", 1)[1] not in _REGISTRY:
                out.append(Finding("REG", "error", f"{e.name}: 교사 '{req}'가 등록되지 않았다.", (), "등록하거나 고친다."))
        for c in e.conflicts:
            if c not in _REGISTRY:
                out.append(Finding("REG", "error", f"{e.name}: conflicts의 '{c}'가 등록되지 않았다.", (), "등록하거나 고친다."))
        for ref in e.paper_refs:
            if ref in CARD_FILES and card_path(ref) is None:
                out.append(Finding("REG", "warning", f"{e.name}: 카드 '{ref}' 파일이 없다.", (), "CARD_FILES를 고친다."))
        if not import_modules or e.factory_path is None:
            continue
        try:
            resolve(e.name)
            importable = True
            err = ""
        except Exception as exc:  # noqa: BLE001 - 어떤 임포트 실패든 보고
            importable, err = False, f"{type(exc).__name__}: {exc}"
        if e.status == "implemented" and not importable:
            out.append(Finding("REG", "error", f"{e.name}: implemented인데 임포트 실패({err}).", (), "경로나 상태를 고친다."))
        elif e.status in ("planned", "stub") and importable:
            out.append(Finding("REG", "warning", f"{e.name}: {e.status}인데 임포트가 된다.", (),
                               "구현이 끝났으면 status를 implemented로 바꾼다."))
    return out


# ---------------------------------------------------------------------------------------------------- 기본 등록
_LM = "sim2d_gen3.learn.modules"
#: (F2, X4a-06) M1 노드 행동과 M2c 교사 라벨의 조합은 지금 지원하지 않는다(학습 시작 전에 거부).
_M1_M2C_UNSUPPORTED = ("M1(node_codec, 노드 행동)과 M2c(bc_aux, 칸 행동 교사 라벨)의 조합은 지원하지 않는다. 교사 R1은 "
                       "목표 칸을 내는데 노드 정책의 행동은 노드 번호라서, 노드 대표 칸과 교사 칸을 잇는 매핑이 필요하다(후속 과제). "
                       "M1에는 M2a(heuristic_guidance_channels)를 쓰거나 M2c는 cell_codec 정책과 쓴다.")


def _register_defaults() -> None:
    reg = register_module
    # B0: 봉인된 model.py를 감싼 래퍼(계약 3절, 6.1절). 구현은 작업 T.
    reg("policy", "b0_masked_cnn", f"{_LM}.b0:B0Policy", "self",
        "현재 정책: 원시 칸 후보, CNN, IPPO. 봉인된 MARLActorCriticMasked와 파라미터 이름·형상·초기화가 같은 래퍼",
        (), ("slot:decoder=cell_codec",), (), "implemented", plan_id="B0", wave=2)
    reg("critic", "shared_value_head", f"{_LM}.b0:SharedValueHead", "self",
        "B0의 공유 가치 머리(actor와 같은 인코더)", (), (), (), "implemented", plan_id="B0", wave=2)
    reg("decoder", "cell_codec", f"{_LM}.b0:CellCodec", "self",
        "정책 행동 번호 = 환경 목표 칸(평면 칸 번호, 1089 후보)", (), (), (), "implemented", plan_id="B0", wave=2)
    # M1
    reg("observation", "frontier_nodes", f"{_LM}.m1_nodes:FrontierNodes", "self",
        "frontier 군집 노드(최대 K개, 기본 32) 후보와 노드 특징(군집 크기, 경로 거리, utility, 팀원 근접)",
        ("ARiADNE", "Cao 2024", "HEADER", "Kool 2019", "Cai 2024", "Ye 2022"), (), (), "implemented", plan_id="M1", wave=2)
    reg("policy", "node_attention", f"{_LM}.m1_nodes:NodeAttentionPolicy", "self",
        "노드 어텐션·포인터 정책", ("ARiADNE", "Kool 2019", "HEADER"),
        ("module:frontier_nodes", "slot:decoder=node_codec"), (), "implemented", plan_id="M1", wave=2)
    reg("decoder", "node_codec", f"{_LM}.m1_nodes:NodeCodec", "self", "노드 번호 -> 목표 칸 코덱",
        ("ARiADNE",), ("module:frontier_nodes",), (), "implemented", plan_id="M1", wave=2)
    # M2a, M2b, M2c
    reg("observation", "heuristic_guidance_channels", f"{_LM}.m2_guidance:HeuristicGuidanceChannels", "heuristic_guided",
        "비학습 계획기가 고른 목표와 경로를 이진 채널 2개로 추가(5+2채널)", ("HEADER",), ("teacher",), (),
        "implemented", plan_id="M2a", wave=2)
    reg("policy", "residual_logits", f"{_LM}.m2_guidance:ResidualLogitPolicy", "heuristic_guided",
        "휴리스틱 선택 원핫 x 세기를 사전으로 두고 0 초기화 잔차 로짓을 더함(원문은 연속 행동, 이산 변형)",
        ("Silver 2018",), ("teacher", "slot:decoder=cell_codec"), ("node_codec",), "implemented", plan_id="M2b", wave=2)
    reg("losses", "bc_aux", f"{_LM}.m2_guidance:BCAuxLoss", "heuristic_guided",
        "교사 행동 복제 초기화와 감쇠 보조 손실, DAgger식 누적", ("Rajeswaran 2018", "Ross 2011", "Tolstaya 2021"),
        ("teacher", "slot:decoder=cell_codec"), ("node_codec",), "implemented", plan_id="M2c", wave=2,
        notes={"node_codec": _M1_M2C_UNSUPPORTED, "slot:decoder=cell_codec": _M1_M2C_UNSUPPORTED})
    # M3
    reg("critic", "privileged_critic", f"{_LM}.m3_privileged:PrivilegedMapCritic", "train_privileged",
        "학습 때만 critic에 정답 지도 채널. 실행 actor는 정답을 보지 않는다(검증 필요)", ("Cao 2024", "HEADER"),
        ("info:train_privileged",), (), "implemented", plan_id="M3", wave=2)
    # M7a, M7b
    reg("training_distribution", "link_randomizer", f"{_LM}.m7_degradation:LinkRandomizer", "self",
        "에피소드마다 link.train_profiles·train_protocols에서 표본을 뽑고 randomize(spread) 적용(열화 노출)",
        ("Chen 2020", "LAUREL"), (), (), "implemented", plan_id="M7a", family=DEGRADATION_EXPOSURE_FAMILY, wave=2)
    reg("training_distribution", "message_dropout", f"{_LM}.m7_degradation:MessageDropout", "self",
        "학습 중 지도 메시지를 확률 p(link.train_map_drop_prob)로 드롭", ("Kim 2019",),
        ("module:link_randomizer",), (), "implemented", plan_id="M7a", family=DEGRADATION_METHOD_FAMILY, wave=2)
    reg("observation", "link_state_features", f"{_LM}.m7_degradation:LinkStateFeatures", "self",
        "링크 상태(연결 이웃 수, 평균 속도, 큐 길이, ACK 비율)와 지도 정보 나이를 보조 벡터로 추가",
        ("LAUREL", "Chen 2020"), ("module:link_randomizer",), (), "implemented", plan_id="M7b", wave=2)
    # M5m
    reg("mask_modifiers", "voronoi_mask", f"{_LM}.m5_partition_mask:VoronoiMask", "self",
        "각 로봇의 목표 후보를 자기 분할 영역으로 한정(어느 정책에도 붙는 마스크 수정기)", ("RACER", "Hu 2020"),
        (), (), "implemented", plan_id="M5m", wave=2)
    # 3물결
    reg("coordination", "hungarian_assignment", f"{_LM}.m4:AssignmentCoordinator", "self",
        "같은 성분 안 로봇-후보 일대일 배정(정책 점수 행렬 위 헝가리안)", ("Ye 2022", "Cai 2024"),
        (), ("rules_ab",), "planned", plan_id="M4", wave=3)
    reg("comms", "priority_transport", f"{_LM}.m6:PriorityTransport", "self",
        "정보 나이, 변화분 우선순위 큐, 최근 의도 반복 전송(I2)", ("Otte 2020", "Chen 2020", "Xue 2026", "Zhang 2020"),
        ("info_structure:I2",), (), "planned", plan_id="M6", wave=3)
    reg("comms", "resync", f"{_LM}.m8:Resync", "self", "손실 뒤 재동기화(버전 벡터류, 카드 근거 없음)",
        (), (), (), "planned", plan_id="M8", wave=3)
    # 비학습 기준선(0단계)
    reg("policy", "r0_nearest", "sim2d_gen3.baselines:FrontierBaseline", "self",
        "전체 믿음 지도 위 최근접 frontier(Yamauchi형)", (), (), (), "implemented", plan_id="R0", learned=False,
        wave=0, factory_kwargs={"kind": "r0_nearest"})
    reg("policy", "r0b_cost_utility", "sim2d_gen3.baselines:FrontierBaseline", "self",
        "비용-효용(Burgard형, 원문 충실). 소규모 팀에서는 R0와 같은 목표를 내는 것이 원문 동작이다(F1 4절: 4대에서 200/200 같음)",
        (), (), (), "implemented", plan_id="R0b", learned=False, wave=0,
        factory_kwargs={"kind": "r0_cost_utility"})
    # [I1, F1 요청 2] 선언 변형: 비용을 센서 범위 단위로 정규화(baselines.VARIANT_KINDS). 원문과 다른 점은 describe()에 있다.
    reg("policy", "r0b_cost_utility_norm", "sim2d_gen3.baselines:FrontierBaseline", "self",
        "비용-효용 변형(F1 선언 변형): 비용 V를 cost_scale(기본 센서 범위 칸)로 나눔. 원문 대비 다른 점은 FrontierBaseline.describe",
        (), (), (), "implemented", plan_id="R0b_norm", learned=False, wave=0,
        factory_kwargs={"kind": "r0_cost_utility_norm"})
    reg("policy", "r1_local_window", "scripts.posttraining_frontier:select_actions", "self",
        "로컬 창 frontier 점수(미지 이웃 칸 수 - 0.1 x 창 안 최단 경로). 조정하지 않은 대리 기준", (), (), (),
        "implemented", plan_id="R1", learned=False, wave=0)
    reg("policy", "r2_distance_advantage", "sim2d_gen3.baselines:FrontierBaseline", "self",
        "distance-advantage 점수", ("Ericson 2025",), (), (), "implemented", plan_id="R2", learned=False, wave=0,
        factory_kwargs={"kind": "r2_distance_advantage"})
    reg("policy", "r3_voronoi", "sim2d_gen3.baselines:FrontierBaseline", "self",
        "성분 안 공간 분할 + 할당(RACER형, Hu 2020의 Voronoi형)", ("RACER", "Hu 2020"), (), (), "implemented",
        plan_id="R3", learned=False, wave=0, factory_kwargs={"kind": "r3_voronoi"})
    reg("coordination", "rules_ab", None, "self",
        "규칙 A(목표 양보)·B(통로 우선권). gen3 연결 위치 확인하지 못함", (), (), ("hungarian_assignment",),
        "planned", plan_id="R1+AB", learned=False, wave=0)


_register_defaults()

#: 계약 3절 표와 기준선의 ID 전체.
PLAN_TABLE_IDS = ("B0", "M1", "M2a", "M2b", "M2c", "M3", "M7a", "M7b", "M5m", "M4", "M6", "M8",
                  "R0", "R0b", "R1", "R2", "R3", "R1+AB")
#: 계약 3절 표 밖에서 더한 선언 변형(I1). 결과표에는 원래 ID와 구분해 보고한다.
VARIANT_PLAN_IDS = ("R0b_norm",)
