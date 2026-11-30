"""지도 스위트와 설정으로 ``Gen3Env``를 만든다. ``scripts/gen3/eval_suite.py``의 지도 로드(``Suite``), 환경 인자
(``env_kwargs``, 미터 단위 변환 ``DEFAULT_METRES``), 링크 시드 소금(``map_salt``), 규약 생성(``make_protocol``)을 **그대로
임포트해** 쓴다. 학습 환경과 평가 환경이 같은 함수에서 나온다.

지도는 환경 생성 때 고정되므로(``map_source``) 지도마다 환경 하나를 만들고 최근 사용 순으로 ``env_cache_size``개를
캐시한다. 에피소드마다 ``reset(seed, options={"gen2": ...})``로 링크 프로필·규약·지도 메시지 드롭을 바꾼다.

보류 집합(``test_*``)은 ``unlock_record``(eval_suite의 ``FROZEN`` 규칙)가 있을 때만 연다. 학습·선택 경로는 보류 집합을
아예 받지 않는다(``for_training``/``for_selection``이 즉시 오류).
"""
from __future__ import annotations

import importlib.util
import sys
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import numpy as np

from .spec_adapter import LearnConfig, SpecAdapterError, is_held_out

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVAL_SUITE_PATH = PROJECT_ROOT / "scripts" / "gen3" / "eval_suite.py"
_EVAL_SUITE_MODULE = "sim2d_gen3_learn_eval_suite"


def load_eval_suite():
    """``scripts/gen3/eval_suite.py``(패키지가 아닌 스크립트)를 경로로 한 번 임포트한다."""
    if _EVAL_SUITE_MODULE in sys.modules:
        return sys.modules[_EVAL_SUITE_MODULE]
    spec = importlib.util.spec_from_file_location(_EVAL_SUITE_MODULE, EVAL_SUITE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[_EVAL_SUITE_MODULE] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(_EVAL_SUITE_MODULE, None)
        raise
    return module


def load_run_naming():
    """루트 ``run_naming.py``(이름은 이 모듈로만 만든다)."""
    try:
        import run_naming  # noqa: WPS433
        return run_naming
    except ImportError:
        path = PROJECT_ROOT / "run_naming.py"
        spec = importlib.util.spec_from_file_location("run_naming", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def reward_config(name: str):
    from sim2d import presets
    return presets.reward_preset(name)


def protocol_config(name: str, encoding: str = "json", routing: str = "etx", profile: Optional[str] = None):
    """규약 설정. ``profile``이 legacy 프로필(``experiment.levels.LEGACY_PROFILES``)이면 ``levels.protocol_overrides``
    (ACK 10초)를 붙인다(F1 요청 1, I1). 프로필을 주지 않거나 이름이 아니면 예전과 같다."""
    from sim2d_gen3.transport import ProtocolConfig
    kw: Dict[str, Any] = {}
    if isinstance(profile, str):
        from sim2d_gen3.experiment.levels import protocol_overrides
        kw.update(protocol_overrides(profile, name))
    return ProtocolConfig(name, encoding=encoding, routing=routing, **kw)


def harness_setup_env(cfg: LearnConfig) -> Dict[str, Any]:
    """eval_suite ``env_kwargs``에 넘길 정책 설정(``setup``)의 환경 부분. 체크포인트에도 같은 값을 적는다."""
    return {"env": {"spawn_mode": cfg.team["spawn_mode"], "reward_config": reward_config(cfg.learn["reward_preset"])},
            "metres": {"comm_range_m": float(cfg.learn["comm_range_m"]),
                       "sensor_range_m": float(cfg.learn["sensor_range_m"]),
                       "travel_distance_m": float(cfg.learn["travel_distance_m"])}}


class EnvFactory:
    """한 지도 집합의 ``Gen3Env`` 공급기.

    ``purpose``: ``train``(학습 지도, ``course.train_max_maps``·``families``·``map_seed_policy`` 적용), ``select``(선택 지도,
    ``learn.select_max_maps``), ``eval``(평가, 보류 집합은 ``unlock_record`` 필요).
    """

    def __init__(self, cfg: LearnConfig, split: str, purpose: str, *, max_maps: Optional[int] = None,
                 unlock_record: Optional[str] = None, horizon: Optional[int] = None) -> None:
        if purpose not in ("train", "select", "eval"):
            raise ValueError("purpose must be train, select or eval")
        if purpose in ("train", "select") and is_held_out(split):
            raise SpecAdapterError(f"보류 집합 {split!r}은 {purpose} 경로에 들어올 수 없다(F10).")
        self.h = load_eval_suite()
        self.unlock = self.h.require_unlock(split, unlock_record)    # held-out: FROZEN record or RuntimeError
        self.cfg, self.split, self.purpose = cfg, split, purpose
        self.horizon = int(horizon if horizon is not None else cfg.max_episode_steps)
        profile = int(cfg.team["suite_team_profile"])
        self.suite = self.h.Suite(cfg.suite_dir, split, profile, None)
        ids = list(self.suite.ids)
        families = cfg.course.get("families")
        if families:
            ids = [i for i in ids if self.suite.records[i].get("family") in set(families)]
        if purpose == "train":
            if cfg.course["map_seed_policy"] == "seeded_shuffle":
                order = np.random.default_rng(int(cfg.course["map_seed"])).permutation(len(ids))
                ids = [ids[i] for i in order]
            limit = cfg.course.get("train_max_maps")
        else:
            limit = max_maps
        if limit is not None:
            ids = ids[:int(limit)]
        if not ids:
            raise SpecAdapterError(f"{split}에서 쓸 지도가 없다(families={families}, limit={limit}).")
        self.ids: List[str] = ids
        self.setup = harness_setup_env(cfg)
        self._args = SimpleNamespace(agents=cfg.n_robots, horizon=self.horizon,
                                     target_coverage=float(cfg.eval["coverage_target"]),
                                     encoding=cfg.link["train_encoding"], routing="etx")
        self._cache: "OrderedDict[str, Any]" = OrderedDict()
        self.cache_size = int(cfg.learn["env_cache_size"])
        self.constructed = 0
        self.realized: Dict[str, Dict[str, Any]] = {}

    def default_protocol(self):
        return protocol_config(self.cfg.link["train_protocols"][0], self.cfg.link["train_encoding"],
                               profile=self.cfg.link["train_profiles"][0])

    def env(self, map_id: str):
        map_id = str(map_id)
        if map_id not in self.ids:
            raise SpecAdapterError(f"지도 {map_id!r}은 이 공급기({self.split}, {self.purpose})의 지도 목록에 없다.")
        if map_id in self._cache:
            self._cache.move_to_end(map_id)
            return self._cache[map_id]
        from sim2d.coordination import CoordinationConfig
        from sim2d_gen3.env import Gen3Env
        loaded = self.suite.load(map_id)
        kw = self.h.env_kwargs(self._args, self.setup, loaded.metadata)
        env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**self.h.RULES["off"]),
                      link_profile=self.cfg.link["train_profiles"][0], protocol=self.default_protocol(),
                      link_seed_salt=self.h.map_salt(map_id), **kw)
        env.gen3_map_metadata = dict(loaded.metadata)
        self.constructed += 1
        self.realized[map_id] = {"lidar_radius": int(env.lidar_radius),
                                 "max_travel_per_decision": int(env.max_travel_per_decision),
                                 "local_window": int(env.local_window), "aux_dim": int(env.aux_dim)}
        self._cache[map_id] = env
        while len(self._cache) > self.cache_size:
            _, old = self._cache.popitem(last=False)
            try:
                old.close()
            except Exception:  # noqa: BLE001
                pass
        return env

    def team_mismatch(self, map_id: str) -> List[str]:
        """spec ``team``의 칸 단위 값과 미터 변환으로 실현된 값이 다르면 설명 목록(eval_suite와 같은 방식이 우선)."""
        real = self.realized.get(str(map_id))
        if real is None:
            return []
        out = []
        for key, team_key in (("lidar_radius", "lidar_radius_cells"), ("max_travel_per_decision", "max_travel_per_decision")):
            want = self.cfg.team.get(team_key)
            if want is not None and int(want) != real[key]:
                out.append(f"team.{team_key}={want}이지만 eval_suite 방식(미터 변환)으로 실현된 값은 {real[key]}이다; "
                           f"학습과 평가는 실현 값을 쓴다")
        return out

    def close(self) -> None:
        for env in self._cache.values():
            try:
                env.close()
            except Exception:  # noqa: BLE001
                pass
        self._cache.clear()


__all__ = ["EnvFactory", "load_eval_suite", "load_run_naming", "harness_setup_env", "reward_config",
           "protocol_config", "EVAL_SUITE_PATH"]
