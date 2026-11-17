"""Read saved training results without conflating artifacts with process exit."""
from pathlib import Path
import json,hashlib,re,datetime
from scripts.training_progress_report import read_metric_rows,_best_eval_row

CPU_RUN='20261104_003150_e6ab2b82d7e2'
GPU_RUN='20261105_020801_2626ae18e828'  # fresh re-run; exit_code confirmed. Superseded 20261104_174310_646b3aee7af9 (exit unverified, preserved unmodified).
GPU_SEED_RUNS={7:GPU_RUN,13:'20261104_174311_2eed00a96372',29:'20261104_174312_c3c1a355c34d'}
CAMPAIGN='20261104_225612_7297cd9402ac'
LABELS={'COMPLETE_CONFIRMED':'정상 종료 확인','LOG_TARGET_REACHED_EXIT_UNVERIFIED':'100회·최종 검증 기록 있음 / 종료 코드 미확인',
        'NOT_STARTED':'학습 미시작','INCOMPLETE_OR_UNKNOWN':'미완료 또는 상태 불명'}

def evidence_status(state,target_artifacts):
    if state.get('state')=='COMPLETE' and state.get('exit_code')==0: return 'COMPLETE_CONFIRMED'
    if target_artifacts: return 'LOG_TARGET_REACHED_EXIT_UNVERIFIED'
    if state.get('state') in (None,'PREPARED'): return 'NOT_STARTED'
    return 'INCOMPLETE_OR_UNKNOWN'

def read_run(run):
    run=Path(run).resolve()
    cfg=json.loads((run/'training_config.json').read_text(encoding='utf-8'))
    state_path=run/'job_state.json'
    state=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'state':'PREPARED'}
    manifest=json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))
    files=list((run/'runs').glob('*/metrics.csv'))
    if len(files)>1: raise ValueError('ambiguous producer metric files')
    rows=read_metric_rows(files[0]) if files else []
    for row in rows:
        for key in ('steps','collisions','invalid_goals'):
            if row.get(key) not in (None,''): row[key]=float(row[key])
    train=[x for x in rows if x['mode']=='train']; ev=[x for x in rows if x['mode']=='eval']
    episode=run/'map_episodes.jsonl'; ends=[]
    if episode.exists():
        for line in episode.read_text(encoding='utf-8').splitlines():
            try: entry=json.loads(line)
            except ValueError: continue
            if entry.get('event')=='end' and entry.get('role')=='validation': ends.append(entry)
    n=cfg.get('num_eval_episodes',3)
    aligned=bool(ev) and len(ends)==len(ev)*n
    map_meta={x['id']:x for x in manifest.get('validation',[])}
    if aligned:
        for i,row in enumerate(ev):
            batch=ends[i*n:(i+1)*n]
            if (abs(sum(x['coverage'] for x in batch)/n-row['coverage'])>1e-9 or
                abs(sum(x['steps'] for x in batch)/n-float(row['steps']))>1e-9):
                raise ValueError('per-map and aggregate validation evidence disagree')
            row['successes']=sum(bool(x['terminated']) for x in batch)
            row['maps']=[{k:x[k] for k in ('map_id','coverage','steps','reward','terminated','truncated','coverage_largest','coverage_best','num_components') if k in x} |
                         {'family':map_meta.get(x['map_id'],{}).get('family','unknown')} for x in batch]
    best=_best_eval_row(ev)
    checkpoints={}
    for kind in ('best','last'):
        p=run/'checkpoints'/f'{kind}_masked_ippo_frontier.pth'
        checkpoints[kind]={'present':p.is_file(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None}
    target=bool(train and ev and train[-1]['update']==cfg['total_updates'] and ev[-1]['update']==cfg['total_updates']
                and aligned and all(x['present'] for x in checkpoints.values()))
    logs=list((run/'logs').glob('*/train.log')); text=logs[0].read_text(encoding='utf-8',errors='replace') if len(logs)==1 else ''
    device=re.search(r'(?m)\bdevice=(cpu|cuda)\s*$',text)
    stamps=re.findall(r'(?m)^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})',text)
    elapsed=None
    if len(stamps)>1:
        fmt='%Y-%m-%d %H:%M:%S,%f'
        elapsed=(datetime.datetime.strptime(stamps[-1],fmt)-datetime.datetime.strptime(stamps[0],fmt)).total_seconds()
    return {'run':str(run),'run_id':run.name,'seed':cfg.get('seed'),'cuda_requested':cfg.get('cuda'),
            'device':device.group(1) if device else None,'state':state.get('state'),'exit_code':state.get('exit_code'),
            'evidence_status':evidence_status(state,target),'target_artifacts':target,'map_means_verified':aligned,
            'last_train':train[-1] if train else None,'last_eval':ev[-1] if ev else None,'best_eval':best,
            'eval_rows':ev,'checkpoints':checkpoints,'log_elapsed_seconds':elapsed,'error':state.get('error'),
            'config':cfg}

def collect(root,include_experiments=False):
    # Axis-E runs (experiment_run.json, pre-registration Appendix C) reproduce registered producers bit for bit
    # and are not producers themselves; listing them would duplicate seeds and break the folder/RUN_CATALOG
    # one-to-one checks downstream, so they are left out unless asked for.
    folder=Path(root)/'runs/active_exploration/iotj_training'
    return [read_run(p) for p in sorted(folder.iterdir()) if p.is_dir() and (p/'external_run.json').exists()
            and (include_experiments or not (p/'experiment_run.json').exists())]

def table_rows(items):
    out=[]
    for r in items:
        best,last=r['best_eval'],r['last_eval']
        fmt=lambda e:'-' if not e else f"{e['coverage']:.2%} / upd{e['update']} / 성공{e.get('successes','?')}/3"
        out.append({'실행':r['run_id'],'시드':r['seed'],'실제 장치':r['device'] or '미기록',
                    '상태 파일':r['state'],'결과 증거':LABELS[r['evidence_status']],
                    '학습 업데이트':r['last_train']['update'] if r['last_train'] else '-',
                    '최고 검증':fmt(best),'마지막 검증':fmt(last)})
    return out

def selected_cases(items):
    by_id={x['run_id']:x for x in items}; cases=[]
    for run_id,key,label in ((CPU_RUN,'best_eval','CPU best90'),(CPU_RUN,'last_eval','CPU last100')):
        r=by_id.get(run_id)
        if r and r.get(key): cases.append((label,r,r[key]))
    for seed,run_id in sorted(GPU_SEED_RUNS.items()):
        r=by_id.get(run_id)
        if not r or not r.get('last_eval'): continue
        suffix='' if r['evidence_status']=='COMPLETE_CONFIRMED' else ' (exit unverified)'
        cases.append((f'GPU seed{seed} last100{suffix}',r,r['last_eval']))
    return cases

def map_comparison(items):
    return [{'모델':label,'지도':m['family'],'탐색률':f"{m['coverage']:.2%}",'결정 횟수':m['steps'],
             '성공':m['terminated'],'최대 통신 그룹 정보':f"{m.get('coverage_largest',0):.2%}",
             '최고 정보 그룹':f"{m.get('coverage_best',0):.2%}",'종료 증거':LABELS[r['evidence_status']]}
            for label,r,ev in selected_cases(items) for m in ev.get('maps',[])]

def plot_comparison(items):
    import matplotlib.pyplot as plt
    import numpy as np
    fig,axes=plt.subplots(2,2,figsize=(13,8))
    run_labels={CPU_RUN:'CPU seed7'}
    for seed,run_id in GPU_SEED_RUNS.items(): run_labels[run_id]=f'GPU seed{seed}'
    for r in items:
        label=run_labels.get(r['run_id'])
        if label is None or not r['eval_rows']: continue
        if r['evidence_status']!='COMPLETE_CONFIRMED': label+=' (exit unverified)'
        ev=r['eval_rows']
        axes[0,0].plot([e['update'] for e in ev],[e['coverage']*100 for e in ev],'-o',label=label)
        axes[0,1].plot([e['update'] for e in ev],[float(e['steps']) for e in ev],'-o',label=label)
    axes[0,0].axhline(95,color='0.5',ls='--'); axes[0,0].set_ylabel('Validation coverage (%)')
    axes[0,1].set_ylabel('Mean team decisions')
    for ax in axes[0]: ax.set_xlabel('Policy update'); ax.legend(fontsize=8)
    families=('office','factory','logistics'); cases=selected_cases(items)
    n=len(cases) or 1; width=min(.23,.8/n); x=np.arange(3)
    for i,(label,r,ev) in enumerate(cases):
        maps={m['family']:m for m in ev.get('maps',[])}
        axes[1,0].bar(x+(i-(n-1)/2)*width,[maps.get(f,{}).get('coverage',float('nan'))*100 for f in families],width,label=label)
    axes[1,0].set_xticks(x,families); axes[1,0].set_ylabel('Per-map coverage (%)'); axes[1,0].legend(fontsize=8)
    groups=[next((m for m in ev.get('maps',[]) if m['family']=='factory'),{}) for _,_,ev in cases]
    width2=.23
    for i,(key,label) in enumerate((('coverage','all robots'),('coverage_largest','largest comm group'),('coverage_best','best-informed group'))):
        axes[1,1].bar(np.arange(len(cases))+(i-1)*width2,[m.get(key,float('nan'))*100 for m in groups],width2,label=label)
    axes[1,1].set_xticks(np.arange(len(cases)),[v[0] for v in cases],rotation=10)
    axes[1,1].set_ylabel('Factory final knowledge (%)'); axes[1,1].legend(fontsize=8)
    for ax in axes.flat: ax.grid(alpha=.2,axis='y')
    fig.suptitle('Saved validation evidence; one independent seed, no matched baseline benchmark')
    fig.tight_layout()
    return fig
