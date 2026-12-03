"""
sensing.py — batched 2D lidar raycast map-reveal.

robot pose 에서 타입별 lidar(LoCoBot 16m/360°, Stretch 12m/287°) 를 쏴서
belief 그리드를 UNK→FREE/OCC 로 갱신(occlusion 처리: 첫 벽에서 ray 정지).
또한 정책 obs 용 per-beam scan range 를 반환.

핵심: fixed-step ray march.  각 ray 를 range 까지 n_steps 샘플 → free_mask gather →
'첫 벽 이전(+첫 벽)' 셀만 visible.  ground-truth free_mask 가 진실원.
"""
import math
import torch
from . import config as C


def _ray_steps(rng, cell):
    # 0.7·cell 간격 샘플 (셀 누락 없이 0.5·cell 대비 ~30% 적게 → reveal 가속)
    n = max(2, int(math.ceil(rng / (0.7 * cell))) + 1)
    return n


def reveal(gw, pos_xy, heading, update_belief=True, return_contrib=False):
    """pos_xy (E,R,2) world, heading (E,R) rad.  gw.belief in-place 갱신.
    반환: ranges_out (list R 의 (E,B_r) scan).  return_contrib=True 면 추가로
    contrib (list R 의 (E,H,W) bool: 각 로봇이 free 로 본 셀) — difference reward 용."""
    E, R = pos_xy.shape[0], pos_xy.shape[1]
    H, W, cell = gw.H, gw.W, gw.cell
    ox, oy = gw.origin
    dev = gw.belief.device
    free = gw.free_mask                                # (E,H,W) bool
    belief = gw.belief
    ranges_out = []
    contrib = [] if return_contrib else None

    for r in range(R):
        t = C.ROBOT_TYPE[r]
        spec = C.LIDAR[t]
        rng = spec["range"]
        B = spec["n_beams"]
        S = _ray_steps(rng, cell)
        # beam 각도 (E,B): heading + linspace(angle_min,angle_max)
        base = torch.linspace(spec["angle_min"], spec["angle_max"], B, device=dev)  # (B,)
        ang = heading[:, r:r + 1] + base[None, :]      # (E,B)
        cos = torch.cos(ang); sin = torch.sin(ang)     # (E,B)
        # step distances (S,)
        tt = torch.linspace(0.0, rng, S, device=dev)   # (S,)
        # sample world points (E,B,S)
        px = pos_xy[:, r, 0][:, None, None] + cos[:, :, None] * tt[None, None, :]
        py = pos_xy[:, r, 1][:, None, None] + sin[:, :, None] * tt[None, None, :]
        col = ((px - ox) / cell).floor().long()
        row = ((py - oy) / cell).floor().long()
        inb = (col >= 0) & (col < W) & (row >= 0) & (row < H)
        cc = col.clamp(0, W - 1); rr = row.clamp(0, H - 1)
        eidx = torch.arange(E, device=dev)[:, None, None].expand(E, B, S)
        samp_free = free[eidx, rr, cc] & inb           # (E,B,S) 범위밖=벽
        blocked = ~samp_free
        # 첫 벽 이전(+첫 벽)만 visible: exclusive prefix sum of blocked == 0
        excl = torch.cumsum(blocked.int(), dim=2) - blocked.int()
        seen = (excl == 0)                             # (E,B,S)
        reveal_free = seen & samp_free
        reveal_occ = seen & blocked & inb              # 첫 벽 셀(맵밖은 제외)
        # scan range = 첫 (맵 내부) 벽까지 거리.  맵 밖(inb=False)에서 멈춘 빔은 hit 아님 → full range.
        hit = seen & blocked & inb
        any_hit = hit.any(dim=2)
        first_hit_idx = torch.argmax(hit.int(), dim=2)  # 첫 True (없으면 0)
        rng_r = torch.where(any_hit, tt[first_hit_idx], torch.full_like(tt[first_hit_idx], rng))
        ranges_out.append(rng_r)                       # (E,B)

        flat = (eidx * (H * W) + rr * W + cc)           # (E,B,S) flat 셀 인덱스
        if update_belief:
            # scatter: FREE 먼저, OCC 나중(벽 우선).
            bflat = belief.view(-1)
            bflat[flat[reveal_free]] = C.FREE
            bflat[flat[reveal_occ]] = C.OCC
        if return_contrib:
            mr = torch.zeros(E * H * W, dtype=torch.bool, device=dev)
            mr[flat[reveal_free]] = True               # 이 로봇이 free 로 본 셀
            contrib.append(mr.view(E, H, W))
    return (ranges_out, contrib) if return_contrib else ranges_out
