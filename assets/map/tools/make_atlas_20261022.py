from pathlib import Path
import json,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];rows=json.loads((ROOT/'catalog_20261022.json').read_text(encoding='utf-8'))['records']
select=sorted([r for r in rows if r['dataset']=='houseexpo'],key=lambda r:int(r['notes'].split('Room count ')[1]),reverse=True)[:3]
for mid in ['50010535_PLAN1','50015847','50052749']:
    select.append(next(r for r in rows if r['dataset']=='kth_mapex' and r['id'].endswith('__'+mid)))
for mid in ['Freiburg101_scan','NLB']:
    select.append(next(r for r in rows if r['dataset']=='ipa_floorplans' and r['id'].endswith('__'+mid)))
for mid in ['factory','small_warehouse','hospital']:
    select.append(next(r for r in rows if r['dataset']=='arena_rosnav' and r['group']==mid))
select.append(next(r for r in rows if r['dataset']=='movingai'))
fig,axes=plt.subplots(4,3,figsize=(15,13),facecolor='#f4f5f6')
for ax,r in zip(axes.flat,select):
    with np.load(ROOT/r['prepared_file'],allow_pickle=False) as z:
        image=np.where(z['gt_map']==0,1.,0.);image[z['unknown_mask']]=.5
    ax.imshow(image,cmap='gray',vmin=0,vmax=1,interpolation='nearest');ax.set_axis_off()
    ax.set_title(r['dataset']+' / '+r['id'].split('__')[1][:27]+'\n'+str(r['shape_hw'][1])+' x '+str(r['shape_hw'][0]),fontsize=9)
fig.suptitle('Candidate map families for generalization studies\nWhite: free | Black: occupied | Gray: source unknown',fontsize=16)
fig.tight_layout(rect=(0,0,1,.95));fig.savefig(ROOT/'map_family_overview_20261022.png',dpi=120);plt.close(fig)
print('Atlas written')
