"""Explicit frozen-policy playback for notebook08; no work on import."""
from pathlib import Path
import json
from scripts import task154_posttraining as post
from scripts.gpu_first_training import _resolve_device


def seed_for_family(records, family, seed_base=10007):
    """Respect ExternalMapEnv's validation seed modulo map-selection contract."""
    if type(seed_base) is not int or seed_base < 10000:
        raise ValueError('validation seed_base must be an integer >= 10000')
    matches=[i for i,record in enumerate(records) if record.get('family')==family]
    if len(matches)!=1:
        raise ValueError('select exactly one validation map family from the producer manifest')
    return seed_base+(matches[0]-seed_base)%len(records)


class GPUFirstBackend(post.RuntimeBackend):
    def __init__(self, prefer_cuda=True, log_every=50):
        if type(prefer_cuda) is not bool or type(log_every) is not int or log_every<1:
            raise ValueError('prefer_cuda must be bool and log_every a positive integer')
        self.prefer_cuda=prefer_cuda
        self.log_every=log_every
        self.calls=0
        self.device=None
        self.device_info={}

    def model(self, env, cfg, bundle):
        import torch
        from train import build_model
        gpu,name,reason=_resolve_device(self.prefer_cuda)
        self.device=torch.device('cuda' if gpu else 'cpu')
        model=build_model(env,cfg)
        try:
            model=model.to(self.device)
        except RuntimeError as exc:
            if not gpu: raise
            reason=f'GPU model allocation failed: {type(exc).__name__}: {exc}'
            gpu=False; name=None; self.device=torch.device('cpu')
            model=build_model(env,cfg).to(self.device)
        # Invalid architecture/weights fail visibly and never trigger CPU retry.
        model.load_state_dict(bundle['model_state_dict'],strict=True)
        model.eval()
        self.device_info={'requested_cuda':self.prefer_cuda,'selected_device':'GPU' if gpu else 'CPU',
                          'device_name':name,'fallback_reason':reason,
                          'scope':'policy inference only; grid simulation remains CPU'}
        print('[mockup device]',json.dumps(self.device_info,ensure_ascii=False),flush=True)
        return model

    def actions(self, model, obs, info):
        from episode_runtime import trained_actions
        self.calls+=1
        if self.calls==1 or self.calls%self.log_every==0:
            print(f"[mockup {self.device_info['selected_device']}] decision={self.calls} "
                  f"coverage_before_action={float(info.get('coverage',0)):.2%}",flush=True)
        return trained_actions(model,obs,info['action_mask'],self.device,stochastic=False,
                               aux=info.get('aux') if getattr(model,'aux_dim',0) else None)


def execute_mockup(root, *, producer_run, enabled=False, kind='best', family='office',
                   seed_base=10007, max_steps=1200, prefer_cuda=True, log_every=50, movie_root=None):
    if enabled is not True:
        return None
    run=Path(producer_run).resolve(strict=True)
    records=json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))['validation']
    seed=seed_for_family(records,family,seed_base)
    print(f'[mockup start] checkpoint={kind} family={family} seed={seed} max_steps={max_steps}',flush=True)
    backend=GPUFirstBackend(prefer_cuda=prefer_cuda,log_every=log_every)
    out=post.execute(root,enabled=True,producer_run=run,kind=kind,mode='playback',split='validation',
                     seeds=[seed],max_steps=max_steps,movie_root=movie_root,backend=backend,policy='trained')
    (out/'runtime_device.json').write_text(json.dumps(backend.device_info,ensure_ascii=False,indent=2),encoding='utf-8')
    return out
