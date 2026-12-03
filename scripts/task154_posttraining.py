"""Read-only status for TASK-154; does not import simulation or touch training outputs."""
from pathlib import Path
import hashlib
import json

RUN_REL = Path('runs/active_exploration/iotj_training/20261104_003150_e6ab2b82d7e2')

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def status(root, producer_run=None):
    root = Path(root).resolve()
    run = (Path(producer_run) if producer_run is not None else root / RUN_REL).resolve()
    if run.parent != (root / 'runs' / 'active_exploration' / 'iotj_training').resolve():
        raise ValueError('producer must be a direct child of the iotj_training run root')
    identity = json.loads((run / 'external_run.json').read_text(encoding='utf-8'))
    config = json.loads((run / 'training_config.json').read_text(encoding='utf-8'))
    state = json.loads((run / 'job_state.json').read_text(encoding='utf-8'))
    evidence = {}
    for name, key in [('training_config.json', 'config_sha256'), ('map_manifest.json', 'map_manifest_sha256')]:
        digest = sha256(run / name)
        evidence[name] = {'sha256': digest, 'matches_prepared': digest == identity[key]}
    checkpoints = {kind: str(run / 'checkpoints' / (kind + '_masked_ippo_frontier.pth'))
                   if (run / 'checkpoints' / (kind + '_masked_ippo_frontier.pth')).is_file() else None
                   for kind in ('best', 'last')}
    return {'run': str(run), 'state': state.get('state'), 'progress': state.get('progress'),
            'config': config, 'identity_hashes': evidence, 'checkpoints': checkpoints,
            'evaluation': ('checkpoint present; producer validation required' if state.get('state') == 'COMPLETE' and state.get('exit_code') == 0 and any(checkpoints.values()) else 'not ready: COMPLETE exit 0 and selected checkpoint required'),
            'playback': 'same readiness as evaluation; optional sampled decision-frame GIF' }

def require_supported(operation, split='validation'):
    if split != 'validation':
        raise RuntimeError('BLOCKED: sealed test/OOD requires an explicit approved protocol')
    if operation not in ('evaluation', 'playback'):
        raise ValueError('unknown operation')
    return True

# Runtime imports are deliberately lazy: merely opening either notebook is read-only.
class RuntimeBackend:
    def verify(self, run):
        from sim2d.iotj_training import verify_training
        from sim2d.external_training import validate_prepared_run
        first = verify_training(run)
        second = validate_prepared_run(run)
        if first != second:
            raise ValueError('producer validators disagree')
        if (Path(run) / 'device_policy.json').is_file():
            # A GPU-first producer retains its requested configuration unchanged.
            # Only the sealed startup device selection may alter effective cuda.
            from dataclasses import replace
            from scripts.gpu_first_training import validate_effective_config
            journal = json.loads((Path(run) / 'device_selection.json').read_text(encoding='utf-8'))
            cuda = journal.get('effective_config', {}).get('cuda')
            if type(cuda) is not bool:
                raise ValueError('missing effective producer device')
            effective = replace(second, cuda=cuda)
            validate_effective_config(run, effective)
            return effective
        return second

    def load(self, blob):
        import io, torch
        return torch.load(io.BytesIO(blob), map_location='cpu', weights_only=True)

    def make_env(self, cfg, episode_log):
        from train import make_env
        return make_env(cfg, evaluation=True, episode_log=episode_log)

    def model(self, env, cfg, bundle):
        import torch
        from train import build_model
        model = build_model(env, cfg).to(torch.device('cpu'))
        model.load_state_dict(bundle['model_state_dict'], strict=True)
        model.eval()
        return model

    def actions(self, model, obs, info):
        import torch
        from episode_runtime import trained_actions
        return trained_actions(model, obs, info['action_mask'], torch.device('cpu'),
                               stochastic=False, aux=info.get('aux') if getattr(model, 'aux_dim', 0) else None)


def _stable_bytes(path):
    """Read one exact checkpoint twice, rejecting observed changes; no writer lock is claimed."""
    before = path.stat()
    first = path.read_bytes()
    middle = path.stat()
    second = path.read_bytes()
    after = path.stat()
    signature = lambda s: (s.st_size, s.st_mtime_ns)
    if signature(before) != signature(middle) or signature(middle) != signature(after) or first != second or not first:
        raise RuntimeError('checkpoint changed while being read; retry after writer finishes')
    return first


def _render(out, maps, positions, coverage, rewards):
    import numpy as np
    from matplotlib.figure import Figure
    for title, data in (('initial_map', maps[0]), ('final_map', maps[-1])):
        fig = Figure(); ax = fig.subplots(); ax.imshow(data, cmap='gray', vmin=-1, vmax=1); ax.set_title(title)
        fig.tight_layout(); fig.savefig(out / (title + '.png'))
    fig = Figure(); ax = fig.subplots(); ax.imshow(maps[-1], cmap='gray', vmin=-1, vmax=1)
    tracks = np.asarray(positions)
    for i in range(tracks.shape[1]): ax.plot(tracks[:, i, 0], tracks[:, i, 1], label=str(i))
    ax.set_title('Decision-boundary positions: segments may cross walls'); fig.tight_layout(); fig.savefig(out/'trajectory.png')
    fig = Figure(); ax = fig.subplots(); ax.plot(coverage); ax.set_xlabel('decision'); ax.set_ylabel('coverage')
    fig.tight_layout(); fig.savefig(out/'coverage.png')
    fig = Figure(); ax = fig.subplots(); ax.bar(range(len(rewards)), rewards); ax.set_xlabel('agent'); ax.set_ylabel('cumulative reward')
    fig.tight_layout(); fig.savefig(out/'agent_reward.png')


def _save_gif(target, frames):
    """Animate sampled decision-boundary beliefs with numbered, colored agents."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    colors = ('#e41a1c','#377eb8','#4daf4a','#984ea3','#ff7f00','#a65628','#f781bf','#17becf',
              '#bcbd22','#8c564b','#9467bd','#2ca02c','#d62728','#1f77b4','#e377c2','#7f7f7f')
    rendered = []
    for entry in frames:
        grid, positions = entry[:2]
        step = entry[2] if len(entry) > 2 else None
        coverage = entry[3] if len(entry) > 3 else None
        pixels = np.where(grid == 0, 128, np.where(grid > 0, 245, 20)).astype('uint8')
        base = Image.fromarray(pixels, mode='L').convert('RGB')
        scale = max(3, min(6, 960 // max(1, base.width)))
        base = base.resize((base.width * scale, base.height * scale), Image.Resampling.NEAREST)
        image = Image.new('RGB', (base.width, base.height + 26), 'white')
        image.paste(base, (0, 26))
        draw = ImageDraw.Draw(image)
        title = 'Sampled decision boundary' + (f'  |  decision {step}' if step is not None else '')
        title += f'  |  coverage {coverage:.1%}' if coverage is not None else ''
        draw.text((5, 5), title, fill='black', font=ImageFont.load_default())
        for i, (x, y) in enumerate(positions):
            px, py = int(x * scale + scale / 2), int(y * scale + scale / 2 + 26)
            radius = max(5, scale)
            draw.ellipse((px-radius,py-radius,px+radius,py+radius), fill=colors[i % len(colors)], outline='black', width=1)
            draw.text((px,py), str(i), fill='white', font=ImageFont.load_default(), anchor='mm', stroke_width=1, stroke_fill='black')
        rendered.append(image)
    rendered[0].save(target, save_all=True, append_images=rendered[1:], duration=180, loop=0)


def _information(info):
    """Keep reported information endpoints distinct; do not infer missing metrics."""
    return {key: info[key] for key in ('coverage_largest', 'coverage_best',
            'num_components', 'delivery_mode', 'transport', 'map_sharing') if key in info}


def frontier_actions(obs, info):
    """Same offered observation/mask; no environment or truth-map access."""
    from posttraining_frontier import select_actions
    return select_actions(obs, info)


def execute(root, *, enabled=False, kind='best', mode='benchmark', split='validation',
            seeds=(20000,), max_steps=None, allow_live_checkpoint=False, producer_run=None, movie_root=None, backend=None,
            policy='trained'):
    """Run an explicitly enabled, CPU, validation-only frozen checkpoint evaluation.

    Live selection remains blocked, including with opt-in, because the producer
    provides no non-disruptive lock or atomic checkpoint publication protocol.
    """
    if enabled is not True:
        return None
    if policy not in ('trained', 'local_frontier'):
        raise ValueError('policy must be trained or local_frontier')
    if kind not in ('best', 'last') or mode not in ('benchmark', 'playback') or split != 'validation':
        raise ValueError('explicit best/last, benchmark/playback and validation are required')
    if not seeds or any(isinstance(s, bool) or not isinstance(s, int) or s < 10000 for s in seeds):
        raise ValueError('validation seeds must be integers >= 10000')
    if movie_root is not None and mode != 'playback':
        raise ValueError('movies require playback mode')
    if len(set(seeds)) != len(seeds) or (mode == 'playback' and len(seeds) != 1):
        raise ValueError('seeds must be unique; playback requires one seed')
    root = Path(root).resolve(strict=True)
    run = Path(producer_run).resolve(strict=True) if producer_run is not None else (root / RUN_REL).resolve(strict=True)
    producer_root = (root / 'runs' / 'active_exploration' / 'iotj_training').resolve()
    if run.parent != producer_root:
        raise ValueError('producer must be a direct child of the iotj_training run root')
    state_record = json.loads((run / 'job_state.json').read_text(encoding='utf-8'))
    state = state_record.get('state')
    if state != 'COMPLETE' or state_record.get('exit_code') != 0:
        raise RuntimeError('completed producer required: no race-free live checkpoint protocol is available')
    checkpoint = run / 'checkpoints' / (kind + '_masked_ippo_frontier.pth')
    if checkpoint.is_symlink() or checkpoint.resolve().parent != (run/'checkpoints').resolve():
        raise ValueError('checkpoint must be a direct producer-owned file')
    if not checkpoint.is_file(): raise FileNotFoundError(checkpoint)
    backend = RuntimeBackend() if backend is None else backend
    cfg = backend.verify(run)
    from dataclasses import asdict
    cfg_dict = asdict(cfg)
    if Path(cfg.map_manifest).resolve() != (run/'map_manifest.json').resolve():
        raise ValueError('manifest must belong to producer')
    if movie_root is not None:
        movie_root = Path(movie_root).resolve()
        manifest_data = json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))
        protected = [(root/'runs').resolve(), (root/'environment').resolve()]
        if manifest_data.get('map_root'): protected.append(Path(manifest_data['map_root']).resolve())
        for side in ('train', 'validation'):
            for record in manifest_data.get(side, []):
                if record.get('path'):
                    protected.append(Path(record['path']).resolve().parent)
        if any(movie_root == p or movie_root.is_relative_to(p) for p in protected):
            raise ValueError('movie output cannot be inside producer, map source, or vendor')
    if cfg.env_variant != 'component' or cfg.delivery_mode != 'transport':
        raise ValueError('component and transport configuration required')
    limit = cfg.max_episode_steps if max_steps is None else max_steps
    if isinstance(limit, bool) or not isinstance(limit, int) or not 0 < limit <= cfg.max_episode_steps:
        raise ValueError('max_steps must be positive and at most the producer limit')
    blob = _stable_bytes(checkpoint)
    bundle = backend.load(blob)
    if not isinstance(bundle, dict) or bundle.get('config') != cfg_dict or 'model_state_dict' not in bundle:
        raise ValueError('checkpoint config or model state does not match producer')
    import uuid
    from datetime import datetime, timezone
    import numpy as np
    output_root = (root/'results'/'active_exploration'/'posttraining').resolve()
    if not output_root.is_relative_to(root/'results'/'active_exploration'):
        raise ValueError('output escapes results root')
    output_root.mkdir(parents=True, exist_ok=True)
    out = output_root/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_')+uuid.uuid4().hex)
    out.mkdir(exist_ok=False)
    (out/'checkpoint.pth').write_bytes(blob)
    ident = {'status':'RUNNING', 'producer':str(run), 'checkpoint_kind':kind,
             'checkpoint_source':str(checkpoint), 'checkpoint_sha256':hashlib.sha256(blob).hexdigest(),
             'producer_state':state, 'live_checkpoint_opt_in':allow_live_checkpoint,
             'freeze_note':'Two matching reads of a producer marked complete; live selection prohibited.',
             'producer_config_sha256':sha256(run/'training_config.json'), 'manifest_sha256':sha256(run/'map_manifest.json'),
             'helper_sha256':sha256(Path(__file__)), 'evaluation_config':cfg_dict, 'split':split,
             'seeds':list(seeds), 'max_steps':limit, 'mode':mode,
             'policy':'trained_greedy' if policy == 'trained' else 'local_frontier',
             'baseline':'local-frontier heuristic on identical observation and mask; ignores aux/KNN; not a faithful paper reproduction',
             'source_map_label_note':'Legacy map_report.communication text can say instant; evaluation_config delivery_mode and runtime information fields specify the actual configured transport.'}
    if policy == 'local_frontier':
        ident.update(baseline_source_sha256=sha256(Path(__file__).with_name('posttraining_frontier.py')),
                     baseline_distance_weight=0.1)
    target = out/'identity.json'
    def save(): target.write_text(json.dumps(ident, ensure_ascii=False, indent=2),encoding='utf-8')
    save(); env = None; rows = []
    try:
        env = backend.make_env(cfg, out/'map_episodes.jsonl')
        model = backend.model(env, cfg, bundle) if policy == 'trained' else None
        for seed in seeds:
            obs, info = env.reset(seed=seed)
            initial_source = info.get('source_map', {})
            coverage = [float(info['coverage'])]; positions = [np.array(env.agent_positions, copy=True)]
            information = [_information(info)]
            proposed_goals, collision_counts, invalid_counts = [], [], []
            maps = [np.array(env.global_map, copy=True)] if mode == 'playback' else []
            frames = [(np.array(env.global_map, copy=True), positions[0].copy(), 0, coverage[0])] if movie_root is not None else []
            stride = max(1, (limit + 58)//59)
            rewards = np.zeros(env.num_agents, dtype=float)
            invalid = collisions = 0; terminated = truncated = False
            for step in range(limit):
                selected = backend.actions(model, obs, info) if policy == 'trained' else frontier_actions(obs, info)
                flat = np.asarray(selected, dtype=np.int64)
                if flat.shape != (env.num_agents,): raise ValueError('invalid action shape')
                mask = np.asarray(info['action_mask'], dtype=bool)
                if np.any(flat < 0) or np.any(flat >= mask.shape[1]) or not np.all(mask[np.arange(env.num_agents), flat]):
                    raise ValueError('policy selected an invalid action')
                goals = np.column_stack((flat % env.action_width, flat // env.action_width))
                if getattr(cfg, 'obs_mode', 'map') == 'local':
                    goals = goals + positions[-1] - env.action_width // 2
                proposed_goals.append(goals.tolist())
                xy = [(int(v) % env.action_width, int(v) // env.action_width) for v in flat]
                obs, reward, terminated, truncated, info = env.step(xy)
                rewards += np.asarray(reward, dtype=float)
                coverage.append(float(info['coverage'])); positions.append(np.array(env.agent_positions, copy=True))
                information.append(_information(info))
                invalid += int(info.get('invalid_goals', 0)); collisions += int(info.get('collisions', 0))
                invalid_counts.append(int(info.get('invalid_goals', 0)))
                collision_counts.append(int(info.get('collisions', 0)))
                if movie_root is not None and ((step+1) % stride == 0 or terminated or truncated or step+1 == limit):
                    frames.append((np.array(env.global_map, copy=True), positions[-1].copy(), step+1, coverage[-1]))
                if terminated or truncated: break
            if not terminated and not truncated: truncated = True
            row = {'seed':seed, 'source_map':initial_source, 'steps':step+1, 'coverage':coverage[-1],
                   'reward':float(rewards.mean()), 'agent_rewards':rewards.tolist(),
                   'invalid_goals':invalid, 'collisions':collisions,
                   'terminated':bool(terminated), 'truncated':bool(truncated),
                   'information': information[-1]}
            rows.append(row)
            with (out/'results.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(row,ensure_ascii=False)+'\n')
            if mode == 'playback':
                maps.append(np.array(env.global_map, copy=True))
                playback_data = {'seed': seed, 'source_map': initial_source, 'positions_xy': [p.tolist() for p in positions],
                                 'goals_xy': proposed_goals, 'step_collisions': collision_counts,
                                 'step_invalid_goals': invalid_counts, 'coverage': coverage, 'information': information,
                                 'agent_rewards': rewards.tolist(),
                                 'goal_note': 'policy-proposed goals; not proof that those goals were executed',
                                 'path_note': 'straight segments connect decision boundaries; not physical paths'}
                (out/'playback.json').write_text(json.dumps(playback_data, ensure_ascii=False, indent=2), encoding='utf-8')
                np.save(out/'initial_occupancy.npy', maps[0], allow_pickle=False)
                np.save(out/'final_occupancy.npy', maps[-1], allow_pickle=False)
                _render(out, maps, positions, coverage, rewards)
                if movie_root is not None:
                    movie_dir = movie_root / out.name
                    movie_dir.mkdir(parents=True, exist_ok=False)
                    _save_gif(movie_dir/'playback.gif', frames)
                    ident['movie'] = str(movie_dir/'playback.gif')
        ident['statistics'] = {k: float(np.mean([r[k] for r in rows])) for k in ('coverage','reward','steps','invalid_goals','collisions')}
        ident['status'] = 'COMPLETE'
    except BaseException as exc:
        ident.update(status='FAILED', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        try:
            if env is not None: env.close()
        except BaseException as exc:
            ident.update(status='FAILED', close_error=f'{type(exc).__name__}: {exc}')
            raise
        finally:
            save()
    return out
