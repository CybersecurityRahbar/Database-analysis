from __future__ import annotations

import unittest

import torch

from small_model_lab.generate_data import (
    OOD_ALIASES, OOD_VALIDATION_ALIASES, TRAIN_ALIASES, generate_samples,
)
from small_model_lab.inference import encode_candidate
from small_model_lab.labels import (
    LABELS, TARGET_CLOSE, TARGET_END_ID, TARGET_OPEN, TARGET_START_ID,
)
from small_model_lab.metrics import encode_sample
from small_model_lab.model import ByteCNNClassifier, parameter_count


class SyntheticCandidateTests(unittest.TestCase):
    def test_candidate_markers_are_single_and_preserve_target_value(self):
        samples = generate_samples(250, 20261212, "test")
        for item in samples:
            self.assertEqual(item["text"].count(TARGET_OPEN), 1)
            self.assertEqual(item["text"].count(TARGET_CLOSE), 1)
            start = item["text"].index(TARGET_OPEN) + len(TARGET_OPEN)
            end = item["text"].index(TARGET_CLOSE)
            self.assertEqual(item["text"][start:end], item["target_value"])

    def test_training_distribution_matches_requested_language_priority(self):
        samples = generate_samples(3000, 777, "train")
        proportions = {
            language: sum(item["language"] == language for item in samples) / len(samples)
            for language in ("en", "ru", "ar")
        }
        self.assertGreater(proportions["en"], proportions["ru"])
        self.assertGreater(proportions["ru"], proportions["ar"])
        self.assertGreater(proportions["en"], 0.60)
        self.assertLess(proportions["en"], 0.80)

    def test_admin_website_and_network_labels_are_present(self):
        expected = {"website_url", "admin_url", "ip_address", "port", "role", "server"}
        self.assertTrue(expected.issubset(set(LABELS)))
        samples = generate_samples(600, 12345, "test")
        observed = {item["label"] for item in samples}
        self.assertTrue(expected.issubset(observed))

    def test_admin_composite_contains_both_public_site_and_admin_context(self):
        samples = generate_samples(900, 31415, "test")
        composites = [item for item in samples if item["case"] == "website-admin-server-composite"]
        self.assertTrue(composites)
        website_aliases = {
            alias
            for table in (TRAIN_ALIASES, OOD_ALIASES)
            for aliases in table["website_url"].values()
            for alias in aliases
        }
        admin_aliases = {
            alias
            for table in (TRAIN_ALIASES, OOD_ALIASES)
            for aliases in table["admin_url"].values()
            for alias in aliases
        }
        self.assertTrue(any(alias in item["text"] for item in composites for alias in website_aliases))
        self.assertTrue(any(alias in item["text"] for item in composites for alias in admin_aliases))
        for item in composites:
            self.assertEqual(item["text"].count(TARGET_OPEN), 1)
            self.assertEqual(item["text"].count(TARGET_CLOSE), 1)

    def test_ood_and_calibration_aliases_are_disjoint_from_training_and_each_other(self):
        for field in LABELS:
            for language, aliases in OOD_ALIASES[field].items():
                training = set(TRAIN_ALIASES[field].get(language, []))
                calibration = set(OOD_VALIDATION_ALIASES[field].get(language, []))
                self.assertTrue(set(aliases).isdisjoint(training))
                self.assertTrue(calibration.isdisjoint(training))
                self.assertTrue(set(aliases).isdisjoint(calibration))

    def test_numeric_password_phone_port_and_identifier_are_all_generated(self):
        samples = generate_samples(3000, 222, "train")
        expected_fields = {"phone", "password", "platform_id", "port", "ip_address", "other"}
        by_label = {field: [item for item in samples if item["label"] == field] for field in expected_fields}
        self.assertTrue(all(by_label[field] for field in expected_fields))
        numeric_passwords = [
            item for item in by_label["password"]
            if item["target_value"].isdigit()
        ]
        self.assertTrue(numeric_passwords, "the hard set must contain numeric-only passwords")

    def test_urls_use_reserved_synthetic_domains_and_admin_paths(self):
        samples = generate_samples(1000, 333, "train")
        admin_values = [item["target_value"] for item in samples if item["label"] == "admin_url"]
        website_values = [item["target_value"] for item in samples if item["label"] == "website_url"]
        self.assertTrue(admin_values)
        self.assertTrue(website_values)
        self.assertTrue(all(".invalid" in value or value.startswith("/") or "192.0.2." in value for value in admin_values))
        self.assertTrue(all(".invalid" in value for value in website_values))


    def test_unresolved_is_generated_in_train_validation_and_ood(self):
        for split, seed in (("train", 410), ("validation", 411), ("ood", 412)):
            samples = generate_samples(1800, seed, split)
            self.assertTrue(
                any(item["label"] == "unresolved" for item in samples),
                f"unresolved class missing from {split} data",
            )

    def test_numeric_collision_records_mix_phone_password_ids_ports_and_other(self):
        samples = generate_samples(2400, 5150, "train")
        collision_records = [
            item for item in samples
            if item["case"] == "numeric-collision-composite"
        ]
        self.assertTrue(collision_records)
        expected_context_fields = [
            "phone", "password", "platform_id", "port", "other",
            "ip_address", "website_url", "admin_url", "role", "username", "email", "unresolved",
        ]
        for sample in collision_records[:100]:
            for field in expected_context_fields:
                aliases = TRAIN_ALIASES[field].get(sample["language"], TRAIN_ALIASES[field]["en"])
                self.assertTrue(
                    any(alias in sample["text"] for alias in aliases),
                    f"{field} context missing in {sample['language']} sample",
                )
            self.assertEqual(sample["text"].count(TARGET_OPEN), 1)
            self.assertEqual(sample["text"].count(TARGET_CLOSE), 1)
            start = sample["text"].index(TARGET_OPEN) + len(TARGET_OPEN)
            end = sample["text"].index(TARGET_CLOSE)
            self.assertEqual(sample["text"][start:end], sample["target_value"])

    def test_utf8_encoding_has_separate_target_start_and_end_ids(self):
        text = "رقم الهاتف: <VALUE>+999 12345678</VALUE> | Passwords: 12345678"
        ids = encode_candidate(text)
        self.assertIn(TARGET_START_ID, ids)
        self.assertIn(TARGET_END_ID, ids)
        self.assertTrue(all(0 <= token < 259 for token in ids))

    def test_training_encoder_preserves_marked_candidate(self):
        sample = {
            "text": 'Admin panel: <VALUE>https://admin.example.invalid/wp-admin</VALUE>',
            "label": "admin_url",
            "target_value": "https://admin.example.invalid/wp-admin",
        }
        ids = encode_sample(sample)
        start = ids.index(TARGET_START_ID)
        end = ids.index(TARGET_END_ID)
        decoded = bytes(token - 1 for token in ids[start + 1:end]).decode("utf-8")
        self.assertEqual(decoded, sample["target_value"])



    def test_unresolved_numeric_candidates_use_the_full_collision_context(self):
        samples = generate_samples(3600, 6161, "train")
        unresolved_collisions = [
            item for item in samples
            if item["label"] == "unresolved"
            and item["case"] == "numeric-collision-composite"
        ]
        self.assertTrue(unresolved_collisions)
        self.assertTrue(any(item["target_value"].isdigit() for item in unresolved_collisions))
        sample = unresolved_collisions[0]
        for field in ("phone", "password", "platform_id", "port", "other", "ip_address", "website_url", "admin_url", "role"):
            aliases = TRAIN_ALIASES[field].get(sample["language"], TRAIN_ALIASES[field]["en"])
            self.assertTrue(any(alias in sample["text"] for alias in aliases), f"{field} context missing")
        self.assertEqual(sample["text"].count(TARGET_OPEN), 1)
        self.assertEqual(sample["text"].count(TARGET_CLOSE), 1)

class ModelShapeTests(unittest.TestCase):
    def test_classifier_outputs_one_logit_vector_per_sample(self):
        model = ByteCNNClassifier(num_labels=len(LABELS))
        texts = [
            "Number: <VALUE>+99912345678</VALUE> | Passwords: 12345678",
            "Admin panel: <VALUE>https://admin.example.invalid/wp-admin</VALUE>",
        ]
        encoded = [encode_candidate(text) for text in texts]
        max_length = max(len(row) for row in encoded)
        inputs = torch.tensor([row + [0] * (max_length - len(row)) for row in encoded], dtype=torch.long)
        output = model(inputs)
        self.assertEqual(tuple(output.shape), (2, len(LABELS)))

    def test_classifier_parameter_budget_is_small(self):
        model = ByteCNNClassifier(num_labels=len(LABELS))
        self.assertLess(parameter_count(model) * 4, 2 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main(verbosity=2)
