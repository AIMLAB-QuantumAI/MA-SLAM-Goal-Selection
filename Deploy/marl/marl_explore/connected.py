"""
connected.py — 순수 torch connected-components (scipy 의존 제거; on-device, 컨테이너 이식성).

label_components(mask): 4-연결 라벨 전파(Jacobi min) → 각 성분은 그 셀들의 최소 flat-index 를
공통 라벨로 가진다(배경=BIG).  GPU 에서 배치 동작.  reset-time(reachable) / per-step(frontier)
양쪽에서 사용.  큰 맵은 반복수가 성분 지름에 비례 → GPU 에서 처리(호스트 CPU 는 느려도 정확).
"""
import torch


def label_components(mask, max_iter=4096, check_every=16, connectivity=8):
    """mask (E,H,W) bool → (labels (E,H,W) long, BIG int).
    fg 셀: 성분 최소 flat-index 라벨.  bg 셀: BIG.  min 전파(Jacobi).
    connectivity=8 기본 — planner 가 8-연결 주행이므로 frontier 군집/reachable 도 8-연결로 일치
    (대각으로만 이어진 frontier 사슬이 쪼개져 버려지는 문제 방지).  roll 시프트 + check_every 수렴검사."""
    E, H, W = mask.shape
    dev = mask.device
    BIG = H * W + 1
    idx = torch.arange(H * W, device=dev).view(1, H, W).expand(E, H, W).contiguous()
    lab = torch.where(mask, idx, torch.full_like(idx, BIG))
    nm = ~mask
    for it in range(max_iter):
        up = torch.roll(lab, 1, 1);  up[:, 0, :] = BIG
        dn = torch.roll(lab, -1, 1); dn[:, -1, :] = BIG
        lf = torch.roll(lab, 1, 2);  lf[:, :, 0] = BIG
        rt = torch.roll(lab, -1, 2); rt[:, :, -1] = BIG
        m = torch.minimum(torch.minimum(up, dn), torch.minimum(lf, rt))
        if connectivity == 8:
            ul = torch.roll(lab, (1, 1), (1, 2));   ul[:, 0, :] = BIG; ul[:, :, 0] = BIG
            ur = torch.roll(lab, (1, -1), (1, 2));  ur[:, 0, :] = BIG; ur[:, :, -1] = BIG
            dl = torch.roll(lab, (-1, 1), (1, 2));  dl[:, -1, :] = BIG; dl[:, :, 0] = BIG
            dr = torch.roll(lab, (-1, -1), (1, 2)); dr[:, -1, :] = BIG; dr[:, :, -1] = BIG
            m = torch.minimum(m, torch.minimum(torch.minimum(ul, ur), torch.minimum(dl, dr)))
        new = torch.minimum(lab, m)
        new[nm] = BIG
        if it % check_every == 0:
            if torch.equal(new, lab):
                break
        lab = new
    return lab, BIG


def reachable_from_seeds(free_mask, seeds_rc):
    """free_mask (E,H,W) bool, seeds_rc list[(row,col)] (env 공통) →
    reach_mask (E,H,W) bool : seed 가 속한 성분들의 합집합."""
    E, H, W = free_mask.shape
    dev = free_mask.device
    lab, BIG = label_components(free_mask)
    reach = torch.zeros_like(free_mask)
    eidx = torch.arange(E, device=dev)
    for (r, c) in seeds_rc:
        r = max(0, min(H - 1, r)); c = max(0, min(W - 1, c))
        seed_lab = lab[eidx, r, c]                          # (E,)
        valid = free_mask[eidx, r, c]                       # seed 가 free 인 env 만
        reach |= (lab == seed_lab[:, None, None]) & valid[:, None, None]
    return reach


def cluster_stats(mask, gw, k, min_size, cluster_cell=1.0):
    """frontier mask (E,H,W) → centroids world (E,k,2) f32, valid (E,k) bool, sizes (E,k) f32.
    **완전 벡터화 grid-pool 클러스터링**(option 나 의 빠른 변형; per-env loop·CC Jacobi 제거):
      - frontier 를 ~cluster_cell[m] 코어스 셀로 pool → 셀별 frontier 질량(cnt) + 질량가중 centroid
      - cnt 상위 k개 코어스 셀 = 클러스터(centroid 는 그 안 frontier 무게중심).  snap 은 cost_to 처리.
    CC 대비: 긴 frontier 선이 여러 bin → 여러 centroid (goal 선택엔 오히려 세밀). parity test 는 D1."""
    E, H, W = mask.shape
    dev = mask.device
    ox, oy = gw.origin
    p = max(1, int(round(cluster_cell / gw.cell)))          # coarse 셀당 native 셀 수
    Hc, Wc = H // p, W // p
    f = mask[:, :Hc * p, :Wc * p].float()                   # crop to 정수배
    yy = torch.arange(H, device=dev).float()[:Hc * p]
    xx = torch.arange(W, device=dev).float()[:Wc * p]
    fy = f * yy[None, :, None]                              # row-weighted
    fx = f * xx[None, None, :]

    def poolsum(t):                                         # (E, Hc*p, Wc*p) → (E,Hc,Wc)
        return t.view(E, Hc, p, Wc, p).sum(dim=(2, 4))
    cnt = poolsum(f)                                        # (E,Hc,Wc) frontier 수
    cr = poolsum(fy) / cnt.clamp(min=1.0)                   # 질량가중 row
    cc = poolsum(fx) / cnt.clamp(min=1.0)                   # 질량가중 col
    flat = cnt.reshape(E, -1)
    kk = min(k, flat.shape[1])
    topv, topi = flat.topk(kk, dim=1)                       # (E,kk) 상위 코어스 셀
    cr_k = cr.reshape(E, -1).gather(1, topi)
    cc_k = cc.reshape(E, -1).gather(1, topi)
    cents = torch.zeros(E, k, 2, device=dev)
    valid = torch.zeros(E, k, dtype=torch.bool, device=dev)
    sizes = torch.zeros(E, k, device=dev)
    cents[:, :kk, 0] = ox + (cc_k + 0.5) * gw.cell
    cents[:, :kk, 1] = oy + (cr_k + 0.5) * gw.cell
    sizes[:, :kk] = topv
    valid[:, :kk] = topv >= min_size
    return cents, valid, sizes
