"""Train and export the compact synthetic-data-only field classifier."""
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
from .labels import LABELS, LABEL_TO_ID, SCHEMA_VERSION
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


def evaluate(model, samples, device) -> dict:
    predictions, confidences = predict_samples(model, samples, device)
    return calculate_metrics(samples, predictions, confidences)


def export_onnx(model, destination: Path) -> None:
    model.eval().cpu()
    dummy = torch.randint(1, 257, (2, 160), dtype=torch.long)
    torch.onnx.export(
        model, (dummy,), str(destination),
        input_names=["input_ids"], output_names=["logits"],
        dynamic_axes={"input_ids": {0: "batch", 1: "sequence"}, "logits": {0: "batch"}},
        opset_version=17, do_constant_folding=True, dynamo=False, external_data=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-count", type=int, default=4000)
    parser.add_argument("--validation-count", type=int, default=600)
    parser.add_argument("--test-count", type=int, default=900)
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--output", type=Path, default=Path("artifacts/model"))
    parser.add_argument("--skip-onnx", action="store_true", help="Skip ONNX only in local smoke tests")
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(max(1, min(2, torch.get_num_threads())))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    args.output.mkdir(parents=True, exist_ok=True)

    print(f"Device: {device}")
    train_samples = generate_samples(args.train_count, args.seed, "train")
    validation_samples = generate_samples(args.validation_count, args.seed + 1, "validation")
    test_samples = generate_samples(args.test_count, args.seed + 2, "challenge")
    write_jsonl(train_samples, args.output / "synthetic_train.jsonl")
    write_jsonl(validation_samples, args.output / "synthetic_validation.jsonl")
    write_jsonl(test_samples, args.output / "synthetic_test.jsonl")

    train_loader = DataLoader(
        CandidateDataset(train_samples), batch_size=args.batch_size,
        shuffle=True, collate_fn=collate_batch, num_workers=0,
    )
    model = ByteCNNClassifier(num_labels=len(LABELS)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0015, weight_decay=1e-4)
    counts = torch.bincount(
        torch.tensor([LABEL_TO_ID[item["label"]] for item in train_samples]),
        minlength=len(LABELS),
    ).float()
    class_weights = (counts.max() / counts.clamp_min(1)).sqrt().clamp(max=3.0).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)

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
            "validation": validation,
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
    test_metrics = evaluate(model, test_samples, device)

    checkpoint = {
        "schema_version": SCHEMA_VERSION,
        "labels": LABELS,
        "model_config": {"embedding_dim": 16, "channels": 24, "dilations": [1, 2, 4, 8, 16]},
        "state_dict": best_state,
    }
    checkpoint_path = args.output / "small_extractor.pt"
    torch.save(checkpoint, checkpoint_path)
    checkpoint_size = checkpoint_path.stat().st_size

    onnx_size, onnx_max_abs_error = None, None
    size_limit = 20 * 1024 * 1024
    if not args.skip_onnx:
        onnx_path = args.output / "small_extractor.onnx"
        export_onnx(model, onnx_path)
        onnx_size = onnx_path.stat().st_size
        if onnx_size > size_limit or checkpoint_size > size_limit:
            raise RuntimeError("Model export exceeded the approved 20 MiB file limit")
        import onnx
        import onnxruntime as ort
        graph = onnx.load(str(onnx_path))
        onnx.checker.check_model(graph)
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        probe = torch.tensor([encode_sample(test_samples[0])], dtype=torch.long)
        with torch.no_grad():
            reference = model.cpu()(probe).numpy()
        actual = session.run(["logits"], {"input_ids": probe.numpy()})[0]
        onnx_max_abs_error = float(np.max(np.abs(reference - actual)))
        if not np.allclose(reference, actual, rtol=1e-3, atol=1e-4):
            raise RuntimeError(f"ONNX Runtime parity check failed; max abs error={onnx_max_abs_error}")

    metrics = {
        "schema_version": SCHEMA_VERSION,
        "model": "ByteCNNClassifier",
        "description": "Compact byte-level field classifier trained only on synthetic marked-candidate examples.",
        "labels": LABELS,
        "parameters": parameter_count(model),
        "checkpoint_size_bytes": checkpoint_size,
        "checkpoint_size_mib": round(checkpoint_size / (1024 * 1024), 4),
        "onnx_size_bytes": onnx_size,
        "onnx_size_mib": round(onnx_size / (1024 * 1024), 4) if onnx_size is not None else None,
        "limit_bytes": size_limit,
        "training_examples": len(train_samples),
        "validation_examples": len(validation_samples),
        "test_examples": len(test_samples),
        "best_validation_macro_f1": best_macro_f1,
        "test": test_metrics,
        "onnx_runtime_max_abs_error": onnx_max_abs_error,
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "device": str(device),
        "history": history,
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.output / "labels.json").write_text(
        json.dumps({"schema_version": SCHEMA_VERSION, "labels": LABELS}, indent=2), encoding="utf-8"
    )

    size_desc = f"{onnx_size:,} bytes ({onnx_size / (1024 * 1024):.3f} MiB)" if onnx_size is not None else "not exported in smoke-test mode"
    card = f"""# Compact Field Classifier — Experimental Model Card

- Architecture: byte-level dilated gated CNN candidate classifier.
- Parameters: {metrics['parameters']:,}
- PyTorch checkpoint size: {checkpoint_size:,} bytes ({checkpoint_size / (1024 * 1024):.3f} MiB).
- ONNX model size: {size_desc}.
- Approved model-file limit: 20 MiB.
- Training data: synthetic only; no user-provided files or credentials.
- Test accuracy: {test_metrics['accuracy']:.4f}.
- Test macro-F1: {test_metrics['macro_f1']:.4f}.
- Test accepted coverage at 0.70 confidence: {test_metrics['accepted_coverage']:.4f}.
- Test accuracy among accepted predictions: {test_metrics['accepted_accuracy']:.4f}.

This is a domain-specific experimental classifier, not a general-purpose language model. The caller must preserve the complete original text and send low-confidence predictions to review rather than force a field assignment. Metrics apply only to the synthetic test distribution and do not establish production accuracy on arbitrary user files.
"""
    (args.output / "MODEL_CARD.md").write_text(card, encoding="utf-8")
    print("FINAL_METRICS=" + json.dumps({
        "parameters": metrics["parameters"],
        "checkpoint_size_bytes": checkpoint_size,
        "onnx_size_bytes": onnx_size,
        "test_accuracy": test_metrics["accuracy"],
        "test_macro_f1": test_metrics["macro_f1"],
        "accepted_coverage": test_metrics["accepted_coverage"],
        "accepted_accuracy": test_metrics["accepted_accuracy"],
        "phone_password_id_confusions": test_metrics["phone_password_id_confusions"],
        "elapsed_seconds": metrics["elapsed_seconds"],
    }))


if __name__ == "__main__":
    main()
