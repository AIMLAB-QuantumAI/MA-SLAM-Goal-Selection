"""Read-only source inventory and document/PDF preparation; no project imports."""
from pathlib import Path
import hashlib, json, shutil, re, sys, runpy, urllib.parse
import fitz
import nbformat

ROOT = Path('C:/AIMLAB')
P = ROOT/'projects/MA-SLAM-Goal-Selection'
D = P/'docs/documents'
E = D/'evidence_package'/'evidence_20261022'
A = P/'archive/papers'
T = P/'thesis'
for folder in (D,E,A,T): folder.mkdir(parents=True,exist_ok=True)
def dump(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

if sys.argv[-1]=='inventory':
    if (E/'preexisting_text_sha256.json').exists():
        raise SystemExit('Existing preservation snapshot retained; use verify_iotj_package_20261022.py to compare.')
    rows=[]
    for p in P.rglob('*'):
        if not p.is_file(): continue
        rel=p.relative_to(P).as_posix()
        if rel.startswith(('docs/documents/','archive/papers/','thesis/','.git/')): continue
        s=p.stat(); rows.append({'path':rel,'bytes':s.st_size,'mtime_ns':s.st_mtime_ns})
    dump(E/'preexisting_inventory.json',rows)
    skip_parts={'.venv','venv','node_modules','__pycache__','.git','src_overlay','src','site-packages'}
    hashes={r['path']:sha(P/r['path']) for r in rows if Path(r['path']).suffix.lower() in {'.py','.md','.ipynb','.toml','.txt','.yaml','.yml'} and r['bytes']<5_000_000 and not (set(Path(r['path']).parts)&skip_parts)}
    dump(E/'preexisting_text_sha256.json',hashes)
    print('Inventory',len(rows),'files;',len(hashes),'text hashes')
    nbrows=[]
    for name in ['01_train_2d_ippo','02_analyze_visualize','04_benchmark_models','05_simul_mockup']:
        p=P/'notebooks'/f'{name}.ipynb'; nb=nbformat.read(p,as_version=4)
        lines=[f'# {name} static source and saved text outputs', 'No cells were executed. Notebook source is unchanged.']
        cells=[]
        for i,c in enumerate(nb.cells):
            lines.extend([f'## Cell {i} id={c.get("id", "missing")} type={c.cell_type} execution={c.get("execution_count")}',c.source])
            outs=[]
            for j,o in enumerate(c.get('outputs',[])):
                text=o.get('text') or o.get('data',{}).get('text/plain') or '\n'.join(o.get('traceback',[]))
                if text: lines.extend(['Saved output:',str(text)])
                outs.append({'type':o.output_type,'mime':list(o.get('data',{})), 'error':o.get('ename'),'text_chars':len(str(text or ''))})
                if 'image/png' in o.get('data',{}):
                    import base64
                    out=E/f'{name}_cell{i}_out{j}.png'; out.write_bytes(base64.b64decode(o.data['image/png']))
            cells.append({'index':i,'id':c.get('id'),'type':c.cell_type,'execution_count':c.get('execution_count'),'source_chars':len(c.source),'outputs':outs})
        (E/f'{name}_static.md').write_text('\n\n'.join(lines),encoding='utf-8')
        nbrows.append({'notebook':p.relative_to(P).as_posix(),'sha256':sha(p),'cells':cells})
    dump(E/'notebook_inventory.json',nbrows)

if sys.argv[-1]=='collect':
    index=json.loads((ROOT/'archive/papers/papers_index.json').read_text(encoding='utf-8'))
    keys=[('P01','Coordinated Multi-Robot Exploration'),('P02','CARE -'),('P03','R-FAC -'),('P04','ACHORD -'),('P05','IR2 -'),('P06','PRoID -'),('P07','WiSER-X -'),('P08','C2-Explorer -'),('P09','Graph Neural Network-based Multi-agent Reinforcement'),('P10','Deep Reinforcement Learning for Decentralized Multi-Robot Exploration')]
    manifest=json.loads((A/'literature_manifest_20261022.json').read_text(encoding='utf-8')) if (A/'literature_manifest_20261022.json').exists() else []
    for ident,key in keys:
        hits=[x for x in index if x['title'].startswith(key)]
        if len(hits)!=1: raise RuntimeError((key,len(hits)))
        rec=dict(hits[0]); src=ROOT/rec['relative_path']; dest=A/src.name
        if not dest.exists(): shutil.copyfile(src,dest)
        assert sha(src)==sha(dest)
        rec.update(id=ident,source_local=str(src),project_pdf=str(dest),collection='existing_local_copy',sha256=sha(dest))
        doc=fitz.open(dest); rec['pages']=len(doc)
        txt='\n\n'.join(f'## PDF page {i+1}\n\n'+p.get_text() for i,p in enumerate(doc))
        (E/f'{ident}_fulltext.md').write_text(txt,encoding='utf-8')
        rec['text_evidence']=str(E/f'{ident}_fulltext.md')
        manifest=[r for r in manifest if r['id']!=ident]
        manifest.append(rec)
        print(ident,rec['title'],rec['year'],rec['venue'],rec['pages'])
    dump(A/'literature_manifest_20261022.json',manifest)

if sys.argv[-1]=='download_iotj':
    import requests
    from bs4 import BeautifulSoup
    existing=json.loads((A/'literature_manifest_20261022.json').read_text(encoding='utf-8'))
    dl=runpy.run_path(str(ROOT/'.agents/skills/browser-paper-downloader/scripts/download_paper.py'))
    targets=[('P11','https://ira.lib.polyu.edu.hk/handle/10397/121084','Qu_Scalable_Bi-level_Reinforcement.pdf','Scalable Bi-Level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments With Obstacles','10.1109/JIOT.2026.3708006','2026'),('P12','https://oulurepo.oulu.fi/handle/10024/51591','nbnfioulu-202408235564.pdf','Beamforming Design for Integrated Sensing, Over-the-Air Computation, and Communication in Internet of Robotic Things','10.1109/JIOT.2024.3433390','2024')]
    for ident,landing,needle,title,doi,year in targets:
        html=requests.get(landing,timeout=40); html.raise_for_status()
        (E/f'{ident}_institutional_metadata.html').write_text(html.text,encoding='utf-8')
        soup=BeautifulSoup(html.text,'html.parser')
        links=[urllib.parse.urljoin(landing,a['href']) for a in soup.select('a[href]') if needle in a['href']]
        if not links:
            links=[m['content'] for m in soup.select('meta[name="citation_pdf_url"]')]
        if not links: raise RuntimeError('No public PDF link '+ident)
        url=links[0]
        data=dl['try_direct_download'](url)
        if not data or not dl['validate_pdf_data'](data): raise RuntimeError('Invalid PDF '+ident)
        dest=A/(dl['sanitize_filename'](title)+'.pdf')
        if not dest.exists(): dest.write_bytes(data)
        doc=fitz.open(dest)
        (E/f'{ident}_fulltext.md').write_text('\n\n'.join(f'## PDF page {i+1}\n\n'+p.get_text() for i,p in enumerate(doc)),encoding='utf-8')
        authors=[m.get('content') for m in soup.select('meta[name="citation_author"]')]
        existing=[r for r in existing if r['id']!=ident]
        existing.append(dict(id=ident,title=title,authors=authors,year=year,venue='IEEE Internet of Things Journal',doi=doi,url=landing,pdf_url=url,collection='new_public_institutional_download',project_pdf=str(dest),sha256=sha(dest),pages=len(doc),text_evidence=str(E/f'{ident}_fulltext.md')))
        dump(A/'literature_manifest_20261022.json',existing)
        print(ident,url,len(data),len(doc))

if sys.argv[-1]=='closest_prior':
    src=ROOT/'archive/papers/Exogenous Fault Detection And Recovery Solutions in Swarm Robotics.pdf'
    dest=A/src.name
    if not dest.exists(): shutil.copyfile(src,dest)
    assert sha(src)==sha(dest)
    doc=fitz.open(dest)
    (E/'P12_fulltext.md').write_text('\n\n'.join(f'## PDF page {i+1}\n\n'+p.get_text() for i,p in enumerate(doc)),encoding='utf-8')
    rows=json.loads((A/'literature_manifest_20261022.json').read_text(encoding='utf-8'))
    rows=[r for r in rows if r['id']!='P12']
    rows.append(dict(id='P12',title='Exogenous Fault Detection And Recovery Solutions in Swarm Robotics',authors=['Adil Khadidos'],year='2017',venue='University of Southampton, PhD thesis',project_pdf=str(dest),source_local=str(src),collection='existing_local_copy',sha256=sha(dest),pages=len(doc),text_evidence=str(E/'P12_fulltext.md'),metadata_status='verify_from_pdf'))
    dump(A/'literature_manifest_20261022.json',rows)
    print('P12',len(doc),dest.stat().st_size)
