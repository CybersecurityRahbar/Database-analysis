"""Reference UTF-8 preprocessing and confidence-gated candidate inference."""
from __future__ import annotations

import torch

from .labels import ID_TO_LABEL, LABEL_TO_ID


def encode_candidate(text: str) -> list[int]:
    """UTF-8 bytes mapped to integer IDs 1..256; 0 remains padding."""
    return [byte + 1 for byte in text.encode("utf-8")]


def classify_candidate(model, text: str, device: str = "cpu", threshold: float = 0.70) -> dict:
    ids = torch.tensor([encode_candidate(text)], dtype=torch.long, device=device)
    model.eval()
    with torch.no_grad():
        probabilities = torch.softmax(model(ids), dim=-1)[0]
    confidence, label_id = torch.max(probabilities, dim=-1)
    score = float(confidence.item())
    label = ID_TO_LABEL[int(label_id.item())]
    accepted = score >= threshold and label != "unresolved"
    return {
        "label": label if accepted else "unresolved",
        "raw_prediction": label,
        "confidence": score,
        "accepted": accepted,
    }
