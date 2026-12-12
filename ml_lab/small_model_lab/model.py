"""Small byte-level CNN with separate target-span and record-context pooling."""
from __future__ import annotations

import torch
from torch import nn

from .labels import TARGET_END_ID, TARGET_START_ID, VOCAB_SIZE


class GatedResidualBlock(nn.Module):
    def __init__(self, channels: int, dilation: int, dropout: float = 0.08) -> None:
        super().__init__()
        self.norm = nn.LayerNorm(channels)
        self.conv = nn.Conv1d(
            channels, channels * 2, kernel_size=3,
            padding=dilation, dilation=dilation,
        )
        self.dropout = nn.Dropout(dropout)

    def forward(self, values: torch.Tensor) -> torch.Tensor:
        normalized = self.norm(values).transpose(1, 2)
        gates = self.conv(normalized).transpose(1, 2)
        left, right = gates.chunk(2, dim=-1)
        update = torch.tanh(left) * torch.sigmoid(right)
        return values + self.dropout(update)


class ByteCNNClassifier(nn.Module):
    """Classify a marked candidate using its own bytes and full record context.

    Input IDs reserve 257 and 258 for the beginning/end of the target value.
    This lets the model pool candidate bytes separately from neighboring fields.
    """

    def __init__(
        self,
        num_labels: int,
        embedding_dim: int = 24,
        channels: int = 32,
        dilations: tuple[int, ...] = (1, 2, 4, 8, 16, 32),
    ) -> None:
        super().__init__()
        self.embedding = nn.Embedding(VOCAB_SIZE, embedding_dim, padding_idx=0)
        self.project = nn.Linear(embedding_dim, channels)
        self.blocks = nn.ModuleList(
            GatedResidualBlock(channels, dilation) for dilation in dilations
        )
        self.classifier = nn.Sequential(
            nn.Linear(channels * 4, 96),
            nn.GELU(),
            nn.Dropout(0.12),
            nn.Linear(96, 64),
            nn.GELU(),
            nn.Linear(64, num_labels),
        )

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        valid = input_ids.ne(0)
        start_candidates = input_ids.eq(TARGET_START_ID)
        end_candidates = input_ids.eq(TARGET_END_ID)
        has_target = start_candidates.any(dim=1) & end_candidates.any(dim=1)

        # Cumulative markers keep this mask fully dynamic in ONNX export.
        # A Python-derived arange(sequence_length) can be frozen to the probe
        # length by the legacy exporter, breaking variable-length inference.
        started = start_candidates.to(torch.int64).cumsum(dim=1).gt(0)
        ended = end_candidates.to(torch.int64).cumsum(dim=1).gt(0)
        target_mask = (
            started & ~ended & valid
            & ~start_candidates & ~end_candidates
            & has_target.unsqueeze(1)
        )
        context_mask = valid & ~target_mask & ~start_candidates & ~end_candidates

        values = self.project(self.embedding(input_ids))
        for block in self.blocks:
            values = block(values)

        target_float = target_mask.unsqueeze(-1).to(values.dtype)
        context_float = context_mask.unsqueeze(-1).to(values.dtype)

        target_max = values.masked_fill(~target_mask.unsqueeze(-1), -1.0e4).amax(dim=1)
        target_mean = (values * target_float).sum(dim=1) / target_float.sum(dim=1).clamp_min(1.0)
        context_max = values.masked_fill(~context_mask.unsqueeze(-1), -1.0e4).amax(dim=1)
        context_mean = (values * context_float).sum(dim=1) / context_float.sum(dim=1).clamp_min(1.0)

        # For malformed input with no markers, use a neutral zero context rather
        # than an all -1e4 max vector.
        context_has_tokens = context_mask.any(dim=1, keepdim=True)
        target_has_tokens = target_mask.any(dim=1, keepdim=True)
        context_max = torch.where(context_has_tokens, context_max, torch.zeros_like(context_max))
        target_max = torch.where(target_has_tokens, target_max, torch.zeros_like(target_max))

        features = torch.cat([target_max, target_mean, context_max, context_mean], dim=-1)
        return self.classifier(features)


def parameter_count(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters())
