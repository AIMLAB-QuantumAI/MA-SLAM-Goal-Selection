"""Convert map data only; preserve original geometry and report eligibility limits."""
from pathlib import Path
import json,re,hashlib,math
import numpy as np
from PIL import Image,ImageDraw
import yaml
from scipy import ndimage as ndi
import os
def raw_root(root):
    """원본 외부 데이터 위치: MA_SLAM_MAP_RAW_ROOT, 없으면 이 폴더의 raw/(내용이 있을 때), 없으면 D 미러(AIMLAB_DATA_ROOT, 기본 D:/AIMLAB)."""
    env=os.environ.get('MA_SLAM_MAP_RAW_ROOT')
    if env:return Path(env)
    local=root/'raw'
    if local.is_dir() and any(local.iterdir()):return local
    return Path(os.environ.get('AIMLAB_DATA_ROOT','D:/AIMLAB'))/root.relative_to(root.parents[3])/'raw'
ROOT=Path(__file__).resolve().parents[1];RAW=raw_root(ROOT);OUT=ROOT/'prepared';OUT.mkdir(exist_ok=True)
def relroot(p):
    """assets/map 기준 상대 경로. RAW가 D 미러에 있으면 raw/<...>로 기록해 기존 기록과 같게 한다."""
    p=Path(p)
    if RAW!=ROOT/'raw' and RAW in p.parents:return 'raw/'+p.relative_to(RAW).as_posix()
    return p.relative_to(ROOT).as_posix()
RECORDS=[];ISSUES=[]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def geometry_hash(free):
    y,x=np.where(free)
    if not len(x):return 'empty'
    a=free[y.min():y.max()+1,x.min():x.max()+1]
    keys=[]
    for k in range(4):
        b=np.rot90(a,k)
        for c in [b,np.fliplr(b)]:
            keys.append(hashlib.sha256(str(c.shape).encode()+np.packbits(c).tobytes()).hexdigest())
    return min(keys)
def add(sid,mid,free,source,res=None,res_status='not supplied',unknown=None,labels=None,origin=None,group=None,kind='floorplan',notes='',evaluation_mask=None):
    free=np.asarray(free,dtype=bool);gt=np.where(free,0,-1).astype(np.int8)
    cc,n=ndi.label(free);sizes=np.bincount(cc.ravel())[1:];largest=int(sizes.max()) if n else 0
    fingerprint=geometry_hash(free)
    record=dict(id=sid+'__'+mid,dataset=sid,source_file=relroot(source),source_sha256=sha(source),shape_hw=list(gt.shape),resolution_m_per_cell=res,resolution_status=res_status,origin=origin,coordinate_frame='source raster: row increases downward; preserve source coordinates',free_cells=int(free.sum()),component_count_4=int(n),largest_component_cells=largest,largest_component_fraction=largest/max(1,int(free.sum())),geometry_d4_sha256=fingerprint,group=group or mid,kind=kind,notes=notes,conversion='data preparation only; runtime loader is not connected')
    evaluation_mask=free if evaluation_mask is None else (np.asarray(evaluation_mask,dtype=bool)&free)
    if n:
        target_per_component=np.bincount(cc[evaluation_mask],minlength=n+1);target_per_component[0]=0
        record['best_target_component_cells']=int(target_per_component.max())
        record['target_reachable_fraction']=int(target_per_component.max())/max(1,int(evaluation_mask.sum()))
    else:record['target_reachable_fraction']=0
    record['evaluation_target_cells']=int(evaluation_mask.sum())
    if sid=='houseexpo':
        bucket=int(fingerprint[:8],16)%8
        record['split']='train' if bucket<6 else ('validation' if bucket==6 else 'test_id')
    elif sid=='kth_mapex':record['split']='test_ood_real'
    elif sid=='ipa_floorplans':record['split']='test_ood_floorplan'
    elif sid=='arena_rosnav':record['split']='test_industrial_sim'
    elif sid=='movingai':record['split']='stress_mapf_only'
    else:record['split']='diagnostic_only'
    if res is not None:
        radius=.20;rp=math.ceil(radius/res);yy,xx=np.ogrid[-rp:rp+1,-rp:rp+1];foot=xx*xx+yy*yy<=(radius/res)**2
        feasible=ndi.binary_erosion(free,structure=foot,border_value=0)
        cc2,n2=ndi.label(feasible);ss=np.bincount(cc2.ravel())[1:];record['radius_0p20m_feasible_cells']=int(feasible.sum());record['radius_0p20m_largest_component_cells']=int(ss.max()) if n2 else 0
        record['radius_check_basis']=res_status
    else:record['radius_0p20m_feasible_cells']=None
    record['grid_connected_99pct']=record['largest_component_fraction']>=.99
    folder=OUT/sid;folder.mkdir(exist_ok=True);target=folder/(mid+'.npz')
    payload={'gt_map':gt,'unknown_mask':np.zeros_like(free) if unknown is None else np.asarray(unknown,dtype=bool),'evaluation_mask':evaluation_mask}
    if labels is not None:payload['source_space_labels']=np.asarray(labels)
    np.savez_compressed(target,**payload)
    record['prepared_file']=target.relative_to(ROOT).as_posix();record['prepared_sha256']=sha(target)
    # Preview uses standard black=occupied, white=free, gray=source-unknown.
    pix=np.where(free,255,0).astype('uint8')
    if unknown is not None:pix[np.asarray(unknown,dtype=bool)]=127
    preview=folder/(mid+'.png');Image.fromarray(pix).save(preview)
    record['preview']=preview.relative_to(ROOT).as_posix();RECORDS.append(record)

for path in sorted((RAW/'houseexpo/selected_json').glob('*.json')):
    j=json.loads(path.read_text());resolution=.05;v=(np.array(j['verts'])/resolution).astype(np.int64);lo=v.min(0);v=v-lo+1
    im=Image.new('L',(int(v[:,0].max())+2,int(v[:,1].max())+2));ImageDraw.Draw(im).polygon([tuple(p) for p in v],fill=255)
    add('houseexpo',j['id'],np.asarray(im)>0,path,resolution,'chosen rasterization from metric polygon; 0.05m/cell',origin=[float(lo[0]*resolution),float(lo[1]*resolution)],kind='SUNCG-derived human-designed residential layout',notes='Polygon filled using source topology; not a measured industrial floor. No furniture added. Room count '+str(j['room_num']))
for path in sorted((RAW/'kth_mapex/kth_test_maps').glob('*/occ_map.npy')):
    occ=np.load(path,allow_pickle=False);labels=np.load(path.parent/'valid_space.npy',allow_pickle=False)
    assert set(np.unique(occ)).issubset({0,254}) and labels.shape==occ.shape
    # Source sim_utils.py: 0=occupied,254=free; valid_space>0 is a room/space ID.
    free=(occ==254)
    add('kth_mapex',path.parent.name,free,path,.05,'inferred native 0.05m from source 2x reduction to paper 0.1m; verify before metric claims',labels=labels,evaluation_mask=(labels>0),group=path.parent.name.split('_PLAN')[0],kind='real campus architectural blueprint',notes='All supplied kth_test_maps held out. valid_space labels define scoring, not obstacles: preserve traversable unlabeled door/corridor pixels. Room IDs are not a boolean array originally. No 2x downsampling applied.')
for path in sorted((RAW/'ipa_floorplans/ipa_room_segmentation/common/files/test_maps').glob('*.png')):
    im=np.asarray(Image.open(path).convert('L'));name=path.stem.lower()
    m=re.search(r'freiburg(?:_building)?(\d+)',name);group='freiburg_'+m.group(1) if m else re.sub(r'_scan|_furnitures','',name)
    add('ipa_floorplans',path.stem,im>=250,path,group=group,kind='published coverage/segmentation floor map; per-map real/synthetic provenance unverified',notes='Conservative white>=250 free; physical resolution not declared per file. Keep furniture/scan variants in the same group. Unknown exterior is not inferred.')
for sid,folder in [('arena_rosnav',RAW/'arena_rosnav/worlds'),('explore_bench',RAW/'explore_bench/exploration_benchmark/blueprints')]:
    paths=sorted(folder.glob('*/map/map.yaml')) if sid=='arena_rosnav' else sorted(folder.glob('*.yaml'))
    for path in paths:
        j=yaml.safe_load(path.read_text());image=(path.parent/j['image']).resolve()
        if not image.exists():
            ISSUES.append({'source':relroot(path),'issue':'upstream YAML refers to unavailable image','image':j['image'],'action':'excluded from prepared set; source retained unchanged'})
            continue
        gray=np.asarray(Image.open(image).convert('L')).astype(np.float32)/255
        occupancy=gray if int(j.get('negate',0)) else 1-gray
        free=occupancy<float(j['free_thresh']);occupied=occupancy>float(j['occupied_thresh']);unknown=~(free|occupied)
        mid=path.parents[1].name if sid=='arena_rosnav' else path.stem
        add(sid,mid,free,image,float(j['resolution']),'source ROS map.yaml',unknown=unknown,origin=j['origin'],group=mid,kind='industrial/application simulation' if sid=='arena_rosnav' else 'authored diagnostic topology',notes='ROS unknown cells remain non-traversable in gt_map; unknown_mask retained. Origin uses ROS bottom-left; raster row is top-down. Map YAML is retained in raw.')
for path in sorted((RAW/'movingai').glob('*.map')):
    lines=path.read_text().splitlines();h=int(lines[1].split()[1]);w=int(lines[2].split()[1]);a=np.array([list(s) for s in lines[4:]])
    assert a.shape==(h,w);free=np.isin(a,['.','G','S'])
    add('movingai',path.stem,free,path,kind='synthetic repetitive warehouse MAPF stress map',notes='No physical scale; known-map pathfinding benchmark, not unknown-map exploration evidence.')

# Exact D4 duplicates must never cross train/validation/test. OOD examples are not used to tune training.
byhash={}
for r in RECORDS:byhash.setdefault(r['geometry_d4_sha256'],[]).append(r)
duplicates=[]
for h,items in byhash.items():
    if len(items)>1:
        duplicates.append({'hash':h,'ids':[r['id'] for r in items]})
        if any(r['dataset']!='houseexpo' for r in items):
            for r in items:
                if r['dataset']=='houseexpo':r['split']='quarantine_cross_source_duplicate'
catalog={'schema_version':1,'date':'2026-10-22','occupancy_encoding':{'occupied':-1,'free':0},'learning_status':'NOT CONNECTED TO RUNTIME; no rollout or training performed','records':RECORDS,'exact_d4_duplicate_groups':duplicates,'source_issues':ISSUES}
(ROOT/'catalog_20261022.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'splits_20261022.json').write_text(json.dumps({s:[r['id'] for r in RECORDS if r['split']==s] for s in sorted({r['split'] for r in RECORDS})},indent=2),encoding='utf-8')
from collections import Counter
summary={'counts_by_dataset':dict(Counter(r['dataset'] for r in RECORDS)),'counts_by_split':dict(Counter(r['split'] for r in RECORDS)),'connected_99pct_by_dataset':{s:sum(r['grid_connected_99pct'] for r in RECORDS if r['dataset']==s) for s in sorted({r['dataset'] for r in RECORDS})},'exact_duplicate_groups':len(duplicates)}
(ROOT/'provenance/preparation_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))
