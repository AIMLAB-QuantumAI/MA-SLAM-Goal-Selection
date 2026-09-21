"""MARLActorCriticMasked with an optional aux input (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4).

The aux-free model must be the model that existed before the aux input (same parameters, same initial values for a seed,
same outputs, the existing checkpoint loads strictly); the aux model extends it without disturbing any shared parameter.
"""
from pathlib import Path
from typing import Tuple

import pytest
import torch
import torch.nn as nn
import torch.nn.functional as F

from model import MARLActorCriticMasked

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = ROOT / "checkpoints" / "best_masked_ippo_frontier.pth"


# ---------------------------------------------------------------------------------------------------------------------
# Frozen copy of the network as it was before the aux input existed (the reference the new code is compared with).
# ---------------------------------------------------------------------------------------------------------------------
class _RefResidualBlock(nn.Module):
    def __init__(self, channels: int, dilation: int = 1):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=dilation, dilation=dilation)
        self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
        self.norm1 = nn.GroupNorm(num_groups=8, num_channels=channels)
        self.norm2 = nn.GroupNorm(num_groups=8, num_channels=channels)

    def forward(self, x):
        residual = x
        x = F.relu(self.norm1(self.conv1(x)))
        x = self.norm2(self.conv2(x))
        return F.relu(x + residual)


class _RefEncoder(nn.Module):
    def __init__(self, map_width, map_height, hidden_dim):
        super().__init__()
        in_channels = 5 + 2
        self.stem = nn.Sequential(
            nn.Conv2d(in_channels, hidden_dim, kernel_size=3, padding=1),
            nn.GroupNorm(num_groups=8, num_channels=hidden_dim),
            nn.ReLU(inplace=True),
        )
        self.blocks = nn.Sequential(
            _RefResidualBlock(hidden_dim, dilation=1),
            _RefResidualBlock(hidden_dim, dilation=2),
            _RefResidualBlock(hidden_dim, dilation=4),
            _RefResidualBlock(hidden_dim, dilation=1),
        )
        yy = torch.linspace(-1.0, 1.0, steps=map_height).view(1, 1, map_height, 1).expand(1, 1, map_height, map_width)
        xx = torch.linspace(-1.0, 1.0, steps=map_width).view(1, 1, 1, map_width).expand(1, 1, map_height, map_width)
        self.register_buffer("coord", torch.cat([xx, yy], dim=1), persistent=False)

    def forward(self, obs):
        coord = self.coord.to(device=obs.device, dtype=obs.dtype).expand(obs.shape[0], -1, -1, -1)
        return self.blocks(self.stem(torch.cat([obs, coord], dim=1)))


class _RefModel(nn.Module):
    def __init__(self, map_width=50, map_height=30, hidden_dim=96):
        super().__init__()
        self.num_actions = map_width * map_height
        self.encoder = _RefEncoder(map_width, map_height, hidden_dim)
        self.actor_head = nn.Sequential(
            nn.Conv2d(hidden_dim, hidden_dim // 2, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(hidden_dim // 2, 1, kernel_size=1),
        )
        self.critic_head = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(inplace=True),
            nn.Linear(hidden_dim, 1),
        )
        for module in self.modules():
            if isinstance(module, (nn.Conv2d, nn.Linear)):
                nn.init.orthogonal_(module.weight, gain=nn.init.calculate_gain("relu"))
                if module.bias is not None:
                    nn.init.zeros_(module.bias)
        nn.init.orthogonal_(self.actor_head[-1].weight, gain=0.01)
        nn.init.zeros_(self.actor_head[-1].bias)
        nn.init.orthogonal_(self.critic_head[-1].weight, gain=1.0)
        nn.init.zeros_(self.critic_head[-1].bias)

    def forward(self, obs, valid_mask=None):
        features = self.encoder(obs)
        logits = self.actor_head(features).squeeze(1).reshape(obs.shape[0], self.num_actions)
        if valid_mask is not None:
            if valid_mask.dtype != torch.bool:
                valid_mask = valid_mask > 0
            no_valid = ~valid_mask.any(dim=1)
            if no_valid.any():
                valid_mask = valid_mask.clone()
                valid_mask[no_valid, 0] = True
            logits = logits.masked_fill(~valid_mask, torch.finfo(logits.dtype).min)
        avg_pool = F.adaptive_avg_pool2d(features, output_size=1).flatten(1)
        max_pool = F.adaptive_max_pool2d(features, output_size=1).flatten(1)
        return logits, self.critic_head(torch.cat([avg_pool, max_pool], dim=1))


def _inputs(batch: int, height: int, width: int, seed: int = 0) -> Tuple[torch.Tensor, torch.Tensor]:
    g = torch.Generator().manual_seed(seed)
    obs = torch.rand(batch, 5, height, width, generator=g)
    mask = torch.rand(batch, height * width, generator=g) > 0.5
    mask[:, 0] = True
    return obs, mask


def _seeded(factory, seed: int = 1234):
    torch.manual_seed(seed)
    return factory()


# ---------------------------------------------------------------------------------------------------------------------
# aux_dim = 0 is the legacy model
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("hidden", [16, 32])
@pytest.mark.parametrize("explicit_zero", [False, True])
def test_aux_free_model_is_the_legacy_model(hidden, explicit_zero):
    kwargs = {"aux_dim": 0} if explicit_zero else {}
    ref = _seeded(lambda: _RefModel(50, 30, hidden))
    new = _seeded(lambda: MARLActorCriticMasked(50, 30, hidden, **kwargs))
    ref_sd, new_sd = ref.state_dict(), new.state_dict()
    assert list(new_sd) == list(ref_sd)                                   # names and order
    assert all(new_sd[k].shape == ref_sd[k].shape for k in ref_sd)          # shapes
    assert all(torch.equal(new_sd[k], ref_sd[k]) for k in ref_sd)           # initial values for the same seed
    assert new.aux_dim == 0 and new.aux_embed is None
    obs, mask = _inputs(3, 30, 50)
    for m in (None, mask):
        ref_logits, ref_value = ref(obs, m)
        new_logits, new_value = new(obs, m)
        assert torch.equal(ref_logits, new_logits) and torch.equal(ref_value, new_value)


def test_default_arguments_still_build_the_50x30_model():
    model = MARLActorCriticMasked()
    assert (model.map_width, model.map_height, model.aux_dim, model.num_actions) == (50, 30, 0, 1500)
    assert model.encoder.hidden_dim == 96


@pytest.mark.skipif(not CHECKPOINT.exists(), reason="checkpoints/best_masked_ippo_frontier.pth not present")
def test_existing_checkpoint_loads_strictly_and_gives_identical_outputs():
    ckpt = torch.load(CHECKPOINT, map_location="cpu", weights_only=False)  # read only
    state = ckpt["model_state_dict"]
    cfg = ckpt["config"]
    hidden = int(cfg.get("hidden_dim", 96))
    width, height = int(cfg.get("map_width", 50)), int(cfg.get("map_height", 30))
    aux_keys = [k for k in state if k.startswith("aux_embed")]
    aux_dim = int(state["aux_embed.0.weight"].shape[1]) if aux_keys else 0

    new = MARLActorCriticMasked(width, height, hidden, aux_dim=aux_dim)
    result = new.load_state_dict(state, strict=True)
    assert not result.missing_keys and not result.unexpected_keys
    if aux_dim:
        pytest.skip("the checkpoint was trained with aux input; the legacy comparison does not apply")

    ref = _RefModel(width, height, hidden)
    ref.load_state_dict(state, strict=True)
    new.eval()
    ref.eval()
    obs, mask = _inputs(4, height, width, seed=5)
    with torch.no_grad():
        new_logits, new_value = new(obs, mask)
        ref_logits, ref_value = ref(obs, mask)
    assert torch.equal(new_logits, ref_logits) and torch.equal(new_value, ref_value)
    assert torch.isfinite(new_value).all()


# ---------------------------------------------------------------------------------------------------------------------
# aux_dim > 0 extends it
# ---------------------------------------------------------------------------------------------------------------------
def test_aux_model_adds_only_the_embedding_parameters_and_keeps_the_shared_ones():
    ref = _seeded(lambda: _RefModel(17, 17, 16))
    new = _seeded(lambda: MARLActorCriticMasked(17, 17, 16, aux_dim=46))
    ref_sd, new_sd = ref.state_dict(), new.state_dict()
    shared = list(ref_sd)
    assert list(new_sd)[: len(shared)] == shared                    # legacy names first, in the legacy order
    extra = list(new_sd)[len(shared):]
    assert extra == ["aux_embed.0.weight", "aux_embed.0.bias", "aux_embed.2.weight", "aux_embed.2.bias"]
    assert new_sd["aux_embed.0.weight"].shape == (16, 46) and new_sd["aux_embed.2.weight"].shape == (16, 16)
    # the aux layers are initialised last, so every shared parameter has the value it has without aux for that seed
    assert all(torch.equal(new_sd[k], ref_sd[k]) for k in shared)
    assert new.aux_dim == 46
    assert torch.count_nonzero(new_sd["aux_embed.0.bias"]) == 0 and torch.count_nonzero(new_sd["aux_embed.2.bias"]) == 0


def test_aux_embedding_is_linear_relu_linear_and_therefore_nonlinear():
    model = _seeded(lambda: MARLActorCriticMasked(9, 9, 16, aux_dim=6))
    assert [type(m) for m in model.aux_embed] == [nn.Linear, nn.ReLU, nn.Linear]
    assert (model.aux_embed[0].in_features, model.aux_embed[0].out_features) == (6, 16)
    assert (model.aux_embed[2].in_features, model.aux_embed[2].out_features) == (16, 16)
    x = torch.randn(8, 6, generator=torch.Generator().manual_seed(6))
    with torch.no_grad():
        # the biases start at zero, so a purely linear embedding would be odd: embed(x) + embed(-x) == 0
        assert not torch.allclose(model.aux_embed(x) + model.aux_embed(-x), torch.zeros(8, 16), atol=1e-4)
        # ... and it would be additive: embed(a + b) == embed(a) + embed(b)
        a, b = x[:4], x[4:]
        assert not torch.allclose(model.aux_embed(a + b), model.aux_embed(a) + model.aux_embed(b), atol=1e-4)


def test_aux_forward_shapes_and_the_aux_reaches_actor_and_critic():
    model = _seeded(lambda: MARLActorCriticMasked(17, 17, 16, aux_dim=11)).eval()
    obs, mask = _inputs(5, 17, 17)
    aux = torch.randn(5, 11, generator=torch.Generator().manual_seed(3))
    with torch.no_grad():
        logits, value = model(obs, mask, aux)
        assert logits.shape == (5, 17 * 17) and value.shape == (5, 1)
        assert torch.isfinite(logits[mask]).all() and torch.isfinite(value).all()
        # masked cells stay masked
        assert torch.all(logits[~mask] == torch.finfo(logits.dtype).min)
        other_logits, other_value = model(obs, mask, aux + 1.0)
        no_mask_a, _ = model(obs, None, aux)
        no_mask_b, _ = model(obs, None, aux + 1.0)
    assert not torch.allclose(value, other_value)                          # critic pooling sees the aux vector
    assert not torch.allclose(no_mask_a, no_mask_b)                        # so do the actor logits
    # the embedding is broadcast over the map: for a fixed observation the change is not a per-row constant only
    spread = (no_mask_a - no_mask_b).reshape(5, -1).std(dim=1)
    assert (spread > 0).all()
    # aux rows only influence their own sample
    aux_mixed = aux.clone()
    aux_mixed[1:] += 2.0
    with torch.no_grad():
        mixed_logits, mixed_value = model(obs, mask, aux_mixed)
    assert torch.allclose(mixed_logits[0], logits[0], atol=1e-6) and torch.allclose(mixed_value[0], value[0], atol=1e-6)
    assert not torch.allclose(mixed_value[1:], value[1:])


def test_gradients_reach_the_aux_embedding():
    model = _seeded(lambda: MARLActorCriticMasked(9, 9, 16, aux_dim=6))
    obs, mask = _inputs(4, 9, 9)
    logits, value = model(obs, mask, torch.randn(4, 6))
    (logits[mask].sum() + value.sum()).backward()
    for name, p in model.aux_embed.named_parameters():
        assert p.grad is not None and torch.isfinite(p.grad).all(), name
    assert model.aux_embed[0].weight.grad.abs().sum() > 0 and model.aux_embed[2].weight.grad.abs().sum() > 0


@pytest.mark.parametrize("shape", [(17, 17), (33, 33), (21, 13), (30, 50), (9, 40)])
def test_any_input_size_works_for_a_model_built_for_one_size(shape):
    height, width = shape
    for aux_dim in (0, 7):
        model = _seeded(lambda: MARLActorCriticMasked(17, 17, 16, aux_dim=aux_dim)).eval()   # built for 17x17
        obs, mask = _inputs(2, height, width)
        args = (obs, mask, torch.zeros(2, 7)) if aux_dim else (obs, mask)
        with torch.no_grad():
            logits, value = model(*args)
        assert logits.shape == (2, height * width) and value.shape == (2, 1)
        assert torch.isfinite(value).all() and torch.isfinite(logits[mask]).all()


def test_stored_coordinate_grid_equals_the_grid_spanned_over_any_other_size():
    small = _seeded(lambda: MARLActorCriticMasked(9, 7, 16, aux_dim=3)).eval()      # input matches: stored grid
    other = MARLActorCriticMasked(17, 17, 16, aux_dim=3).eval()                     # same input: grid built on the fly
    other.load_state_dict(small.state_dict())
    obs, mask = _inputs(2, 7, 9)
    aux = torch.ones(2, 3)
    with torch.no_grad():
        a = small(obs, mask, aux)
        b = other(obs, mask, aux)
    assert torch.equal(a[0], b[0]) and torch.equal(a[1], b[1])
    assert small.encoder.coord.shape == (1, 2, 7, 9)


def test_all_masked_row_falls_back_to_the_first_cell_like_before():
    model = _seeded(lambda: MARLActorCriticMasked(9, 9, 16, aux_dim=3)).eval()
    obs, _ = _inputs(2, 9, 9)
    mask = torch.zeros(2, 81, dtype=torch.bool)
    mask[1, 40] = True
    with torch.no_grad():
        logits, _ = model(obs, mask, torch.zeros(2, 3))
    assert torch.argmax(logits[0]) == 0 and torch.argmax(logits[1]) == 40
    assert (logits[0, 1:] == torch.finfo(logits.dtype).min).all()
    float_mask = mask.float()
    with torch.no_grad():
        again, _ = model(obs, float_mask, torch.zeros(2, 3))
    assert torch.equal(again, logits)                                       # a float mask means "> 0"


# ---------------------------------------------------------------------------------------------------------------------
# error cases
# ---------------------------------------------------------------------------------------------------------------------
def test_aux_model_requires_a_correctly_shaped_aux():
    model = MARLActorCriticMasked(9, 9, 16, aux_dim=6)
    obs, mask = _inputs(3, 9, 9)
    with pytest.raises(ValueError, match="aux_dim=6"):
        model(obs, mask)
    with pytest.raises(ValueError, match="aux_dim=6"):
        model(obs, mask, None)
    for bad in (torch.zeros(3, 5), torch.zeros(3, 7), torch.zeros(2, 6), torch.zeros(6), torch.zeros(3, 6, 1), torch.zeros(1, 3, 6)):
        with pytest.raises(ValueError, match="aux must have shape"):
            model(obs, mask, bad)


def test_aux_free_model_rejects_an_aux_input():
    model = MARLActorCriticMasked(9, 9, 16)
    obs, mask = _inputs(3, 9, 9)
    with pytest.raises(ValueError, match="aux_dim=0"):
        model(obs, mask, torch.zeros(3, 6))


@pytest.mark.parametrize("bad", [-1, 2.5, True, "3", None])
def test_invalid_aux_dim_is_rejected(bad):
    with pytest.raises((ValueError, TypeError)):
        MARLActorCriticMasked(9, 9, 16, aux_dim=bad)


def test_bad_observation_or_mask_shapes_raise_value_error():
    model = MARLActorCriticMasked(9, 9, 16)
    with pytest.raises(ValueError, match=r"\[B, 5, H, W\]"):
        model(torch.zeros(2, 4, 9, 9))
    with pytest.raises(ValueError, match=r"\[B, 5, H, W\]"):
        model(torch.zeros(5, 9, 9))
    with pytest.raises(ValueError, match="valid_mask"):
        model(torch.zeros(2, 5, 9, 9), torch.ones(2, 80, dtype=torch.bool))


# ---------------------------------------------------------------------------------------------------------------------
# determinism
# ---------------------------------------------------------------------------------------------------------------------
def test_same_seed_same_parameters_and_repeatable_forward():
    a = _seeded(lambda: MARLActorCriticMasked(13, 13, 16, aux_dim=9), seed=77)
    b = _seeded(lambda: MARLActorCriticMasked(13, 13, 16, aux_dim=9), seed=77)
    c = _seeded(lambda: MARLActorCriticMasked(13, 13, 16, aux_dim=9), seed=78)
    assert all(torch.equal(p, q) for p, q in zip(a.state_dict().values(), b.state_dict().values()))
    assert not torch.equal(a.aux_embed[0].weight, c.aux_embed[0].weight)
    obs, mask = _inputs(4, 13, 13, seed=9)
    aux = torch.randn(4, 9, generator=torch.Generator().manual_seed(1))
    with torch.no_grad():
        l1, v1 = a(obs, mask, aux)
        l2, v2 = a(obs, mask, aux)
        l3, v3 = b(obs, mask, aux)
    assert torch.equal(l1, l2) and torch.equal(v1, v2) and torch.equal(l1, l3) and torch.equal(v1, v3)


def test_batched_forward_matches_single_sample_forward():
    model = _seeded(lambda: MARLActorCriticMasked(13, 13, 16, aux_dim=9)).eval()
    obs, mask = _inputs(3, 13, 13, seed=2)
    aux = torch.randn(3, 9, generator=torch.Generator().manual_seed(4))
    with torch.no_grad():
        logits, value = model(obs, mask, aux)
        for i in range(3):
            li, vi = model(obs[i:i + 1], mask[i:i + 1], aux[i:i + 1])
            assert torch.allclose(li[0], logits[i], atol=1e-5) and torch.allclose(vi[0], value[i], atol=1e-5)


def test_aux_accepts_numpy_and_matches_the_tensor_result():
    import numpy as np

    model = _seeded(lambda: MARLActorCriticMasked(9, 9, 16, aux_dim=4)).eval()
    obs, mask = _inputs(2, 9, 9)
    aux = np.random.default_rng(0).standard_normal((2, 4)).astype(np.float32)
    with torch.no_grad():
        from_np = model(obs, mask, aux)
        from_t = model(obs, mask, torch.from_numpy(aux))
    assert torch.equal(from_np[0], from_t[0]) and torch.equal(from_np[1], from_t[1])
