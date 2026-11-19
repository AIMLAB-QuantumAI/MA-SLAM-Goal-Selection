"""gen2 실험 설정층(계약: docs/research/stage1_experiment_framework_plan_20261118.md 1~5절).

노트북 사용 예::

    from sim2d_gen2.experiment import ExperimentSpec, build_matrix
    spec = ExperimentSpec.preset("b0_nominal").with_(**{"team.n_robots": 32})
    print(spec.describe())
    report = spec.validate()
    m = build_matrix(spec, {"method.preset": ["m2a_guidance_channels", "m3_privileged_critic"]})

이 패키지는 ``torch``, ``sim2d_gen2.env``, ``sim2d_gen2.learn``을 임포트하지 않는다.
"""
from .spec import (ExperimentSpec, TeamSpec, CourseSpec, LinkSpec, MethodSpec, FairnessSpec, TrainSpec, EvalSpec,
                   TargetsSpec, ProvenanceSpec, Finding, ValidationReport, SpecError, SpecTypeError,
                   resolve_suite_dir, load_run_naming)
from .levels import (LinkCondition, LEVELS, GENERALIZATION_GRID, register_condition, get_condition,
                     classify_condition, generalization_grid, verify_levels, training_distribution_of)
from .registry import register_module, get_module, modules, resolve, check_registry, derive_info_class
from .fairness import validate, check_capacity, CHECKS
from .presets import get_preset, list_presets, preset_names, register_preset
from .matrix import ArmMatrix, build_matrix, apply_preset, stage1_matrix
from .describe import describe, describe_matrix, module_options_table
from .budget import BudgetError, effective_decisions
from .manifest import ManifestMismatchError, run_manifest, verify_manifest

__all__ = [
    "ExperimentSpec", "TeamSpec", "CourseSpec", "LinkSpec", "MethodSpec", "FairnessSpec", "TrainSpec", "EvalSpec",
    "TargetsSpec", "ProvenanceSpec", "Finding", "ValidationReport", "SpecError", "SpecTypeError",
    "resolve_suite_dir", "load_run_naming", "LinkCondition", "LEVELS", "GENERALIZATION_GRID", "register_condition",
    "get_condition", "classify_condition", "generalization_grid", "verify_levels", "register_module", "get_module",
    "modules", "resolve", "check_registry", "derive_info_class", "validate", "check_capacity", "CHECKS",
    "get_preset", "list_presets", "preset_names", "register_preset", "ArmMatrix", "build_matrix", "apply_preset",
    "stage1_matrix", "describe", "describe_matrix", "module_options_table",
    # F2(2026-11-19): 실제 예산, 실행 manifest, 실제 학습 분포
    "effective_decisions", "BudgetError", "run_manifest", "verify_manifest", "ManifestMismatchError",
    "training_distribution_of",
]
