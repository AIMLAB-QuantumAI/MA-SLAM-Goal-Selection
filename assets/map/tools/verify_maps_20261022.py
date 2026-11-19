"""Verify acquired geometry/provenance, not learning performance."""
from pathlib import Path
import json,hashlib,collections,ast
import numpy as np
from scipy import ndimage as ndi
import fitz
import os
def raw_root(root):
    """원본 외부 데이터 위치: MA_SLAM_MAP_RAW_ROOT, 없으면 이 폴더의 raw/(내용이 있을 때), 없으면 D 미러(AIMLAB_DATA_ROOT, 기본 D:/AIMLAB)."""
    env=os.environ.get('MA_SLAM_MAP_RAW_ROOT')
    if env:return Path(env)
    local=root/'raw'
    if local.is_dir() and any(local.iterdir()):return local
    return Path(os.environ.get('AIMLAB_DATA_ROOT','D:/AIMLAB'))/root.relative_to(root.parents[3])/'raw'
ROOT=Path(__file__).resolve().parents[1];P=ROOT.parents[1];RAW=raw_root(ROOT)
catalog=json.loads((ROOT/'catalog_20261022.json').read_text(encoding='utf-8'));records=catalog['records'];errors=[]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for r in json.loads((ROOT/'provenance/raw_file_manifest_20261022.json').read_text(encoding='utf-8')):
    p=(RAW/r['local_path'][len('raw/'):]) if r['local_path'].startswith('raw/') else ROOT/r['local_path'];b=p.read_bytes()
    if len(b)!=r['bytes'] or sha(p)!=r['sha256'] or hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()!=r['git_blob_sha1']:errors.append('raw provenance '+r['local_path'])
for r in records:
    source=ROOT/r['source_file'];prepared=ROOT/r['prepared_file']
    if sha(source)!=r['source_sha256'] or sha(prepared)!=r['prepared_sha256']:errors.append('content hash '+r['id'])
    with np.load(prepared,allow_pickle=False) as z:
        gt=z['gt_map'];unknown=z['unknown_mask'];target=z['evaluation_mask']
        if gt.dtype!=np.int8 or list(gt.shape)!=r['shape_hw'] or not set(np.unique(gt)).issubset({-1,0}):errors.append('occupancy schema '+r['id'])
        if np.any((gt==0)&unknown) or np.any(target&(gt!=0)):errors.append('target/unknown semantics '+r['id'])
        if int((gt==0).sum())!=r['free_cells']:errors.append('free count '+r['id'])
        if r['dataset']=='kth_mapex':
            occ=np.load(source,allow_pickle=False);labels=np.load(source.parent/'valid_space.npy',allow_pickle=False)
            if not np.array_equal(gt==0,occ==254):errors.append('KTH occupancy inversion or closed doors '+r['id'])
            if not np.array_equal(target,(labels>0)&(occ==254)):errors.append('KTH scoring mask '+r['id'])
            if not np.any((gt==0)&(labels==0)):errors.append('KTH corridor-mask regression '+r['id'])
        if r['dataset']=='houseexpo' and r['largest_component_fraction']<.99:errors.append('HouseExpo disconnected '+r['id'])
hash_splits={}
for r in records:hash_splits.setdefault(r['geometry_d4_sha256'],set()).add(r['split'])
leaks=[h for h,s in hash_splits.items() if 'train' in s and len(s)>1]
if leaks:errors.append('exact rotation/reflection train leakage')
for p in (ROOT/'tools').glob('*.py'):ast.parse(p.read_text(encoding='utf-8'))
# Reuse the earlier immutable text snapshot only as an independent preservation reference.
old=P/'docs/documents/evidence_package/evidence_20261022/preexisting_text_sha256.json';changes=[]
if old.exists():
    frozen=json.loads(old.read_text(encoding='utf-8'))
    for path,h in frozen.items():
        q=P/path
        if not q.exists() or sha(q)!=h:changes.append(path)
    nbs=json.loads((old.parent/'notebook_inventory.json').read_text(encoding='utf-8'))
    nb_changes=[r['notebook'] for r in nbs if sha(P/r['notebook'])!=r['sha256']]
else:frozen={};nb_changes=[]
old_package=P/'docs/documents/evidence_package/deliverables_manifest_20261022.json';old_changes=[]
if old_package.exists():
    old_entries=json.loads(old_package.read_text(encoding='utf-8'))['files']
    for r in old_entries:
        if r['sha256'] and sha(Path(r['path']))!=r['sha256']:old_changes.append(r['path'])
else:old_entries=[]
papers=json.loads((ROOT/'references/paper_manifest_20261022.json').read_text(encoding='utf-8'))
for r in papers:
    p=Path(r['pdf'])
    if sha(p)!=r['sha256'] or len(fitz.open(p))!=r['pages']:errors.append('reference PDF '+r['key'])
link_count=0
import re,yaml
for p in [ROOT/'README.md',ROOT/'ADOPTION_PLAN_20261022.md',ROOT/'references/REFERENCE_NOTES_20261022.md',ROOT/'provenance/TASK_MAPS_20261022.md']:
    text=p.read_text(encoding='utf-8');end=text.find('\n---',4);front=yaml.safe_load(text[4:end]);body=text[end+4:]
    if not isinstance(front['tags'],list) or str(front['date'])!='2026-10-22':errors.append('note schema '+p.name)
    if re.search(r'^#{1,6} .*?(?:\$|\*\*)',body,re.M):errors.append('note heading '+p.name)
    for target in re.findall(r'\[\[([^\]|]+)(?:\|[^\]]*)?\]\]',text):
        q=Path('C:/AIMLAB')/target.split('#')[0]
        if not q.exists() and not Path(str(q)+'.md').exists():errors.append('wiki target '+target)
        link_count+=1
out={'date':'2026-10-22','prepared_maps_checked':len(records),'map_encoding':'int8: -1 occupied, 0 free; separate unknown and scoring masks','upstream_files_checked':len(json.loads((ROOT/'provenance/raw_file_manifest_20261022.json').read_text(encoding='utf-8'))),'reference_pdfs_checked':len(papers),'authored_wikilinks_checked':link_count,'exact_d4_train_leak_groups':leaks,'preexisting_text_hashes_checked':len(frozen),'preexisting_text_changes':changes,'preexisting_notebook_changes':nb_changes,'prior_deliverable_files_checked':len(old_entries),'prior_deliverable_changes':old_changes,'source_issues_retained':catalog['source_issues'],'errors':errors,'run_training':False,'run_rollout':False,'runtime_integration_tested':False}
(ROOT/'provenance/verification_20261022.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k!='source_issues_retained'},ensure_ascii=False))
raise SystemExit(bool(errors or changes or nb_changes or old_changes))
