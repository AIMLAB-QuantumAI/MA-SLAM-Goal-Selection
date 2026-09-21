"""Frozen copy of the env.py that existed before the large-scale rework (initial import, commit 5dacd05).

It is the oracle of the equivalence tests: Numba kernels, move resolution and the legacy env behaviour are compared
against the functions defined here. Do not edit it and do not import it from production code."""
import heapq
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union

import gymnasium as gym
import numba as nb
import numpy as np
from gymnasium import spaces

GridPos = Tuple[int, int]
Action = Union[int, Sequence[int], np.ndarray]

@dataclass
class RewardConfig:
    step_penalty: float = -0.03
    invalid_goal_penalty: float = -0.60
    no_progress_penalty: float = -0.25
    collision_penalty: float = -0.35
    proximity_penalty_near: float = -0.12
    proximity_penalty_close: float = -0.35
    revisit_penalty: float = -0.015
    travel_cost: float = -0.01
    free_cell_reward: float = 0.12
    obstacle_cell_reward: float = 0.03
    frontier_utility_coef: float = 0.004
    path_length_coef: float = -0.004
    team_delta_free_coef: float = 0.01
    success_bonus: float = 35.0


# ==========================================
# 🚀 Numba JIT Compiled Core Algorithms 🚀
# ==========================================

@nb.njit(cache=True)
def bresenham_line_numba(x0, y0, x1, y1):
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy

    max_len = dx + dy + 1
    pts = np.zeros((max_len, 2), dtype=np.int32)
    idx = 0

    while True:
        pts[idx, 0] = x0
        pts[idx, 1] = y0
        idx += 1
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy
    return pts[:idx]

@nb.njit(cache=True)
def ray_endpoints_numba(x, y, radius, num_rays):
    pts = np.zeros((num_rays, 2), dtype=np.int32)
    for ray_id in range(num_rays):
        angle = (2.0 * np.pi * ray_id) / num_rays
        pts[ray_id, 0] = int(round(x + radius * np.cos(angle)))
        pts[ray_id, 1] = int(round(y + radius * np.sin(angle)))
    return pts

@nb.njit(cache=True)
def lidar_visible_new_cells_numba(x, y, global_map, gt_map, map_width, map_height, radius, num_rays):
    endpoints = ray_endpoints_numba(x, y, radius, num_rays)
    visible_mask = np.zeros((map_height, map_width), dtype=np.bool_)

    for i in range(num_rays):
        ex, ey = endpoints[i]
        line = bresenham_line_numba(x, y, ex, ey)
        for j in range(len(line)):
            rx, ry = line[j, 0], line[j, 1]
            if rx < 0 or rx >= map_width or ry < 0 or ry >= map_height:
                break
            if global_map[ry, rx] == 0:  # UNKNOWN
                visible_mask[ry, rx] = True
            if gt_map[ry, rx] == -1:     # OCCUPIED
                break
                
    y_idx, x_idx = np.where(visible_mask)
    res = np.zeros((len(y_idx), 2), dtype=np.int32)
    res[:, 0] = x_idx
    res[:, 1] = y_idx
    return res

@nb.njit(cache=True)
def estimate_information_gain_numba(x, y, global_map, map_width, map_height, radius, num_rays):
    if x < 0 or x >= map_width or y < 0 or y >= map_height:
        return 0
    if global_map[y, x] != 1:  # MUST BE FREE
        return 0

    endpoints = ray_endpoints_numba(x, y, radius, num_rays)
    gain = 0
    visited = np.zeros((map_height, map_width), dtype=np.bool_)

    for i in range(num_rays):
        ex, ey = endpoints[i]
        line = bresenham_line_numba(x, y, ex, ey)
        for j in range(len(line)):
            rx, ry = line[j, 0], line[j, 1]
            if rx < 0 or rx >= map_width or ry < 0 or ry >= map_height:
                break
            if global_map[ry, rx] == -1:  # OCCUPIED
                break
            if global_map[ry, rx] == 0:   # UNKNOWN
                if not visited[ry, rx]:
                    visited[ry, rx] = True
                    gain += 1
    return gain

@nb.njit(cache=True)
def estimate_ig_map_numba(global_map, map_width, map_height, radius, num_rays):
    ig_map = np.zeros((map_height, map_width), dtype=np.int16)
    for y in range(map_height):
        for x in range(map_width):
            if global_map[y, x] == 1:
                ig_map[y, x] = estimate_information_gain_numba(x, y, global_map, map_width, map_height, radius, num_rays)
    return ig_map

@nb.njit(cache=True)
def a_star_numba(start_x, start_y, goal_x, goal_y, global_map, map_width, map_height):
    if start_x == goal_x and start_y == goal_y:
        res = np.zeros((1, 2), dtype=np.int32)
        res[0, 0] = start_x; res[0, 1] = start_y
        return res

    if global_map[start_y, start_x] != 1 or global_map[goal_y, goal_x] != 1:
        return np.zeros((0, 2), dtype=np.int32)

    open_set = [(0.0, start_x, start_y)] 
    g_score = np.full((map_height, map_width), np.inf, dtype=np.float32)
    g_score[start_y, start_x] = 0.0

    came_from_x = np.full((map_height, map_width), -1, dtype=np.int32)
    came_from_y = np.full((map_height, map_width), -1, dtype=np.int32)
    closed_set = np.zeros((map_height, map_width), dtype=np.bool_)

    dx = np.array([0, 0, -1, 1])
    dy = np.array([-1, 1, 0, 0])
    found = False

    while len(open_set) > 0:
        _, cx, cy = heapq.heappop(open_set)

        if cx == goal_x and cy == goal_y:
            found = True
            break
        if closed_set[cy, cx]:
            continue
        closed_set[cy, cx] = True

        for i in range(4):
            nx, ny = cx + dx[i], cy + dy[i]
            if 0 <= nx < map_width and 0 <= ny < map_height:
                if global_map[ny, nx] == 1 and not closed_set[ny, nx]:
                    tentative_g = g_score[cy, cx] + 1.0
                    if tentative_g < g_score[ny, nx]:
                        came_from_x[ny, nx], came_from_y[ny, nx] = cx, cy
                        g_score[ny, nx] = tentative_g
                        f_score = tentative_g + abs(nx - goal_x) + abs(ny - goal_y)
                        heapq.heappush(open_set, (f_score, nx, ny))

    if not found:
        return np.zeros((0, 2), dtype=np.int32)

    path_len = 0
    cx, cy = goal_x, goal_y
    while cx != -1 and cy != -1:
        path_len += 1
        cx, cy = came_from_x[cy, cx], came_from_y[cy, cx]

    path = np.zeros((path_len, 2), dtype=np.int32)
    cx, cy = goal_x, goal_y
    for i in range(path_len - 1, -1, -1):
        path[i, 0], path[i, 1] = cx, cy
        cx, cy = came_from_x[cy, cx], came_from_y[cy, cx]

    return path

@nb.njit(cache=True)
def reachable_free_from_numba(start_x, start_y, global_map, map_width, map_height):
    reachable = np.zeros((map_height, map_width), dtype=np.bool_)
    dist = np.full((map_height, map_width), np.inf, dtype=np.float32)

    if start_x < 0 or start_x >= map_width or start_y < 0 or start_y >= map_height:
        return reachable, dist
    if global_map[start_y, start_x] != 1:
        return reachable, dist

    reachable[start_y, start_x] = True
    dist[start_y, start_x] = 0.0

    max_q = map_width * map_height
    q_x, q_y = np.zeros(max_q, dtype=np.int32), np.zeros(max_q, dtype=np.int32)
    head, tail = 0, 0

    q_x[tail], q_y[tail] = start_x, start_y
    tail += 1

    dx = np.array([0, 0, -1, 1])
    dy = np.array([-1, 1, 0, 0])

    while head < tail:
        cx, cy = q_x[head], q_y[head]
        head += 1

        for i in range(4):
            nx, ny = cx + dx[i], cy + dy[i]
            if 0 <= nx < map_width and 0 <= ny < map_height:
                if not reachable[ny, nx] and global_map[ny, nx] == 1:
                    reachable[ny, nx] = True
                    dist[ny, nx] = dist[cy, cx] + 1.0
                    q_x[tail], q_y[tail] = nx, ny
                    tail += 1

    return reachable, dist

# ==========================================
# Environment Class
# ==========================================

class MultiAgentExplorationEnv(gym.Env):
    metadata = {"render_modes": []}

    UNKNOWN = 0
    GT_FREE = 0
    FREE = 1
    OCCUPIED = -1

    def __init__(
        self,
        num_agents: int = 4,
        map_width: int = 50,
        map_height: int = 30,
        lidar_radius: int = 5,
        lidar_rays: int = 48,
        max_travel_per_decision: int = 5,
        max_episode_steps: int = 120,
        target_coverage: float = 0.95,
        frontier_min_gain: int = 1,
        spawn_mode: str = "random",
        reward_config: Optional[RewardConfig] = None,
    ):
        super().__init__()
        self.num_agents = int(num_agents)
        self.map_width = int(map_width)
        self.map_height = int(map_height)
        self.lidar_radius = int(lidar_radius)
        self.lidar_rays = int(lidar_rays)
        self.max_travel_per_decision = int(max_travel_per_decision)
        self.max_episode_steps = int(max_episode_steps)
        self.target_coverage = float(target_coverage)
        self.frontier_min_gain = int(frontier_min_gain)
        self.spawn_mode = spawn_mode
        self.reward_config = reward_config or RewardConfig()

        self.gt_map = np.zeros((self.map_height, self.map_width), dtype=np.int8)
        self.global_map = np.zeros((self.map_height, self.map_width), dtype=np.int8)
        self.agent_positions = np.zeros((self.num_agents, 2), dtype=np.int32)
        self.visit_counts = np.zeros((self.num_agents, self.map_height, self.map_width), dtype=np.int16)

        self.action_space = spaces.MultiDiscrete(
            np.tile(np.array([self.map_width, self.map_height], dtype=np.int64), (self.num_agents, 1))
        )
        self.observation_space = spaces.Box(
            low=0.0,
            high=1.0,
            shape=(self.num_agents, 5, self.map_height, self.map_width),
            dtype=np.float32,
        )

        self._build_obstacles()
        self._free_space_total = max(1, int(np.sum(self.gt_map != self.OCCUPIED)))
        self._prev_explored_free = 0
        self.step_count = 0
        self._last_info: Dict[str, object] = {}

    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        super().reset(seed=seed)
        self.global_map.fill(self.UNKNOWN)
        self.visit_counts.fill(0)
        self.step_count = 0
        self._spawn_agents()

        for pos in self.agent_positions:
            self._simulate_lidar_and_update_map(tuple(map(int, pos)))
        for i, (x, y) in enumerate(self.agent_positions):
            self.visit_counts[i, int(y), int(x)] += 1

        self._prev_explored_free = int(np.sum(self.global_map == self.FREE))
        info = self._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
        self._last_info = info
        return self._get_obs(), info

    def step(self, actions: Sequence[Action]):
        if len(actions) != self.num_agents:
            raise ValueError(f"Expected {self.num_agents} actions, got {len(actions)}")

        cfg = self.reward_config
        self.step_count += 1
        rewards = np.full(self.num_agents, cfg.step_penalty, dtype=np.float32)
        masks = self.get_action_masks()
        paths: List[List[GridPos]] = []
        invalid_goals = 0
        collisions = 0
        moved_counts = np.zeros(self.num_agents, dtype=np.int32)
        total_new_free = 0
        total_new_obstacles = 0

        for agent_id, raw_action in enumerate(actions):
            goal = self._decode_action(raw_action)
            start = tuple(map(int, self.agent_positions[agent_id]))
            if not self._in_bounds(goal) or not masks[agent_id, self._flat_index(goal)]:
                invalid_goals += 1
                rewards[agent_id] += cfg.invalid_goal_penalty
                paths.append([start])
                continue

            path = self._a_star(start, goal)
            if len(path) <= 1:
                rewards[agent_id] += cfg.no_progress_penalty
                paths.append([start])
                continue

            estimated_gain = self._estimate_information_gain(goal)
            path_len = len(path) - 1
            rewards[agent_id] += cfg.frontier_utility_coef * min(float(estimated_gain), 40.0)
            rewards[agent_id] += cfg.path_length_coef * float(path_len)
            paths.append(path)

        for micro_step in range(self.max_travel_per_decision):
            current_positions = [tuple(map(int, p)) for p in self.agent_positions]
            proposals: List[GridPos] = []
            for i, path in enumerate(paths):
                next_index = min(micro_step + 1, len(path) - 1)
                proposals.append(path[next_index] if len(path) > 1 else current_positions[i])

            accepted = self._resolve_moves(current_positions, proposals)
            for i, ok in enumerate(accepted):
                if not ok:
                    if proposals[i] != current_positions[i]:
                        rewards[i] += cfg.collision_penalty
                        collisions += 1
                    continue
                if proposals[i] != current_positions[i]:
                    self.agent_positions[i] = proposals[i]
                    moved_counts[i] += 1
                    rewards[i] += cfg.travel_cost

            contributors: Dict[GridPos, List[int]] = defaultdict(list)
            for i, ok in enumerate(accepted):
                if ok and proposals[i] != current_positions[i]:
                    for cell in self._lidar_visible_new_cells(tuple(map(int, self.agent_positions[i]))):
                        contributors[cell].append(i)

            for cell, agent_ids in contributors.items():
                x, y = cell
                if self.global_map[y, x] != self.UNKNOWN:
                    continue
                is_free = self.gt_map[y, x] != self.OCCUPIED
                weight = cfg.free_cell_reward if is_free else cfg.obstacle_cell_reward
                credit = weight / float(len(agent_ids))
                for agent_id in agent_ids:
                    rewards[agent_id] += credit
                if is_free:
                    total_new_free += 1
                    self.global_map[y, x] = self.FREE
                else:
                    total_new_obstacles += 1
                    self.global_map[y, x] = self.OCCUPIED

        for i in range(self.num_agents):
            for j in range(i + 1, self.num_agents):
                dist = float(np.linalg.norm(self.agent_positions[i] - self.agent_positions[j]))
                if dist < 2.0:
                    rewards[i] += cfg.proximity_penalty_close
                    rewards[j] += cfg.proximity_penalty_close
                elif dist < 4.0:
                    rewards[i] += cfg.proximity_penalty_near
                    rewards[j] += cfg.proximity_penalty_near

        for i, (x, y) in enumerate(self.agent_positions):
            x, y = int(x), int(y)
            revisit = int(self.visit_counts[i, y, x])
            if revisit > 0:
                rewards[i] += cfg.revisit_penalty * float(min(revisit, 6))
            self.visit_counts[i, y, x] += 1
            if moved_counts[i] == 0:
                rewards[i] += cfg.no_progress_penalty

        explored_free = int(np.sum(self.global_map == self.FREE))
        delta_free = max(0, explored_free - self._prev_explored_free)
        if delta_free > 0:
            rewards += cfg.team_delta_free_coef * float(delta_free) / float(self.num_agents)
        self._prev_explored_free = explored_free

        coverage = explored_free / float(self._free_space_total)
        terminated = bool(coverage >= self.target_coverage)
        truncated = bool(self.step_count >= self.max_episode_steps)
        if terminated:
            rewards += cfg.success_bonus

        info = self._build_info(
            invalid_goals=invalid_goals,
            collisions=collisions,
            new_free=total_new_free,
            new_obstacles=total_new_obstacles,
        )
        self._last_info = info
        return self._get_obs(), rewards.astype(np.float32), terminated, truncated, info

    def get_action_masks(self) -> np.ndarray:
        ig_map = self._estimate_ig_map()
        occupied_now = {tuple(map(int, pos)) for pos in self.agent_positions}
        masks = np.zeros((self.num_agents, self.map_height * self.map_width), dtype=bool)

        for agent_id, start in enumerate(self.agent_positions):
            start = tuple(map(int, start))
            reachable, _ = self._reachable_free_from(start)
            candidates = reachable & (ig_map >= self.frontier_min_gain)
            if not np.any(candidates):
                candidates = reachable & (self.global_map == self.FREE)
            candidates = candidates.copy()
            for pos in occupied_now:
                if pos != start:
                    candidates[pos[1], pos[0]] = False
            if not np.any(candidates):
                candidates[start[1], start[0]] = True
            masks[agent_id] = candidates.reshape(-1)
        return masks

    def _estimate_ig_map(self) -> np.ndarray:
        return estimate_ig_map_numba(
            self.global_map, self.map_width, self.map_height, 
            self.lidar_radius, max(16, self.lidar_rays // 2)
        )

    def _estimate_information_gain(self, position: GridPos) -> int:
        return int(estimate_information_gain_numba(
            position[0], position[1], self.global_map, 
            self.map_width, self.map_height, 
            self.lidar_radius, max(16, self.lidar_rays // 2)
        ))

    def _a_star(self, start: GridPos, goal: GridPos) -> List[GridPos]:
        path_arr = a_star_numba(
            start[0], start[1], goal[0], goal[1], 
            self.global_map, self.map_width, self.map_height
        )
        return [(int(p[0]), int(p[1])) for p in path_arr]

    def _reachable_free_from(self, start: GridPos) -> Tuple[np.ndarray, np.ndarray]:
        return reachable_free_from_numba(
            start[0], start[1], self.global_map, 
            self.map_width, self.map_height
        )

    def _resolve_moves(self, current_positions: List[GridPos], proposals: List[GridPos]) -> List[bool]:
        accepted = [True for _ in range(self.num_agents)]
        for i, p in enumerate(proposals):
            if not self._in_bounds(p) or self.gt_map[p[1], p[0]] == self.OCCUPIED:
                accepted[i] = False

        counts: Dict[GridPos, int] = defaultdict(int)
        for p in proposals:
            counts[p] += 1
        for i, p in enumerate(proposals):
            if p != current_positions[i] and counts[p] > 1:
                accepted[i] = False

        for i in range(self.num_agents):
            for j in range(i + 1, self.num_agents):
                if proposals[i] == current_positions[j] and proposals[j] == current_positions[i]:
                    if proposals[i] != current_positions[i] or proposals[j] != current_positions[j]:
                        accepted[i] = False
                        accepted[j] = False

        staying_positions = {
            current_positions[i]
            for i in range(self.num_agents)
            if proposals[i] == current_positions[i] or not accepted[i]
        }
        for i, p in enumerate(proposals):
            if p != current_positions[i] and p in staying_positions:
                accepted[i] = False
        return accepted

    def _simulate_lidar_and_update_map(self, position: GridPos) -> int:
        cells = self._lidar_visible_new_cells(position)
        for x, y in cells:
            self.global_map[y, x] = self.FREE if self.gt_map[y, x] != self.OCCUPIED else self.OCCUPIED
        return len(cells)

    def _lidar_visible_new_cells(self, position: GridPos) -> Set[GridPos]:
        pts = lidar_visible_new_cells_numba(
            position[0], position[1], self.global_map, self.gt_map, 
            self.map_width, self.map_height, self.lidar_radius, self.lidar_rays
        )
        return {(int(p[0]), int(p[1])) for p in pts}

    def _get_obs(self) -> np.ndarray:
        obs_all = np.zeros((self.num_agents, 5, self.map_height, self.map_width), dtype=np.float32)
        known_obstacles = self.global_map == self.OCCUPIED
        known_free = self.global_map == self.FREE
        for i in range(self.num_agents):
            obs = obs_all[i]
            obs[0, known_obstacles] = 1.0
            obs[1, known_free] = 1.0
            my_x, my_y = map(int, self.agent_positions[i])
            obs[2, my_y, my_x] = 1.0
            for j, (x, y) in enumerate(self.agent_positions):
                if i != j:
                    obs[3, int(y), int(x)] = 1.0
            obs[4, :, :] = i / max(1, self.num_agents - 1)
        return obs_all

    def _build_info(self, invalid_goals: int, collisions: int, new_free: int, new_obstacles: int) -> Dict[str, object]:
        explored_free = int(np.sum(self.global_map == self.FREE))
        coverage = explored_free / float(self._free_space_total)
        return {
            "action_mask": self.get_action_masks(),
            "coverage": coverage,
            "explored_free": explored_free,
            "free_space_total": self._free_space_total,
            "invalid_goals": int(invalid_goals),
            "collisions": int(collisions),
            "new_free": int(new_free),
            "new_obstacles": int(new_obstacles),
            "step_count": int(self.step_count),
        }

    def _spawn_agents(self) -> None:
        free_y, free_x = np.where(self.gt_map != self.OCCUPIED)
        free = np.stack([free_x, free_y], axis=1)
        if self.spawn_mode == "clustered":
            center = np.array([self.map_width // 2, self.map_height // 2], dtype=np.int32)
            order = np.argsort(np.sum((free - center) ** 2, axis=1))
            selected = free[order[: self.num_agents]]
        else:
            idx = self.np_random.choice(len(free), self.num_agents, replace=False)
            selected = free[idx]
        for i, (x, y) in enumerate(selected):
            self.agent_positions[i] = [int(x), int(y)]

    def _build_obstacles(self) -> None:
        self.gt_map.fill(self.GT_FREE)
        self.gt_map[0, :] = self.OCCUPIED
        self.gt_map[-1, :] = self.OCCUPIED
        self.gt_map[:, 0] = self.OCCUPIED
        self.gt_map[:, -1] = self.OCCUPIED

        self.gt_map[6, 10:16] = self.OCCUPIED
        self.gt_map[6:10, 10] = self.OCCUPIED
        self.gt_map[12:17, 10] = self.OCCUPIED
        self.gt_map[14, 11:16] = self.OCCUPIED
        self.gt_map[19:24, 10] = self.OCCUPIED
        self.gt_map[23, 11:16] = self.OCCUPIED

        self.gt_map[6, 18:31] = self.OCCUPIED
        self.gt_map[6:10, 24] = self.OCCUPIED
        self.gt_map[12:17, 24] = self.OCCUPIED
        self.gt_map[14, 18:31] = self.OCCUPIED
        self.gt_map[19:24, 24] = self.OCCUPIED
        self.gt_map[23, 18:31] = self.OCCUPIED

        self.gt_map[6, 33:39] = self.OCCUPIED
        self.gt_map[6:10, 38] = self.OCCUPIED
        self.gt_map[12:17, 38] = self.OCCUPIED
        self.gt_map[14, 33:38] = self.OCCUPIED
        self.gt_map[19:24, 38] = self.OCCUPIED
        self.gt_map[23, 33:39] = self.OCCUPIED

    def _decode_action(self, action: Action) -> GridPos:
        arr = np.asarray(action).astype(np.int64).reshape(-1)
        if arr.size == 1:
            flat = int(arr[0])
            return flat % self.map_width, flat // self.map_width
        if arr.size >= 2:
            return int(arr[0]), int(arr[1])
        raise ValueError(f"Cannot decode empty action: {action}")

    def _flat_index(self, pos: GridPos) -> int:
        x, y = pos
        return int(y) * self.map_width + int(x)

    def _in_bounds(self, pos: GridPos) -> bool:
        x, y = pos
        return 0 <= int(x) < self.map_width and 0 <= int(y) < self.map_height