"""GAE와 PPO 갱신(봉인 ``train.compute_gae``, ``train.ppo_update``와 같은 수식, 같은 연산 순서).

확장 지점(아무것도 켜지 않으면 봉인 함수와 같은 값, ``tests/gen2/test_learn_parity.py``):

* 정책 입력은 ``BatchLayout``이 만든 사전이다(추가 채널, 보조 벡터, ``extras``, critic 전용 입력).
* ``losses``: ``LossModule`` 목록. 각 손실이 PPO 손실에 더해진다(``loss = 정책 + c_v 가치 - c_e 엔트로피 + sum 보조``).
* ``generator``: 미니배치 순열 난수. ``None``이면 봉인 함수처럼 전역 ``torch`` 난수를 쓴다.

보조 손실에 넘기는 미니배치 사전: 정책 입력(``obs``, ``mask``, ``aux``, ``extras``, ``critic_obs``…) +
``logits``(현재 모델, 마스크 적용), ``new_values``, ``actions``(정책 행동 번호), ``old_log_probs``, ``advantages``(정규화 뒤),
``returns``, ``old_values``, ``index``(버퍼를 편 [T*N] 위치), ``update``(업데이트 번호).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import torch

from .buffer import BatchLayout, DictRolloutBuffer


@dataclass
class PPOHyper:
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_coef: float = 0.20
    value_clip_coef: float = 0.20
    value_loss_coef: float = 0.50
    entropy_coef_start: float = 0.030
    entropy_coef_end: float = 0.006
    lr: float = 3e-4
    max_grad_norm: float = 0.50
    target_kl: float = 0.035
    ppo_epochs: int = 4
    minibatch_size: int = 512
    total_updates: int = 1

    @classmethod
    def from_ppo_config(cls, cfg) -> "PPOHyper":
        return cls(**{k: getattr(cfg, k) for k in asdict(cls()).keys()})

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_gae(rewards: np.ndarray, values: np.ndarray, dones: Sequence[float], active: np.ndarray,
                last_values: np.ndarray, hp: PPOHyper, device, last_active: Optional[np.ndarray] = None):
    """[T, N] GAE. 봉인 ``train.compute_gae``와 같은 식: 다음 상태에서 비활성인 로봇의 전이는 종료로 본다."""
    rewards_t = torch.as_tensor(np.asarray(rewards), dtype=torch.float32, device=device)
    values_t = torch.as_tensor(np.asarray(values), dtype=torch.float32, device=device)
    dones_t = torch.as_tensor(np.asarray(dones), dtype=torch.float32, device=device)
    last_values_t = torch.as_tensor(last_values, dtype=torch.float32, device=device)
    T, N = rewards_t.shape
    active_t = torch.as_tensor(np.asarray(active), dtype=torch.float32, device=device)
    if last_active is None:
        last_active_t = torch.ones(N, dtype=torch.float32, device=device)
    else:
        last_active_t = torch.as_tensor(np.asarray(last_active, dtype=np.float32), device=device)
    advantages = torch.zeros((T, N), dtype=torch.float32, device=device)
    last_gae = torch.zeros(N, dtype=torch.float32, device=device)
    for t in reversed(range(T)):
        next_value = last_values_t if t == T - 1 else values_t[t + 1]
        next_active = last_active_t if t == T - 1 else active_t[t + 1]
        nonterminal = (1.0 - dones_t[t]) * next_active
        delta = rewards_t[t] + hp.gamma * next_value * nonterminal - values_t[t]
        last_gae = delta + hp.gamma * hp.gae_lambda * nonterminal * last_gae
        advantages[t] = last_gae
    returns = advantages + values_t
    return advantages, returns


def compute_gae_buffer(buffer: DictRolloutBuffer, last_values: np.ndarray, hp: PPOHyper, device,
                       last_active: Optional[np.ndarray] = None):
    return compute_gae(np.stack(buffer.rewards), buffer.stack("values"), buffer.dones, buffer.active_array(),
                       last_values, hp, device, last_active=last_active)


def schedule(hp: PPOHyper, update_idx: int):
    """봉인 ``ppo_update``의 엔트로피 계수·학습률 일정."""
    frac = 1.0 - (update_idx - 1.0) / max(1.0, float(hp.total_updates))
    entropy_coef = hp.entropy_coef_end + (hp.entropy_coef_start - hp.entropy_coef_end) * frac
    lr_now = hp.lr * max(0.10, frac)
    return entropy_coef, lr_now


def ppo_update(model, optimizer, buffer: DictRolloutBuffer, advantages, returns, hp: PPOHyper, device,
               update_idx: int, *, layout: Optional[BatchLayout] = None, losses: Sequence[Any] = (),
               generator: Optional[torch.Generator] = None) -> Dict[str, Any]:
    layout = layout or BatchLayout()
    T = len(buffer)
    n_agents = buffer.rewards[0].shape[0]
    batch_size = T * n_agents
    flat = layout.flatten(buffer, device, model=model)
    b_actions = torch.as_tensor(buffer.stack("actions"), dtype=torch.long, device=device).reshape(batch_size)
    b_old_log_probs = torch.as_tensor(buffer.stack("log_probs"), dtype=torch.float32, device=device).reshape(batch_size)
    b_old_values = torch.as_tensor(buffer.stack("values"), dtype=torch.float32, device=device).reshape(batch_size)
    b_active = torch.as_tensor(buffer.active_array(), dtype=torch.bool, device=device).reshape(batch_size)
    b_adv = advantages.reshape(batch_size)
    b_returns = returns.reshape(batch_size)

    entropy_coef, lr_now = schedule(hp, update_idx)
    for group in optimizer.param_groups:
        group["lr"] = lr_now

    active_idx = torch.nonzero(b_active, as_tuple=False).squeeze(1)
    n_active = int(active_idx.numel())
    active_frac = n_active / float(batch_size)
    if n_active == 0:
        return {"policy_loss": 0.0, "value_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0, "clip_frac": 0.0,
                "entropy_coef": float(entropy_coef), "lr": float(lr_now), "active_frac": active_frac,
                "minibatches": 0, "epochs_run": 0}
    adv_active = b_adv[active_idx]
    b_adv = (b_adv - adv_active.mean()) / (adv_active.std(unbiased=False) + 1e-8)

    approx_kls, clip_fracs, pi_losses, vf_losses, entropies = [], [], [], [], []
    module_stats: Dict[str, List[float]] = {}
    epochs_run = 0
    for _ in range(hp.ppo_epochs):
        epochs_run += 1
        perm = active_idx[torch.randperm(n_active, device=device, generator=generator)]
        early_stop = False
        for start in range(0, n_active, hp.minibatch_size):
            mb_idx = perm[start:start + hp.minibatch_size]
            mb = BatchLayout.index(flat, mb_idx)
            logits, new_values = model(mb)
            dist = torch.distributions.Categorical(logits=logits)
            new_log_probs = dist.log_prob(b_actions[mb_idx])
            entropy = dist.entropy().mean()

            log_ratio = new_log_probs - b_old_log_probs[mb_idx]
            ratio = torch.exp(log_ratio)
            unclipped = -b_adv[mb_idx] * ratio
            clipped = -b_adv[mb_idx] * torch.clamp(ratio, 1.0 - hp.clip_coef, 1.0 + hp.clip_coef)
            policy_loss = torch.max(unclipped, clipped).mean()

            value_pred_clipped = b_old_values[mb_idx] + torch.clamp(new_values - b_old_values[mb_idx],
                                                                   -hp.value_clip_coef, hp.value_clip_coef)
            value_loss_unclipped = (new_values - b_returns[mb_idx]).pow(2)
            value_loss_clipped = (value_pred_clipped - b_returns[mb_idx]).pow(2)
            value_loss = 0.5 * torch.max(value_loss_unclipped, value_loss_clipped).mean()

            loss = policy_loss + hp.value_loss_coef * value_loss - entropy_coef * entropy
            if losses:
                aux_batch = dict(mb, logits=logits, new_values=new_values, actions=b_actions[mb_idx],
                                 old_log_probs=b_old_log_probs[mb_idx], advantages=b_adv[mb_idx],
                                 returns=b_returns[mb_idx], old_values=b_old_values[mb_idx], index=mb_idx,
                                 update=update_idx)
                for module in losses:
                    extra_loss, stats = module(model, aux_batch, update_idx)
                    loss = loss + extra_loss
                    for k, v in (stats or {}).items():
                        module_stats.setdefault(f"loss.{module.name}.{k}", []).append(float(v))
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), hp.max_grad_norm)
            optimizer.step()

            with torch.no_grad():
                approx_kl = ((ratio - 1.0) - log_ratio).mean().item()
                clip_frac = ((ratio - 1.0).abs() > hp.clip_coef).float().mean().item()
                approx_kls.append(approx_kl)
                clip_fracs.append(clip_frac)
                pi_losses.append(policy_loss.item())
                vf_losses.append(value_loss.item())
                entropies.append(entropy.item())
                if approx_kl > hp.target_kl:
                    early_stop = True
        if early_stop:
            break

    out = {
        "policy_loss": float(np.mean(pi_losses)) if pi_losses else 0.0,
        "value_loss": float(np.mean(vf_losses)) if vf_losses else 0.0,
        "entropy": float(np.mean(entropies)) if entropies else 0.0,
        "approx_kl": float(np.mean(approx_kls)) if approx_kls else 0.0,
        "clip_frac": float(np.mean(clip_fracs)) if clip_fracs else 0.0,
        "entropy_coef": float(entropy_coef),
        "lr": float(lr_now),
        "active_frac": active_frac,
        "minibatches": len(pi_losses),
        "epochs_run": epochs_run,
    }
    out.update({k: float(np.mean(v)) for k, v in module_stats.items()})
    return out


__all__ = ["PPOHyper", "compute_gae", "compute_gae_buffer", "ppo_update", "schedule"]
