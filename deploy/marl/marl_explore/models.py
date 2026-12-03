"""
models.py — MAPPO/CTDE 신경망 (skrl Model 호환, 단 torch 단독으로도 검증 가능).

설계(MARL_DESIGN §4·§5):
  - 정책 = per-centroid scoring + IDLE → (K+1) masked categorical.
  - grouped parameter sharing: 타입별 정책 가중치 분리(P_L: LoCoBot×3 공유, P_S: Stretch).
    여기선 '하나의 backbone + robot_type onehot 입력' 으로 type-conditioning,
    그리고 train_mappo.py 에서 타입별로 별도 인스턴스를 두어 가중치도 분리(grouped)한다.
  - 중앙집중 critic(CTDE): global pooled map(CNN) + joint robot state + centroid 요약 → V(s).

정책 obs(flat per agent, env_skrl 가 패킹):
   [ cand(K*Fc) | scalars(Sg) | type(2) | mask(K+1) ]     (mask 는 logit masking 용)
critic state(flat, 공유):
   [ gmap_pool(5*Gp*Gp) | joint_robot(R*Rj) | cent(K*Fc) ]
"""
import torch
import torch.nn as nn
import torch.nn.functional as F
from . import config as C

FC = 13                     # 정책 cand feature dim (B1: 6→12; +committed-goal 거리 2026-06-14: 12→13)
CENT_FC = 6                 # critic 의 centroid 요약 dim (정책 FC 와 분리; env_skrl._pack 이 6-d 생성)
SG = 3                      # scalars dim
SCAN = 16                   # B2: per-agent lidar scan 섹터 수 (= config.SCAN_SECTORS)
RTYPE = 2
GP = 16                     # critic 용 global map pooling 한 변
RJ = 4                      # critic joint per-robot dim: pos_n(2)+type(2)


# --------------------------------------------------------------------------- #
# 정책: per-centroid scoring head (masked categorical)
# --------------------------------------------------------------------------- #
class CandidatePolicyNet(nn.Module):
    """obs_flat → (K+1) masked logits.  타입 하나당 한 인스턴스(grouped sharing)."""
    def __init__(self, k=C.K, hidden=128):
        super().__init__()
        self.k = k
        ctx = SG + SCAN + RTYPE                            # 후보-비의존 컨텍스트(+lidar scan B2)
        self.ctx = nn.Sequential(nn.Linear(ctx, hidden), nn.ELU(),
                                 nn.Linear(hidden, hidden), nn.ELU())
        # per-centroid: [cand(FC) ⊕ ctx(hidden)] → score
        self.scorer = nn.Sequential(nn.Linear(FC + hidden, hidden), nn.ELU(),
                                    nn.Linear(hidden, 1))
        self.idle = nn.Sequential(nn.Linear(hidden, hidden // 2), nn.ELU(),
                                  nn.Linear(hidden // 2, 1))

    @staticmethod
    def unpack(obs, k=C.K):
        n_cand = k * FC
        cand = obs[:, :n_cand].view(-1, k, FC)
        i = n_cand
        scalars = obs[:, i:i + SG]; i += SG
        scan = obs[:, i:i + SCAN]; i += SCAN
        rtype = obs[:, i:i + RTYPE]; i += RTYPE
        mask = obs[:, i:i + k + 1]                        # (B,K+1) 1=valid
        return cand, scalars, scan, rtype, mask

    def forward(self, obs):
        cand, scalars, scan, rtype, mask = self.unpack(obs, self.k)
        B = obs.shape[0]
        ctx = self.ctx(torch.cat([scalars, scan, rtype], dim=-1))    # (B,hidden)
        ctx_k = ctx[:, None, :].expand(B, self.k, ctx.shape[-1])     # (B,K,hidden)
        s = self.scorer(torch.cat([cand, ctx_k], dim=-1))[..., 0]    # (B,K)
        idle = self.idle(ctx)                                        # (B,1)
        logits = torch.cat([s, idle], dim=-1)                        # (B,K+1)
        # IDLE(마지막) 슬롯은 항상 유효 보장 → 전 행 마스킹(softmax/log_prob NaN) 방지(defense-in-depth)
        mask = mask.clone(); mask[:, -1] = 1.0
        logits = logits.masked_fill(mask < 0.5, -1e9)                # invalid → ~-inf (유효 1개 이상 보장)
        return logits


# --------------------------------------------------------------------------- #
# 중앙집중 critic
# --------------------------------------------------------------------------- #
class CentralizedCriticNet(nn.Module):
    def __init__(self, k=C.K, hidden=256, gp=GP):
        super().__init__()
        self.k = k; self.gp = gp
        self.cnn = nn.Sequential(
            nn.Conv2d(5, 16, 3, 2, 1), nn.ELU(),         # gp→gp/2
            nn.Conv2d(16, 32, 3, 2, 1), nn.ELU(),        # →gp/4
            nn.Flatten())
        cnn_out = 32 * (gp // 4) * (gp // 4)
        joint = C.R * RJ + k * CENT_FC
        self.head = nn.Sequential(
            nn.Linear(cnn_out + joint, hidden), nn.ELU(),
            nn.Linear(hidden, hidden), nn.ELU(),
            nn.Linear(hidden, 1))

    def unpack(self, state):
        gp = self.gp
        n_map = 5 * gp * gp
        gmap = state[:, :n_map].view(-1, 5, gp, gp)
        i = n_map
        joint = state[:, i:i + C.R * RJ]; i += C.R * RJ
        cent = state[:, i:i + self.k * CENT_FC]
        return gmap, joint, cent

    def forward(self, state):
        gmap, joint, cent = self.unpack(state)
        g = self.cnn(gmap)
        return self.head(torch.cat([g, joint, cent], dim=-1))        # (B,1)


# obs/state 평탄화 dim (env_skrl 와 공유)
def policy_obs_dim(k=C.K):
    return k * FC + SG + SCAN + RTYPE + (k + 1)

def critic_state_dim(k=C.K, gp=GP):
    return 5 * gp * gp + C.R * RJ + k * CENT_FC
