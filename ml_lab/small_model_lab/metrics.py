"""Candidate-level classification metrics with explicit ambiguous-case coverage."""
from __future__ import annotations

from collections import Counter, defaultdict

from .labels import ID_TO_LABEL, LABELS, LABEL_TO_ID


def encode_sample(sample: dict) -> list[int]:
    return [byte + 1 for byte in sample["text"].encode("utf-8")]


def calculate_metrics(samples: list[dict], predictions: list[int], confidences: list[float], threshold: float = 0.70) -> dict:
    matrix = Counter()
    by_class = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    correct = 0
    accepted_correct = 0
    accepted = 0
    confusion = Counter()
    for sample, predicted, confidence in zip(samples, predictions, confidences):
        actual = LABEL_TO_ID[sample["label"]]
        matrix[(actual, predicted)] += 1
        correct += int(actual == predicted)
        if confidence >= threshold and predicted != LABEL_TO_ID["unresolved"]:
            accepted += 1
            accepted_correct += int(actual == predicted)
        if actual == predicted:
            by_class[sample["label"]]["tp"] += 1
        else:
            by_class[ID_TO_LABEL[predicted]]["fp"] += 1
            by_class[sample["label"]]["fn"] += 1
        if ID_TO_LABEL[actual] in {"phone", "password", "platform_id"} and ID_TO_LABEL[predicted] in {"phone", "password", "platform_id"} and actual != predicted:
            confusion[f"{ID_TO_LABEL[actual]}_as_{ID_TO_LABEL[predicted]}"] += 1

    per_class = {}
    f1s = []
    for label in LABELS:
        counts = by_class[label]
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}
        if tp + fp + fn:
            f1s.append(f1)
    total = len(samples)
    return {
        "accuracy": round(correct / total, 4) if total else 0.0,
        "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
        "accepted_confidence_threshold": threshold,
        "accepted_coverage": round(accepted / total, 4) if total else 0.0,
        "accepted_accuracy": round(accepted_correct / accepted, 4) if accepted else 0.0,
        "per_class": per_class,
        "phone_password_id_confusions": dict(confusion),
        "confusion_matrix": {
            ID_TO_LABEL[actual] + "_as_" + ID_TO_LABEL[predicted]: count
            for (actual, predicted), count in matrix.items()
        },
    }
