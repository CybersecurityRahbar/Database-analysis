"""Small byte-level dilated CNN for candidate-level semantic classification."""
from __future__ import annotations

import torch
from torch import nn

from .labels import VOCAB_SIZE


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
    """Classify one marked candidate using its field label and record context.

    The structural parser marks the target value with literal <VALUE> and
    </VALUE> tokens. The model predicts one semantic class for that candidate.
    """

    def __init__(
        self,
        num_labels: int,
        embedding_dim: int = 16,
        channels: int = 24,
        dilations: tuple[int, ...] = (1, 2, 4, 8, 16),
    ) -> None:
        super().__init__()
        self.embedding = nn.Embedding(VOCAB_SIZE, embedding_dim, padding_idx=0)
        self.project = nn.Linear(embedding_dim, channels)
        self.blocks = nn.ModuleList(
            GatedResidualBlock(channels, dilation) for dilation in dilations
        )
        self.classifier = nn.Sequential(
            nn.Linear(channels * 2, 48),
            nn.ReLU(),
            nn.Dropout(0.10),
            nn.Linear(48, num_labels),
        )

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        mask = input_ids.ne(0).unsqueeze(-1)
        values = self.project(self.embedding(input_ids))
        for block in self.blocks:
            values = block(values)
        masked = values.masked_fill(~mask, -1.0e4)
        max_pool = masked.amax(dim=1)
        mask_float = mask.to(values.dtype)
        mean_pool = (values * mask_float).sum(dim=1) / mask_float.sum(dim=1).clamp_min(1.0)
        return self.classifier(torch.cat([max_pool, mean_pool], dim=-1))


def parameter_count(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters())
