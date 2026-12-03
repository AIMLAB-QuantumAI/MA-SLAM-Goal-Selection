"""Read-only metrics, remaining work and conservative ETA for notebook06."""
from pathlib import Path
import datetime as dt,html,json,math,re,statistics,time,uuid
from scripts import resilient_training_campaign as campaign,gpu_first_training as g
from scripts.training_progress_report import _best_eval_row

def number(value):
    try: out=float(value)
    except (TypeError,ValueError): return None
    return out if math.isfinite(out) else None

def estimate_timing(text,total,completed,last_eval,interval):
    train={}; evaluations={}
    for line in text.splitlines():
        match=re.search(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}).*?\b(Train|Eval)\s*\|\s*Upd\s+(\d+)',line)
        if match:
            clock=dt.datetime.strptime(match[1],'%Y-%m-%d %H:%M:%S,%f')
            (train if match[2]=='Train' else evaluations)[int(match[3])]=clock
    points=sorted(train.items()); rates=[]
    for (a,ta),(b,tb) in zip(points,points[1:]):
        spent=(tb-ta).total_seconds()
        if a in evaluations and ta<=evaluations[a]<=tb: spent-=(evaluations[a]-ta).total_seconds()
        if b>a and spent>0: rates.append(spent/(b-a))
    eval_durations=[(t-train[u]).total_seconds() for u,t in evaluations.items() if u in train and t>train[u]]
    rate=statistics.median(rates[-3:]) if rates else None
    evaluation=statistics.median(eval_durations[-3:]) if eval_durations else None
    eta=(max(0,total-completed)*rate+max(0,total//interval-last_eval//interval)*evaluation
         if rate is not None and evaluation is not None else None)
    return {'seconds_per_update':rate,'seconds_per_validation':evaluation,'eta_seconds':eta}

def summarize(status,cfg,rows,text=''):
    metrics=status.get('metrics',[])
    train=[r for r in metrics if r.get('mode')=='train' and number(r.get('update')) is not None]
    ev=[r for r in metrics if r.get('mode')=='eval' and number(r.get('update')) is not None]
    tr=train[-1] if train else {}; last=ev[-1] if ev else {}
    total=int(cfg['total_updates']); update=int(number(tr.get('update')) or 0)
    eu=int(number(last.get('update')) or 0); interval=max(1,int(cfg.get('eval_interval',10)))
    next_eval=min(total,((eu//interval)+1)*interval)
    phase='검증 중' if update>0 and update%interval==0 and eu<update else '학습 중'
    if update>=total and eu>=total: phase='종료 기록 대기'
    if status.get('state') in ('COMPLETE','FAILED','UNKNOWN','PREPARED','LOST'): phase=status['state']
    remaining=max(0,total-update)
    pending=sum(0 if r.get('state')=='COMPLETE' else max(0,int(r.get('total_updates',total))-int(number(r.get('update')) or 0)) for r in rows)
    successes=None
    for match in re.finditer(r'EvalFaults\s*\|\s*Upd\s+(\d+).*?success\s+(\d+)/(\d+)',text):
        if int(match[1])==eu: successes=f'{match[2]}/{match[3]}'
    out={'train':tr,'eval':last,'best_eval':_best_eval_row(ev) if ev else None,
         'update':update,'total_updates':total,'remaining_updates':remaining,
         'campaign_remaining_updates':pending,'remaining_agent_decisions':remaining*int(cfg.get('rollout_steps',128))*int(cfg.get('num_agents',16)),
         'phase':phase,'next_validation':next_eval,'successes':successes}
    out.update(estimate_timing(text,total,update,eu,interval))
    if phase!='학습 중' and phase!='검증 중': out['eta_seconds']=None
    # A validation underway has already consumed part of the predicted duration.
    if phase=='검증 중' and out['eta_seconds'] is not None:
        matches=re.findall(r'(?m)^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}).*?Train\s*\|\s*Upd\s+'+str(update)+r'/',text)
        if matches:
            start=dt.datetime.strptime(matches[-1],'%Y-%m-%d %H:%M:%S,%f')
            spent=max(0,(dt.datetime.now()-start).total_seconds())
            out['eta_seconds']=max(0,out['eta_seconds']-min(spent,out['seconds_per_validation']))
    return out

def snapshot(path):
    report=campaign.read_campaign(path)
    active=next((i for i,r in enumerate(report['runs']) if r['state']=='RUNNING'),None)
    index=active if active is not None else min(report['state'].get('current_index',0),len(report['runs'])-1)
    row=report['runs'][index]; run=Path(row['run'])
    status=g.read_training_status(run)
    if row.get('completion_basis'):
        status.update(state=row['state'],exit_code=row['exit_code'],completion_basis=row['completion_basis'])
    for r in report['runs']:
        cfg_r=json.loads((Path(r['run'])/'training_config.json').read_text(encoding='utf-8'))
        r['total_updates']=cfg_r['total_updates']
        r['remaining_updates']=0 if r['state']=='COMPLETE' else max(0,cfg_r['total_updates']-int(r['update'] or 0))
    cfg=json.loads((run/'training_config.json').read_text(encoding='utf-8'))
    logpath=status.get('trainer_log_path')
    text=Path(logpath).read_text(encoding='utf-8',errors='replace') if logpath else ''
    details=summarize(status,cfg,report['runs'],text)
    now=dt.datetime.now(dt.timezone.utc)
    def age(iso):
        try: return max(0,(now-dt.datetime.fromisoformat(iso)).total_seconds())
        except (TypeError,ValueError): return None
    details.update(elapsed_seconds=age(status.get('started_at')),heartbeat_age_seconds=age(status.get('heartbeat_at')),
        campaign_elapsed_seconds=age(report['state'].get('started_at')),
        metric_age_seconds=max(0,time.time()-max((p.stat().st_mtime for p in (run/'runs').glob('*/metrics.jsonl')),default=time.time())),
        writer_error_count=sum(len(p.read_text(encoding='utf-8',errors='replace').splitlines()) for p in (run/'state_write_errors.jsonl',Path(path)/'state_write_errors.jsonl') if p.exists()))
    return {'campaign':report,'status':status,'details':details,'seed':row['seed'],'index':index,'log':text}

def duration(seconds):
    if seconds is None: return '미기록'
    n=max(0,int(seconds)); h,n=divmod(n,3600); m,s=divmod(n,60)
    return f'{h}시간 {m}분 {s}초' if h else f'{m}분 {s}초'

def fmt(value,percent=False):
    n=number(value)
    if n is None: return '-'
    return f'{n:.2%}' if percent else f'{n:.5g}'

def render_summary(s):
    d=s['details']; rep=s['campaign']; state=s['status']; tr=d['train']; ev=d['eval']; dev=state.get('device',{})
    esc=lambda x:html.escape(str(x))
    rate=d['seconds_per_update']; eta=d['eta_seconds']
    timing=f"최근 학습 속도 {rate:.1f}초/업데이트" if rate is not None else '학습 속도 계산 대기'
    if eta is None:
        timing+=(' | 현재 시드 종료 예상: 첫 검증 및 속도 자료가 모이면 계산'
                 if d['phase'] in ('학습 중','검증 중') else ' | 종료/대기 상태: 예상 잔여시간 미제공')
    else:
        finish=dt.datetime.now().astimezone()+dt.timedelta(seconds=eta)
        timing+=f" | 현재 시드 예상 잔여 {duration(eta)} / {finish:%m-%d %H:%M}경 (근사값)"
    header=(f"전체 상태 {rep['state']['state']} | 시드 {s['seed']} ({s['index']+1}/{len(rep['runs'])}) | {d['phase']}\n"
       f"현재 {d['update']}/{d['total_updates']}회 ({d['update']/d['total_updates']:.1%}) | 현재 시드 남은 {d['remaining_updates']}회 | 대기열 전체 남은 {d['campaign_remaining_updates']}회\n"
       f"현재 시드 남은 개별 로봇 행동 표본 {d['remaining_agent_decisions']:,}개 | 다음/진행 중 검증 {d['next_validation']}회\n"
       f"장치 {dev.get('observed') or '확인 중'} / {dev.get('name') or '-'} | CPU 전환 사유 {dev.get('reason') or '없음'}\n"
       f"시드 경과 {duration(d['elapsed_seconds'])} | 관리 heartbeat {duration(d['heartbeat_age_seconds'])} 전 | 지표 갱신 {duration(d['metric_age_seconds'])} 전\n"
       f"{timing}\n상태 기록 오류 {d['writer_error_count']}건 | 검증 중에는 학습 업데이트 수가 유지될 수 있다.")
    fields=[('탐색률','coverage',True),('평균 보상','reward',False),('평균 결정 횟수','steps',False),
        ('무효 목표','invalid_goals',False),('격자 이동 거절','collisions',False),('정책 손실','policy_loss',False),
        ('가치 손실','value_loss',False),('엔트로피','entropy',False),('근사 KL','approx_kl',False),
        ('클립 비율','clip_frac',False),('학습률','lr',False),('신규 자유 셀','new_free',False)]
    body=''.join(f'<tr><td>{label}</td><td>{fmt(tr.get(key),pct)}</td><td>{fmt(ev.get(key),pct)}</td></tr>' for label,key,pct in fields)
    best=d['best_eval']; best_text='-' if not best else f"{best['coverage']:.2%} (update {best['update']})"
    table=f'<table><tr><th>지표</th><th>최근 학습</th><th>최근 검증</th></tr>{body}</table>'
    queue=''.join(f"<tr><td>{r['seed']}</td><td>{esc(r['state'])}</td><td>{esc(r['update'])}/{r['total_updates']}</td><td>{r['remaining_updates']}</td><td>{esc(r['device'] or '-')}</td></tr>" for r in rep['runs'])
    return ('<div style="font-size:13px;line-height:1.45"><pre style="white-space:pre-wrap">'+esc(header)+'</pre>'+table+
        f"<p>최근 검증 성공 {esc(d['successes'] or '미기록')} | 최고 검증 {esc(best_text)}. 학습 탐색률·보상은 최근 완료 에피소드 평균이며 검증과 구분한다.</p>"+
        '<table><tr><th>시드</th><th>상태</th><th>업데이트</th><th>남은 횟수</th><th>장치</th></tr>'+queue+'</table></div>')

def print_snapshot(path):
    s=snapshot(path)
    from IPython.display import HTML,display
    display(HTML(render_summary(s)))
    return s

def watch_campaign(path,poll_seconds=5,max_polls=None,log_lines=40):
    if (type(poll_seconds) not in (int,float) or not math.isfinite(poll_seconds) or poll_seconds<=0 or
        (max_polls is not None and (type(max_polls) is not int or max_polls<1)) or
        type(log_lines) is not int or not 5<=log_lines<=200): raise ValueError('invalid monitor options')
    path=Path(path).resolve(strict=True)
    if not (path/'campaign.json').is_file(): raise FileNotFoundError(path/'campaign.json')
    from IPython.display import HTML,display,update_display
    import matplotlib.pyplot as plt
    from sim2d.training_monitor import _make_figure,_metric_series,_FIELDS
    token=uuid.uuid4().hex; ids={k:f'detailed-{k}-{token}' for k in ('summary','graph','log')}
    shown=set(); previous={}; fig,axes,lines=_make_figure(plt); last=None
    fig.subplots_adjust(top=.90,hspace=.35)
    for (field,mode),line in lines.items():
        line.set_marker('o' if mode=='eval' else '.')
        line.set_markersize(4 if mode=='eval' else 2)
    def emit(key,value):
        (update_display if key in shown else display)(value,display_id=ids[key]); shown.add(key)
    try:
        for i in range(max_polls if max_polls is not None else 2**63-1):
            try: last=snapshot(path)
            except (OSError,json.JSONDecodeError) as exc:
                emit('summary',HTML('<pre>'+html.escape(f'일시적 상태 읽기 실패: {exc}\n다음 주기에 다시 읽는다. 백그라운드 학습은 계속된다.')+'</pre>'))
                previous.pop('summary',None)
                if max_polls is None or i+1<max_polls: time.sleep(poll_seconds)
                continue
            rendered=render_summary(last)
            if rendered!=previous.get('summary'):
                emit('summary',HTML(rendered)); previous['summary']=rendered
            series=_metric_series(last['status'])
            signature=(last['seed'],series)
            if signature!=previous.get('graph'):
                for key,points in series.items():
                    lines[key].set_data([p[0] for p in points],[p[1] for p in points])
                for ax in axes.flat: ax.relim(); ax.autoscale_view()
                fig.suptitle(f"Seed {last['seed']} — training and validation",fontsize=11,y=.99)
                emit('graph',fig); previous['graph']=signature
            tail='\n'.join(last['log'].splitlines()[-log_lines:]) or 'Trainer log not available yet.'
            if tail!=previous.get('log'):
                emit('log',HTML('<pre style="white-space:pre-wrap;height:22em;overflow:auto">'+html.escape(tail)+'</pre>'))
                previous['log']=tail
            if last['campaign']['state']['state'] in ('COMPLETE','FAILED','UNKNOWN'): break
            if max_polls is None or i+1<max_polls: time.sleep(poll_seconds)
    except KeyboardInterrupt: pass
    finally: plt.close(fig)
    return last
