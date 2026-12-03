"""Data-only map atlas, source hashes and physical geometry inventory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
os.environ.setdefault('MPLBACKEND','Agg')
os.environ.setdefault('NUMBA_NUM_THREADS','1')
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
import numpy as np
import matplotlib.pyplot as plt
from sim2d.industrial_maps import TEAM_SIZES
from sim2d.external_maps import load_external_map

def review(root):
    root=Path(root).resolve()
    catalog=json.loads((root/'catalog.json').read_text(encoding='utf-8'))
    records=catalog['records']
    for r in records:
        data=load_external_map(root/r['prepared_file'],expected_sha256=r['prepared_sha256'],metadata=r,spawn_clearance_cells=1)
        assert data.metadata['target_reachable_fraction']>=.95
    fig,axes=plt.subplots(3,6,figsize=(22,10),layout='constrained')
    for row,family in enumerate(('office','factory','logistics')):
        for col,n in enumerate(TEAM_SIZES):
            r=next(r for r in records if r.get('family')==family and r.get('agents_profile')==n and r.get('generator_seed')==11000)
            with np.load(root/r['prepared_file']) as z: grid=z['gt_map']
            h,w=grid.shape
            ax=axes[row,col]
            ax.imshow(grid==0,cmap='gray',interpolation='nearest',extent=(0,w*.4,h*.4,0))
            ax.set_title(f'{family} | N={n}\n{w*.4:g} x {h*.4:g} m | {r["rooms"]} zones',fontsize=10)
            ax.set(xlabel='x [m]',ylabel='y down [m]')
    fig.suptitle('Training building 11000: variable partitions, doors and obstacles; synthetic layouts',fontsize=15)
    fig.savefig(root/'overview.png',dpi=120)
    plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(20,7),layout='constrained')
    for ax,family in zip(axes,('office','factory','logistics')):
        r=next(r for r in records if r.get('family')==family and r.get('agents_profile')==128 and r.get('generator_seed')==11000)
        with np.load(root/r['prepared_file']) as z:grid=z['gt_map']
        ax.imshow(grid==0,cmap='gray',interpolation='nearest',extent=(0,256,192,0))
        ax.set(title=f'{family} | {r["rooms"]} zones | {r["obstacles"]} obstacles',xlabel='x [m]',ylabel='y down [m]')
    fig.suptitle('N=128 profile | 256 x 192 m | original 640 x 480 raster, 0.4 m/cell',fontsize=15)
    fig.savefig(root/'profile_128.png',dpi=150)
    plt.close(fig)
    inventory=[]
    for n in TEAM_SIZES:
        rr=[r for r in records if r.get('agents_profile')==n]
        inventory.append(dict(agents=n,maps=len(rr),shape_hw=rr[0]['shape_hw'],
            min_free_area_m2=min(r['free_area_m2'] for r in rr),max_free_area_m2=max(r['free_area_m2'] for r in rr),
            min_m2_per_robot=min(r['free_area_m2'] for r in rr)/n,
            rooms_range=[min(r['rooms'] for r in rr),max(r['rooms'] for r in rr)],
            doors_range=[min(r['doors'] for r in rr),max(r['doors'] for r in rr)]))
    (root/'geometry_inventory.json').write_text(json.dumps(inventory,indent=2),encoding='utf-8')
    archive=hashlib.sha256((root/'generator_source.py.txt').read_bytes()).hexdigest()
    assert archive==catalog['generator_sha256']
    hashes={str(p.relative_to(root)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file() and p.name!='bundle_manifest.json'}
    (root/'bundle_manifest.json').write_text(json.dumps(dict(schema_version=1,files=hashes,
        generator_snapshot_sha256=archive,status='data only; no training/evaluation'),indent=2),encoding='utf-8')
    print(json.dumps(dict(maps=len(records),profiles=inventory,files=len(hashes)),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--map-root',type=Path,default=ROOT/'assets/map/scale_suite_v1_20261023')
    review(p.parse_args().map_root)
