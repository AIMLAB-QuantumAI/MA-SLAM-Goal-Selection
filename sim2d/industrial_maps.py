"""Versioned, non-tiled synthetic industrial layouts and conservative source reduction.

Data preparation only. No environment, policy, optimizer or external simulator is run.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from sim2d.maps import connected_components

TEAM_SIZES = (4, 8, 16, 32, 64, 128)
RESOLUTION = 0.4
PROFILES = {n: dict(width_m=w, height_m=h, resolution_m_per_cell=RESOLUTION)
            for n, w, h in [(4,48,40),(8,64,48),(16,96,64),(32,128,96),(64,192,128),(128,256,192)]}
FAMILIES = ('office', 'factory', 'logistics')


def conservative_coarsen(gt, unknown, target, factor):
    if isinstance(factor, bool) or not isinstance(factor, int) or factor < 1:
        raise ValueError('factor must be a positive integer')
    if gt.ndim != 2 or unknown.shape != gt.shape or target.shape != gt.shape:
        raise ValueError('coarsening inputs must have the same HxW shape')
    ph, pw = (-gt.shape[0]) % factor, (-gt.shape[1]) % factor
    def pool(array, padding):
        a = np.pad(array, ((0,ph),(0,pw)), constant_values=padding)
        return a.reshape(a.shape[0]//factor,factor,a.shape[1]//factor,factor).any(axis=(1,3))
    blocked = pool((gt == -1) | unknown, True)
    return dict(gt_map=np.where(blocked,-1,0).astype(np.int8), unknown_mask=pool(unknown, True),
                evaluation_mask=pool(target, False) & ~blocked, padding_hw=[ph,pw])


def generate_industrial_map(family, agents, seed):
    if family not in (*FAMILIES,'campus') or agents not in PROFILES:
        raise ValueError('unknown layout family or unsupported team size')
    profile = PROFILES[agents]
    h, w = round(profile['height_m']/RESOLUTION), round(profile['width_m']/RESOLUTION)
    rng = np.random.default_rng(seed)
    grid = np.zeros((h,w), np.int8)
    grid[[0,-1],:] = -1
    grid[:,[0,-1]] = -1
    rooms, doors, obstacles = [], [], []
    min_side = {'office':18,'factory':30,'logistics':32,'campus':14}[family]
    max_side = {'office':42,'factory':72,'logistics':80,'campus':32}[family]
    door_width = {'office':4,'factory':6,'logistics':8,'campus':4}[family]

    def split(x0,y0,x1,y1):
        sx,sy=x1-x0,y1-y0
        axes=[axis for axis,span in [(0,sx),(1,sy)] if span >= 2*min_side+1]
        if not axes or (max(sx,sy)<=max_side and rng.random()<0.75):
            rooms.append((x0,y0,x1,y1)); return
        if sx > 1.6*sy and 0 in axes: axis=0
        elif sy > 1.6*sx and 1 in axes: axis=1
        else: axis=int(rng.choice(axes))
        if axis==0:
            cut=int(rng.integers(x0+min_side,x1-min_side))
            grid[y0:y1,cut]=-1
            split(x0,y0,cut,y1); split(cut+1,y0,x1,y1)
            good=(grid[y0:y1,cut-1]==0)&(grid[y0:y1,cut+1]==0)
        else:
            cut=int(rng.integers(y0+min_side,y1-min_side))
            grid[cut,x0:x1]=-1
            split(x0,y0,x1,cut); split(x0,cut+1,x1,y1)
            good=(grid[cut-1,x0:x1]==0)&(grid[cut+1,x0:x1]==0)
        candidates=[i for i in range(2,len(good)-door_width-1) if good[i:i+door_width].all()]
        if not candidates: raise ValueError('layout has no safe doorway; generator parameters need revision')
        for _ in range(min(2,len(candidates))):
            start=int(rng.choice(candidates))
            if axis==0: grid[y0+start:y0+start+door_width,cut]=0
            else: grid[cut,x0+start:x0+start+door_width]=0
            doors.append((axis,cut,start,door_width))
            candidates=[c for c in candidates if abs(c-start)>door_width+2]
            if not candidates: break

    split(1,1,w-1,h-1)
    for x0,y0,x1,y1 in rooms:
        sx,sy=x1-x0,y1-y0
        # A free perimeter inside every room preserves access to all its doors.
        margin=4
        attempts={'office':6,'factory':12,'logistics':18,'campus':3}[family]
        for _ in range(attempts):
            if family=='office': ow,oh=int(rng.integers(2,6)),int(rng.integers(2,5))
            elif family=='factory': ow,oh=int(rng.integers(3,13)),int(rng.integers(3,10))
            elif family=='logistics':
                ow,oh=int(rng.integers(3,6)),int(rng.integers(10,24))
                if rng.random()<.5: ow,oh=oh,ow
            else: ow,oh=int(rng.integers(3,7)),int(rng.integers(3,7))
            if sx<=2*margin+ow or sy<=2*margin+oh: continue
            x=int(rng.integers(x0+margin,x1-margin-ow))
            y=int(rng.integers(y0+margin,y1-margin-oh))
            if np.all(grid[y-2:y+oh+2,x-2:x+ow+2]==0):
                grid[y:y+oh,x:x+ow]=-1
                obstacles.append((x,y,ow,oh))
    labels,count=connected_components(grid)
    if count!=1: raise ValueError('generator produced disconnected free space; no wall repair is allowed')
    free=int(np.count_nonzero(grid==0))
    metadata=dict(kind='procedural synthetic industrial-style layout; not a real building',
                  family=family, agents_profile=agents, generator_seed=int(seed), rooms=len(rooms),
                  doors=len(doors), obstacles=len(obstacles), resolution_m_per_cell=RESOLUTION,
                  resolution_status='declared metric procedural raster',
                  coordinate_frame='raster x right, y down', free_cells=free, free_area_m2=free*RESOLUTION**2,
                  component_count_4=count, target_reachable_fraction=1.0, shape_hw=[h,w],
                  geometry_construction='global stochastic BSP; no copied tiles, image upscaling or post-hoc wall carving')
    return dict(gt_map=grid, unknown_mask=np.zeros_like(grid,bool), evaluation_mask=grid==0, metadata=metadata)


def write_scale_suite(output, source_map_root):
    """Create a new immutable data bundle; refuse overwriting an existing bundle."""
    from sim2d.external_maps import sha256, load_external_map
    output,source_map_root=Path(output).resolve(),Path(source_map_root).resolve()
    output.mkdir(parents=True,exist_ok=False)
    prepared=output/'prepared'; prepared.mkdir()
    records=[]
    generator_hash=sha256(Path(__file__))
    (output/'generator_source.py.txt').write_bytes(Path(__file__).read_bytes())
    for n in TEAM_SIZES:
        specs=[(f,s,role) for f in FAMILIES for role,seeds in
               [('train',(11000,11001,11002)),('validation',(21000,)),('test_id',(31000,))] for s in seeds]
        specs.append(('campus',41000,'test_family'))
        for family,seed,role in specs:
            data=generate_industrial_map(family,n,seed)
            key=f'synthetic_{family}__n{n:03d}_b{seed}'
            path=prepared/f'{key}.npz'
            np.savez_compressed(path,**{k:data[k] for k in ('gt_map','unknown_mask','evaluation_mask')})
            loaded=load_external_map(path,metadata=data['metadata'])
            rec=dict(loaded.metadata,id=key,dataset='synthetic_industrial',split=role,
                     group=f'{family}:building{seed}',prepared_file=f'prepared/{key}.npz',prepared_sha256=sha256(path),
                     generator_sha256=generator_hash, source_file='project:sim2d/industrial_maps.py')
            records.append(rec)
    upstream=json.loads((source_map_root/'catalog_20261022.json').read_text(encoding='utf-8'))
    for r in upstream['records']:
        if r['id'] not in {f'arena_rosnav__arena_nus_com{i}_building' for i in (1,2,3)}: continue
        src=source_map_root/r['prepared_file']
        if sha256(src)!=r['prepared_sha256']: raise ValueError('upstream prepared map SHA mismatch')
        with np.load(src,allow_pickle=False) as d:
            data=conservative_coarsen(d['gt_map'],d['unknown_mask'],d['evaluation_mask'],4)
        key=r['id'].replace('arena_rosnav__','arena_coarse4__')
        path=prepared/f'{key}.npz'
        np.savez_compressed(path,**{k:data[k] for k in ('gt_map','unknown_mask','evaluation_mask')})
        meta=dict(r,resolution_m_per_cell=float(r['resolution_m_per_cell'])*4,
                  resolution_status='source ROS YAML resolution times integer conservative factor 4',
                  source_file=str(src),source_sha256=sha256(src), source_shape_hw=r['shape_hw'],
                  coarsening_factor=4,padding_hw=data['padding_hw'],source_free_area_m2=r['free_cells']*.1**2,
                  kind='held-out Arena simulated building; conservative derived raster, not a site measurement')
        if meta.get('origin') is not None:
            origin=list(meta['origin']); origin[1]-=data['padding_hw'][0]*float(r['resolution_m_per_cell']); meta['origin']=origin
        loaded=load_external_map(path,metadata=meta)
        records.append(dict(loaded.metadata,id=key,dataset='arena_rosnav_coarse4',split='test_industrial_sim',
                            group=r.get('group',r['id']),prepared_file=f'prepared/{key}.npz',prepared_sha256=sha256(path),
                            free_cells=int((loaded.gt_map==0).sum()),free_area_m2=float((loaded.gt_map==0).sum())*.4**2))
    catalog=dict(schema_version=1,date='2026-10-23',bundle='large_team_suite_v1',records=records,
                 team_sizes=list(TEAM_SIZES),profiles=PROFILES,
                 status='data prepared; no environment rollout or training',generator_sha256=generator_hash,
                 source_catalog_sha256=sha256(source_map_root/'catalog_20261022.json'))
    (output/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    return catalog
