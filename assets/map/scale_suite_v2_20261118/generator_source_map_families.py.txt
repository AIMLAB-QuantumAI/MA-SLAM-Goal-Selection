"""Two new procedural map families for the held-out ``test_family`` set of the gen2 suite.

``corridor_office``: a long central corridor, secondary corridors, rooms whose doors open to a corridor and
one or two cross corridors. ``rack_warehouse``: aligned parallel rack rows, narrow aisles between them, cross
aisles and an open work zone.

Conventions are those of ``sim2d.industrial_maps``: ``gt_map`` is ``int8`` with ``-1`` for walls and ``0`` for free
cells, a one-cell outer wall, 0.4 m/cell, profile of the 16-robot team (160 x 240 cells), ``unknown_mask`` all
False and ``evaluation_mask == (gt_map == 0)``. Every map is a single 4-connected free component and every
generator is a pure function of ``(family, seed)``; no wall repair or carving after the fact is performed, the
connectivity is a checked property (a ``ValueError`` is raised if it fails).
"""
from __future__ import annotations

import numpy as np

from sim2d.maps import connected_components

RESOLUTION = 0.4
SHAPE_HW = (160, 240)            # profile of the 16-robot team: 64 m x 96 m at 0.4 m/cell
FREE_RATIO_RANGE = (0.75, 0.90)
NEW_FAMILIES = ('corridor_office', 'rack_warehouse')


def _finish(grid, family, seed, extra):
    labels, count = connected_components(grid)
    if count != 1:
        raise ValueError(f'{family} seed {seed}: free space has {count} components')
    free = int(np.count_nonzero(grid == 0))
    meta = dict(kind='procedural synthetic layout (new gen2 family); not a real building', family=family,
                agents_profile=16, generator_seed=int(seed), resolution_m_per_cell=RESOLUTION,
                resolution_status='declared metric procedural raster', coordinate_frame='raster x right, y down',
                free_cells=free, free_ratio=free / grid.size, free_area_m2=free * RESOLUTION ** 2,
                component_count_4=count, target_reachable_fraction=1.0, shape_hw=list(grid.shape),
                geometry_construction='procedural bands/rows from seeded parameters; no tiles, no wall carving after construction')
    meta.update(extra)
    return dict(gt_map=grid, unknown_mask=np.zeros_like(grid, bool), evaluation_mask=grid == 0, metadata=meta)


def _place_obstacles(grid, rng, rects, target_free, attempts, size_fn):
    """Drop blocks inside ``rects`` (x0, y0, x1, y1 half-open interiors) while keeping a 2-cell free halo, which
    cannot split the free space and keeps every passage at least 2 cells wide, until ``target_free`` is reached."""
    placed = 0
    total = grid.size
    for _ in range(attempts):
        if np.count_nonzero(grid == 0) / total <= target_free:
            break
        x0, y0, x1, y1 = rects[int(rng.integers(len(rects)))]
        ow, oh = size_fn(rng)
        if x1 - x0 <= ow + 6 or y1 - y0 <= oh + 6:
            continue
        x = int(rng.integers(x0 + 3, x1 - 3 - ow))
        y = int(rng.integers(y0 + 3, y1 - 3 - oh))
        if np.all(grid[y - 2:y + oh + 2, x - 2:x + ow + 2] == 0):
            grid[y:y + oh, x:x + ow] = -1
            placed += 1
    return placed


def generate_corridor_office(seed):
    """Central corridor (2-3 cells wide) with secondary corridors, rooms on both sides and cross corridors."""
    rng = np.random.default_rng(seed)
    h, w = SHAPE_HW
    grid = np.full((h, w), -1, np.int8)
    wc = int(rng.integers(2, 4))                      # central corridor width
    cw = [int(rng.integers(2, 4)) for _ in range(2)]  # secondary corridor widths (top, bottom)
    xw = int(rng.integers(2, 4))                      # cross corridor width
    avail = h - (wc + sum(cw)) - 8                     # rows left for the four room bands
    weights = rng.uniform(0.8, 1.2, 4)
    depth = np.floor(weights / weights.sum() * avail).astype(int)
    depth[0] += avail - int(depth.sum())
    d0t, d1t, d1b, d0b = (int(v) for v in depth)
    # row layout, top to bottom (the wall rows between a band and a corridor carry the doors)
    y = 1
    bands, corr = {}, {}
    bands['R0t'] = (y, y + d0t); y += d0t + 1
    corr['C1t'] = (y, y + cw[0]); y += cw[0] + 1
    bands['R1t'] = (y, y + d1t); y += d1t + 1
    corr['C0'] = (y, y + wc); y += wc + 1
    bands['R1b'] = (y, y + d1b); y += d1b + 1
    corr['C1b'] = (y, y + cw[1]); y += cw[1] + 1
    bands['R0b'] = (y, y + d0b); y += d0b
    if y != h - 1:
        raise ValueError('internal layout error: rows do not add up')
    # cross corridors
    n_cross = int(rng.integers(1, 3))
    cross = []
    while len(cross) < n_cross:
        x = int(rng.integers(40, w - 40 - xw))
        if all(abs(x - c) >= 60 for c in cross):
            cross.append(x)
    cross.sort()
    for name, (a, b) in corr.items():
        grid[a:b, 1:w - 1] = 0
    for x in cross:
        grid[1:h - 1, x:x + xw] = 0
    # rooms: segments between cross corridors, split into rooms of random width
    segments, start = [], 1
    for x in cross:
        segments.append((start, x - 1)); start = x + xw + 1
    segments.append((start, w - 1))
    rooms, doors, interiors = [], [], []
    door_w = int(rng.integers(2, 4))
    faces = {'R0t': ['C1t'], 'R1t': ['C1t', 'C0'], 'R1b': ['C0', 'C1b'], 'R0b': ['C1b']}
    for band, (ya, yb) in bands.items():
        for sx0, sx1 in segments:
            x = sx0
            while x < sx1:
                rw = int(rng.integers(16, 31))
                if sx1 - (x + rw + 1) < 16:
                    rw = sx1 - x
                grid[ya:yb, x:x + rw] = 0
                rooms.append((band, x, ya, x + rw, yb))
                interiors.append((x, ya, x + rw, yb))
                wanted = list(faces[band])
                if len(wanted) == 2 and rng.random() < 0.5:
                    wanted = [wanted[int(rng.integers(2))]]
                for cname in wanted:
                    ca, cb = corr[cname]
                    wall_row = ya - 1 if ca < ya else yb      # wall row between the band and that corridor
                    dx = int(rng.integers(x + 2, x + rw - door_w - 1))
                    grid[wall_row, dx:dx + door_w] = 0
                    doors.append((band, cname, dx, wall_row))
                x += rw + 1
    target = float(rng.uniform(0.80, 0.89))
    n_obs = _place_obstacles(grid, rng, interiors, target, 600,
                             lambda r: (int(r.integers(2, 6)), int(r.integers(2, 5))))
    return _finish(grid, 'corridor_office', seed, dict(
        central_corridor_width=wc, secondary_corridor_widths=cw, cross_corridor_width=xw,
        cross_corridor_x=cross, central_corridor_rows=list(corr['C0']), door_width=door_w, rooms=len(rooms),
        doors=len(doors), obstacles=int(n_obs), band_depths=[d0t, d1t, d1b, d0b]))


def generate_rack_warehouse(seed):
    """Aligned horizontal rack rows with 2-4 cell aisles, aligned cross aisles and an open work zone."""
    rng = np.random.default_rng(seed)
    h, w = SHAPE_HW
    rd = int(rng.integers(2, 4))              # rack depth (cells)
    aw = int(rng.integers(2, 5))              # aisle width
    ca = int(rng.integers(2, 5))              # cross aisle width
    seg = int(rng.integers(14, 29))           # rack bay length between cross aisles
    zone_w = int(rng.integers(40, 81))        # open work zone width on the right
    max_free = float(rng.uniform(0.77, 0.86))  # rack rows are removed until this much space is free

    def build(n_rows):
        grid = np.zeros((h, w), np.int8)
        grid[[0, -1], :] = -1
        grid[:, [0, -1]] = -1
        fx0, fx1 = 1 + aw, w - 1 - zone_w          # rack field columns [fx0, fx1)
        rows = []
        y = 1 + aw
        for _ in range(n_rows):
            if y + rd > h - 1 - aw:
                break
            rows.append(y)
            y += rd + aw
        # cross aisle positions, shared by every rack row
        gaps = []
        x = fx0 + seg
        while x + ca < fx1 - 6:
            gaps.append(x); x += seg + ca
        for y0 in rows:
            xs = fx0
            for g in gaps + [fx1]:
                grid[y0:y0 + rd, xs:g] = -1
                xs = g + ca
        return grid, rows, gaps, (fx0, fx1)

    n_rows = max(1, (h - 2 - aw) // (rd + aw))
    grid, rows, gaps, (fx0, fx1) = build(n_rows)
    while np.count_nonzero(grid == 0) / grid.size < max_free and n_rows > 1:
        n_rows -= 1
        grid, rows, gaps, (fx0, fx1) = build(n_rows)
    zone = [(fx1, 1, w - 1, h - 1)]
    target = float(rng.uniform(0.80, 0.89))
    n_obs = _place_obstacles(grid, rng, zone, target, 400,
                             lambda r: (int(r.integers(2, 5)), int(r.integers(2, 5))))
    return _finish(grid, 'rack_warehouse', seed, dict(
        rack_rows=len(rows), rack_depth=rd, aisle_width=aw, cross_aisle_width=ca, cross_aisles=len(gaps),
        rack_bay_length=seg, work_zone_width=zone_w, rack_field_x=[int(fx0), int(fx1)], rack_row_y=[int(v) for v in rows],
        obstacles=int(n_obs), rooms=0, doors=0))


GENERATORS = {'corridor_office': generate_corridor_office, 'rack_warehouse': generate_rack_warehouse}


def generate_family_map(family, seed):
    if family not in GENERATORS:
        raise ValueError(f'unknown new family {family!r}; have {NEW_FAMILIES}')
    return GENERATORS[family](int(seed))
