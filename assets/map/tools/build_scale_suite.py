"""Generate a fresh large-team map bundle. Never starts a simulator or training."""
import argparse
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
os.environ.setdefault('NUMBA_NUM_THREADS','1')
from sim2d.industrial_maps import write_scale_suite

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=ROOT/'assets/map/scale_suite_v1_20261023')
    p.add_argument('--source-map-root',type=Path,default=ROOT/'assets/map')
    a=p.parse_args()
    catalog=write_scale_suite(a.output,a.source_map_root)
    print('data maps:',len(catalog['records']),'output:',a.output)
