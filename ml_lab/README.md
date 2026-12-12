# Compact Semantic Extraction Lab

This is the first reproducible training lab for the Database Analysis project. **Training runs in GitHub Actions on the repository; it does not run on the user's phone or require the user's computer.** The phone will only run inference after a trained model has passed the quality gate and been integrated in a later step.

## What is being trained?

A small, byte-level, dilated gated-CNN candidate classifier. It is not a chat model and it does not generate text. The structural reader identifies a candidate value and surrounds it with the explicit markers `<VALUE>` and `</VALUE>` in its field context (for example `Number: <VALUE>+999 12345678</VALUE>`). The model uses the key label, candidate value, and neighboring fields to classify that candidate.

Supported tags in this experimental version:

- `display_name`, `account_name`, `username`
- `phone`, `email`, `password`
- `platform_id`, `url`, `platform`
- `other` for known auxiliary fields such as department/document codes
- `unresolved` for ambiguous or unknown labels

The `unresolved` class is intentional: unknown or ambiguous content must not be forced into a username, password, phone, or ID. The original text remains in the dataset and must always be preserved by the caller.

## Data privacy

The lab generates all training, validation, and test examples synthetically. It does not read production TXT/CSV/XLSX files, user databases, passwords, or personal information. Email addresses use the reserved `.invalid` domain and phone-like examples use fictitious calling code `+999`.

## Run in GitHub Actions

1. Open the repository's **Actions** tab.
2. Select **Small Model Training Lab**.
3. Choose **Run workflow** on `main`.
4. Wait for the workflow to finish, then download the `database-analysis-small-model-lab` artifact.

The artifact contains the trained checkpoint, ONNX model, label schema, generated synthetic sets, metrics, and model card. The first run is an experimental baseline; it does not automatically modify the Android APK or commit binary weights into the repository.

A push to `main` that changes `ml_lab/**` or the training workflow also starts the lab automatically.

## Run locally (optional)

Python 3.11 is recommended. From the repository root:

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1
python -m pip install -r ml_lab/requirements.txt
python -m unittest discover -s ml_lab -p 'tests.py' -v
python -m ml_lab.small_model_lab.train --output artifacts/model
```

## Model size gate

The workflow checks both the exported ONNX model and the training checkpoint against a strict 20 MiB per-file limit. The deployment candidate is the ONNX file; the PyTorch checkpoint is retained for reproducibility. The model's weight file is not the same as the Android inference runtime; a later Android integration must separately measure the added APK/AAB size and choose a suitably small runtime build. No runtime dependency is added to the current app in this lab stage.

## Evaluation

The primary metrics are candidate-level accuracy and macro-F1, with per-class precision/recall/F1 and a confidence-gated coverage/accuracy report. Metrics also report phone/password/platform-ID confusions. The test set includes a held-out composite layout using `Number`, `Passwords`, a numeric department code, and two emails in one line; each target is marked separately. This tests semantic classification after candidate boundaries are identified by the structural reader.

High synthetic metrics do not prove real-world accuracy. The inference helper already routes scores below 0.70 (and any `unresolved` top class) to `unresolved`. Before app integration, evaluate against additional held-out templates, calibrate that threshold, and ensure the full raw text remains recoverable.
