"""gen2 학습기 코어(계약: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 6절,
모듈 작성자 안내: ``docs/research/proposal/20261118_learn_module_contract.md``).

구성: ``protocols``(모듈 프로토콜), ``spec_adapter``(사전 spec -> 학습기 입력), ``assembly``(조립), ``policies``(B0 래퍼,
``SpatialPolicyV2``), ``buffer``, ``ppo``, ``rollout``, ``env_factory``, ``evaluate``, ``capacity``, ``state_io``,
``trainer``(``train_gen2``), ``run``(CLI), ``bench``(처리량), ``testing``(모듈 작성자용 공용 시험 도구), ``modules/``(모듈 구현).

이 패키지는 봉인 소스(``train.py``, ``model.py``, ``env.py`` 등)를 읽기·임포트만 한다.
"""
from .protocols import (INFO_CLASSES, ActionCodec, CriticModule, EpisodeConditions, LossModule, MaskModifier,
                        MethodBundle, ObservationModule, StepContext, TrainingDistribution)
from .policies import B0Policy, SpatialPolicyV2
from .spec_adapter import LearnConfig, SpecAdapterError, adapt
from .assembly import AssemblyError, assemble, batch_layout, build_policy

__all__ = ["ActionCodec", "CriticModule", "EpisodeConditions", "LossModule", "MaskModifier", "MethodBundle",
           "ObservationModule", "StepContext", "TrainingDistribution", "INFO_CLASSES", "B0Policy", "SpatialPolicyV2",
           "LearnConfig", "SpecAdapterError", "adapt", "AssemblyError", "assemble", "batch_layout", "build_policy"]
