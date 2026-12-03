"""저장된 결정 경계의 근접 및 제안 목표 중복을 진단한다.

근접은 물리 접촉이나 충돌이 아니고 중복 목표는 공동 배정 충돌이 아니다.
결정점 사이 경로를 보간하지 않으며 최종 점유도는 살아 있는 집합 belief이다.
실행, 평가, 체크포인트 로드, 환경 접근은 하지 않는다.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import uuid

import numpy as np


def _finite_tree(value):
    if isinstance(value, dict):
        for x in value.values(): _finite_tree(x)
    elif isinstance(value, np.ndarray):
        _finite_tree(value.tolist())
    elif isinstance(value, (list, tuple)):
        for x in value: _finite_tree(x)
    elif isinstance(value, (float, np.floating)) and not np.isfinite(value):
        raise ValueError('trace contains a nonfinite number')


def _points(value, name):
    try:
        a = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{name} must contain finite grid points') from exc
    if a.ndim != 3 or a.shape[2] != 2 or not np.isfinite(a).all() or not np.equal(a, np.floor(a)).all():
        raise ValueError(f'{name} must have finite integer shape [T,N,2]')
    return a


def analyze_trace(data, *, relay_policy='none'):
    """결정 시점 좌표와 선택적으로 기록된 제안 목표의 진단을 반환한다."""
    if not isinstance(data, dict) or not isinstance(relay_policy, str) or not relay_policy:
        raise ValueError('data must be a dict and relay_policy a nonempty string')
    _finite_tree(data)
    closest = {'status': 'unavailable'}
    shared = {'status': 'unavailable'}
    pos = None
    if 'positions_xy' in data:
        if isinstance(data['positions_xy'], (list, tuple)) and len(data['positions_xy']) == 0:
            closest = {'status': 'no_event'}
        else:
            pos = _points(data['positions_xy'], 'positions_xy')
            t, n, _ = pos.shape
            closest = {'status': 'no_event'}
            best = None
            for step in range(t):
                for i in range(n):
                    for j in range(i + 1, n):
                        d = float(np.max(np.abs(pos[step, i] - pos[step, j])))
                        if best is None or d < best:
                            best = d
                            closest = {'status': 'available', 'decision': step, 'pair': [i, j], 'chebyshev_distance': int(d)}
            steps = max(t - 1, 0)
            if 'goals_xy' in data:
                raw = data['goals_xy']
                goals = np.empty((0, n, 2)) if steps == 0 and isinstance(raw, (list, tuple)) and len(raw) == 0 else _points(raw, 'goals_xy')
                if goals.shape != (steps, n, 2):
                    raise ValueError('goals_xy must have shape [T,N,2]')
                events = []
                for step in range(steps):
                    for i in range(n):
                        for j in range(i + 1, n):
                            if np.array_equal(goals[step, i], goals[step, j]):
                                events.append({'decision':step, 'goal_xy':goals[step, i].astype(int).tolist(), 'pair':[i,j]})
                shared = {'status':'available', 'events':events}
            for key, length in (('coverage', t), ('information', t), ('step_collisions', steps), ('step_invalid_goals', steps)):
                if key in data:
                    v = data[key]
                    if not isinstance(v, list) or len(v) != length:
                        raise ValueError(f'{key} length must be {length}')
                    if key != 'information':
                        try: a = np.asarray(v, dtype=float)
                        except (TypeError, ValueError) as exc: raise ValueError(f'{key} must be numeric') from exc
                        if a.shape != (length,) or not np.isfinite(a).all(): raise ValueError(f'{key} must be finite vector')
    result = {'closest_approach':closest, 'shared_proposed_goals':shared,
              'relay_context':{'status':'not_applicable' if relay_policy == 'none' else ('unavailable' if relay_policy == 'unknown' else 'context_only'), 'relay_policy':relay_policy},
              'interpretation':'결정 경계 근접은 충돌이나 접촉이 아니며 중복 제안은 공동 배정 충돌이 아니다.'}
    for key in ('coverage','information','step_collisions','step_invalid_goals'):
        result[key] = {'status':'available', 'values':data[key]} if key in data else {'status':'unavailable'}
    return result


def _file_inside(parent, name):
    path = parent / name
    if path.resolve().parent != parent:
        raise ValueError(f'{name} must be inside playback directory')
    return path


def _card(path, occupancy, positions, decision, pair, focus, title):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import ListedColormap, BoundaryNorm
    fig = Figure(figsize=(6, 6)); FigureCanvasAgg(fig)
    ax = fig.subplots()
    cmap = ListedColormap(['#252a33', '#d9dde3', '#ffffff'])
    ax.imshow(occupancy, origin='upper', cmap=cmap, norm=BoundaryNorm([-1.5,-0.5,0.5,1.5], 3), interpolation='nearest')
    lo, hi = max(0, decision - 8), min(len(positions), decision + 9)
    for agent, color in zip(pair, ('#0072b2', '#d55e00')):
        points = positions[lo:hi, agent]
        ax.scatter(points[:,0], points[:,1], s=18, color=color, alpha=.5, label=f'agent {agent} decision points')
        xy = positions[decision, agent]
        ax.scatter([xy[0]], [xy[1]], s=90, color=color, edgecolors='black')
    ax.scatter([focus[0]], [focus[1]], marker='x', s=130, color='#d0009b', linewidths=2, label='event focus')
    h, w = occupancy.shape
    ax.set_xlim(max(-.5, focus[0]-8.5), min(w-.5, focus[0]+8.5))
    ax.set_ylim(min(h-.5, focus[1]+8.5), max(-.5, focus[1]-8.5))
    ax.set_title(title); ax.legend(loc='best', fontsize='x-small'); fig.tight_layout()
    fig.savefig(path, dpi=120)
    fig.clear()


def render_scene_cards(playback_dir, *, relay_policy=None, result_root=None):
    """독립 posttraining 결과 디렉터리에 새 장면 폴더를 만들고 경로를 반환한다."""
    expected = Path(__file__).resolve().parents[1] / 'results' / 'active_exploration' / 'posttraining'
    root = Path(result_root).resolve() if result_root is not None else expected.resolve()
    if tuple(p.lower() for p in root.parts[-3:]) != ('results','active_exploration','posttraining'):
        raise ValueError('result_root must be an independent posttraining results root')
    if any(p.lower() in {'runs','environment','archive','map_inputs'} for p in root.parts):
        raise ValueError('protected input or producer root')
    p = Path(playback_dir).resolve()
    if p.parent != root or not p.is_dir():
        raise ValueError('playback_dir must be a direct child of result_root')
    playback_file = _file_inside(p, 'playback.json')
    raw = playback_file.read_bytes()
    data = json.loads(raw)
    identity_file = _file_inside(p, 'identity.json')
    identity = json.loads(identity_file.read_text(encoding='utf-8')) if identity_file.exists() else None
    _finite_tree(identity)
    if isinstance(identity, dict) and identity.get('producer'):
        producer = Path(identity['producer']).resolve()
        if p == producer or p.is_relative_to(producer): raise ValueError('output inside producer')
    config = identity.get('evaluation_config', {}) if isinstance(identity, dict) else {}
    recorded_relay = config.get('relay_policy') if isinstance(config, dict) else None
    if recorded_relay is not None and relay_policy is not None and recorded_relay != relay_policy:
        raise ValueError('relay_policy conflicts with recorded configuration')
    selected_relay = recorded_relay if recorded_relay is not None else (relay_policy if relay_policy is not None else 'unknown')
    diagnostics = analyze_trace(data, relay_policy=selected_relay)
    source = data.get('source_map')
    if isinstance(source, dict) and source.get('path'):
        source_parent = Path(source['path']).resolve().parent
        if p == source_parent or p.is_relative_to(source_parent):
            raise ValueError('output inside source map directory')
    if isinstance(config, dict) and config.get('map_root'):
        map_root = Path(config['map_root']).resolve()
        if p == map_root or p.is_relative_to(map_root):
            raise ValueError('output inside declared map root')
    map_file = _file_inside(p, 'final_occupancy.npy')
    occupancy = None
    if map_file.exists():
        occupancy = np.load(map_file, allow_pickle=False)
        if occupancy.ndim != 2 or not occupancy.size or not np.isfinite(occupancy).all() or not np.isin(occupancy, [-1,0,1]).all():
            raise ValueError('final_occupancy must be a finite 2D -1/0/1 belief')
    name = 'scenes_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_') + uuid.uuid4().hex
    out = p / name
    out.mkdir(exist_ok=False)
    summary = {'playback_sha256':hashlib.sha256(raw).hexdigest(), 'identity':identity,
               'source_map':data.get('source_map'), 'map':{'status':'available' if occupancy is not None else 'unavailable',
               'meaning':'final saved alive-union occupancy belief'}, 'diagnostics':diagnostics, 'images':{}}
    if occupancy is not None and diagnostics['closest_approach']['status'] == 'available':
        pos = _points(data['positions_xy'], 'positions_xy')
        event = diagnostics['closest_approach']; step = event['decision']; pair = event['pair']
        focus = pos[step, pair].mean(axis=0)
        _card(out/'closest_approach.png', occupancy, pos, step, pair, focus, 'Closest decision-boundary pair (not collision)')
        summary['images']['closest_approach'] = 'closest_approach.png'
    events = diagnostics['shared_proposed_goals'].get('events', [])
    if occupancy is not None and events:
        pos = _points(data['positions_xy'], 'positions_xy'); event = events[0]
        _card(out/'shared_goal.png', occupancy, pos, event['decision'], event['pair'], event['goal_xy'], 'Shared proposed goal (not assignment conflict)')
        summary['images']['shared_proposed_goal'] = 'shared_goal.png'
    (out/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    return out
