"""Inspect public upstream metadata; save receipts, never execute upstream code."""
from pathlib import Path
import json,requests,concurrent.futures
BASE=Path(__file__).resolve().parents[1]
OUT=BASE/'provenance'/'discovery_20261022';OUT.mkdir(parents=True,exist_ok=True)
REPOS=['BYU-FROST-Lab/indoor-exploration-competition','TeaganLi/HouseExpo','efc-robot/Explore-Bench','open-rmf/rmf_demos','aws-robotics/aws-robomaker-small-warehouse-world','aws-robotics/aws-robomaker-hospital-world','ipa320/ipa_coverage_planning','castacks/MapEx','MIT-SPARK/Kimera-Multi-Data','Arena-Rosnav/arena-simulation-setup']
def one(repo):
    prefix=repo.replace('/','__')
    # Keep the dated discovery receipts immutable when rerunning this helper.
    if (OUT/(prefix+'__metadata.json')).exists() and (OUT/(prefix+'__tree.json')).exists():
        meta=json.loads((OUT/(prefix+'__metadata.json')).read_text(encoding='utf-8'));tree=json.loads((OUT/(prefix+'__tree.json')).read_text(encoding='utf-8'))
        return dict(repo=repo,branch=meta['default_branch'],commit=tree['sha'],cached=True)
    s=requests.Session();s.headers['User-Agent']='AIMLAB-map-research/1.0'
    r=s.get('https://api.github.com/repos/'+repo,timeout=35);r.raise_for_status();meta=r.json()
    b=meta['default_branch'];r=s.get(f'https://api.github.com/repos/{repo}/git/trees/{b}?recursive=1',timeout=60);r.raise_for_status();tree=r.json()
    (OUT/(prefix+'__metadata.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/(prefix+'__tree.json')).write_text(json.dumps(tree,ensure_ascii=False,indent=2),encoding='utf-8')
    paths=[x for x in tree.get('tree',[]) if x['type']=='blob']
    notices=[x for x in paths if Path(x['path']).name.lower() in ['readme.md','license','license.txt','license.md','copying','notice'] and '/' not in x['path']]
    for x in notices:
        data=s.get(f'https://raw.githubusercontent.com/{repo}/{tree["sha"]}/{x["path"]}',timeout=35);data.raise_for_status()
        (OUT/(prefix+'__'+Path(x['path']).name)).write_bytes(data.content)
    hits=[{'path':x['path'],'size':x.get('size')} for x in paths if x['path'].lower().endswith(('.map','.pgm','.png','.yaml','.world','.tar.gz','.zip','.npy','.npz','.json','.xml')) and not any(v in x['path'].lower() for v in ['texture','node_modules','__pycache__'])]
    return dict(repo=repo,branch=b,commit=tree['sha'],license=meta.get('license'),archived=meta['archived'],file_count=len(paths),matches=hits[:100],total_matches=len(hits))
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    for repo,res in zip(REPOS,pool.map(lambda r:one(r),REPOS)):
        print(json.dumps(res,ensure_ascii=False))
