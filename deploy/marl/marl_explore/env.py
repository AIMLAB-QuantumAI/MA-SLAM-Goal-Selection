"""
env.py — 벡터화 협동 다중로봇 프론티어 탐사 MARL 환경 (semi-MDP, 동기 옵션 라운드).

설계: MARL_DESIGN.md.  action = centroid 선택(K슬롯)+IDLE.  1 macro-step = 각 에이전트가
선택한 centroid 옵션을 (거의) 완료할 때까지 주행(동기 라운드 = event-driven semi-MDP 의
실용 근사; 비동기는 추후 정련).  reward = team Δ-area − 자기거리 − 충돌 − idle.

상태(per-env, device):
  pos (E,R,2) world, heading (E,R), committed_goal (E,R,2), opt_count (E,), sim_t (E,)
관측: get_obs() → dict {cand_feats, cand_mask, global_map, scalars, robot_type}

NOTE: 동기 라운드 / 운동학 follower / 보수적 충돌모델은 v1 근사. 표시는 본문 주석 참조.
"""
import math
import numpy as np
import torch
from . import config as C
from .gridworld import GridWorld
from .sensing import reveal
from . import frontier as Fr
from . import planner as P


class ExploreMARLEnv:
    def __init__(self, num_envs, device="cpu", cell=C.CELL,
                 map_pgm=C.EVAL_MAP_PGM, map_yaml=C.EVAL_MAP_YAML,
                 spawns=C.SPAWNS_WORLD, fixed_map=True):
        self.E = num_envs
        self.R = C.R
        self.device = device
        self.spawns = spawns
        self.fixed_map = fixed_map
        self.gw = GridWorld(num_envs, device, cell=cell).load_fixed_map(map_pgm, map_yaml)
        self.gw.compute_reachable(spawns)
        self.types = torch.tensor(C.ROBOT_TYPE, device=device)            # (R,)
        self.type_onehot = torch.nn.functional.one_hot(self.types, 2).float()  # (R,2)
        # 상태
        self.pos = torch.zeros(self.E, self.R, 2, device=device)
        self.heading = torch.zeros(self.E, self.R, device=device)
        self.committed_goal = torch.full((self.E, self.R, 2), float("nan"), device=device)
        self.opt_count = torch.zeros(self.E, device=device)
        self.sim_t = torch.zeros(self.E, device=device)
        self.area_prev = torch.zeros(self.E, device=device)
        # 현재 라운드 centroid 캐시 (action→goal 매핑용)
        self._cents = None; self._cvalid = None; self._csize = None
        self._cost = None; self._reach_cell = None; self._D = None
        self._info = None; self._info_norm = 1.0; self._open = None
        self._scan = None                                              # B2: reveal 이 반환한 빔 거리
        # B3: frontier-ban (STUCK 목표 일시 금지) — per-env 슬롯
        self._ban_pts = torch.full((self.E, C.NBAN, 2), float("nan"), device=device)
        self._ban_ttl = torch.zeros(self.E, C.NBAN, device=device)
        self.reset()

    # ----------------------------------------------------------------- reset
    def reset(self, env_ids=None):
        if env_ids is None:
            env_ids = torch.arange(self.E, device=self.device)
        # belief 초기화
        self.gw.belief[env_ids] = C.UNK
        spawn_t = torch.tensor(self.spawns, dtype=torch.float32, device=self.device)  # (R,2)
        self.pos[env_ids] = spawn_t[None]
        self.heading[env_ids] = 0.0
        self.committed_goal[env_ids] = float("nan")
        self.opt_count[env_ids] = 0
        self.sim_t[env_ids] = 0.0
        self._ban_pts[env_ids] = float("nan"); self._ban_ttl[env_ids] = 0   # B3: ban 초기화
        # 첫 스캔 (reveal 은 비-reset env 의 현재 pos 에서 멱등 — belief 불변; area_prev 만 reset env 로 스코프)
        self._scan = reveal(self.gw, self.pos, self.heading)               # B2: 빔 거리 보관
        self.area_prev[env_ids] = self.gw.reachable_free_known()[env_ids]
        self._refresh_candidates()
        return self.get_obs()

    # --------------------------------------------------- candidate 갱신/cost
    def _refresh_candidates(self):
        """현재 belief 로 frontier centroid + (로봇0 타입 기준) cost/reach 갱신.
        action mask 는 '어떤 로봇이든 도달가능' 기준이 아니라, 선택 로봇별 cost 로 step 시 판정.
        여기선 obs/마스크용으로 로봇별 cost 를 모두 계산해 둔다."""
        cents, valid, sizes = Fr.detect(self.gw, k=C.K)
        self._cents, self._cvalid, self._csize = cents, valid, sizes
        # info_gain = centroid 주변 1.0m 원 안 UNK 셀 수 (Δarea 와 동일 의미; cluster size 보다 좋은 신호)
        self._info, self._info_norm = Fr.info_gain_disk(self.gw, cents, radius=1.0)
        self._open = Fr.free_density_at(self.gw, cents, radius=C.OPENNESS_RADIUS)   # B1: openness (E,K)
        # cost grid 는 type 당 1회만 빌드(LoCoBot 3대 동일), distance field 는 (E·R) 단일 배치 solve.
        E, R = self.E, self.R
        pen_by_type = {t: P.build_cost(self.gw.belief, C.COSTMAP[t])[0]
                       for t in set(C.ROBOT_TYPE)}                       # 각 (E,Hp,Wp)
        Hp, Wp = next(iter(pen_by_type.values())).shape[1:]
        pen_R = torch.stack([pen_by_type[C.ROBOT_TYPE[r]] for r in range(R)], dim=1)  # (E,R,Hp,Wp)
        seeds_R = torch.stack([self._world_to_plan(self.pos[:, r, :]) for r in range(R)], dim=1)  # (E,R,2)
        Df = P.distance_field(pen_R.reshape(E * R, Hp, Wp), seeds_R.reshape(E * R, 2))  # (E·R,Hp,Wp) 1회
        cents_ER = cents.repeat_interleave(R, dim=0)                     # (E·R,K,2)
        cost_ER, rc_ER = P.cost_to(Df, cents_ER, self.gw)
        self._cost = cost_ER.reshape(E, R, C.K)                         # (E,R,K)
        self._reach_cell = rc_ER.reshape(E, R, C.K, 2)                  # (E,R,K,2)
        self._Df = Df.reshape(E, R, Hp, Wp)                             # 경로추종 backtrace 용 (로봇-seed 거리장)
        self._plan_hw = (Hp, Wp)

    def _world_to_plan(self, xy):
        ox, oy = self.gw.origin
        col = ((xy[..., 0] - ox) / C.PLAN_CELL).floor().long()
        row = ((xy[..., 1] - oy) / C.PLAN_CELL).floor().long()
        return torch.stack([row, col], dim=-1)

    def action_mask(self):
        """(E,R,N_ACTIONS) bool.  centroid 슬롯 i 유효 ⟺ real ∧ reachable(cost≤MAX) ∧ not-banned.
        not-lethal 은 reachable 에 포함됨(lethal 셀=cost INF → cost≤MAX 에서 자동 탈락; D2 build_cost).
        IDLE(마지막) 항상 유효."""
        real = self._cvalid[:, None, :].expand(self.E, self.R, C.K)        # (E,R,K)
        reach = self._cost < (C.MAX_GOAL_COST)                             # lethal=INF → 포함 탈락
        not_banned = ~self._banned_centroids()[:, None, :].expand(self.E, self.R, C.K)  # B3
        m = real & reach & not_banned
        idle = torch.ones(self.E, self.R, 1, dtype=torch.bool, device=self.device)
        return torch.cat([m, idle], dim=2)

    def _banned_centroids(self):
        """(E,K) bool — 활성 ban 지점 반경 내 centroid (B3 frontier-ban)."""
        active = self._ban_ttl > 0                                        # (E,NBAN)
        if not bool(active.any()):
            return torch.zeros(self.E, C.K, dtype=torch.bool, device=self.device)
        d = (self._cents[:, None, :, :] - self._ban_pts[:, :, None, :]).norm(dim=-1)  # (E,NBAN,K)
        return ((d < C.BAN_RADIUS) & active[:, :, None]).any(dim=1)        # (E,K)

    # ---------------------------------------------- 경로추종 follower (v2)
    def _drive_follow_paths(self, drive, gcost, goal_rc):
        """teleport 대체. self._Df(로봇-seed 거리장)에서 goal→robot backtrace 로 경로 추출 →
        Df 값(=로봇으로부터 geodesic 거리)으로 arc-length 파라미터화 → sub-step 주행하며 매 step
        로봇 원-겹침 충돌 시 그 자리 freeze(복도 잼 모델링). 반환 (pos,head,dist,collided,round_time)."""
        E, R, dev = self.E, self.R, self.device
        Hp, Wp = self._plan_hw
        pc = C.PLAN_CELL; ox, oy = self.gw.origin
        N = E * R
        Df = self._Df.reshape(N, Hp, Wp)
        eidx = torch.arange(N, device=dev)
        drv = drive.reshape(N)
        # ---- backtrace: goal 셀 → 로봇(Df=0) (Df 내림차순 8-이웃 하강) ----
        L = int(1.5 * C.MAX_GOAL_COST / pc) + 8
        offs = torch.tensor([[-1, 0], [1, 0], [0, -1], [0, 1], [-1, -1], [-1, 1], [1, -1], [1, 1]],
                            device=dev, dtype=torch.long)
        path = torch.zeros(N, L, 2, dtype=torch.long, device=dev)
        cur = goal_rc.reshape(N, 2).long().clone()
        done = ~drv
        for k in range(L):
            path[:, k, :] = cur
            nr = (cur[:, 0:1] + offs[:, 0][None, :]).clamp(0, Hp - 1)   # (N,8)
            nc = (cur[:, 1:2] + offs[:, 1][None, :]).clamp(0, Wp - 1)
            dn = Df[eidx[:, None], nr, nc]                              # (N,8)
            dcur = Df[eidx, cur[:, 0], cur[:, 1]]                       # (N,)
            b = dn.argmin(dim=1)
            bD = dn.gather(1, b[:, None])[:, 0]
            reached = (bD >= dcur - 1e-6) | done                       # 더 못 내려감 = 로봇 도달
            nxtr = nr.gather(1, b[:, None])[:, 0]; nxtc = nc.gather(1, b[:, None])[:, 0]
            upd = ~reached
            cur = torch.stack([torch.where(upd, nxtr, cur[:, 0]),
                               torch.where(upd, nxtc, cur[:, 1])], dim=1)
            done = done | reached
            if bool(done.all()):
                path[:, k + 1:, :] = cur[:, None, :]
                break
        pr, pcc = path[..., 0], path[..., 1]                           # (N,L)
        pathDf = Df[eidx[:, None], pr, pcc]                            # (N,L) gcost→0
        pathx = ox + (pcc.float() + 0.5) * pc                          # (N,L)
        pathy = oy + (pr.float() + 0.5) * pc
        # ---- sub-step 주행 (arc-length s = Df 값) ----
        vt = torch.tensor([C.V_MAX[C.ROBOT_TYPE[r]] for r in range(R)], device=dev)          # (R,)
        rad = torch.tensor([C.COSTMAP[C.ROBOT_TYPE[r]]['radius'] for r in range(R)], device=dev)
        v_n = vt.repeat(E)                                             # (N,) n%R 타입 v_max
        gcost_n = gcost.reshape(N)
        tt = torch.where(drive, gcost / vt[None, :], torch.zeros(E, R, device=dev))  # (E,R) 주행시간
        T = tt.amax(dim=1).clamp(min=1.0)                             # (E,) 라운드=가장 느린 주행
        Te = T.repeat_interleave(R)                                   # (N,)
        K = C.N_FOLLOW_SUBSTEPS
        s_cap = gcost_n.clone()
        collided = torch.zeros(N, dtype=torch.bool, device=dev)
        rr = rad[None, :, None] + rad[None, None, :] + C.COLLIDE_MARGIN   # (1,R,R) 충돌 거리
        noteye = ~torch.eye(R, dtype=torch.bool, device=dev)[None]

        def pos_at(s):                                                # s (N,) → world (N,),(N,)
            j = (pathDf - s[:, None]).abs().argmin(dim=1)
            return pathx[eidx, j], pathy[eidx, j]

        real_x = self.pos.reshape(N, 2)[:, 0]; real_y = self.pos.reshape(N, 2)[:, 1]
        for k in range(1, K + 1):
            s = torch.minimum(v_n * (k / K) * Te, s_cap)              # geodesic 진행 (freeze 시 cap)
            px, py = pos_at(s)
            px = torch.where(drv, px, real_x); py = torch.where(drv, py, real_y)  # 비주행=실제 위치(차단원)
            PX = px.reshape(E, R); PY = py.reshape(E, R)
            d = torch.sqrt((PX[:, :, None] - PX[:, None, :]) ** 2 +
                           (PY[:, :, None] - PY[:, None, :]) ** 2)     # (E,R,R)
            hit = ((d < rr) & noteye).any(dim=2).reshape(N) & drv      # (N,) 누군가와 겹침
            s_cap = torch.where(hit, torch.minimum(s_cap, s), s_cap)   # 충돌 로봇 freeze
            collided = collided | hit
        s_final = torch.minimum(v_n * Te, s_cap)
        fx, fy = pos_at(s_final)
        new_pos = torch.stack([fx, fy], dim=1).reshape(E, R, 2)
        dist_tr = s_final.reshape(E, R)                               # 실제 geodesic 주행거리
        gx = ox + (goal_rc[..., 1].float() + 0.5) * pc
        gy = oy + (goal_rc[..., 0].float() + 0.5) * pc
        new_head = torch.atan2(gy - new_pos[..., 1], gx - new_pos[..., 0])
        m = drive
        new_pos = torch.where(m[..., None], new_pos, self.pos)
        new_head = torch.where(m, new_head, self.heading)
        dist_tr = torch.where(m, dist_tr, torch.zeros_like(dist_tr))
        collided = collided.reshape(E, R) & m
        return new_pos, new_head, dist_tr, collided, T

    # ------------------------------------------------------------------ step
    def apply_tentative(self, actions):
        """2-pass autoregressive(사용자 요청 2026-06-15): 잠정 actions(E,R)를 '주행 없이' 디코드해
        committed_goal 만 갱신한다. 다음 get_obs 의 d_other_cg/claimed/disp 가 '이번 라운드 다른 로봇의
        잠정 goal'을 반영 → 정책이 서로의 현재 선택을 보고 분산하도록(같은-라운드 몰림/동일goal 방지).
        실제 주행·보상은 그 뒤 step(최종 actions)에서 일어남(step 이 committed_goal 을 재설정)."""
        E, R = self.E, self.R
        mask = self.action_mask()
        idle_act = (actions == C.K)
        chosen_valid = torch.gather(mask, 2, actions.clamp(max=C.K)[..., None])[..., 0]
        drive = (~idle_act) & chosen_valid
        gidx = actions.clamp(0, C.K - 1)
        rc = torch.gather(self._reach_cell, 2,
                          gidx[..., None, None].expand(E, R, 1, 2))[:, :, 0, :]
        ox, oy = self.gw.origin
        goal_w = torch.stack([ox + (rc[..., 1].float() + 0.5) * C.PLAN_CELL,
                              oy + (rc[..., 0].float() + 0.5) * C.PLAN_CELL], dim=-1)
        self.committed_goal = torch.where(drive[..., None], goal_w, self.committed_goal)

    def commit_one(self, r, action_r):
        """freeze-sequential autoregressive(사용자 spec 2026-06-15): 로봇 r 의 action(E,) 을 '주행 없이'
        디코드해 committed_goal[:,r] 만 고정. 이후 다른(아직 미고정) 로봇의 get_obs d_other_cg 가 이
        '고정된 현재 goal'을 봐서 안 겹치게 결정. 라운드: 모두결정→로봇0고정→나머지재결정→...→마지막."""
        E = self.E
        mask_r = self.action_mask()[:, r, :]                              # (E,K+1)
        idle = (action_r == C.K)
        valid = torch.gather(mask_r, 1, action_r.clamp(max=C.K)[:, None])[:, 0]
        drive = (~idle) & valid
        gidx = action_r.clamp(0, C.K - 1)
        rc = torch.gather(self._reach_cell[:, r], 1,
                          gidx[:, None, None].expand(E, 1, 2))[:, 0, :]    # (E,2) (row,col)
        ox, oy = self.gw.origin
        goal_w = torch.stack([ox + (rc[:, 1].float() + 0.5) * C.PLAN_CELL,
                              oy + (rc[:, 0].float() + 0.5) * C.PLAN_CELL], dim=-1)  # (E,2)
        self.committed_goal[:, r] = torch.where(drive[:, None], goal_w, self.committed_goal[:, r])

    def step(self, actions):
        """actions (E,R) long in [0,N_ACTIONS-1].  return obs, reward(E,R), term(E), trunc(E), info."""
        E, R = self.E, self.R
        mask = self.action_mask()
        idle_act = (actions == C.K)
        # 유효성: 선택 슬롯이 mask True 인가
        chosen_valid = torch.gather(mask, 2, actions.clamp(max=C.K)[..., None])[..., 0]  # (E,R)
        invalid_sel = (~idle_act) & (~chosen_valid)
        # 주행 대상: 비-IDLE & 유효
        drive = (~idle_act) & chosen_valid
        # --- 주행: FOLLOW_PATHS=경로추종(transit 충돌/복도 잼 학습) / teleport(구버전, A/B) ---
        gidx = actions.clamp(0, C.K - 1)                                 # idle/invalid 는 drive 로 무시
        rc = torch.gather(self._reach_cell, 2,
                          gidx[..., None, None].expand(E, R, 1, 2))[:, :, 0, :]   # (E,R,2) (row,col)
        gcost = torch.gather(self._cost, 2, gidx[..., None])[..., 0]     # (E,R) geodesic D[goal]
        ox, oy = self.gw.origin
        goal_w = torch.stack([ox + (rc[..., 1].float() + 0.5) * C.PLAN_CELL,
                              oy + (rc[..., 0].float() + 0.5) * C.PLAN_CELL], dim=-1)   # (E,R,2)
        m = drive                                                        # (E,R)
        self.committed_goal = torch.where(m[..., None], goal_w, self.committed_goal)
        if C.FOLLOW_PATHS:
            # 경로 따라 sub-step 주행 + 로봇 충돌 시 freeze (좁은 복도 잼 모델링; transit collision)
            self.pos, self.heading, dist_traveled, collided, round_time = \
                self._drive_follow_paths(drive, gcost, rc)
        else:
            # (구버전) teleport: 선택 goal 로 순간이동, dist=geodesic. 빠르나 transit 충돌 모델 못 함.
            dxy = goal_w - self.pos
            new_head = torch.atan2(dxy[..., 1], dxy[..., 0])
            self.heading = torch.where(m, new_head, self.heading)
            self.pos = torch.where(m[..., None], goal_w, self.pos)
            dist_traveled = torch.where(m, gcost, torch.zeros_like(gcost))   # (E,R)
            collided = self._collisions()
            vvec = torch.tensor([C.V_MAX[C.ROBOT_TYPE[r]] for r in range(R)], device=self.device)
            round_time = (dist_traveled / vvec[None, :]).max(dim=1).values.clamp(min=1.0)  # (E,)
        # 맵 재-reveal (주행 후) + 빔거리(B2) + 로봇별 기여(difference reward 용)
        unk_before = (self.gw.belief == C.UNK)                          # reveal 전 unknown 스냅
        self._scan, contrib = reveal(self.gw, self.pos, self.heading, return_contrib=True)
        # B3: STUCK(주행 선택했으나 거의 못 감) 목표 frontier-ban; 기존 ban TTL 감소
        self._ban_ttl = (self._ban_ttl - 1).clamp(min=0)
        self._add_bans(drive & (dist_traveled < C.STUCK_PROGRESS_EPS))
        self.sim_t += round_time
        self.opt_count += 1
        # ------ reward (difference reward / per-agent exclusive contribution) ------
        # 각 로봇이 '남들과 안 겹치게' 새로 밝힌 reachable 면적 = 그 로봇만 본 셀(count==1).
        # 겹친 셀(2+ 로봇)은 누구에게도 안 줌 → overlap 자동 페널티 → 조율 학습. idle/무기여=0 → free-riding 자동 차단.
        cell2 = self.gw.cell ** 2
        new_r = [contrib[r] & unk_before & self.gw.reach_mask for r in range(R)]   # (E,H,W) 각 로봇 새 reachable 셀
        count = sum(m.int() for m in new_r)                                       # (E,H,W) 몇 로봇이 봤나
        D = torch.stack([(new_r[r] & (count == 1)).flatten(1).sum(1).float()
                         for r in range(R)], dim=1) * cell2                       # (E,R) 배타적 기여 [m²]
        # coverage/로그용 area_prev 갱신
        area_now = self.gw.reachable_free_known()
        delta = (area_now - self.area_prev).clamp(min=0.0)             # (E,) team Δ (로그용)
        self.area_prev = area_now
        has_front = self.action_mask()[..., :C.K].any(dim=2)          # (E,R) reachable frontier 존재?
        # 탐색 시간(team 공유): round_time = 동기 라운드 소요시간(에이전트 max 주행시간, ≥1s). 누적 = 총 탐색시간.
        #   노는 로봇이 있으면 라운드당 면적↓ → 더 많은 라운드 → 더 큰 누적 시간 페널티 → 4번째 로봇 활용 유도.
        time_pen = C.W_TIME * (round_time / C.T_NORM)                 # (E,) 모든 에이전트에 동일 적용
        # goal 분산 보너스: 주행 로봇이 가장 가까운 '다른 로봇 goal' 과 멀수록 보너스 → 스폰 뭉침/충돌·전복 방지
        gp = torch.where(drive[..., None], goal_w, self.pos)          # (E,R,2) goal(주행)/현위치(idle)
        dd = torch.cdist(gp, gp) + torch.eye(R, device=self.device)[None] * 1e6  # (E,R,R) 자기 제외
        sep = dd.min(dim=2).values                                    # (E,R) 최근접 다른 로봇 goal 거리
        disp_reward = C.W_DISP * (sep / C.DISP_NORM).clamp(max=1.0) * drive.float()  # 주행 로봇만
        # 공통중심(centroid) 이탈 보너스: 전 로봇 goal/pos 의 평균(중심)에서 멀수록 + → 한곳 뭉침 억제·부채살 확산
        center = gp.mean(dim=1, keepdim=True)                         # (E,1,2) 공통중심
        d_center = (gp - center).norm(dim=-1)                         # (E,R) 중심거리
        center_reward = C.W_CENTER * (d_center / C.CENTER_NORM).clamp(max=1.0) * drive.float()  # 주행 로봇만
        rew = torch.zeros(E, R, device=self.device)
        for r in range(R):
            t = C.ROBOT_TYPE[r]
            rew[:, r] = (C.W_AREA * D[:, r] / C.A_NORM_TEAM           # per-agent 배타적 기여(difference reward)
                         - C.W_DIST * dist_traveled[:, r] / C.L_NORM[t]   # 이동거리 페널티(per-agent; 합=team 총거리)
                         - C.W_COLLISION * collided[:, r].float()
                         - C.W_IDLE_COST * idle_act[:, r].float()
                         - C.W_IDLE_WASTE * (idle_act[:, r] & has_front[:, r]).float()  # frontier 있는데 IDLE → 4번째 로봇 idle 차단
                         - C.W_INVALID * invalid_sel[:, r].float()
                         - time_pen                                    # 탐색 시간(공유) — 빨리 끝낼수록 이득
                         + disp_reward[:, r]                           # goal 분산 보너스(최근접 이웃과 멀수록 +)
                         + center_reward[:, r])                        # 공통중심 이탈 보너스(중심서 멀수록 +) → 한곳 뭉침 방지
        frontiers_exist = has_front.any(dim=1)                         # (E,) info 용
        # ------ done ------
        cov = self.gw.coverage_frac()
        terminated = cov >= C.COVER_THRESH
        truncated = (self.opt_count >= C.MAX_OPTIONS_PER_AGENT) | (self.sim_t >= C.MAX_SIM_SECONDS)
        # 다음 라운드 candidate 갱신
        self._refresh_candidates()
        info = {"coverage": cov, "delta_area": delta, "dist": dist_traveled,
                "collided": collided, "frontiers_exist": frontiers_exist}
        # auto-reset done envs
        done = terminated | truncated
        if done.any():
            self.reset(torch.where(done)[0])
        return self.get_obs(), rew, terminated, truncated, info

    def _add_bans(self, stuck):
        """stuck (E,R) bool → 해당 로봇 committed_goal 을 ban 슬롯에 BAN_TTL 로 등록 (B3).
        STUCK 은 kinematic v1 에선 드묾 — 현실적 동역학/충돌 막힘 대비 안전장치."""
        for ij in torch.nonzero(stuck).tolist():
            e, r = ij
            g = self.committed_goal[e, r]
            if bool(torch.isnan(g[0])):
                continue
            free = (self._ban_ttl[e] == 0)
            slot = int(free.float().argmax()) if bool(free.any()) else int(self._ban_ttl[e].argmin())
            self._ban_pts[e, slot, 0] = g[0]; self._ban_pts[e, slot, 1] = g[1]
            self._ban_ttl[e, slot] = C.BAN_TTL

    def _scan_feat(self):
        """(E,R,SCAN_SECTORS) — 각 로봇 lidar 빔 거리를 섹터로 묶어 min/range 정규화 (B2).
        값 작음 = 그 방향 가까이 장애물.  scan 미보관 시 1(개방)."""
        E, R, S = self.E, self.R, C.SCAN_SECTORS
        out = torch.ones(E, R, S, device=self.device)
        if self._scan is None:
            return out
        for r in range(R):
            rng = C.LIDAR[C.ROBOT_TYPE[r]]["range"]
            rr = self._scan[r]                                            # (E,B)
            per = max(1, rr.shape[1] // S)
            rr = rr[:, :per * S].view(E, S, per).min(dim=2).values        # (E,S) 섹터별 최근접
            out[:, r, :] = (rr / rng).clamp(max=1.0)
        return out

    def _collisions(self):
        E, R = self.E, self.R
        col = torch.zeros(E, R, dtype=torch.bool, device=self.device)
        for i in range(R):
            for j in range(i + 1, R):
                d = (self.pos[:, i] - self.pos[:, j]).norm(dim=-1)
                rsum = C.COSTMAP[C.ROBOT_TYPE[i]]["radius"] + C.COSTMAP[C.ROBOT_TYPE[j]]["radius"]
                hit = d < rsum                                          # per-type circumscribed 반경 합 (D2)
                col[:, i] |= hit; col[:, j] |= hit
        return col

    # ------------------------------------------------------------------ obs
    def get_obs(self):
        """dict 관측.  per-agent 후보 feature + 전역 맵 + 스칼라 + 타입.  마스크 포함."""
        E, R, K = self.E, self.R, C.K
        ox, oy = self.gw.origin
        # ---- per-centroid features (E,R,K,13) — B1(6→12) + committed-goal 거리(12→13) ----
        rel = self._cents[:, None, :, :] - self.pos[:, :, None, :]       # (E,R,K,2)
        reln = rel / 16.0
        cost = self._cost                                               # (E,R,K)
        cost_n = (cost.clamp(max=C.MAX_GOAL_COST) / C.MAX_GOAL_COST)
        reachable = (cost < C.MAX_GOAL_COST).float()
        info_g = (self._info / max(self._info_norm, 1.0))[:, None, :].expand(E, R, K).clamp(max=1.0)
        valid = self._cvalid[:, None, :].expand(E, R, K).float()
        # 다른 로봇 목표(claimed) / 내 직전 목표(hysteresis) — committed_goal 기반
        cg = self.committed_goal                                        # (E,R,2) NaN=미커밋
        d_cg = (self._cents[:, None, :, :] - cg[:, :, None, :]).norm(dim=-1)   # (E,Rown,K)
        valid_cg = ~torch.isnan(cg[..., 0])                            # (E,Rown)
        near_cg = (d_cg < C.CLAIM_RADIUS) & valid_cg[:, :, None]        # (E,Rown,K)
        is_my_goal = near_cg.float()                                    # (E,R,K) owner==robot=hysteresis
        claimed_other = torch.zeros(E, R, K, device=self.device)
        for r in range(R):
            mo = near_cg.clone(); mo[:, r, :] = False
            claimed_other[:, r, :] = mo.any(dim=1).float()             # 다른 로봇이 찜함
        # dispersion: centroid 까지 최근접 로봇 거리(작을수록 이미 누가 근처)
        d_rob = (self._cents[:, None, :, :] - self.pos[:, :, None, :]).norm(dim=-1)  # (E,R,K)
        disp = (d_rob.min(dim=1).values / 16.0).clamp(max=1.0)[:, None, :].expand(E, R, K)
        # committed-goal 통신 입력: 각 후보 → '가장 가까운 다른 로봇의 (직전)committed goal' 거리(연속).
        #   claimed_other(이진, CLAIM_RADIUS 내)보다 graded — 멀수록 1(자유). 미커밋/자기 owner 제외.
        d_cg_m = torch.where(valid_cg[:, :, None], d_cg, torch.full_like(d_cg, float('inf')))  # (E,O,K)
        d_other_cg = torch.empty(E, R, K, device=self.device)
        for r in range(R):
            dd = d_cg_m.clone(); dd[:, r, :] = float('inf')             # 자기 goal 제외
            d_other_cg[:, r, :] = dd.amin(dim=1)                        # 다른 로봇 중 최근접 (E,K)
        d_other_cg = (d_other_cg / C.COMMIT_NORM).clamp(max=1.0)        # inf(다른 commit 없음)→1
        ang = torch.atan2(rel[..., 1], rel[..., 0]) - self.heading[:, :, None]       # bearing
        openn = self._open[:, None, :].expand(E, R, K)                  # openness
        cand = torch.stack([reln[..., 0], reln[..., 1], cost_n, info_g, reachable, valid,
                            claimed_other, is_my_goal, disp,
                            torch.cos(ang), torch.sin(ang), openn, d_other_cg], dim=-1)  # (E,R,K,13)
        mask = self.action_mask()                                       # (E,R,K+1)
        scan = self._scan_feat()                                        # (E,R,SCAN) B2
        # global map (E,5,Gh,Gw): free,unk,occ,robots,goals  (pooled)
        gmap = self._global_map()
        # scalars (E,R,Gs) — per-agent, 전역 누설 금지(전역 coverage 는 critic state 에만).
        ft = (self.opt_count / C.MAX_OPTIONS_PER_AGENT)[:, None].expand(E, R)
        nvalid = mask[..., :K].float().sum(-1) / K                      # (E,R)  자기 유효 frontier 비율
        cn = (self._cost.clamp(max=C.MAX_GOAL_COST) / C.MAX_GOAL_COST)  # (E,R,K)
        cn = torch.where(mask[..., :K], cn, torch.ones_like(cn))
        min_cost = cn.min(dim=2).values                                 # (E,R) 자기 최근접 reachable frontier cost
        scal = torch.stack([ft, nvalid, min_cost], dim=-1)             # (E,R,3)
        rtype = self.type_onehot[None].expand(E, R, 2)
        return {"cand": cand, "mask": mask, "global_map": gmap,
                "scalars": scal, "robot_type": rtype, "scan": scan}

    def _global_map(self):
        E = self.E
        b = self.gw.belief
        free = (b == C.FREE).float()[:, None]
        unk = (b == C.UNK).float()[:, None]
        occ = (b == C.OCC).float()[:, None]
        import torch.nn.functional as Fnn
        G = C.GLOBAL_OBS_HW
        def pool(x):
            return Fnn.adaptive_max_pool2d(x, (G, G))
        fm, um, om = pool(free), pool(unk), pool(occ)
        # robots / goals splat
        rob = torch.zeros(E, 1, G, G, device=self.device)
        goal = torch.zeros(E, 1, G, G, device=self.device)
        ox, oy = self.gw.origin
        gx = (self.pos[..., 0] - ox) / (self.gw.W * self.gw.cell) * (G - 1)
        gy = (self.pos[..., 1] - oy) / (self.gw.H * self.gw.cell) * (G - 1)
        gx = gx.long().clamp(0, G - 1); gy = gy.long().clamp(0, G - 1)
        for r in range(self.R):
            rob[torch.arange(E), 0, gy[:, r], gx[:, r]] = 1.0
        # goals channel: 각 로봇 committed_goal splat (NaN=미커밋 제외)
        cg = self.committed_goal
        valid_g = ~torch.isnan(cg[..., 0])
        ggx = ((cg[..., 0] - ox) / (self.gw.W * self.gw.cell) * (G - 1)).clamp(0, G - 1)
        ggy = ((cg[..., 1] - oy) / (self.gw.H * self.gw.cell) * (G - 1)).clamp(0, G - 1)
        for r in range(self.R):
            v = valid_g[:, r]
            if v.any():
                ei = torch.arange(E, device=self.device)[v]
                goal[ei, 0, ggy[v, r].long(), ggx[v, r].long()] = 1.0
        return torch.cat([fm, um, om, rob, goal], dim=1)                 # (E,5,G,G)
