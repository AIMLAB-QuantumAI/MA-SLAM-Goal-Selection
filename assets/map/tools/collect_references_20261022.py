from pathlib import Path
import json,requests,hashlib,runpy,concurrent.futures,urllib.parse
R=Path('C:/AIMLAB');P=R/'projects/MA-SLAM-Goal-Selection';M=P/'assets/map'
dl=runpy.run_path(str(R/'.agents/skills/browser-paper-downloader/scripts/download_paper.py'))
papers=[('houseexpo','1903.09845'),('explore_bench','2202.11931'),('mapex','2409.15590'),('arena4','2409.12471')]
def get(pair):
    key,aid=pair;u='https://arxiv.org/pdf/'+aid
    b=dl['try_direct_download'](u)
    if not b or not dl['validate_pdf_data'](b):return {'key':key,'arxiv':aid,'status':'download_failed','url':u}
    import fitz
    doc=fitz.open(stream=b,filetype='pdf');out=P/'archive/papers'/(key+'_'+aid+'.pdf')
    if not out.exists():out.write_bytes(b)
    full='\n\n'.join(f'## PDF page {i+1}\n'+p.get_text() for i,p in enumerate(doc))
    text=M/'references'/f'{key}_{aid}_fulltext.md';text.parent.mkdir(parents=True,exist_ok=True);text.write_text(full,encoding='utf-8')
    return dict(key=key,arxiv=aid,status='full_text_available',url=u,pdf=str(out),pages=len(doc),sha256=hashlib.sha256(b).hexdigest(),text=str(text))
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(get,papers))
(M/'references/paper_manifest_20261022.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(rows,ensure_ascii=False))
# Publisher-operated MovingAI data download links are resolved from its own index.
from bs4 import BeautifulSoup
u='https://movingai.com/benchmarks/mapf/index.html';r=requests.get(u,timeout=30);r.raise_for_status();soup=BeautifulSoup(r.text,'html.parser');mf=[]
for a in soup.select('a[href]'):
    name=a.get_text().strip()
    if name.startswith('warehouse-') and name.endswith('.map'):
        url=urllib.parse.urljoin(u,a['href']);rr=requests.get(url,timeout=30);rr.raise_for_status()
        # Some links contain zip-compressed single maps.
        import zipfile,io
        if rr.content[:2]==b'PK':
            z=zipfile.ZipFile(io.BytesIO(rr.content));b=z.read(next(n for n in z.namelist() if n.endswith('.map')))
        else:b=rr.content
        assert b.startswith(b'type '),(url,b[:50])
        path=M/'raw/movingai'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
        mf.append(dict(dataset='movingai',url=url,path=path.relative_to(M).as_posix(),sha256=hashlib.sha256(b).hexdigest(),bytes=len(b)))
(M/'provenance/movingai_files.json').write_text(json.dumps(mf,indent=2),encoding='utf-8')
print('MovingAI warehouses',len(mf))
