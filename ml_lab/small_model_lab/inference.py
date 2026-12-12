"""Reference confidence-gated local inference for the compact classifier."""
from __future__ import annotations

import torch

from .labels import (
    DEFAULT_CONFIDENCE_THRESHOLD, ID_TO_LABEL,
)
from .metrics import encode_marked_text


def encode_candidate(text: str) -> list[int]:
    """Encode a context string; mark the candidate with <VALUE>...</VALUE>."""
    return encode_marked_text(text)


def classify_candidate(
    model,
    text: str,
    device: str = "cpu",
    threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
) -> dict:
    ids = torch.tensor([encode_candidate(text)], dtype=torch.long, device=device)
    model.eval()
    with torch.no_grad():
        probabilities = torch.softmax(model(ids), dim=-1)[0]
    confidence, label_id = torch.max(probabilities, dim=-1)
    score = float(confidence.item())
    raw_label = ID_TO_LABEL[int(label_id.item())]
    accepted = score >= threshold and raw_label != "unresolved"
    return {
        "label": raw_label if accepted else "unresolved",
        "raw_prediction": raw_label,
        "confidence": score,
        "accepted": accepted,
        "threshold": threshold,
    }
