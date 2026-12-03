import json, sys, tempfile, unittest
from pathlib import Path
from dataclasses import dataclass, asdict
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task154_posttraining as post

@dataclass
class Config:
    map_manifest: str
    env_variant: str = 'component'
    delivery_mode: str = 'transport'
    transport_json: str = '{"seed":7}'
    execution_mode: str = 'grid'
    reward_preset: str = 'legacy'
    fault_preset: str = 'none'
    max_episode_steps: int = 5

class Env:
    action_width=2
    def __init__(self, seen):
        self.seen=seen; self.num_agents=2
        self.global_map=np.zeros((3,3)); self.agent_positions=np.array([[0,0],[1,1]])
    def reset(self,seed):
        self.seen.append(seed); self.n=0
        return np.zeros((2,1)), {'action_mask':np.ones((2,4),bool),'coverage':0.,'source_map':{'id':f'map{seed%3}','sha256':'x'}}
    def step(self,actions):
        self.n+=1; self.agent_positions+=1; self.global_map[1,1]=1
        return np.zeros((2,1)), np.array([1.,2.]), self.n==2, False, {'action_mask':np.ones((2,4),bool),'coverage':.5,'source_map':{'id':f'map{self.seen[-1]%3}','sha256':'x'}, 'invalid_goals':0,'collisions':0}
    def close(self): pass
class Backend:
    def __init__(self,cfg): self.cfg=cfg; self.seen=[]; self.made=[]
    def verify(self,run): return self.cfg
    def load(self,blob): return {'config':asdict(self.cfg),'model_state_dict':{'w':1}}
    def make_env(self,cfg,episode_log): self.made.append((cfg,episode_log)); return Env(self.seen)
    def model(self,env,cfg,bundle): return object()
    def actions(self,model,obs,info): return [0,3]

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.run=self.root/post.RUN_REL
        self.run.mkdir(parents=True); (self.run/'checkpoints').mkdir()
        self.cfg=Config(str(self.run/'map_manifest.json'))
        (self.run/'map_manifest.json').write_text('{}'); (self.run/'training_config.json').write_text(json.dumps(asdict(self.cfg)))
        (self.run/'job_state.json').write_text('{"state":"COMPLETE","exit_code":0}')
        (self.run/'checkpoints'/'best_masked_ippo_frontier.pth').write_bytes(b'checkpoint')
        self.backend=Backend(self.cfg)
    def tearDown(self): self.tmp.cleanup()
    def test_disabled_no_access(self):
        self.assertIsNone(post.execute(self.root,enabled=False,kind='best',backend=self.backend))
        self.assertEqual(self.backend.made,[])
    def test_validation_evaluation_and_freeze(self):
        out=post.execute(self.root,enabled=True,kind='best',seeds=[20000,20001],backend=self.backend)
        meta=json.loads((out/'identity.json').read_text()); rows=[json.loads(x) for x in (out/'results.jsonl').read_text().splitlines()]
        self.assertEqual(self.backend.seen,[20000,20001]); self.assertEqual(meta['status'],'COMPLETE')
        self.assertEqual(meta['evaluation_config']['transport_json'],self.cfg.transport_json)
        self.assertEqual([x['steps'] for x in rows],[2,2]); self.assertTrue(all(x['terminated'] for x in rows))
        self.assertEqual((out/'checkpoint.pth').read_bytes(),b'checkpoint')
        import hashlib
        self.assertEqual(meta['checkpoint_sha256'],hashlib.sha256(b'checkpoint').hexdigest())
        self.assertTrue(out.is_relative_to(self.root/'results'/'active_exploration'))
    def test_playback_truncated_and_render(self):
        out=post.execute(self.root,enabled=True,kind='best',mode='playback',seeds=[20000],max_steps=1,backend=self.backend)
        row=json.loads((out/'results.jsonl').read_text())
        self.assertTrue(row['truncated']); self.assertFalse(row['terminated'])
        data=json.loads((out/'playback.json').read_text())
        self.assertEqual(len(data['positions_xy']),2); self.assertEqual(len(data['coverage']),2)
        for name in ('initial_map.png','final_map.png','trajectory.png','coverage.png','agent_reward.png'):
            self.assertTrue((out/name).is_file(),name)
    def test_safety_guards(self):
        for kw in ({'kind':'last'}, {'kind':'other'}, {'kind':'best','split':'test_id'}):
            with self.assertRaises((ValueError,FileNotFoundError)): post.execute(self.root,enabled=True,backend=self.backend,**kw)
        (self.run/'job_state.json').write_text('{"state":"RUNNING"}')
        with self.assertRaises(RuntimeError): post.execute(self.root,enabled=True,kind='best',backend=self.backend)
        with self.assertRaises(RuntimeError): post.execute(self.root,enabled=True,kind='best',allow_live_checkpoint=True,backend=self.backend)
    def test_runtime_backend_passes_validation_and_log(self):
        import types
        from unittest.mock import patch
        calls = []
        fake = types.SimpleNamespace(make_env=lambda cfg, **kw: calls.append((cfg, kw)) or object())
        with patch.dict(sys.modules, {'train': fake}):
            post.RuntimeBackend().make_env(self.cfg, self.root/'episode.jsonl')
        self.assertIs(calls[0][0], self.cfg)
        self.assertTrue(calls[0][1]['evaluation'])
        self.assertEqual(calls[0][1]['episode_log'], self.root/'episode.jsonl')
    def test_changed_checkpoint_rejected(self):
        from types import SimpleNamespace
        class Changing:
            def __init__(self): self.count=0
            def stat(self): return SimpleNamespace(st_size=2, st_mtime_ns=4)
            def read_bytes(self):
                self.count += 1
                return b'aa' if self.count == 1 else b'bb'
        with self.assertRaises(RuntimeError): post._stable_bytes(Changing())
    def test_error_is_recorded_and_env_closed(self):
        class Broken(Backend):
            def actions(self,model,obs,info): return [5,5]
        with self.assertRaises(ValueError): post.execute(self.root,enabled=True,kind='best',backend=Broken(self.cfg))
        outputs = list((self.root/'results'/'active_exploration'/'posttraining').glob('*/identity.json'))
        self.assertEqual(len(outputs),1)
        self.assertEqual(json.loads(outputs[0].read_text())['status'],'FAILED')
    def test_other_producer_outside_root_is_rejected(self):
        with self.assertRaises(ValueError):
            post.execute(self.root, enabled=True, kind='best', producer_run=self.root, backend=self.backend)

    def test_optional_gif(self):
        out=post.execute(self.root, enabled=True, kind='best', mode='playback', seeds=[20000], max_steps=2, movie_root=self.root/'movies', backend=self.backend)
        ident=json.loads((out/'identity.json').read_text())
        self.assertTrue(Path(ident['movie']).is_file())
        with self.assertRaises(ValueError):
            post.execute(self.root, enabled=True, kind='best', mode='playback', movie_root=self.run/'movies', backend=self.backend)

    def test_output_resolve_escape_rejected(self):
        from unittest.mock import patch
        real_resolve=Path.resolve
        original=self.root/'results'/'active_exploration'/'posttraining'
        def resolve(path, *args, **kwargs):
            if path == original: return self.root/'outside'
            return real_resolve(path,*args,**kwargs)
        with patch.object(Path,'resolve',resolve):
            with self.assertRaises(ValueError):
                post.execute(self.root,enabled=True,kind='best',backend=self.backend)

    def test_output_symlink_escape_is_rejected(self):
        outside=self.root/'outside'; outside.mkdir()
        try: (self.root/'results').symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError): self.skipTest('directory symlink unavailable')
        with self.assertRaises(ValueError): post.execute(self.root,enabled=True,kind='best',backend=self.backend)

    def test_config_mismatch(self):
        class Wrong(Backend):
            def load(self,blob):
                b=super().load(blob); b['config']['delivery_mode']='instant'; return b
        with self.assertRaises(ValueError): post.execute(self.root,enabled=True,kind='best',backend=Wrong(self.cfg))

if __name__=='__main__': unittest.main()
