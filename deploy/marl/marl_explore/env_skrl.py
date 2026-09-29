"""
env_skrl.py — ExploreMARLEnv 를 skrl multi-agent(MAPPO/CTDE) 인터페이스로 어댑트.

제공: possible_agents, observation_spaces/action_spaces/shared_observation_spaces,
reset()→(obs_dict, info{shared_states}), step(actions_dict)→(obs,rew,term,trunc,info{shared_states}),
state().  per-agent 정책 obs = [cand|scalars|type|mask] (models.CandidatePolicyNet 가 unpack),
shared state(critic) = [pooled gmap|joint robot|centroid 요약].
"""
import gymnasium as gym
import numpy as np
import torch
import torch.nn.functional as F
from . import config as C
from .env import ExploreMARLEnv
from . import models as M

AGENTS = ["locobot_0", "locobot_1", "locobot_2", "stretch_0"]   # 순서 = robot index 0..3


class ExploreMARLEnvSKRL:
    def __init__(self, num_envs, device="cpu", **kw):
        self.env = ExploreMARLEnv(num_envs, device=device, **kw)
        self.device = torch.device(device)
        self.num_envs = num_envs
        self.possible_agents = list(AGENTS)
        self.agents = list(AGENTS)
        self.num_agents = len(AGENTS)
        self.max_num_agents = len(AGENTS)
        pdim = M.policy_obs_dim(); sdim = M.critic_state_dim()
        ospace = gym.spaces.Box(-np.inf, np.inf, (pdim,), np.float32)
        sspace = gym.spaces.Box(-np.inf, np.inf, (sdim,), np.float32)
        aspace = gym.spaces.Discrete(C.N_ACTIONS)
        self.observation_spaces = {a: ospace for a in AGENTS}
        self.action_spaces = {a: aspace for a in AGENTS}
        self.state_spaces = {a: sspace for a in AGENTS}   # skrl 2.x: 공유 전역 state space
        self._shared = None                               # 최신 공유 state 텐서 (E,sdim)
        self._state = None                                # {agent: 공유 state} (env.state() 반환)
        self._pack(self.env.get_obs())                    # _state 초기화(reset 전 state() 호출 대비)

    # convenience single-agent props (wrapper __getattr__ 호환)
    @property
    def observation_space(self): return self.observation_spaces[AGENTS[0]]
    @property
    def action_space(self): return self.action_spaces[AGENTS[0]]
    @property
    def state_space(self): return self.state_spaces[AGENTS[0]]

    # ---------------------------------------------------------------- pack
    def _pack(self, obs):
        """env.get_obs() dict → (per-agent obs dict, shared_state (E,sdim))."""
        E = self.num_envs
        cand = obs["cand"]; mask = obs["mask"].float()
        scal = obs["scalars"]; rtype = obs["robot_type"]; scan = obs["scan"]
        out = {}
        for r, a in enumerate(AGENTS):
            # 순서 = models.CandidatePolicyNet.unpack: [cand | scalars | scan | type | mask]
            v = torch.cat([cand[:, r].reshape(E, -1), scal[:, r], scan[:, r], rtype[:, r], mask[:, r]], dim=-1)
            out[a] = v.to(self.device)
        # shared state
        gmap = self.env._global_map()                                   # (E,5,128,128)
        gp = F.adaptive_max_pool2d(gmap, (M.GP, M.GP)).reshape(E, -1)    # (E,5*GP*GP)
        ox, oy = self.env.gw.origin
        ex, ey = self.env.gw.W * self.env.gw.cell, self.env.gw.H * self.env.gw.cell
        pos = self.env.pos                                              # (E,R,2)
        posn = torch.stack([(pos[..., 0] - ox) / ex, (pos[..., 1] - oy) / ey], dim=-1)  # (E,R,2)
        joint = torch.cat([posn, self.env.type_onehot[None].expand(E, C.R, 2)], dim=-1).reshape(E, -1)
        # centroid 요약 (E,K,FC): cx_n,cy_n,mean_cost_n,info_g,reach_any,valid
        cents = self.env._cents
        cxn = (cents[..., 0] - ox) / ex; cyn = (cents[..., 1] - oy) / ey
        cost_n = (self.env._cost.clamp(max=C.MAX_GOAL_COST) / C.MAX_GOAL_COST).mean(1)   # (E,K)
        reach_any = (self.env._cost < C.MAX_GOAL_COST).any(1).float()
        info_g = (self.env._csize / 50.0).clamp(max=1.0)
        validf = self.env._cvalid.float()
        cent = torch.stack([cxn, cyn, cost_n, info_g, reach_any, validf], dim=-1).reshape(E, -1)
        shared = torch.cat([gp, joint, cent], dim=-1).to(self.device)   # (E,sdim)
        self._shared = shared
        self._state = {a: shared for a in AGENTS}       # skrl 2.x: env.state() 가 반환할 dict
        return out, shared

    def state(self):
        """skrl 2.x: 공유 전역 state dict {agent: (E,sdim)} (CTDE; 모든 에이전트 동일 전역 state)."""
        return self._state

    # ---------------------------------------------------------------- API
    def reset(self):
        obs = self.env.reset()
        per, _ = self._pack(obs)                         # _pack 이 self._state 갱신
        return per, {}

    def set_tentative_and_repack(self, actions):
        """N-pass autoregressive(사용자 제안 2026-06-15): actions dict → committed_goal 갱신(주행X)
        후 obs 재계산. 반환 obs 의 d_other_cg 가 '다른 로봇의 잠정 현재 goal'을 반영 → 다음 pass 결정이
        서로 안 겹치게(분산). N=로봇수 만큼 반복하면 수렴; 마지막 pass 를 step/record 에 사용."""
        a = torch.stack([actions[ag].reshape(-1).long() for ag in AGENTS], dim=1).to(self.env.device)
        self.env.apply_tentative(a)
        per, _ = self._pack(self.env.get_obs())          # _pack 이 self._state 도 갱신
        return per

    def step(self, actions):
        # actions: dict agent → (E,) or (E,1) long
        a = torch.stack([actions[ag].reshape(-1).long() for ag in AGENTS], dim=1)  # (E,R)
        obs, rew, term, trunc, info = self.env.step(a.to(self.env.device))
        per, _ = self._pack(obs)                         # self._state = post-step 공유 state
        # 내부 auto-reset 가 done env 에 reset-obs/state 를 next 로 돌려주므로, skrl GAE 가 그 경계에서
        # bootstrap 하지 않도록 truncation 을 terminal 로 합침(terminated=term|trunc, truncated=0).
        # → 모든 episode 경계에서 not_done=0 → reset-state value 가 advantage 에 안 섞임(블로커 해소).
        # (truncation=시간초과를 terminal 취급: coverage task 에서 타당. time_limit_bootstrap 도 off.)
        done = (term | trunc)
        zeros = torch.zeros_like(done)
        rew_d = {ag: rew[:, r:r + 1].to(self.device) for r, ag in enumerate(AGENTS)}
        term_d = {ag: done[:, None].to(self.device) for ag in AGENTS}
        trunc_d = {ag: zeros[:, None].to(self.device) for ag in AGENTS}
        cov = info["coverage"].float()
        coll = info["collided"].float() if "collided" in info else torch.zeros_like(rew)  # (E,R)
        out_info = {"coverage": info["coverage"], "collided": info.get("collided"),
                    "episode": {"coverage": cov.mean(), "explored_frac": cov.mean(),
                                "collision_rate": coll.mean()}}  # trainer TB 로깅 (충돌율 추이)
        return per, rew_d, term_d, trunc_d, out_info

    def render(self, *a, **k):
        return None

    def close(self):
        return None
