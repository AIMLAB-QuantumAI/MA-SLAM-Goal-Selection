from typing import Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F


class ResidualBlock(nn.Module):
    def __init__(self, channels: int, dilation: int = 1):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=dilation, dilation=dilation)
        self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
        self.norm1 = nn.GroupNorm(num_groups=8, num_channels=channels)
        self.norm2 = nn.GroupNorm(num_groups=8, num_channels=channels)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = x
        x = F.relu(self.norm1(self.conv1(x)))
        x = self.norm2(self.conv2(x))
        return F.relu(x + residual)


class SpatialMapEncoder(nn.Module):
    """Fully convolutional map encoder.

    The environment observation remains 5 channels. Two normalized coordinate
    channels are appended inside the model to improve spatial action localization.
    """

    def __init__(self, map_width: int = 50, map_height: int = 30, hidden_dim: int = 96, use_coordconv: bool = True):
        super().__init__()
        self.map_width = int(map_width)
        self.map_height = int(map_height)
        self.hidden_dim = int(hidden_dim)
        self.use_coordconv = bool(use_coordconv)
        in_channels = 5 + (2 if self.use_coordconv else 0)

        self.stem = nn.Sequential(
            nn.Conv2d(in_channels, hidden_dim, kernel_size=3, padding=1),
            nn.GroupNorm(num_groups=8, num_channels=hidden_dim),
            nn.ReLU(inplace=True),
        )
        self.blocks = nn.Sequential(
            ResidualBlock(hidden_dim, dilation=1),
            ResidualBlock(hidden_dim, dilation=2),
            ResidualBlock(hidden_dim, dilation=4),
            ResidualBlock(hidden_dim, dilation=1),
        )

        yy = torch.linspace(-1.0, 1.0, steps=map_height).view(1, 1, map_height, 1).expand(1, 1, map_height, map_width)
        xx = torch.linspace(-1.0, 1.0, steps=map_width).view(1, 1, 1, map_width).expand(1, 1, map_height, map_width)
        self.register_buffer("coord", torch.cat([xx, yy], dim=1), persistent=False)

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        if self.use_coordconv:
            if obs.shape[-2:] == (self.map_height, self.map_width):
                coord = self.coord.to(device=obs.device, dtype=obs.dtype).expand(obs.shape[0], -1, -1, -1)
            else:
                # any other input size (a local window, a crop): the grid is spanned over the actual extent
                height, width = obs.shape[-2:]
                yy = torch.linspace(-1.0, 1.0, steps=height, device=obs.device, dtype=obs.dtype)
                xx = torch.linspace(-1.0, 1.0, steps=width, device=obs.device, dtype=obs.dtype)
                yy = yy.view(1, 1, height, 1).expand(obs.shape[0], 1, height, width)
                xx = xx.view(1, 1, 1, width).expand(obs.shape[0], 1, height, width)
                coord = torch.cat([xx, yy], dim=1)
            obs = torch.cat([obs, coord], dim=1)
        return self.blocks(self.stem(obs))


class MARLActorCriticMasked(nn.Module):
    """Shared-parameter IPPO actor-critic with spatial logits.

    Input:  [B, 5, H, W] and optionally an auxiliary vector [B, aux_dim]
    Output: logits [B, H*W], value [B, 1]

    The network is fully convolutional, so ``(H, W)`` may differ from ``(map_height, map_width)`` (local windows of any
    size); those two only size the coordinate channels. With ``aux_dim == 0`` the parameters (names, shapes, order and the
    random stream of their initialisation) are exactly those of the model that had no auxiliary input. With ``aux_dim > 0``
    an MLP embeds the vector to ``hidden_dim`` channels and adds it to every cell of the encoder feature map, so it reaches
    the actor logits and the critic pooling alike.
    """

    def __init__(self, map_width: int = 50, map_height: int = 30, hidden_dim: int = 96, aux_dim: int = 0):
        super().__init__()
        if isinstance(aux_dim, bool) or int(aux_dim) != aux_dim or int(aux_dim) < 0:
            raise ValueError(f"aux_dim must be a non-negative integer, got {aux_dim!r}")
        self.map_width = int(map_width)
        self.map_height = int(map_height)
        self.aux_dim = int(aux_dim)
        self.num_actions = self.map_width * self.map_height
        self.encoder = SpatialMapEncoder(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim)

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
        self._init_weights()

        # Built and initialised after everything else: creating a layer draws from the random stream, so this keeps every
        # shared parameter at the value it has for the same seed in a model without aux input.
        self.aux_embed = None
        if self.aux_dim > 0:
            self.aux_embed = nn.Sequential(
                nn.Linear(self.aux_dim, hidden_dim),
                nn.ReLU(inplace=True),
                nn.Linear(hidden_dim, hidden_dim),
            )
            first, last = self.aux_embed[0], self.aux_embed[-1]
            nn.init.orthogonal_(first.weight, gain=nn.init.calculate_gain("relu"))
            nn.init.zeros_(first.bias)
            # the embedding is added to features that are already O(1), so its last layer is not scaled up
            nn.init.orthogonal_(last.weight, gain=1.0)
            nn.init.zeros_(last.bias)

    def _init_weights(self) -> None:
        for module in self.modules():
            if isinstance(module, (nn.Conv2d, nn.Linear)):
                nn.init.orthogonal_(module.weight, gain=nn.init.calculate_gain("relu"))
                if module.bias is not None:
                    nn.init.zeros_(module.bias)
        final_actor = self.actor_head[-1]
        if isinstance(final_actor, nn.Conv2d):
            nn.init.orthogonal_(final_actor.weight, gain=0.01)
            nn.init.zeros_(final_actor.bias)
        final_value = self.critic_head[-1]
        if isinstance(final_value, nn.Linear):
            nn.init.orthogonal_(final_value.weight, gain=1.0)
            nn.init.zeros_(final_value.bias)

    def forward(
        self,
        obs_tensor: torch.Tensor,
        valid_mask: Optional[torch.Tensor] = None,
        aux: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        if obs_tensor.ndim != 4 or obs_tensor.shape[1] != 5:
            raise ValueError(f"obs must have shape [B, 5, H, W], got {tuple(obs_tensor.shape)}")
        batch = obs_tensor.shape[0]
        if self.aux_dim > 0:
            if aux is None:
                raise ValueError(f"this model was built with aux_dim={self.aux_dim} and needs the aux input")
            aux = torch.as_tensor(aux, dtype=obs_tensor.dtype, device=obs_tensor.device)
            if aux.shape != (batch, self.aux_dim):
                raise ValueError(f"aux must have shape [{batch}, {self.aux_dim}], got {tuple(aux.shape)}")
        elif aux is not None:
            raise ValueError("this model was built with aux_dim=0 and takes no aux input; construct it with aux_dim > 0")
        features = self.encoder(obs_tensor)
        if self.aux_dim > 0:
            features = features + self.aux_embed(aux)[:, :, None, None]
        logits_2d = self.actor_head(features).squeeze(1)
        logits = logits_2d.reshape(batch, -1)

        if valid_mask is not None:
            if valid_mask.dtype != torch.bool:
                valid_mask = valid_mask > 0
            if valid_mask.shape != logits.shape:
                raise ValueError(f"valid_mask must have shape {tuple(logits.shape)}, got {tuple(valid_mask.shape)}")
            no_valid = ~valid_mask.any(dim=1)
            if no_valid.any():
                valid_mask = valid_mask.clone()
                valid_mask[no_valid, 0] = True
            logits = logits.masked_fill(~valid_mask, torch.finfo(logits.dtype).min)

        avg_pool = F.adaptive_avg_pool2d(features, output_size=1).flatten(1)
        max_pool = F.adaptive_max_pool2d(features, output_size=1).flatten(1)
        value = self.critic_head(torch.cat([avg_pool, max_pool], dim=1))
        return logits, value
