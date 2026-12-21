import json,sys
from collections import defaultdict
rows=[json.loads(l) for l in open(sys.argv[1],encoding="utf-8-sig") if l.strip()]
g=defaultdict(list)
for r in rows:
    if r["cfg"]=="s5t_P502": g[r["cond"]].append(r)
for c,rs in sorted(g.items()):
    print(c, "pairs", round(sum(r["mean_connected_pairs"] for r in rs)/len(rs),1), "comps", round(sum(r["mean_components"] for r in rs)/len(rs),2))
# which D-lock sg episode splits
for r in rows:
    if r["cfg"]=="dxP502_D_sg" and r["mean_components"]>1.0000001:
        print("split episode", r["map"], r["seed"], r["mean_components"], r["d95"])
