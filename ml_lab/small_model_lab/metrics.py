"""Candidate-level metrics and UTF-8 byte encoding with target-span markers."""
from __future__ import annotations

from collections import Counter, defaultdict

from .labels import (
    BYTE_OFFSET, DEFAULT_CONFIDENCE_THRESHOLD, ID_TO_LABEL, LABELS,
    LABEL_TO_ID, MAX_SEQUENCE_BYTES, TARGET_CLOSE, TARGET_END_ID,
    TARGET_OPEN, TARGET_START_ID,
)


def _encode_bytes(text: str) -> list[int]:
    return [byte + BYTE_OFFSET for byte in text.encode("utf-8")]


def encode_marked_text(text: str, max_bytes: int = MAX_SEQUENCE_BYTES) -> list[int]:
    """Encode text while representing the candidate span using two special IDs.

    The full candidate is preserved. If context is too long, trim the far
    context around it rather than cutting its value.
    """
    start = text.find(TARGET_OPEN)
    end = text.find(TARGET_CLOSE, start + len(TARGET_OPEN)) if start >= 0 else -1
    if start < 0 or end < 0:
        return _encode_bytes(text[:max_bytes])

    prefix = text[:start].encode("utf-8")
    target = text[start + len(TARGET_OPEN):end].encode("utf-8")
    suffix = text[end + len(TARGET_CLOSE):].encode("utf-8")

    target_budget = max(0, max_bytes - 2)
    if len(target) > target_budget:
        target = target[:target_budget]
    context_budget = max(0, max_bytes - len(target) - 2)
    left_budget = context_budget // 2
    right_budget = context_budget - left_budget
    if len(prefix) > left_budget:
        prefix = prefix[-left_budget:] if left_budget else b""
    if len(suffix) > right_budget:
        suffix = suffix[:right_budget]

    return (
        [byte + BYTE_OFFSET for byte in prefix]
        + [TARGET_START_ID]
        + [byte + BYTE_OFFSET for byte in target]
        + [TARGET_END_ID]
        + [byte + BYTE_OFFSET for byte in suffix]
    )


def encode_sample(sample: dict) -> list[int]:
    return encode_marked_text(sample["text"])


def calculate_metrics(
    samples: list[dict],
    predictions: list[int],
    confidences: list[float],
    threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
) -> dict:
    matrix = Counter()
    by_class = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    by_language = defaultdict(lambda: {"total": 0, "correct": 0, "accepted": 0, "accepted_correct": 0})
    correct = accepted_correct = accepted = 0
    confusion = Counter()

    for sample, predicted, confidence in zip(samples, predictions, confidences):
        actual = LABEL_TO_ID[sample["label"]]
        actual_label = sample["label"]
        predicted_label = ID_TO_LABEL[predicted]
        language = sample.get("language", "unknown")
        matrix[(actual, predicted)] += 1
        is_correct = actual == predicted
        correct += int(is_correct)
        by_language[language]["total"] += 1
        by_language[language]["correct"] += int(is_correct)

        if confidence >= threshold and predicted_label != "unresolved":
            accepted += 1
            accepted_correct += int(is_correct)
            by_language[language]["accepted"] += 1
            by_language[language]["accepted_correct"] += int(is_correct)

        if is_correct:
            by_class[actual_label]["tp"] += 1
        else:
            by_class[predicted_label]["fp"] += 1
            by_class[actual_label]["fn"] += 1

        numeric_sensitive = {"phone", "password", "platform_id", "port", "ip_address", "other"}
        if actual_label in numeric_sensitive or predicted_label in numeric_sensitive:
            if actual_label != predicted_label:
                confusion[f"{actual_label}_as_{predicted_label}"] += 1

    per_class = {}
    f1s = []
    for label in LABELS:
        counts = by_class[label]
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            "precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn,
        }
        if tp + fp + fn:
            f1s.append(f1)

    language_metrics = {}
    for language, counts in by_language.items():
        language_metrics[language] = {
            "accuracy": round(counts["correct"] / counts["total"], 4) if counts["total"] else 0.0,
            "accepted_coverage": round(counts["accepted"] / counts["total"], 4) if counts["total"] else 0.0,
            "accepted_accuracy": round(counts["accepted_correct"] / counts["accepted"], 4) if counts["accepted"] else 0.0,
            "total": counts["total"],
        }

    total = len(samples)
    return {
        "accuracy": round(correct / total, 4) if total else 0.0,
        "macro_f1": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
        "accepted_confidence_threshold": threshold,
        "accepted_coverage": round(accepted / total, 4) if total else 0.0,
        "accepted_accuracy": round(accepted_correct / accepted, 4) if accepted else 0.0,
        "per_class": per_class,
        "by_language": language_metrics,
        "numeric_and_network_confusions": dict(confusion),
        "confusion_matrix": {
            ID_TO_LABEL[actual] + "_as_" + ID_TO_LABEL[predicted]: count
            for (actual, predicted), count in matrix.items()
        },
    }
