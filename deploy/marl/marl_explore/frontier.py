"""
frontier.py — 프론티어 검출(option 나) + 클러스터링 → centroid 액션 후보.

frontier cell = FREE 이면서 4-이웃에 UNK 가 있는 셀 (탐색경계).
conv-stencil 로 마스크 한 번에 구하고, connected-components 로 군집화해
각 군집 centroid 를 액션 후보로 반환 (E,K,2) world + valid mask (E,K).

NOTE(D1): 실제 getfrontier(RRT+MeanShift / OpenCV) 와의 centroid-분포 parity 는
학습 후 deploy-parity 게이트에서 검증(여기선 빠른 conv-CC 로 진행).
"""
import torch
import torch.nn.functional as Fnn
from . import config as C
from .connected import cluster_stats


_NB4 = torch.tensor([[0, 1, 0], [1, 0, 1], [0, 1, 0]], dtype=torch.float32)


def frontier_mask(belief):
    """belief (E,H,W) int8 → frontier bool (E,H,W).  FREE ∧ (4-이웃에 UNK)."""
    free = (belief == C.FREE).float()[:, None]            # (E,1,H,W)
    unk = (belief == C.UNK).float()[:, None]
    k = _NB4.to(belief.device)[None, None]
    unk_adj = Fnn.conv2d(unk, k, padding=1)[:, 0] > 0.5   # (E,H,W) 이웃에 UNK 존재
    return (free[:, 0] > 0.5) & unk_adj


def detect(gw, k=C.K):
    """belief → (centroids world (E,k,2), valid (E,k), sizes (E,k)).  torch CC 클러스터링."""
    fm = frontier_mask(gw.belief)
    return cluster_stats(fm, gw, k=k, min_size=C.MIN_FRONTIER_CLUSTER)


def info_gain_disk(gw, centroids, radius=1.0):
    """각 centroid 주변 radius[m] 원 안 UNK 셀 수 (≈ 그 frontier 탐색 시 새로 밝혀질 양).
    reward 의 Δarea / assigner informationGain 과 동일 의미 → cluster cell-count 보다 좋은 신호.
    반환 (E,K) float [cells].  (MARL_DESIGN: info_radius=1.0m)"""
    belief = gw.belief
    E, H, W = belief.shape
    dev = belief.device
    unk = (belief == C.UNK).float()[:, None]
    rc = max(1, int(round(radius / gw.cell)))
    # separable box sum (2× 1D conv, O(H·W·k)) — disk 대비 ~k× 빠름. 휴리스틱 feature 라 box 로 충분.
    kx = torch.ones((1, 1, 1, 2 * rc + 1), device=dev)
    ky = torch.ones((1, 1, 2 * rc + 1, 1), device=dev)
    dens = Fnn.conv2d(Fnn.conv2d(unk, kx, padding=(0, rc)), ky, padding=(rc, 0))[:, 0]   # (E,H,W) box 내 UNK 수
    ox, oy = gw.origin
    col = ((centroids[..., 0] - ox) / gw.cell).floor().long().clamp(0, W - 1)
    row = ((centroids[..., 1] - oy) / gw.cell).floor().long().clamp(0, H - 1)
    eidx = torch.arange(E, device=dev)[:, None].expand(E, centroids.shape[1])
    return dens[eidx, row, col], float((2 * rc + 1) ** 2)               # (E,K), box 셀수(정규화용)


def free_density_at(gw, centroids, radius=0.6):
    """centroid 주변 radius[m] 원 안 FREE 비율 (openness; 0=구석/벽, 1=열린 공간).  (E,K) ∈[0,1].
    B1: 정책이 '막다른 구석 frontier' vs '열린 공간 frontier' 를 구분하도록."""
    belief = gw.belief
    E, H, W = belief.shape
    dev = belief.device
    free = (belief == C.FREE).float()[:, None]
    rc = max(1, int(round(radius / gw.cell)))
    yy, xx = torch.meshgrid(torch.arange(2 * rc + 1, device=dev),
                            torch.arange(2 * rc + 1, device=dev), indexing="ij")
    disk = (((yy - rc) ** 2 + (xx - rc) ** 2) <= rc * rc).float()[None, None]
    dens = Fnn.conv2d(free, disk, padding=rc)[:, 0] / float(disk.sum())
    ox, oy = gw.origin
    col = ((centroids[..., 0] - ox) / gw.cell).floor().long().clamp(0, W - 1)
    row = ((centroids[..., 1] - oy) / gw.cell).floor().long().clamp(0, H - 1)
    eidx = torch.arange(E, device=dev)[:, None].expand(E, centroids.shape[1])
    return dens[eidx, row, col]                                         # (E,K)
