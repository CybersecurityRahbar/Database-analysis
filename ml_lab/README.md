# Compact Multilingual Semantic Classifier Lab

This is the isolated training and evaluation laboratory for the Database Analysis app. Training runs in GitHub Actions on a hosted Linux CPU runner. It does not train on the user's phone or require their computer. The phone will only run inference after the candidate model passes the quality gates and is integrated in a later step.

## Model task

The model is a compact UTF-8 byte-level gated CNN. It is not a chat model and does not generate text. A structural reader must first identify a candidate value and mark it with <VALUE> and </VALUE> inside its original record context. The classifier separately pools the marked candidate bytes and the surrounding record bytes, then predicts the field type.

This design is intentionally different from the first baseline: it does not summarize the entire record into one pooled vector, and it can see multiple neighboring fields while keeping the target candidate isolated.

## Labels

- Identity/account: display_name, account_name, username
- Credentials/contact: phone, email, password
- Identifiers and links: platform_id, url, website_url, admin_url
- Host and access data: platform, ip_address, port, role, server
- Safe fallback: other, unresolved

website_url is for ordinary website/domain/homepage links. admin_url is for management or administration endpoints and paths such as /admin, /administrator, /wp-admin, /control, /panel/login and their Russian/Arabic label equivalents. These are synthetic examples on .invalid domains or reserved documentation IP ranges; the lab does not access real admin portals.

The unresolved class is intentional. Unknown or ambiguous content must not be forced into username/password/phone/ID. The calling parser must preserve the full original text and all values even when the classifier abstains.

## Hard multilingual data

All train, validation, calibration and test examples are generated locally by generate_data.py; the script does not read user TXT/CSV/XLSX files, user databases, passwords, or personal information.

The data generator targets the distribution the user described:
- English: approximately 70%
- Russian: approximately 22%
- Arabic: approximately 8%

The expanded generator includes:
- many English/Russian/Arabic aliases for each label, including plural forms and alternative wording;
- website URLs, subdomains, domains, homepage links, profile links, admin panels and admin paths;
- usernames/passwords alongside website/admin URLs;
- server hostnames, reserved example IP addresses, service ports and roles such as admin, root, operator, and moderator;
- numeric-only passwords, numeric platform IDs, numeric phone-shaped values, ports, document/department references and explicitly unresolved numeric values to make shape-only guesses fail;
- multi-field records, JSON-like, INI-like, pipe, tab, key/value and multiline layouts; the unknown/unresolved category also appears in crowded numeric-collision records;
- different neighboring fields, mixed languages, separators, orderings and harmless noise;
- multiple email candidates and long/mixed records.

Synthetic email addresses end in .invalid. Website hostnames also end in .invalid. IP examples use documentation-only ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24). The lab uses fictional phone code +999.

## Evaluation protocol

The workflow produces separate evaluations:
1. Known-alias hard test: unseen generated values and different record layouts, but field labels are from the training alias vocabulary.
2. Unseen-alias OOD test: field-label phrases deliberately excluded from training and from confidence calibration.
3. OOD calibration split: separate unseen phrases used only to choose the confidence threshold; it does not share phrases with the final OOD test.

Metrics include candidate accuracy, macro-F1, per-class precision/recall/F1, English/Russian/Arabic breakdown, confidence-gated coverage/accuracy, confusion matrices, and confusions among numeric/network-like categories. The confidence threshold is selected on the known validation set plus a distinct OOD calibration set, preferring at least 99.5% accuracy on accepted candidates. Candidates below the calibrated threshold or whose top class is unresolved must remain unresolved for review.

The known-alias test and unseen-alias test answer different questions. Strong results on known aliases do not mean the model can understand arbitrary unknown wording. A low OOD result must be reported, not hidden or averaged away.

## Run in GitHub Actions

1. Open the repository's Actions tab.
2. Select Small Model Training Lab.
3. Choose Run workflow on main.
4. Download the database-analysis-small-model-lab artifact after the job succeeds.

The workflow runs 14 unit tests, generates 30,600 training examples (1,800 per class), 3,400 known validation examples, 1,700 OOD calibration examples, 5,100 known-layout hard-test examples and 5,100 final OOD examples. It trains for 12 epochs, exports ONNX, compares ONNX Runtime output with PyTorch, checks the 20 MiB file limit and uploads all metrics and synthetic datasets.

## Run locally (optional)

Python 3.11 is recommended. From the repository root:

    python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1
    python -m pip install -r ml_lab/requirements.txt
    python -m unittest discover -s ml_lab -p tests.py -v
    python -m ml_lab.small_model_lab.train --output artifacts/model

## Model size and Android integration

The workflow checks both the ONNX model and PyTorch checkpoint against a strict 20 MiB per-file limit. The ONNX file is the deployment candidate; the PyTorch checkpoint is retained for reproducible training. The model weights are separate from the Android inference runtime. No inference runtime, model file, or app parser code is changed by this lab stage. A later Android integration must separately measure the added APK/AAB size and test real device speed, memory and thermal behavior.

## Current limitations

- This model classifies a candidate after another component has found its boundaries. It does not yet discover all fields from arbitrary raw files by itself.
- Synthetic data cannot represent every real-world export or unknown label. Results must be validated against diverse, privacy-safe examples before app integration.
- The final OOD aliases are unseen during training and calibration, but they are still a finite, deliberately constructed test set. They do not measure all possible user formats.
- Candidate-level classification scores do not establish full-file extraction recall or guarantee that no values are lost. A structural parser and an explicit value-preservation audit are still required.
- No Android runtime is bundled yet, and no on-device latency result is available.
