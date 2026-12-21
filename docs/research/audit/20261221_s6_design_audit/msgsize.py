import json,sys
rows=[json.loads(l) for l in open(sys.argv[1],encoding="utf-8-sig") if l.strip()]
from collections import defaultdict
g=defaultdict(list)
for r in rows: g[(r["cfg"],r["cond"])].append(r)
for k in sorted(g):
    if k[1] not in ("rate1e4","sub_ghz_lowrate"): continue
    rs=g[k]
    msgs=sum(r["msgs"] for r in rs); pb=sum(r["pair_bytes_total"] for r in rs); sb=sum(r["sync_bytes"] for r in rs); sm=sum(r["sync_messages"] for r in rs)
    rm=sum(r["relay_messages"] for r in rs); dm=sum(r["direct_messages"] for r in rs)
    print(k, "map msgs",msgs,"relay",rm,"direct",dm,"avg bytes/map msg (incl summaries in pair_bytes?)", round(pb/max(1,msgs)), "sync msgs",sm,"sync bytes/msg", round(sb/max(1,sm)))
