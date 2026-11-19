"""Acquire pinned public map assets; never install or execute upstream code."""
from pathlib import Path
import requests,json,hashlib,tarfile,io,concurrent.futures
import os
def raw_root(root):
    """원본 외부 데이터 위치: MA_SLAM_MAP_RAW_ROOT, 없으면 이 폴더의 raw/(내용이 있을 때), 없으면 D 미러(AIMLAB_DATA_ROOT, 기본 D:/AIMLAB)."""
    env=os.environ.get('MA_SLAM_MAP_RAW_ROOT')
    if env:return Path(env)
    local=root/'raw'
    if local.is_dir() and any(local.iterdir()):return local
    return Path(os.environ.get('AIMLAB_DATA_ROOT','D:/AIMLAB'))/root.relative_to(root.parents[3])/'raw'
ROOT=Path(__file__).resolve().parents[1]; DISC=ROOT/'provenance/discovery_20261022';RAW=raw_root(ROOT)
def relroot(p):
    """assets/map 기준 상대 경로. RAW가 D 미러에 있으면 raw/<...>로 기록해 기존 기록과 같게 한다."""
    p=Path(p)
    if RAW!=ROOT/'raw' and RAW in p.parents:return 'raw/'+p.relative_to(RAW).as_posix()
    return p.relative_to(ROOT).as_posix()
def read(repo):
    pre=repo.replace('/','__');return json.loads((DISC/(pre+'__tree.json')).read_text(encoding='utf-8'))
def sha(b):return hashlib.sha256(b).hexdigest()
jobs=[]
def add(repo,source_id,predicate):
    tree=read(repo)
    for x in tree['tree']:
        if x['type']=='blob' and predicate(x['path']):jobs.append((repo,source_id,tree['sha'],x))
add('TeaganLi/HouseExpo','houseexpo',lambda p:p=='HouseExpo/json.tar.gz' or p.endswith('jsonReader.py') or p in ['LICENSE','README.md'])
add('castacks/MapEx','kth_mapex',lambda p:p.startswith('kth_test_maps/') and p.endswith(('.npy','.png')) or p in ['README.md','LICENSE','scripts/explore.py','scripts/sim_utils.py','configs/base.yaml'])
add('ipa320/ipa_coverage_planning','ipa_floorplans',lambda p:p.startswith('ipa_room_segmentation/common/files/test_maps/') and p.endswith('.png') and not any(s in p for s in ['_gt_','trashbins']) or p.endswith('LICENSE') or p in ['README.md','ipa_room_segmentation/README.md','ipa_room_segmentation/package.xml'])
add('efc-robot/Explore-Bench','explore_bench',lambda p:p.startswith('exploration_benchmark/blueprints/') and p.endswith(('.pgm','.yaml')) or p in ['README.md','exploration_benchmark/package.xml'])
add('open-rmf/rmf_demos','open_rmf',lambda p:p.startswith('rmf_demos_maps/maps/') and any('/'+s+'/' in p for s in ['airport_terminal','clinic','hotel','office','campus']) and p.endswith(('.png','.yaml')) or p in ['README.md','LICENSE','rmf_demos_maps/package.xml'])
ARENA_WORLDS=['factory','small_warehouse','hospital','arena_hospital_small','arena_hospital_large','arena_nus_com1_building','arena_nus_com2_building','arena_nus_com3_building','arena_hawker_centre','arena_corridor']
add('Arena-Rosnav/arena-simulation-setup','arena_rosnav',lambda p:any(p.startswith('worlds/'+w+'/map/') for w in ARENA_WORLDS) and Path(p).name in ['map.pgm','map.yaml','map.world.yaml'] or p in ['README.md','LICENSE','package.xml'])
def fetch(job):
    repo,sid,commit,x=job;url=f'https://raw.githubusercontent.com/{repo}/{commit}/{x["path"]}';dest=RAW/sid/x['path'];dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():data=dest.read_bytes()
    else:
        r=requests.get(url,timeout=90);r.raise_for_status();data=r.content
        dest.write_bytes(data)
    assert len(data)==x['size'],(url,len(data),x['size'])
    assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==x['sha']
    return dict(dataset=sid,repository=repo,commit=commit,upstream_path=x['path'],url=url,local_path=relroot(dest),bytes=len(data),sha256=sha(data),git_blob_sha1=x['sha'])
if __name__=='__main__':
    rows=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for row in pool.map(fetch,jobs):rows.append(row)
    (ROOT/'provenance/raw_file_manifest_20261022.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    archive=RAW/'houseexpo/HouseExpo/json.tar.gz'
    with tarfile.open(archive,'r:gz') as tf:
        members=[m for m in tf.getmembers() if m.isfile() and m.name.endswith('.json')]
        selected=sorted(members,key=lambda m:sha(m.name.encode()))[:256]
        index=[dict(member=m.name,bytes=m.size,selected=m in selected) for m in members]
        (ROOT/'provenance/houseexpo_archive_index.json').write_text(json.dumps(index,indent=2),encoding='utf-8')
        for m in selected:
            # Deliberately do not extract paths supplied by tar members.
            data=tf.extractfile(m).read();out=RAW/'houseexpo/selected_json'/Path(m.name).name
            out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
        print('HouseExpo total layouts',len(members),'selected',len(selected))
    print('Raw downloads',len(rows),'bytes',sum(r['bytes'] for r in rows))
    print('Per source',{s:sum(r['dataset']==s for r in rows) for s in sorted({r['dataset'] for r in rows})})
