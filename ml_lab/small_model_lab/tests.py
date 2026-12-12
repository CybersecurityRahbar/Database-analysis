from __future__ import annotations

import unittest

import torch

from small_model_lab.generate_data import generate_samples
from small_model_lab.inference import encode_candidate
from small_model_lab.labels import LABELS, LABEL_TO_ID, TARGET_CLOSE, TARGET_OPEN
from small_model_lab.model import ByteCNNClassifier, parameter_count


class SyntheticCandidateTests(unittest.TestCase):
    def test_number_passwords_department_and_multiple_emails_challenge_cases(self):
        samples = generate_samples(60, 2026, "challenge")
        candidates = [item for item in samples if item.get("case") == "number-passwords-department-multiple-emails"]
        self.assertTrue(candidates)
        expected = {"phone", "password", "other", "email", "display_name"}
        for item in candidates:
            self.assertIn(item["label"], expected)
            self.assertEqual(item["text"].count(TARGET_OPEN), 1)
            self.assertEqual(item["text"].count(TARGET_CLOSE), 1)
            start = item["text"].index(TARGET_OPEN) + len(TARGET_OPEN)
            end = item["text"].index(TARGET_CLOSE)
            self.assertEqual(item["text"][start:end], item["target_value"])

    def test_same_numeric_shape_appears_under_different_semantic_contexts(self):
        samples = generate_samples(500, 99, "train")
        phone = [item for item in samples if item["label"] == "phone"]
        password = [item for item in samples if item["label"] == "password"]
        platform_id = [item for item in samples if item["label"] == "platform_id"]
        self.assertTrue(phone and password and platform_id)
        self.assertTrue(any("Number" in item["text"] for item in phone))
        self.assertTrue(any("Passwords" in item["text"] for item in password))

    def test_multilingual_candidate_text_encodes_as_utf8(self):
        ids = encode_candidate("رقم الهاتف: <VALUE>+999 12345678</VALUE>")
        self.assertTrue(ids)
        self.assertTrue(all(1 <= token <= 256 for token in ids))

    def test_unknown_fields_have_a_safe_unresolved_training_class(self):
        samples = generate_samples(1000, 45, "train")
        unresolved = [item for item in samples if item["label"] == "unresolved"]
        self.assertTrue(unresolved)
        self.assertTrue(all(TARGET_OPEN in item["text"] for item in unresolved))


class ModelShapeTests(unittest.TestCase):
    def test_classifier_output_and_parameter_budget(self):
        model = ByteCNNClassifier(num_labels=len(LABELS))
        inputs = torch.randint(1, 257, (4, 128), dtype=torch.long)
        output = model(inputs)
        self.assertEqual(tuple(output.shape), (4, len(LABELS)))
        self.assertLess(parameter_count(model) * 4, 20 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main(verbosity=2)
