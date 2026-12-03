"""Default-off, local-observation exploration for the legacy spatial IPPO trainer.

Q is fitted AFTER PPO, and is frozen during collection and all PPO epochs. PPO
therefore optimizes the same tilted categorical policy that collected its data.
This is an experimental PPO adaptation, not an implementation of EMAX/CoopTS.
UCB disagreement is an unvalidated heuristic, not calibrated confidence.
"""
import copy
import hashlib
import json
from numbers import Real

import numpy as np
import torch
from torch import nn


# Explicit engineering limits, independent of the legacy 8 GiB rollout gate.
MAX_ENSEMBLE_SIZE = 8
MAX_ENSEMBLE_BATCH_SIZE = 256
MAX_REFERENCE_SIZE = 256


def diagnostic_distribution(values):
    """Population statistics, JSON-safe undefined values; never normalize inputs."""
    values = np.asarray(values, dtype=np.float64).reshape(-1)
    nonfinite_count = int((~np.isfinite(values)).sum())
    values = values[np.isfinite(values)]
    if not values.size:
        return dict(count=0, nonfinite_count=nonfinite_count, mean=None, variance=None, p05=None, p50=None, p95=None)
    return dict(count=int(values.size), nonfinite_count=nonfinite_count, mean=float(values.mean()), variance=float(values.var()),
                **dict(zip(("p05", "p50", "p95"), map(float, np.quantile(values, [.05, .5, .95])))))


def _diagnostic_correlation(left, right):
    left, right = np.asarray(left, dtype=np.float64), np.asarray(right, dtype=np.float64)
    if left.size < 2 or np.ptp(left) == 0 or np.ptp(right) == 0:
        return None  # Undefined is not evidence of independent heads.
    return float(np.corrcoef(left, right)[0, 1])


def prediction_diagnostics(predictions, mask):
    """All head pairs on valid reference cells; constant Pearson is undefined.

    MSE measures value disagreement, argmax disagreement measures ordering. The
    candidate axis is a local spatial action slot, not a persistent frontier ID.
    """
    q = torch.as_tensor(predictions).detach().cpu().double().numpy()
    valid = torch.as_tensor(mask).cpu().bool().numpy().copy()
    if q.ndim != 3 or q.shape[1:] != valid.shape:
        raise ValueError("prediction diagnostics need [heads,rows,actions] and matching mask")
    valid[~valid.any(axis=1), 0] = True
    if not valid.size or not np.isfinite(q[:, valid]).all():
        return {"available": False, "reason": "empty or nonfinite predictions"}
    pairs = []
    choices = np.where(valid[None], q, -np.inf).argmax(axis=2)
    for i in range(len(q)):
        for j in range(i + 1, len(q)):
            a, b = q[i][valid], q[j][valid]
            pairs.append(dict(head_i=i, head_j=j, correlation=_diagnostic_correlation(a, b),
                              mse=float(np.mean((a - b) ** 2)),
                              argmax_disagreement=float(np.mean(choices[i] != choices[j]))))
    correlations = [p["correlation"] for p in pairs if p["correlation"] is not None]
    return dict(available=True, rows=int(valid.shape[0]), valid_predictions=int(valid.sum()), pairs=pairs,
                mean_pairwise_correlation=float(np.mean(correlations)) if correlations else None,
                mean_pairwise_mse=float(np.mean([p["mse"] for p in pairs])) if pairs else None,
                head_std=diagnostic_distribution(q.std(axis=0)[valid]))


def summarize_exploration_usefulness(updates, actor_only_evaluations):
    """Descriptive TASK-169 rejection evidence, never an automatic verdict.

    Each actor-only evaluation interval receives the mean diagnostics from
    updates AFTER the previous evaluation and BEFORE the current one (strictly
    earlier update IDs). No future diagnostics enter a preceding outcome.
    Equal-update diagnostics are excluded: Q fit happens after that PPO update.
    Original-return changes are between completed-episode means, not shaped Q
    targets. Constant or insufficient data produce None correlations.
    """
    evaluations = sorted(actor_only_evaluations, key=lambda row: row["update"])
    intervals = []
    for before, after in zip(evaluations, evaluations[1:]):
        rows = [row for row in updates if before["update"] < row["update"] < after["update"]]
        disagreement = [row["disagreement"] for row in rows if row.get("disagreement") is not None]
        returns = [row["original_return"] for row in rows if row.get("original_return") is not None]
        intervals.append(dict(start_update=before["update"], end_update=after["update"],
                              diagnostic_updates=[row["update"] for row in rows],
                              disagreement=float(np.mean(disagreement)) if disagreement else None,
                              actor_only_return_change=float(after["reward"] - before["reward"]),
                              original_return_change=float(returns[-1] - returns[0]) if len(returns) > 1 else None))
    def association(key):
        pairs = [(row["disagreement"], row[key]) for row in intervals
                 if row["disagreement"] is not None and row[key] is not None]
        return dict(intervals=len(pairs), correlation=_diagnostic_correlation(*zip(*pairs)) if pairs else None)
    return dict(intervals=intervals, actor_only_change=association("actor_only_return_change"),
                original_return_change=association("original_return_change"),
                interpretation="Descriptive only; rising disagreement without original-return/actor-only gains "
                               "supports rejection review; matched none controls and uncertainty remain required.")


class ExplorationDiagnostics:
    """CPU-only recording state, excluded from optimizer/checkpoint/guard inputs.

    Fixed reference MUST be supplied separately (never a slice of fresh fit
    data). Observed input overlap with any fit permanently marks it contaminated
    without removing training rows. Previous-rollout validation is historical
    replay diagnostics, NOT an untouched test-set estimate. No RNG is used.
    """

    def __init__(self, reference_size=64):
        self.reference_size = min(int(reference_size), MAX_REFERENCE_SIZE)
        if self.reference_size < 1:
            raise ValueError("diagnostic reference_size must be positive")
        self.reference = self.previous = self.validation = None
        self.reference_contaminated = False
        self.fit_started = False
        self.history, self.evaluations = [], []
        self.begin_update(None)

    def set_reference(self, obs, mask, aux=None, *, provenance):
        if self.fit_started or self.reference is not None:
            raise ValueError("fixed reference must be set exactly once, before Q fitting")
        obs = np.asarray(obs, dtype=np.float32)
        mask = np.asarray(mask, dtype=bool)
        if obs.ndim != 4 or mask.shape != (len(obs), obs.shape[-2] * obs.shape[-1]) or not len(obs):
            raise ValueError("reference obs/mask shape mismatch")
        if not provenance or not np.isfinite(obs).all():
            raise ValueError("finite reference and explicit never-fit provenance required")
        if aux is not None and (len(aux) != len(obs) or not np.isfinite(aux).all()):
            raise ValueError("reference aux mismatch/nonfinite values")
        n = self.reference_size
        self.reference = dict(obs=obs[:n].copy(), mask=mask[:n].copy(),
                              aux=None if aux is None else np.asarray(aux[:n], dtype=np.float32).copy(),
                              provenance=str(provenance))
        self.reference["fingerprints"] = self._fingerprints(self.reference)

    def load_reference(self, path):
        # No pickle, RNG or environment construction. Use a validation pool, not test/OOD.
        with np.load(path, allow_pickle=False) as data:
            self.set_reference(data["obs"], data["mask"], data["aux"] if "aux" in data else None,
                               provenance=f"declared never-fit validation reference: {path}")

    @staticmethod
    def _fingerprints(batch):
        return {hashlib.sha256(row.tobytes() + (b"" if batch["aux"] is None else batch["aux"][i].tobytes())).hexdigest()
                for i, row in enumerate(batch["obs"])}

    def begin_update(self, update):
        self.update = update
        self.row_metadata = []
        self.action_records = []
        self.position_visits = {}
        self.episodes = []
        self.raw_advantages = None

    @staticmethod
    def map_identity(env):
        """Privileged map identity for split auditing only, never a Q input."""
        ground_truth = getattr(env, "gt_map", None)
        if ground_truth is None:
            return None
        grid = np.asarray(ground_truth)
        digest = hashlib.sha256(str((grid.shape, grid.dtype.str)).encode("ascii") + grid.tobytes()).hexdigest()
        return digest

    def record_position_visits(self, map_id, positions, active):
        """Decision-end cell occupancy counts, not continuous path coverage."""
        if map_id is None:
            return
        for x, y in np.asarray(positions)[np.asarray(active, dtype=bool)]:
            key = (map_id, int(x), int(y))
            self.position_visits[key] = self.position_visits.get(key, 0) + 1

    def record_transition(self, agents, episode_id, map_id):
        self.row_metadata.extend([(episode_id, map_id)] * agents)

    def record_episode(self, *, success, timeout, original_return):
        self.episodes.append(dict(success=bool(success), timeout=bool(timeout and not success),
                                  original_return=float(original_return)))

    def record_advantages(self, advantages, active):
        values = torch.as_tensor(advantages).detach().cpu().double().numpy().reshape(-1)
        self.raw_advantages = diagnostic_distribution(values[np.asarray(active, dtype=bool).reshape(-1)])

    def record_actions(self, logits, bias, actions, mask, *, active=None, bonus=None):
        logits, bias = logits.detach().cpu().double().numpy(), bias.detach().cpu().double().numpy()
        valid = mask.detach().cpu().bool().numpy().copy()
        valid[~valid.any(axis=1), 0] = True
        active = np.ones(len(valid), dtype=bool) if active is None else np.asarray(active, dtype=bool)
        baseline = np.where(valid, logits, -np.inf).argmax(axis=1)
        tilted = np.where(valid, logits + bias, -np.inf).argmax(axis=1)
        actions = torch.as_tensor(actions).detach().cpu().numpy()
        record = dict(bias=bias[active][valid[active]], baseline=baseline[active], tilted=tilted[active],
                      actual=actions[active], actions=valid.shape[1])
        if bonus is not None:
            record["bonus"] = bonus.detach().cpu().double().numpy()[active][valid[active]]
        self.action_records.append(record)

    def collection_summary(self):
        def values(key):
            parts = [row[key] for row in self.action_records if key in row]
            return np.concatenate(parts) if parts else np.array([])
        baseline, tilted, actual = (values(key).astype(int) for key in ("baseline", "tilted", "actual"))
        actions = self.action_records[0]["actions"] if self.action_records else 0
        baseline_counts = np.bincount(baseline, minlength=actions)
        tilted_counts = np.bincount(tilted, minlength=actions)
        n = len(self.episodes)
        return dict(bias=diagnostic_distribution(values("bias")),
                    bias_absolute=diagnostic_distribution(np.abs(values("bias"))),
                    uncertainty_bonus=diagnostic_distribution(values("bonus")),
                    uncertainty_bonus_scope="strength * beta * head std before centering/scaling; bias is the actual applied tilt",
                    action_rows=len(actual), argmax_changed_fraction=float(np.mean(baseline != tilted)) if len(actual) else None,
                    sampled_differs_from_baseline_fraction=float(np.mean(baseline != actual)) if len(actual) else None,
                    baseline_argmax_counts=baseline_counts.tolist(), tilted_argmax_counts=tilted_counts.tolist(),
                    argmax_count_delta=(tilted_counts - baseline_counts).tolist(),
                    selected_local_slot_counts=np.bincount(actual, minlength=actions).tolist(),
                    decision_end_cell_visits=[dict(map_id=key[0], x=key[1], y=key[2], count=count)
                                             for key, count in sorted(self.position_visits.items())],
                    raw_advantages=self.raw_advantages,
                    completed_episodes=n, success_fraction=sum(row["success"] for row in self.episodes) / n if n else None,
                    timeout_fraction=sum(row["timeout"] for row in self.episodes) / n if n else None,
                    other_fraction=sum(not row["timeout"] and not row["success"] for row in self.episodes) / n if n else None,
                    original_return=diagnostic_distribution([row["original_return"] for row in self.episodes]))

    def before_fit(self, explorer, buffer, returns):
        observations = np.stack(buffer.obs)
        flat = observations.reshape(-1, *observations.shape[2:])
        indices = np.flatnonzero(buffer.active_array().reshape(-1))
        aux = np.stack(buffer.aux).reshape(len(flat), -1) if buffer.aux else None
        # Check ALL active rows for fixed-reference contamination before capping storage.
        if self.reference is not None:
            fit_inputs = dict(obs=flat[indices], aux=None if aux is None else aux[indices])
            self.reference_contaminated |= bool(self.reference["fingerprints"] & self._fingerprints(fit_inputs))
        all_metadata = (self.row_metadata if len(self.row_metadata) == len(flat) else [(None, None)] * len(flat))
        current_metadata = [all_metadata[i] for i in indices]
        selected = indices[:self.reference_size]
        self.current = dict(obs=flat[selected].copy(), mask=np.stack(buffer.masks).reshape(len(flat), -1)[selected].copy(),
                            aux=None if aux is None else aux[selected].copy(),
                            actions=np.stack(buffer.actions).reshape(-1)[selected].astype(np.int64).copy(),
                            targets=returns.detach().cpu().numpy().reshape(-1)[selected].copy(),
                            metadata=[all_metadata[i] for i in selected], update=self.update)
        self.validation = self.previous
        self.split_masks = {}
        if self.validation is not None:
            for axis, name in enumerate(("episode_disjoint", "map_disjoint")):
                seen = {row[axis] for row in current_metadata}
                self.split_masks[name] = np.array([row[axis] is not None and None not in seen and row[axis] not in seen
                                                   for row in self.validation["metadata"]])
        self.validation_before = self._validation_metrics(explorer)
        self.fit_started = True

    def _validation_metrics(self, explorer):
        batch = self.validation
        if batch is None or not len(batch["obs"]) or not len(explorer.q):
            return {"available": False, "reason": "no previous active rollout or no Q heads"}
        q = explorer.diagnostic_predictions(batch).double().numpy()
        targets = np.asarray(batch["targets"], dtype=np.float64)
        if not np.isfinite(q).all() or not np.isfinite(targets).all():
            return dict(available=False, reason="nonfinite previous-rollout predictions or targets")
        errors = (q[:, np.arange(len(batch["obs"])), batch["actions"]] - targets[None]) ** 2
        result = dict(available=True, previous_update=batch["update"], rows=len(batch["obs"]),
                      time_disjoint=(batch["update"] is not None and self.update is not None and batch["update"] < self.update),
                      mse=float(errors.mean()), head_mse=errors.mean(axis=1).tolist(),
                      scope="previous rollout; previously fitted; not an untouched test set")
        for name, selected in self.split_masks.items():
            result[name] = dict(rows=int(selected.sum()), mse=float(errors[:, selected].mean()) if selected.any() else None)
        return result

    def reference_metrics(self, explorer):
        if self.reference is None or self.reference_contaminated or not len(explorer.q):
            return dict(available=False, reason="not supplied" if self.reference is None else
                        ("overlaps Q fit inputs" if self.reference_contaminated else "no Q heads"))
        return dict(prediction_diagnostics(explorer.diagnostic_predictions(self.reference), self.reference["mask"]),
                    provenance=self.reference["provenance"])

    def after_fit(self, explorer, head_counts, head_squared_errors):
        result = dict(update=self.update, heads=[dict(head=i, included_samples=int(count),
                      mse=float(error / count) if count and np.isfinite(error) else None) for i, (count, error) in
                      enumerate(zip(head_counts, head_squared_errors))],
                      head_loss_scope="sample-weighted pre-step fit MSE; proposed fit even if guard rejects",
                      collection=self.collection_summary(), reference=self.reference_metrics(explorer),
                      validation=dict(before=self.validation_before, after=self._validation_metrics(explorer)),
                      q_state="fitted")
        self.previous = self.current
        return result

    def refresh_applied(self, explorer, result, rejected):
        result["reference"] = self.reference_metrics(explorer)
        result["validation"]["after"] = self._validation_metrics(explorer)
        result["q_state"] = "applied_after_guard"
        result["q_fit_rejected"] = bool(rejected)

    def record_update(self, result):
        diagnostics = result.get("diagnostics", {})
        reference = diagnostics.get("reference", {})
        self.history.append(dict(update=self.update, disagreement=reference.get("head_std", {}).get("mean"),
                                 original_return=self.collection_summary()["original_return"]["mean"]))

    def record_actor_only_evaluation(self, update, reward):
        self.evaluations.append(dict(update=int(update), reward=float(reward)))
        return summarize_exploration_usefulness(self.history, self.evaluations)


def validate_exploration(cfg):
    if cfg.exploration_mechanism not in ("none", "ensemble_ucb", "mean_only", "random_tilt"):
        raise ValueError("exploration_mechanism must be none, ensemble_ucb, mean_only or random_tilt")
    if cfg.exploration_mechanism == "none":
        return  # No allocations, RNG draws, new restrictions or optional imports.
    if cfg.obs_mode != "local" or cfg.env_variant != "component":
        raise ValueError("exploration requires local observations and component beliefs")
    # Disabled communication means an omniscient complete graph in this env.
    from sim2d.presets import apply_overrides, comm_preset
    comm = comm_preset(cfg.comm_preset)
    if cfg.comm_json is not None:
        comm = apply_overrides(comm, json.loads(cfg.comm_json))
    if comm.enabled is not True:
        raise ValueError("exploration requires comm.enabled=True for component-local information")
    tail = cfg.exploration_actor_only_tail_updates
    if isinstance(tail, bool) or not isinstance(tail, int) or not 0 <= tail <= cfg.total_updates:
        raise ValueError("exploration_actor_only_tail_updates must be an integer in [0, total_updates]")
    if tail and cfg.exploration_strength_end != 0:
        raise ValueError("actor-only tail requires exploration_strength_end=0")
    if tail == cfg.total_updates and cfg.total_updates > 1:
        raise ValueError("actor-only tail must leave at least one exploration update")
    if (isinstance(cfg.ensemble_size, bool) or not isinstance(cfg.ensemble_size, int)
            or not 2 <= cfg.ensemble_size <= MAX_ENSEMBLE_SIZE):
        raise ValueError(f"ensemble_size must be an integer in [2, {MAX_ENSEMBLE_SIZE}]")
    for name, upper in (("ensemble_batch_size", MAX_ENSEMBLE_BATCH_SIZE),
                        ("exploration_reference_size", MAX_REFERENCE_SIZE)):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= upper:
            raise ValueError(f"{name} must be an integer in [1, {upper}]")
    for name in ("ensemble_beta", "exploration_strength_start", "exploration_strength_end", "ensemble_lr",
                 "ensemble_bootstrap_prob"):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, Real) or not np.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite non-negative number")
    if cfg.ensemble_lr <= 0 or not 0 < cfg.ensemble_bootstrap_prob <= 1:
        raise ValueError("ensemble_lr must be positive and ensemble_bootstrap_prob in (0, 1]")
    if cfg.exploration_strength_end > cfg.exploration_strength_start:
        raise ValueError("exploration strength must not increase")
    for name in ("exploration_boundary_kl", "ensemble_memory_budget_gib", "ensemble_macs_budget"):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, Real) or not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a finite positive number")


def estimate_ensemble_cost(cfg, aux_dim):
    """Allocation/RNG-free Q-only preflight, NOT total VRAM or measured GPU peak.

    FP32, full membership (never the optimistic bootstrap expectation). Retain all
    head graphs: 232 spatial channels/head cover conv inputs, pre/post ReLU,
    aux-add, concat and output; double for backward live tensors. Include Adam,
    gradients, optimizer scratch, device fit data and reference/inference buffers.
    CPU rollback snapshots are not GPU allocations. CUDA allocator/workspaces and
    the actor are outside this Q allowance: actual peak/wall time still require a
    separately approved bounded GPU smoke test before any production enablement.
    MACs count conv/linear work with backward charged as two forwards, not timing.
    """
    if cfg.exploration_mechanism == "random_tilt":
        return {"parameters": 0, "total_bytes": 0, "total_gib": 0., "macs_per_update": 0,
                "heads": 0, "scope": "Q only; random hash/noise buffers and CPU work excluded"}
    heads, cells = cfg.ensemble_size, cfg.local_window ** 2
    rows = cfg.rollout_steps * cfg.num_agents
    batch = min(cfg.ensemble_batch_size, rows)
    reference = min(cfg.exploration_reference_size, rows)
    parameters = heads * (11361 + (32 * aux_dim + 32 if aux_dim else 0))
    state = parameters * 16  # FP32 weights, gradients, Adam first/second moments.
    scratch = parameters * 8  # conservative extra optimizer temporary tensors.
    saved_feature_concat = heads * batch * cells * 96 * 4  # TASK-170's 1020.94 MiB at batch=512.
    activation = heads * batch * cells * 232 * 4 * 2
    data = rows * (5 * cells * 4 + aux_dim * 4 + 8 + 4 + 1 + heads)
    # Several float64 KL/logit arrays, old/new biases, cloned obs/mask/aux.
    reference_bytes = reference * (cells * (5 * 4 + 1 + 16 * 8) + aux_dim * 4)
    inference = cfg.ensemble_batch_size * cells * (232 + 3 * heads) * 4
    total = state + scratch + activation + data + reference_bytes + inference
    mac_per_row_head = cells * (7 * 32 * 9 + 32 * 32 * 9 + 64) + aux_dim * 32
    # Collection + PPO replay + fit forward/backward + two reference Q passes.
    macs = heads * mac_per_row_head * (rows * (1 + cfg.ppo_epochs + 3) + 2 * reference)
    return dict(parameters=parameters, state_bytes=state, optimizer_scratch_bytes=scratch,
                saved_feature_concat_bytes=saved_feature_concat, activation_bytes=activation,
                data_bytes=data, reference_bytes=reference_bytes, inference_bytes=inference,
                total_bytes=total, total_gib=total / 1024 ** 3, macs_per_update=macs,
                fit_batch_size=batch, heads=heads, full_membership=True)


def validate_ensemble_cost(cfg, aux_dim):
    estimate = estimate_ensemble_cost(cfg, aux_dim)
    if estimate["total_gib"] > cfg.ensemble_memory_budget_gib:
        raise ValueError(f"Q ensemble estimate {estimate['total_gib']:.3f} GiB exceeds Q memory budget "
                         f"{cfg.ensemble_memory_budget_gib:g} GiB; reduce ensemble_batch_size/ensemble_size/window")
    if estimate["macs_per_update"] > cfg.ensemble_macs_budget:
        raise ValueError(f"Q ensemble estimate {estimate['macs_per_update']:.0f} MAC/update exceeds Q MAC budget "
                         f"{cfg.ensemble_macs_budget:g}; reduce heads/rollout_steps/ppo_epochs/window")
    return estimate


def categorical_kl(before, after, mask):
    """Exact forward categorical KL per row, float64, over valid actions only."""
    valid = mask.bool().clone()
    valid[~valid.any(dim=-1), 0] = True
    old = torch.distributions.Categorical(logits=before.double().masked_fill(~valid, -torch.inf))
    new = torch.distributions.Categorical(logits=after.double().masked_fill(~valid, -torch.inf))
    return torch.distributions.kl_divergence(old, new).clamp_min(0)


def _kl_stats(before, after, mask):
    kl = categorical_kl(before, after, mask)
    return {"mean": kl.mean().item(), "max": kl.max().item()}


def _cpu_snapshot(value):
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().clone()
    if isinstance(value, dict):
        return {key: _cpu_snapshot(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_cpu_snapshot(item) for item in value]
    return copy.deepcopy(value)


def ucb_bias(q, mask, beta, strength):
    """[heads,batch,actions] -> bounded centered UCB tilt [batch,actions].

    A common positive scale preserves UCB ordering. Constant UCB produces zero,
    rather than magnifying numerical noise with per-row standardization.
    All-invalid rows reproduce the actor's documented action-0 fallback.
    """
    if q.ndim != 3 or q.shape[0] < 2 or q.shape[1:] != mask.shape:
        raise ValueError("Q must be [heads>=2,batch,actions] matching mask")
    if not torch.isfinite(q).all():
        raise ValueError("non-finite ensemble predictions")
    valid = mask.bool().clone()
    valid[~valid.any(dim=-1), 0] = True
    score = q.mean(dim=0) + beta * q.std(dim=0, unbiased=False)
    count = valid.sum(dim=-1, keepdim=True)
    center = (score * valid).sum(dim=-1, keepdim=True) / count
    scale = score.abs().masked_fill(~valid, 0).amax(dim=-1, keepdim=True).clamp_min(1.0)
    return (strength * (score - center) / scale).masked_fill(~valid, 0)


class LocalActionQ(nn.Module):
    """A separate spatial Q network; no batch norm, joint features or agent axis."""

    def __init__(self, aux_dim):
        super().__init__()
        self.features = nn.Sequential(nn.Conv2d(7, 32, 3, padding=1), nn.ReLU(),
                                      nn.Conv2d(32, 32, 3, padding=1), nn.ReLU())
        self.head = nn.Conv2d(64, 1, 1)
        self.aux = nn.Linear(aux_dim, 32) if aux_dim else None

    def forward(self, obs, aux=None):
        height, width = obs.shape[-2:]
        yy, xx = torch.meshgrid(torch.linspace(-1, 1, height, device=obs.device, dtype=obs.dtype),
                                torch.linspace(-1, 1, width, device=obs.device, dtype=obs.dtype), indexing="ij")
        coords = torch.stack((xx, yy)).expand(obs.shape[0], -1, -1, -1)
        features = self.features(torch.cat((obs, coords), dim=1))
        if self.aux is not None:
            if aux is None:
                raise ValueError("Q ensemble requires the actor's auxiliary observations")
            features = features + self.aux(aux)[:, :, None, None]
        context = features.mean(dim=(-1, -2), keepdim=True).expand_as(features)
        return self.head(torch.cat((features, context), dim=1)).flatten(1)


class EnsembleUCB:
    def __init__(self, cfg, aux_dim, device):
        validate_exploration(cfg)
        if cfg.exploration_mechanism not in ("ensemble_ucb", "mean_only"):
            raise ValueError("use build_exploration for none/random_tilt")
        validate_ensemble_cost(cfg, aux_dim)  # before Q parameters/Adam are allocated
        self.cfg, self.device = cfg, device
        self.q = nn.ModuleList([LocalActionQ(aux_dim) for _ in range(cfg.ensemble_size)]).to(device)
        # One shared Adam over all heads (default 5), not independent optimizers.
        self.optimizer = torch.optim.Adam(self.q.parameters(), lr=cfg.ensemble_lr, eps=1e-5)
        self.actor_only_updates = 0
        self.actor_only_tail_completed = 0
        self.diagnostics = self._build_diagnostics()
        self.set_update(1)

    def _build_diagnostics(self):
        if not getattr(self.cfg, "exploration_diagnostics", False):
            return None
        diagnostics = ExplorationDiagnostics(self.cfg.exploration_reference_size)
        path = getattr(self.cfg, "exploration_diagnostics_reference", None)
        if path is not None:
            diagnostics.load_reference(path)
        return diagnostics

    @torch.no_grad()
    def diagnostic_predictions(self, batch):
        """Bounded extra forwards; returned diagnostics never enter training."""
        parts = []
        for start in range(0, len(batch["obs"]), self.cfg.ensemble_batch_size):
            end = start + self.cfg.ensemble_batch_size
            obs = torch.as_tensor(batch["obs"][start:end], dtype=torch.float32, device=self.device)
            aux = None if batch["aux"] is None else torch.as_tensor(batch["aux"][start:end], dtype=torch.float32,
                                                                  device=self.device)
            parts.append(torch.stack([head(obs, aux) for head in self.q]).detach().cpu())
        return torch.cat(parts, dim=1)

    def set_update(self, update):
        """Unconstrained schedule helper; trainer uses fit_guarded after PPO instead."""
        self.strength = self.scheduled_strength(update)

    def scheduled_strength(self, update):
        # Reserve the last N collections/updates at zero. N=0 preserves the
        # legacy final endpoint; a one-update smoke retains the start strength.
        zero_update = self.cfg.total_updates - max(1, self.cfg.exploration_actor_only_tail_updates) + 1
        fraction = min(1.0, max(0.0, (update - 1) / max(1, zero_update - 1)))
        return ((1 - fraction) * self.cfg.exploration_strength_start
                + fraction * self.cfg.exploration_strength_end)

    def log_schedule(self, logger):
        logger.info("%s requested_actor_only_tail_updates=%d end_strength=%g; boundary KL guard may delay zero",
                    self.cfg.exploration_mechanism, self.cfg.exploration_actor_only_tail_updates,
                    self.cfg.exploration_strength_end)
        if self.cfg.total_updates == 1:
            logger.warning("incomplete annealing (smoke): total_updates=1 retains start strength; "
                           "actor-only transfer is unverified")

    def record_completed_update(self, update, logger):
        """Count the strength used for collection/PPO, BEFORE the next boundary."""
        actor_only = self.strength == 0
        self.actor_only_updates += int(actor_only)
        self.actor_only_tail_completed = self.actor_only_tail_completed + 1 if actor_only else 0
        if update == self.cfg.total_updates:
            logger.info("%s actor_only_updates=%d actor_only_tail_completed=%d requested_tail=%d",
                        self.cfg.exploration_mechanism, self.actor_only_updates,
                        self.actor_only_tail_completed, self.cfg.exploration_actor_only_tail_updates)
            if self.actor_only_tail_completed < self.cfg.exploration_actor_only_tail_updates:
                logger.warning("actor-only tail incomplete: completed=%d requested=%d; "
                               "annealing alone does not establish actor-only performance",
                               self.actor_only_tail_completed, self.cfg.exploration_actor_only_tail_updates)

    @torch.no_grad()
    def _unit_bias(self, obs, mask, aux=None):
        parts = []
        for start in range(0, obs.shape[0], self.cfg.ensemble_batch_size):
            end = start + self.cfg.ensemble_batch_size
            predictions = torch.stack([head(obs[start:end], None if aux is None else aux[start:end])
                                       for head in self.q])
            beta = 0.0 if self.cfg.exploration_mechanism == "mean_only" else self.cfg.ensemble_beta
            parts.append(ucb_bias(predictions, mask[start:end], beta, 1.0))
        return torch.cat(parts)

    @torch.no_grad()
    def bias(self, obs, mask, aux=None):
        if self.strength == 0:
            return torch.zeros_like(mask, dtype=obs.dtype)
        return self.strength * self._unit_bias(obs, mask, aux)

    def fit_guarded(self, model, buffer, returns, next_update, *, diagnostics=None):
        """Transactional boundary AFTER PPO, BEFORE the next collection.

        Reference = deterministic first N active rollout rows (all rows if none
        active), cloned once; actor logits are evaluated once AFTER PPO and held
        fixed. This limits sampled reference rows, not all possible observations.
        Default max-row KL=0.035 matches the legacy target_kl scale as a protocol
        engineering choice, not a theorem or PPO's sampled early-stop guarantee.
        Reject Q+Adam together if fit jumps too far. Then backtrack the schedule
        change until BOTH incremental and combined boundary KL pass. An abrupt
        1->0 may therefore retain positive strength; no actor-only-tail guarantee.
        """
        cfg = self.cfg
        observations = np.stack(buffer.obs)
        flat_obs = observations.reshape(-1, *observations.shape[2:])
        flat_mask = np.stack(buffer.masks).reshape(flat_obs.shape[0], -1)
        indices = np.flatnonzero(buffer.active_array().reshape(-1))
        if not indices.size:
            indices = np.arange(flat_obs.shape[0])
        indices = indices[:cfg.exploration_reference_size]
        obs = torch.as_tensor(flat_obs[indices].copy(), dtype=torch.float32, device=self.device)
        mask = torch.as_tensor(flat_mask[indices].copy(), dtype=torch.bool, device=self.device)
        aux = None
        if buffer.aux:
            flat_aux = np.stack(buffer.aux).reshape(flat_obs.shape[0], -1)
            aux = torch.as_tensor(flat_aux[indices].copy(), dtype=torch.float32, device=self.device)
        with torch.no_grad():
            actor, _ = model(obs, mask, aux) if aux is not None else model(obs, mask)
            # Materialize logits with the SAME dtype/arithmetic as collection;
            # only categorical normalization/KL is promoted to float64.
            actor = actor.detach().clone()
            old_unit = self._unit_bias(obs, mask, aux)
            old = actor + self.strength * old_unit
        q_state = _cpu_snapshot(self.q.state_dict())
        optimizer_state = _cpu_snapshot(self.optimizer.state_dict()) if self.optimizer is not None else None
        result = self.fit(buffer, returns) if diagnostics is None else self.fit(buffer, returns, diagnostics=diagnostics)
        with torch.no_grad():
            proposed_unit = self._unit_bias(obs, mask, aux)
            proposed_q = actor + self.strength * proposed_unit
            q_kl = _kl_stats(old, proposed_q, mask)
            rejected = q_kl["max"] > cfg.exploration_boundary_kl
            if rejected:
                self.q.load_state_dict(q_state)
                if self.optimizer is not None:
                    self.optimizer.load_state_dict(optimizer_state)
                unit = old_unit
            else:
                unit = proposed_unit
            fitted = actor + self.strength * unit
            requested = self.scheduled_strength(next_update)
            scheduled = actor + requested * unit
            applied = requested
            backtracks = 0
            for _ in range(33):
                final = actor + applied * unit
                total_kl = _kl_stats(old, final, mask)
                strength_kl = _kl_stats(fitted, final, mask)
                if max(total_kl["max"], strength_kl["max"]) <= cfg.exploration_boundary_kl:
                    break
                backtracks += 1
                # Interpolate toward the previous strength, including downward
                # annealing: blindly scaling a requested zero cannot help.
                applied = self.strength + (requested - self.strength) * 0.5 ** backtracks
            else:
                applied = self.strength
                final = fitted
                total_kl = _kl_stats(old, final, mask)
                strength_kl = _kl_stats(fitted, final, mask)
            result["boundary"] = dict(
                reference_rows=len(indices), limit=cfg.exploration_boundary_kl,
                strength_before=self.strength, strength_requested=requested, strength_applied=applied,
                q_fit_proposed=q_kl, q_fit_applied=_kl_stats(old, fitted, mask), q_rejected=rejected,
                strength_proposed=_kl_stats(fitted, scheduled, mask), strength_applied_kl=strength_kl,
                combined_proposed=_kl_stats(old, scheduled, mask), combined_applied=total_kl,
                actor_gap_before=_kl_stats(actor, old, mask),
                actor_gap_after=_kl_stats(actor, final, mask),
                tilted_to_actor_after=_kl_stats(final, actor, mask), backtracks=backtracks)
            self.strength = applied
        if self.optimizer is not None:
            self.optimizer.zero_grad(set_to_none=True)
        recorder = diagnostics if diagnostics is not None else self.diagnostics
        if recorder is not None and "diagnostics" in result:
            recorder.refresh_applied(self, result["diagnostics"], rejected)
        return result

    def select_actions(self, model, obs, mask, device, aux=None):
        obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
        mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
        aux_t = None if aux is None else torch.as_tensor(aux, dtype=torch.float32, device=device)
        with torch.no_grad():
            logits, values = model(obs_t, mask_t, aux_t) if aux_t is not None else model(obs_t, mask_t)
            bias = self.bias(obs_t, mask_t, aux_t)
            dist = torch.distributions.Categorical(logits=logits + bias)
            actions = dist.sample()
            log_probs = dist.log_prob(actions)
            if self.diagnostics is not None:
                bonus = None
                if len(self.q):
                    predictions = self.diagnostic_predictions(dict(obs=obs, aux=aux))
                    beta = 0.0 if self.cfg.exploration_mechanism == "mean_only" else self.cfg.ensemble_beta
                    bonus = self.strength * beta * predictions.std(dim=0, unbiased=False)
                self.diagnostics.record_actions(logits, bias, actions, mask_t,
                                                active=getattr(self.diagnostics, "collection_active", None), bonus=bonus)
        return actions.cpu().numpy(), log_probs.cpu().numpy(), values.squeeze(-1).cpu().numpy()

    def fit(self, buffer, returns, *, diagnostics=None):
        """Action-conditional lambda-return regression on executed local actions.

        No reward modification, replay, counterfactual label or cross-agent input.
        Call only after the corresponding PPO update has finished.
        Targets are GAE advantages + old V. Both termination and time-limit
        truncation stop bootstrap in this trainer; ordinary rollout cuts use old
        V for next-active agents. Not optimal Q-learning or unbiased MC.
        """
        recorder = diagnostics if diagnostics is not None else self.diagnostics
        if recorder is not None:
            recorder.before_fit(self, buffer, returns)
        head_counts = np.zeros(len(self.q), dtype=np.int64) if recorder is not None else None
        head_errors = np.zeros(len(self.q), dtype=np.float64) if recorder is not None else None
        observations = np.stack(buffer.obs)
        shape = observations.shape
        obs = torch.as_tensor(observations, dtype=torch.float32, device=self.device).reshape(-1, *shape[2:])
        actions = torch.as_tensor(np.stack(buffer.actions), dtype=torch.long, device=self.device).flatten()
        active = torch.as_tensor(buffer.active_array(), dtype=torch.bool, device=self.device).flatten()
        targets = returns.detach().to(self.device).flatten()
        aux = None
        if buffer.aux:
            aux = torch.as_tensor(np.stack(buffer.aux), dtype=torch.float32, device=self.device).reshape(obs.shape[0], -1)
        indices = torch.nonzero(active, as_tuple=False).flatten()
        if indices.numel() == 0:
            result = {"q_loss": 0.0, "q_samples": 0}
            if recorder is not None:
                result["diagnostics"] = recorder.after_fit(self, head_counts, head_errors)
            return result
        membership = torch.rand(len(self.q), obs.shape[0], device=self.device) < self.cfg.ensemble_bootstrap_prob
        losses = []
        for start in range(0, indices.numel(), self.cfg.ensemble_batch_size):
            idx = indices[start:start + self.cfg.ensemble_batch_size]
            head_losses = []
            for head_index, head in enumerate(self.q):
                chosen = idx[membership[head_index, idx]]
                if chosen.numel():
                    pred = head(obs[chosen], None if aux is None else aux[chosen])
                    value = pred.gather(1, actions[chosen, None]).squeeze(1)
                    head_loss = (value - targets[chosen]).square().mean()
                    head_losses.append(head_loss)
                    if recorder is not None:
                        head_counts[head_index] += chosen.numel()
                        head_errors[head_index] += head_loss.detach().item() * chosen.numel()
            if head_losses:
                # Mean loss over participating heads, one shared Adam and one
                # joint gradient-norm clip across every head's parameters.
                loss = torch.stack(head_losses).mean()
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(self.q.parameters(), self.cfg.max_grad_norm)
                self.optimizer.step()
                losses.append(loss.detach().item())
        result = {"q_loss": float(np.mean(losses)) if losses else 0.0, "q_samples": int(indices.numel())}
        if recorder is not None:
            result["diagnostics"] = recorder.after_fit(self, head_counts, head_errors)
        return result

    def state_dict(self):
        return {"q": self.q.state_dict(), "optimizer": self.optimizer.state_dict(), "strength": self.strength,
                "mechanism": self.cfg.exploration_mechanism, "actor_only_updates": self.actor_only_updates,
                "actor_only_tail_completed": self.actor_only_tail_completed}

    def load_state_dict(self, state):
        if state.get("mechanism", "ensemble_ucb") != self.cfg.exploration_mechanism:
            raise ValueError("exploration checkpoint mechanism mismatch")
        self.q.load_state_dict(state["q"])
        self.optimizer.load_state_dict(state["optimizer"])
        self.strength = float(state["strength"])
        self.actor_only_updates = int(state.get("actor_only_updates", 0))
        self.actor_only_tail_completed = int(state.get("actor_only_tail_completed", 0))


class RandomTilt(EnsembleUCB):
    """Q-free uniform noise control with the same strength/bound (not matched RMS).

    Each local observation/aux row seeds a private CPU generator via SHA-256.
    Thus collection and shuffled/chunked PPO replay see identical frozen noise,
    without consuming global RNG or introducing a learned network. Repeated
    identical local observations get identical noise, shared across agent rows.
    This control does not match Q's compute cost or claim calibrated uncertainty.
    """

    def __init__(self, cfg, aux_dim, device):
        validate_exploration(cfg)
        self.cfg, self.device = cfg, device
        self.q = nn.ModuleList()  # No Q parameters, optimizer or regression.
        self.optimizer = None
        self.noise_seed = int(cfg.seed)
        self.actor_only_updates = 0
        self.actor_only_tail_completed = 0
        self.diagnostics = self._build_diagnostics()
        self.set_update(1)

    @torch.no_grad()
    def _unit_bias(self, obs, mask, aux=None):
        observations = obs.detach().cpu().contiguous().numpy()
        auxiliary = None if aux is None else aux.detach().cpu().contiguous().numpy()
        rows = []
        for index, row in enumerate(observations):
            digest = hashlib.sha256(str(self.noise_seed).encode("ascii") + row.tobytes())
            if auxiliary is not None:
                digest.update(auxiliary[index].tobytes())
            generator = torch.Generator(device="cpu")
            generator.manual_seed(int.from_bytes(digest.digest()[:8], "little") % (2 ** 63))
            rows.append(torch.rand(mask.shape[-1], generator=generator) * 2 - 1)
        score = torch.stack(rows).to(device=obs.device, dtype=obs.dtype)
        # Reuse exactly the UCB centering/masking/scale and 2*strength bound,
        # with two identical synthetic score rows (no learned Q predictions).
        return ucb_bias(score.unsqueeze(0).expand(2, -1, -1), mask, 0., 1.)

    def fit(self, buffer, returns, *, diagnostics=None):
        result = {"q_loss": 0., "q_samples": 0}
        recorder = diagnostics if diagnostics is not None else self.diagnostics
        if recorder is not None:
            recorder.before_fit(self, buffer, returns)
            result["diagnostics"] = recorder.after_fit(self, [], [])
        return result

    def state_dict(self):
        return {"mechanism": "random_tilt", "noise_seed": self.noise_seed, "strength": self.strength,
                "actor_only_updates": self.actor_only_updates,
                "actor_only_tail_completed": self.actor_only_tail_completed}

    def load_state_dict(self, state):
        if state.get("mechanism") != "random_tilt":
            raise ValueError("exploration checkpoint mechanism mismatch")
        self.noise_seed = int(state["noise_seed"])
        self.strength = float(state["strength"])
        self.actor_only_updates = int(state.get("actor_only_updates", 0))
        self.actor_only_tail_completed = int(state.get("actor_only_tail_completed", 0))


def build_exploration(cfg, aux_dim, device):
    validate_exploration(cfg)
    if cfg.exploration_mechanism == "none":
        return None
    return RandomTilt(cfg, aux_dim, device) if cfg.exploration_mechanism == "random_tilt" else EnsembleUCB(cfg, aux_dim, device)
