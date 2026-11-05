"""Validate new research documentation without importing or executing project code."""
from pathlib import Path
import json,hashlib,re,sys
import fitz
import yaml
P=Path('C:/AIMLAB/projects/MA-SLAM-Goal-Selection'); R=Path('C:/AIMLAB');D=P/'docs/documents';E=D/'evidence_package'/'evidence_20261022';T=P/'thesis';A=P/'archive/papers'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
hashes=json.loads((E/'preexisting_text_sha256.json').read_text(encoding='utf-8'))
changed=[k for k,v in hashes.items() if not (P/k).exists() or sha(P/k)!=v]
notebooks=json.loads((E/'notebook_inventory.json').read_text(encoding='utf-8'))
nbchanged=[n['notebook'] for n in notebooks if sha(P/n['notebook'])!=n['sha256']]
before=json.loads((E/'preexisting_inventory.json').read_text(encoding='utf-8'))
metachanged=[]
for r in before:
    p=P/r['path']
    if not p.exists():metachanged.append({'path':r['path'],'status':'missing'});continue
    s=p.stat()
    if s.st_size!=r['bytes'] or s.st_mtime_ns!=r['mtime_ns']:metachanged.append({'path':r['path'],'status':'size_or_mtime_changed'})
rows=json.loads((A/'literature_manifest_20261022.json').read_text(encoding='utf-8'));pdfs=[]
errors=[]
for r in rows:
    p=Path(r['project_pdf']);doc=fitz.open(p)
    okay=p.read_bytes()[:5]==b'%PDF-' and len(doc)==r['pages'] and sha(p)==r['sha256'] and len(doc[0].get_text())>50
    pdfs.append({'id':r['id'],'pages':len(doc),'bytes':p.stat().st_size,'valid':okay})
    if not okay:errors.append('PDF '+r['id'])
    if not Path(r['note']).exists():errors.append('missing note '+r['id'])
linkcount=0;mdcount=0
for p in list(D.glob('*/*.md'))+list(T.glob('*.md')):
    txt=p.read_text(encoding='utf-8');mdcount+=1
    if txt.startswith('---\n'):
        end=txt.find('\n---',4);front=yaml.safe_load(txt[4:end]);body=txt[end+4:]
        if not isinstance(front.get('tags'),list) or str(front.get('date'))!='2026-10-22':errors.append('frontmatter '+p.name)
    else:body=txt
    if re.search(r'^(?:---+|\*\*\*+|___+)\s*$',body,re.M):errors.append('horizontal rule '+p.name)
    if re.search(r'^#{1,6} .*?(?:\$|\*\*)',body,re.M):errors.append('heading style '+p.name)
    for target in re.findall(r'\[\[([^\]|]+)(?:\|[^\]]*)?\]\]',txt):
        target=target.split('#')[0]
        if not target:continue
        q=(p.parent/target).resolve() if target.startswith('.') else R/target
        if not q.exists() and not Path(str(q)+'.md').exists():errors.append('broken wiki '+p.name+' => '+target)
        linkcount+=1
out={'date':'2026-10-22','checks':'static documents and files only; no simulation/training','preexisting_file_count':len(before),'preexisting_text_hash_count':len(hashes),'preexisting_text_hash_changes':changed,'preexisting_metadata_changes':metachanged,'notebook_hash_changes':nbchanged,'pdfs':pdfs,'authored_markdown_checked':mdcount,'wikilinks_checked':linkcount,'errors':errors}
(E/'package_verification.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:out[k] for k in ['preexisting_file_count','preexisting_text_hash_count','preexisting_text_hash_changes','preexisting_metadata_changes','notebook_hash_changes','authored_markdown_checked','wikilinks_checked','errors']},ensure_ascii=False))
print('PDF valid',sum(r['valid'] for r in pdfs),'/',len(pdfs))
sys.exit(1 if errors or changed or nbchanged else 0)
