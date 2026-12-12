"""Train, calibrate, evaluate, and export the compact multilingual classifier."""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

from .generate_data import generate_samples, write_jsonl
from .labels import (
    DEFAULT_CONFIDENCE_THRESHOLD, LABELS, LABEL_TO_ID, SCHEMA_VERSION,
)
from .metrics import calculate_metrics, encode_sample
from .model import ByteCNNClassifier, parameter_count


class CandidateDataset(Dataset):
    def __init__(self, samples: list[dict]) -> None:
        self.samples = samples
        self.encoded = [encode_sample(sample) for sample in samples]

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int):
        return torch.tensor(self.encoded[index], dtype=torch.long), LABEL_TO_ID[self.samples[index]["label"]]


def collate_batch(items):
    max_length = max(len(ids) for ids, _ in items)
    input_ids = torch.zeros((len(items), max_length), dtype=torch.long)
    targets = torch.tensor([label for _, label in items], dtype=torch.long)
    for row, (ids, _) in enumerate(items):
        input_ids[row, :len(ids)] = ids
    return input_ids, targets


def encode_text_batch(texts: list[str]) -> torch.Tensor:
    from .metrics import encode_marked_text
    rows = [encode_marked_text(text) for text in texts]
    max_length = max(len(row) for row in rows)
    return torch.tensor(
        [row + [0] * (max_length - len(row)) for row in rows],
        dtype=torch.long,
    )


def predict_samples(model, samples, device, batch_size=128):
    dataset = CandidateDataset(samples)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, collate_fn=collate_batch)
    predictions, confidences = [], []
    model.eval()
    with torch.no_grad():
        for input_ids, _ in loader:
            probabilities = torch.softmax(model(input_ids.to(device)), dim=-1).cpu()
            confidence, labels = probabilities.max(dim=-1)
            predictions.extend(labels.tolist())
            confidences.extend(confidence.tolist())
    return predictions, confidences


def evaluate(model, samples, device, threshold=DEFAULT_CONFIDENCE_THRESHOLD) -> dict:
    predictions, confidences = predict_samples(model, samples, device)
    return calculate_metrics(samples, predictions, confidences, threshold)


def choose_confidence_threshold(model, known_validation, ood_validation, device) -> tuple[float, dict]:
    calibration = known_validation + ood_validation
    predictions, confidences = predict_samples(model, calibration, device)
    best_threshold = 0.95
    best_coverage = -1.0
    best_metrics = None
    # Prefer a high accepted precision. Low-confidence/unknown cases go to review.
    for threshold in [round(value, 2) for value in np.arange(0.55, 0.991, 0.01)]:
        metrics = calculate_metrics(calibration, predictions, confidences, threshold)
        if metrics["accepted_coverage"] > best_coverage and metrics["accepted_accuracy"] >= 0.995:
            best_threshold = threshold
            best_coverage = metrics["accepted_coverage"]
            best_metrics = metrics
    if best_metrics is None:
        best_threshold = 0.99
        best_metrics = calculate_metrics(calibration, predictions, confidences, best_threshold)
    return best_threshold, best_metrics


def export_onnx(model, destination: Path) -> None:
    model.eval().cpu()
    dummy = encode_text_batch([
        'Number: <VALUE>+99912345678</VALUE> | Passwords: 12345678',
        'Admin panel: <VALUE>https://admin.example.invalid/wp-admin</VALUE>',
    ])
    if dummy.shape[1] < 4:
        raise RuntimeError("Invalid ONNX export probe")
    torch.onnx.export(
        model, (dummy,), str(destination),
        input_names=["input_ids"], output_names=["logits"],
        dynamic_axes={"input_ids": {0: "batch", 1: "sequence"}, "logits": {0: "batch"}},
        opset_version=17, do_constant_folding=True, dynamo=False, external_data=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-count", type=int, default=24000)
    parser.add_argument("--validation-count", type=int, default=3400)
    parser.add_argument("--test-count", type=int, default=5100)
    parser.add_argument("--ood-count", type=int, default=5100)
    parser.add_argument("--ood-validation-count", type=int, default=1700)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--output", type=Path, default=Path("artifacts/model"))
    parser.add_argument("--skip-onnx", action="store_true", help="Skip ONNX only in local smoke tests")
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    args.output.mkdir(parents=True, exist_ok=True)

    print(f"Device: {device}")
    train_samples = generate_samples(args.train_count, args.seed, "train")
    validation_samples = generate_samples(args.validation_count, args.seed + 1, "validation")
    validation_ood = generate_samples(args.ood_validation_count, args.seed + 2, "ood_validation")
    test_samples = generate_samples(args.test_count, args.seed + 3, "test")
    ood_samples = generate_samples(args.ood_count, args.seed + 4, "ood")

    datasets = {
        "synthetic_train.jsonl": train_samples,
        "synthetic_validation.jsonl": validation_samples,
        "synthetic_validation_ood.jsonl": validation_ood,
        "synthetic_test_known_layouts.jsonl": test_samples,
        "synthetic_test_unseen_aliases.jsonl": ood_samples,
    }
    for filename, samples in datasets.items():
        write_jsonl(samples, args.output / filename)

    train_loader = DataLoader(
        CandidateDataset(train_samples), batch_size=args.batch_size,
        shuffle=True, collate_fn=collate_batch, num_workers=0,
    )
    model = ByteCNNClassifier(num_labels=len(LABELS)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0012, weight_decay=2e-4)
    counts = torch.bincount(
        torch.tensor([LABEL_TO_ID[item["label"]] for item in train_samples]),
        minlength=len(LABELS),
    ).float()
    class_weights = (counts.mean() / counts.clamp_min(1)).sqrt().clamp(0.70, 1.50).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=0.015)

    best_macro_f1, best_state, history = -1.0, None, []
    started = time.perf_counter()
    for epoch in range(1, args.epochs + 1):
        model.train()
        loss_total = correct = seen = 0
        for input_ids, targets in train_loader:
            input_ids, targets = input_ids.to(device), targets.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(input_ids)
            loss = criterion(logits, targets)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            loss_total += float(loss.item())
            correct += int((logits.argmax(dim=-1) == targets).sum().item())
            seen += int(targets.numel())

        validation = evaluate(model, validation_samples, device)
        row = {
            "epoch": epoch,
            "train_loss": round(loss_total / max(1, len(train_loader)), 5),
            "train_accuracy": round(correct / max(1, seen), 4),
            "validation_accuracy": validation["accuracy"],
            "validation_macro_f1": validation["macro_f1"],
        }
        history.append(row)
        print(json.dumps(row, ensure_ascii=False))
        if validation["macro_f1"] > best_macro_f1:
            best_macro_f1 = validation["macro_f1"]
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}

    if best_state is None:
        raise RuntimeError("Training did not produce a model checkpoint")
    model.load_state_dict(best_state)
    model.to(device)

    threshold, calibration_metrics = choose_confidence_threshold(
        model, validation_samples, validation_ood, device
    )
    known_test_metrics = evaluate(model, test_samples, device, threshold)
    ood_test_metrics = evaluate(model, ood_samples, device, threshold)

    checkpoint = {
        "schema_version": SCHEMA_VERSION,
        "labels": LABELS,
        "model_config": {
            "embedding_dim": 24,
            "channels": 32,
            "dilations": [1, 2, 4, 8, 16, 32],
            "vocab_size": 259,
            "target_start_id": 257,
            "target_end_id": 258,
        },
        "confidence_threshold": threshold,
        "state_dict": best_state,
    }
    checkpoint_path = args.output / "small_extractor.pt"
    torch.save(checkpoint, checkpoint_path)
    checkpoint_size = checkpoint_path.stat().st_size

    onnx_size, onnx_max_abs_error, onnx_parity = None, None, None
    size_limit = 20 * 1024 * 1024
    if not args.skip_onnx:
        onnx_path = args.output / "small_extractor.onnx"
        export_onnx(model, onnx_path)
        onnx_size = onnx_path.stat().st_size
        if onnx_size > size_limit or checkpoint_size > size_limit:
            raise RuntimeError("Model export exceeded the approved 20 MiB limit")
        import onnx
        import onnxruntime as ort
        graph = onnx.load(str(onnx_path))
        onnx.checker.check_model(graph)
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        probe = encode_text_batch([
            "Number: <VALUE>+99912345678</VALUE> | Passwords: 12345678",
            "Admin panel: <VALUE>https://admin.example.invalid/wp-admin</VALUE>",
        ])
        with torch.no_grad():
            reference = model.cpu()(probe).numpy()
        actual = session.run(["logits"], {"input_ids": probe.numpy()})[0]
        onnx_max_abs_error = float(np.max(np.abs(reference - actual)))
        onnx_parity = bool(np.allclose(reference, actual, rtol=1e-3, atol=1e-4))
        if not onnx_parity:
            raise RuntimeError(f"ONNX Runtime parity check failed; max abs error={onnx_max_abs_error}")

    elapsed = time.perf_counter() - started
    metrics = {
        "schema_version": SCHEMA_VERSION,
        "model": "ByteCNNClassifier",
        "description": "Byte-level target-span/context classifier trained only on synthetic data.",
        "labels": LABELS,
        "parameters": parameter_count(model),
        "checkpoint_size_bytes": checkpoint_size,
        "checkpoint_size_mib": round(checkpoint_size / (1024 * 1024), 4),
        "onnx_size_bytes": onnx_size,
        "onnx_size_mib": round(onnx_size / (1024 * 1024), 4) if onnx_size is not None else None,
        "limit_bytes": size_limit,
        "training_examples": len(train_samples),
        "validation_examples": len(validation_samples),
        "ood_validation_examples": len(validation_ood),
        "known_layout_test_examples": len(test_samples),
        "unseen_alias_test_examples": len(ood_samples),
        "best_validation_macro_f1": best_macro_f1,
        "confidence_threshold": threshold,
        "calibration": calibration_metrics,
        "known_layout_test": known_test_metrics,
        "unseen_alias_test": ood_test_metrics,
        "onnx_runtime_max_abs_error": onnx_max_abs_error,
        "onnx_parity_passed": onnx_parity,
        "elapsed_seconds": round(elapsed, 2),
        "device": str(device),
        "language_distribution": {
            "train": {lang: sum(item["language"] == lang for item in train_samples) for lang in ["en", "ru", "ar"]},
            "validation": {lang: sum(item["language"] == lang for item in validation_samples) for lang in ["en", "ru", "ar"]},
            "known_test": {lang: sum(item["language"] == lang for item in test_samples) for lang in ["en", "ru", "ar"]},
            "ood_test": {lang: sum(item["language"] == lang for item in ood_samples) for lang in ["en", "ru", "ar"]},
        },
        "history": history,
    }
    (args.output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (args.output / "labels.json").write_text(
        json.dumps({
            "schema_version": SCHEMA_VERSION,
            "labels": LABELS,
            "confidence_threshold": threshold,
            "target_start_id": 257,
            "target_end_id": 258,
        }, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    def size_desc(size):
        return f"{size:,} bytes ({size / (1024 * 1024):.3f} MiB)" if size is not None else "not exported"

    card = f"""# Compact Multilingual Field Classifier — Experimental Model Card

- Architecture: byte-level gated CNN with separate target-value and surrounding-context pooling.
- Parameters: {metrics['parameters']:,}
- PyTorch checkpoint: {size_desc(checkpoint_size)}
- ONNX model: {size_desc(onnx_size)}
- Approved per-file limit: 20 MiB
- Training: {len(train_samples):,} synthetic samples; language target distribution English 70%, Russian 22%, Arabic 8%.
- Candidate classes: {", ".join(LABELS)}
- Calibrated confidence threshold: {threshold:.2f}
- Known-layout test accuracy / macro-F1: {known_test_metrics['accuracy']:.4f} / {known_test_metrics['macro_f1']:.4f}
- Known-layout accepted coverage / accuracy: {known_test_metrics['accepted_coverage']:.4f} / {known_test_metrics['accepted_accuracy']:.4f}
- Unseen-alias OOD accuracy / macro-F1: {ood_test_metrics['accuracy']:.4f} / {ood_test_metrics['macro_f1']:.4f}
- Unseen-alias accepted coverage / accuracy: {ood_test_metrics['accepted_coverage']:.4f} / {ood_test_metrics['accepted_accuracy']:.4f}
- ONNX parity: {onnx_parity}; maximum absolute error: {onnx_max_abs_error}

The OOD evaluation uses aliases intentionally excluded from training. Results apply only to the synthetic distributions in this artifact. They do not establish performance on arbitrary user files. The model classifies a candidate already bounded by the structural parser; it does not autonomously extract all values from raw documents. Low-confidence or unknown predictions must remain unresolved, and the caller must preserve all raw input values.
"""
    (args.output / "MODEL_CARD.md").write_text(card, encoding="utf-8")
    print("FINAL_METRICS=" + json.dumps({
        "parameters": metrics["parameters"],
        "checkpoint_size_bytes": checkpoint_size,
        "onnx_size_bytes": onnx_size,
        "confidence_threshold": threshold,
        "known_test_accuracy": known_test_metrics["accuracy"],
        "known_test_macro_f1": known_test_metrics["macro_f1"],
        "known_test_accepted_coverage": known_test_metrics["accepted_coverage"],
        "known_test_accepted_accuracy": known_test_metrics["accepted_accuracy"],
        "ood_test_accuracy": ood_test_metrics["accuracy"],
        "ood_test_macro_f1": ood_test_metrics["macro_f1"],
        "ood_test_accepted_coverage": ood_test_metrics["accepted_coverage"],
        "ood_test_accepted_accuracy": ood_test_metrics["accepted_accuracy"],
        "known_numeric_network_confusions": known_test_metrics["numeric_and_network_confusions"],
        "ood_numeric_network_confusions": ood_test_metrics["numeric_and_network_confusions"],
        "elapsed_seconds": metrics["elapsed_seconds"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
