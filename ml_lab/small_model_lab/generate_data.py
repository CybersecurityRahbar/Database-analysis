"""Synthetic-only data generator for contextual field classification."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from .labels import SCHEMA_VERSION, TARGET_CLOSE, TARGET_OPEN

ALIASES = {
    "display_name": ["Name", "Full name", "Display name", "Contact name", "الاسم", "الاسم الكامل", "ФИО"],
    "account_name": ["Account", "Account name", "الحساب", "اسم الحساب", "Аккаунт"],
    "username": ["Username", "User name", "Login", "User", "Handle", "اسم المستخدم", "اسم الدخول", "Логин"],
    "phone": ["Number", "Phone", "Phone number", "Mobile", "Mobile number", "Telephone", "Tel", "رقم الهاتف", "رقم الموبايل", "الهاتف", "Номер телефона"],
    "email": ["Email", "Emails", "E-mail", "Email address", "Mail", "البريد الإلكتروني", "إيميلات", "Почта"],
    "password": ["Password", "Passwords", "Pass", "Passcode", "PWD", "كلمة المرور", "كلمات المرور", "كلمة السر", "Пароль", "Пароли"],
    "platform_id": ["ID", "User ID", "Account ID", "Platform ID", "UID", "Identifier", "معرف الحساب", "المعرف", "ID аккаунта"],
    "url": ["URL", "Link", "Profile URL", "Profile link", "رابط الحساب", "Ссылка профиля"],
    "platform": ["Platform", "Site", "Service", "المنصة", "الموقع", "Платформа"],
    "other": ["Department code", "SNILS", "INN", "Address", "Document code", "رمز القسم", "رقم الوثيقة", "Код отдела"],
    "unresolved": ["Value", "Data", "Entry", "Unknown field", "قيمة", "بيانات", "Значение"],
}

FIRST_NAMES = ["Ivan", "Elena", "Maksim", "Sara", "Nadia", "Omar", "Lina", "Alex"]
LAST_NAMES = ["Example", "Sample", "Demo", "Testov", "Fiction"]
AR_NAMES = ["سامي تجريبي", "ليلى اختبار", "عمر افتراضي", "نورا مثال"]
RU_NAMES = ["Иван Примеров", "Елена Тестова", "Максим Образцов"]
PLATFORMS = ["Telegram", "VK", "Instagram", "ExampleNet", "DemoForum"]
SEPARATORS = [": ", " = ", " -> ", " : ", "\t", " :: ", " => "]
JOINERS = [" | ", " ; ", "    ", "\n", "  /  "]


def make_value(rng: random.Random, field: str, index: int) -> str:
    if field == "display_name":
        if rng.random() < 0.3:
            return rng.choice(FIRST_NAMES + AR_NAMES + RU_NAMES)
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
    if field == "account_name":
        return f"Demo account {index % 10000:04d}"
    if field == "username":
        return f"sample_user_{index % 100000:05d}"
    if field == "phone":
        digits = rng.randint(10000000, 99999999)
        return f"+999 {digits:08d}" if rng.random() < 0.75 else f"00 999 {digits:08d}"
    if field == "email":
        return f"person{index % 100000:05d}@example.invalid"
    if field == "password":
        return rng.choice([
            f"{rng.randint(10000000, 99999999)}",
            f"QWE{rng.randint(1000, 9999)}ZZ",
            f"DemoOnly-{rng.randint(10000, 99999)}",
            f"ZX{rng.randint(100000, 999999)}",
        ])
    if field == "platform_id":
        return f"{rng.randint(100000, 99999999)}"
    if field == "url":
        return f"https://example.invalid/profile/demo_{index % 100000:05d}"
    if field == "platform":
        return rng.choice(PLATFORMS)
    if field == "other":
        return rng.choice([f"{rng.randint(100000, 999999)}", f"FICT-{rng.randint(1000, 9999)}", "Example District, Demo City"])
    if field == "unresolved":
        return rng.choice([f"{rng.randint(100000, 999999)}", "unlabelled sample", "UNKNOWN-DEMO-17"])
    raise ValueError(f"Unknown field: {field}")


def render_pair(rng: random.Random, field: str, index: int) -> tuple[str, str]:
    alias = rng.choice(ALIASES[field])
    value = make_value(rng, field, index)
    return alias + rng.choice(SEPARATORS) + f"{TARGET_OPEN}{value}{TARGET_CLOSE}", value


def challenge_sample(rng: random.Random, index: int) -> dict:
    # Deliberately hard: numeric phone, numeric password and numeric auxiliary ID
    # share one record with two email values; only one candidate is tagged.
    fields = [
        ("Name: ", f"Test Person {index % 10000:04d}", "display_name"),
        ("Number: ", f"+999 {rng.randint(10000000, 99999999):08d}", "phone"),
        ("Passwords: ", f"{rng.randint(10000000, 99999999)}", "password"),
        ("Department code: ", f"{rng.randint(100000, 999999)}", "other"),
        ("Emails: ", f"alpha{index}@example.invalid", "email"),
        ("Emails: ", f"beta{index}@example.invalid", "email"),
    ]
    target = (index // 6) % len(fields)
    parts = []
    for position, (prefix, value, _) in enumerate(fields):
        shown = f"{TARGET_OPEN}{value}{TARGET_CLOSE}" if position == target else value
        parts.append(prefix + shown)
    return {
        "text": " | ".join(parts),
        "label": fields[target][2],
        "target_value": fields[target][1],
        "schema_version": SCHEMA_VERSION,
        "case": "number-passwords-department-multiple-emails",
    }


def make_sample(rng: random.Random, index: int, split: str) -> dict:
    if split == "challenge" and index % 6 == 0:
        return challenge_sample(rng, index)

    field = rng.choice(list(ALIASES))
    pair, value = render_pair(rng, field, index)
    if rng.random() < 0.65:
        other_fields = [key for key in ALIASES if key != field]
        neighbors = []
        for neighbor in rng.sample(other_fields, rng.randint(1, 3)):
            alias = rng.choice(ALIASES[neighbor])
            neighbor_value = make_value(rng, neighbor, index + rng.randint(1, 9999))
            neighbors.append(alias + rng.choice(SEPARATORS) + neighbor_value)
        position = rng.randrange(len(neighbors) + 1)
        parts = neighbors[:position] + [pair] + neighbors[position:]
        text = rng.choice(JOINERS).join(parts)
    else:
        text = pair

    if field == "email" and rng.random() < 0.5:
        extra = f"alt{index % 100000:05d}@example.invalid"
        insert_at = text.find(TARGET_CLOSE) + len(TARGET_CLOSE)
        text = text[:insert_at] + rng.choice([" ; ", ", ", " | "]) + extra + text[insert_at:]

    return {
        "text": text,
        "label": field,
        "target_value": value,
        "schema_version": SCHEMA_VERSION,
        "case": "synthetic-context-candidate",
    }


def generate_samples(count: int, seed: int, split: str) -> list[dict]:
    rng = random.Random(seed)
    return [make_sample(rng, seed * 100000 + index, split) for index in range(count)]


def write_jsonl(samples: list[dict], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for sample in samples:
            handle.write(json.dumps(sample, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, default=8000)
    parser.add_argument("--validation", type=int, default=1000)
    parser.add_argument("--test", type=int, default=1200)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--output", type=Path, default=Path("artifacts/data"))
    args = parser.parse_args()

    splits = {
        "train": generate_samples(args.train, args.seed, "train"),
        "validation": generate_samples(args.validation, args.seed + 1, "validation"),
        "test": generate_samples(args.test, args.seed + 2, "challenge"),
    }
    for name, samples in splits.items():
        write_jsonl(samples, args.output / f"{name}.jsonl")
        counts = {}
        for sample in samples:
            counts[sample["label"]] = counts.get(sample["label"], 0) + 1
        print(f"{name}: {len(samples)} candidates; labels={json.dumps(counts, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
