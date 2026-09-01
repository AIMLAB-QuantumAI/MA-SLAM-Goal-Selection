"""
gridworld.py — batched occupancy grid state (E envs) + 맵 로드/리샘플 + reachable-area BFS.

핵심 텐서 (모두 device 위, 배치 E):
  free_mask  (E,H,W) bool   : ground-truth 통행가능(True=free).  reveal/충돌/planner 의 진실.
  belief     (E,H,W) int8   : 로봇이 '발견한' 상태 {UNK,FREE,OCC}.  obs/frontier 의 입력.
  reach_mask (E,H,W) bool   : spawn 에서 BFS-flood 한 도달가능 free (coverage 분모).

규약은 config.py 참조.  world↔grid 변환은 GridWorld.world_to_grid / grid_to_world.
"""
import math
import numpy as np
import torch
import torch.nn.functional as Fnn

from . import config as C


# --------------------------------------------------------------------------- #
# PGM 로드 (호스트 numpy) → free_mask numpy (row 0 = world bottom)
# --------------------------------------------------------------------------- #
def load_pgm_free(pgm_path, yaml_path):
    """ROS occupancy pgm → (free_np bool [H,W], res, origin(x,y)).
    PGM 은 위→아래 저장이므로 ROS 관례(아래=row0)로 vflip 한다."""
    with open(pgm_path, "rb") as f:
        head = f.read()
    # P2(ascii) 만 지원 (map_pohang_open 는 P2)
    txt = head.decode("latin-1")
    toks = txt.split()
    assert toks[0] == "P2", f"only P2 supported, got {toks[0]}"
    w, h, mx = int(toks[1]), int(toks[2]), int(toks[3])
    arr = np.array(toks[4:4 + w * h], dtype=np.int32).reshape(h, w)
    # yaml
    res, ox, oy, occ_th, free_th, negate = 0.05, 0.0, 0.0, 0.65, 0.196, 0
    for line in open(yaml_path):
        line = line.strip()
        if line.startswith("resolution:"):
            res = float(line.split(":")[1])
        elif line.startswith("origin:"):
            nums = line.split("[")[1].split("]")[0].split(",")
            ox, oy = float(nums[0]), float(nums[1])
        elif line.startswith("occupied_thresh:"):
            occ_th = float(line.split(":")[1])
        elif line.startswith("free_thresh:"):
            free_th = float(line.split(":")[1])
        elif line.startswith("negate:"):
            negate = int(line.split(":")[1])
    # occupancy prob p = (255 - val)/255  (negate=0).  free if p < free_th.
    p = (255.0 - arr) / 255.0
    if negate:
        p = 1.0 - p
    free = p < free_th                       # True = free
    free = np.flipud(free).copy()            # 위→아래 저장 → 아래(row0)
    return free, res, (ox, oy)


# --------------------------------------------------------------------------- #
# GridWorld : 배치 환경 그리드 상태
# --------------------------------------------------------------------------- #
class GridWorld:
    """E개 환경의 occupancy/belief/reachable 그리드를 보관·갱신.
    map_pohang_open 같은 고정 맵 또는 (추후) procedural 맵으로 reset."""

    def __init__(self, num_envs, device, cell=C.CELL):
        self.E = num_envs
        self.device = device
        self.cell = cell
        self.H = self.W = 0
        self.origin = (0.0, 0.0)            # world coord of grid (row0,col0) corner
        self.free_mask = None              # (E,H,W) bool
        self.belief = None                 # (E,H,W) int8
        self.reach_mask = None             # (E,H,W) bool
        self.reach_area = None             # (E,) float  [m²]  분모

    # ---- 좌표 변환 (배치) ----
    def world_to_grid(self, xy):
        """xy (...,2) world m → (col,row) long.  out of range 는 clamp 안 함(호출측 마스크)."""
        ox, oy = self.origin
        col = ((xy[..., 0] - ox) / self.cell).floor().long()
        row = ((xy[..., 1] - oy) / self.cell).floor().long()
        return col, row

    def grid_to_world(self, col, row):
        ox, oy = self.origin
        x = ox + (col.float() + 0.5) * self.cell
        y = oy + (row.float() + 0.5) * self.cell
        return torch.stack([x, y], dim=-1)

    # ---- 맵 로드 (고정 맵을 E개로 broadcast) ----
    def load_fixed_map(self, pgm_path, yaml_path):
        free_np, res, origin = load_pgm_free(pgm_path, yaml_path)
        H0, W0 = free_np.shape
        free_t = torch.from_numpy(free_np.astype(np.float32))[None, None]   # (1,1,H0,W0)
        # native res → cell 로 리샘플 (면적보존: max-pool 하면 벽이 두꺼워짐 → 통행 보수적으로
        # free 는 min(=벽 우선) 으로 다운샘플하여 벽을 보존)
        scale = res / self.cell                     # <1 이면 다운샘플
        Ht, Wt = max(1, round(H0 * scale)), max(1, round(W0 * scale))
        # free=1, wall=0 → area-pool 후 임계.  벽이 leak 하지 않도록 보수적(≥0.75) 판정:
        # 셀의 75% 이상이 free 여야 free → 1px 벽/문틀 보존, 1.2m 문은 열린 채 유지.
        down = Fnn.interpolate(free_t, size=(Ht, Wt), mode="area")
        free_ds = (down[0, 0] >= C.FREE_DOWNSAMPLE_THRESH)    # True=free
        self.H, self.W = Ht, Wt
        self.origin = origin
        self.free_mask = free_ds.to(self.device)[None].repeat(self.E, 1, 1).contiguous()
        self.belief = torch.full((self.E, self.H, self.W), C.UNK,
                                 dtype=torch.int8, device=self.device)
        return self

    # ---- reachable-area (분모) : spawn 에서 도달가능한 free 연결성분 (torch CC, reset-time) ----
    def compute_reachable(self, spawns_world, cache_dir=None):
        """spawns_world: list[(x,y)] world m.  free_mask 의 connected-components 중
        seed 가 닿는 성분들의 합집합 → reach_mask/reach_area.  (순수 torch CC, on-device.)
        고정맵(모든 env 동일) 가정: env0 으로 계산 후 broadcast + 디스크 캐시.
        (procedural 맵은 env 별 재계산 필요 — 추후.)"""
        import os, hashlib
        from .connected import reachable_from_seeds
        if cache_dir is None:
            cache_dir = C.CACHE_DIR
        ox, oy = self.origin
        seeds_rc = [(int((y - oy) / self.cell), int((x - ox) / self.cell)) for (x, y) in spawns_world]
        # 캐시 키: free_mask[0] + cell + spawns
        f0 = self.free_mask[0].detach().cpu().contiguous()
        key = hashlib.md5(f0.numpy().tobytes() + str((self.cell, seeds_rc, "8conn-v2")).encode()).hexdigest()[:16]
        path = os.path.join(cache_dir, f"reach_{key}.pt")
        r0 = None
        if os.path.exists(path):
            try:
                r0 = torch.load(path, weights_only=True).to(self.device)   # 부분쓰기/손상 시 재계산
            except Exception:
                r0 = None
        if r0 is None:
            r0 = reachable_from_seeds(self.free_mask[:1], seeds_rc)[0]      # 단일 env 계산
            try:                                                           # 원자적 쓰기(분산 8-proc race 안전)
                os.makedirs(cache_dir, exist_ok=True)
                tmp = f"{path}.{os.getpid()}.tmp"
                torch.save(r0.cpu(), tmp); os.replace(tmp, path)
            except Exception:
                pass
        self.reach_mask = r0[None].expand(self.E, -1, -1).contiguous().to(self.device)
        self.reach_area = self.reach_mask.flatten(1).sum(1).float() * (self.cell ** 2)
        return self.reach_mask

    @staticmethod
    def _flood(seed, passable, max_iter=4096):
        """배치 BFS flood: passable(True) 위에서 seed 를 4-이웃 dilation 반복(고정점)."""
        cur = seed & passable
        k = torch.tensor([[0, 1, 0], [1, 1, 1], [0, 1, 0]],
                         dtype=torch.float32, device=seed.device)[None, None]
        for _ in range(max_iter):
            x = cur.float()[:, None]                      # (E,1,H,W)
            grown = Fnn.conv2d(x, k, padding=1)[:, 0] > 0.5
            grown &= passable
            if torch.equal(grown, cur):
                break
            cur = grown
        return cur

    # ---- coverage: belief 에서 FREE 로 밝혀진 reachable 셀 비율 ----
    def coverage_frac(self):
        known_free = (self.belief == C.FREE) & self.reach_mask
        num = known_free.flatten(1).sum(1).float()
        den = self.reach_mask.flatten(1).sum(1).float().clamp(min=1.0)
        return num / den                                  # (E,)

    def reachable_free_known(self):
        """(E,) 현재까지 발견한 reachable free 면적 [m²] (Δ-area 보상의 기반)."""
        known_free = (self.belief == C.FREE) & self.reach_mask
        return known_free.flatten(1).sum(1).float() * (self.cell ** 2)
