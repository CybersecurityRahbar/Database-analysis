"""Generate difficult synthetic multilingual account/server records.

The generator deliberately creates ambiguous numeric values, mixed layouts,
website and administration URLs, and neighboring fields. No user files,
production domains, credentials, or personal data are read.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from .labels import (
    LABELS, SCHEMA_VERSION, TARGET_CLOSE, TARGET_OPEN,
)

LANGUAGE_WEIGHTS = (("en", 0.70), ("ru", 0.22), ("ar", 0.08))

TRAIN_ALIASES = {
    "display_name": {
        "en": ["Name", "Full name", "Contact name", "Display name", "First and last name", "Person name", "Contact person", "Full legal name"],
        "ru": ["Имя", "Полное имя", "ФИО", "Имя владельца", "Имя и фамилия", "Контактное лицо"],
        "ar": ["الاسم", "الاسم الكامل", "اسم صاحب الحساب", "اسم الشخص", "اسم جهة الاتصال"],
    },
    "account_name": {
        "en": ["Account", "Account name", "Account title", "Profile name", "Account label", "Workspace name", "Profile title"],
        "ru": ["Аккаунт", "Имя аккаунта", "Название учетной записи", "Заголовок профиля"],
        "ar": ["الحساب", "اسم الحساب", "عنوان الحساب", "اسم مساحة الحساب"],
    },
    "username": {
        "en": ["Username", "User name", "Login", "User ID name", "Handle", "Admin username", "Administrator login", "CMS username", "Account username", "User login", "Sign-in ID"],
        "ru": ["Логин", "Имя пользователя", "Имя входа", "Никнейм", "Логин администратора", "Имя входа в аккаунт"],
        "ar": ["اسم المستخدم", "اسم الدخول", "المعرف المستخدم", "اسم مستخدم المدير", "اسم دخول الحساب"],
    },
    "phone": {
        "en": ["Phone", "Phone number", "Number", "Mobile", "Mobile number", "Telephone", "Tel", "Contact phone", "Phone contact", "Cell phone number"],
        "ru": ["Телефон", "Номер телефона", "Мобильный телефон", "Мобильный", "Контактный телефон"],
        "ar": ["الهاتف", "رقم الهاتف", "رقم الموبايل", "الجوال", "هاتف الاتصال"],
    },
    "email": {
        "en": ["Email", "E-mail", "Email address", "Mail", "Emails", "Contact email", "Email contact", "Mail address"],
        "ru": ["Почта", "Электронная почта", "Email", "Адрес почты", "Контактная почта"],
        "ar": ["البريد", "البريد الإلكتروني", "الإيميل", "عناوين البريد", "عنوان البريد"],
    },
    "password": {
        "en": ["Password", "Passwords", "Pass", "Passcode", "PWD", "Secret", "Admin password", "Administrator password", "CMS password", "Login password", "Account password", "Access password", "Authentication password", "Security code", "Secret code"],
        "ru": ["Пароль", "Пароли", "Код доступа", "Секрет", "Пароль администратора", "Пароль входа", "Код авторизации", "Защитный код"],
        "ar": ["كلمة المرور", "كلمات المرور", "كلمة السر", "رمز الدخول", "كلمة مرور المدير", "كلمة مرور الدخول", "رمز التحقق السري"],
    },
    "platform_id": {
        "en": ["ID", "User ID", "Account ID", "Platform ID", "UID", "Profile ID", "Unique ID", "External ID", "Member ID", "Record ID", "Customer ID"],
        "ru": ["ID", "Идентификатор", "ID аккаунта", "ID пользователя", "Уникальный идентификатор", "ID участника"],
        "ar": ["المعرف", "معرف الحساب", "معرف المستخدم", "رقم الحساب", "المعرف الفريد"],
    },
    "url": {
        "en": ["URL", "Profile URL", "Profile link", "Account link", "Link", "User page URL", "Public profile link", "Web link"],
        "ru": ["Ссылка", "Ссылка профиля", "Ссылка аккаунта", "URL профиля"],
        "ar": ["الرابط", "رابط الحساب", "رابط الملف الشخصي", "وصلة الملف الشخصي"],
    },
    "website_url": {
        "en": ["Website", "Website URL", "Site", "Site URL", "Homepage", "Web address", "Domain", "Main URL", "Web URL", "Primary website", "Website address", "Public site URL", "Site address"],
        "ru": ["Сайт", "Адрес сайта", "Главная страница", "Веб-сайт", "Домен", "Адрес веб-сайта"],
        "ar": ["الموقع", "رابط الموقع", "الموقع الإلكتروني", "الصفحة الرئيسية", "النطاق", "عنوان الموقع"],
    },
    "admin_url": {
        "en": ["Admin URL", "Admin panel", "Admin panel URL", "Control panel", "CMS login", "Administrator page", "Admin path", "Backend URL", "Management URL", "Admin login URL", "Dashboard URL", "Back-end path"],
        "ru": ["Админка", "Панель администратора", "Вход администратора", "Ссылка админки", "Путь администратора", "Адрес панели администратора"],
        "ar": ["لوحة الإدارة", "رابط لوحة الإدارة", "لوحة تحكم المدير", "صفحة دخول الإدارة", "مسار الإدارة", "رابط تسجيل دخول المدير"],
    },
    "platform": {
        "en": ["Platform", "Network", "Service", "Social network", "Platform name", "Service name", "Application platform"],
        "ru": ["Платформа", "Сервис", "Социальная сеть", "Название сервиса"],
        "ar": ["المنصة", "الخدمة", "الشبكة الاجتماعية", "اسم المنصة"],
    },
    "ip_address": {
        "en": ["IP", "IP address", "Server IP", "Host IP", "IPv4 address", "Host address", "Network IP"],
        "ru": ["IP", "IP-адрес", "Адрес сервера", "IP-адрес узла"],
        "ar": ["IP", "عنوان IP", "عنوان الخادم", "عنوان الشبكة IP"],
    },
    "port": {
        "en": ["Port", "Port number", "Service port", "TCP port number", "Listening service port", "Network service port", "Connection port"],
        "ru": ["Порт", "Номер порта", "Сетевой порт сервиса"],
        "ar": ["المنفذ", "رقم المنفذ", "منفذ الشبكة"],
    },
    "role": {
        "en": ["Role", "Account role", "Access level", "Permission", "Account type", "User permission", "Access role", "Privilege level"],
        "ru": ["Роль", "Права доступа", "Тип учетной записи", "Роль пользователя"],
        "ar": ["الصلاحية", "الدور", "نوع الحساب", "مستوى الوصول", "صلاحية المستخدم"],
    },
    "server": {
        "en": ["Server", "Host", "Hostname", "Server host", "Server name", "Machine host", "Host name"],
        "ru": ["Сервер", "Имя хоста", "Хост", "Имя сервера"],
        "ar": ["الخادم", "اسم المضيف", "المضيف", "اسم الخادم"],
    },
    "other": {
        "en": ["Department code", "Document number", "Reference", "Customer code", "Region code", "Asset tag", "Inventory number", "Registry code", "Tracking reference", "Ticket number"],
        "ru": ["Код отдела", "Номер документа", "Справочный код", "Инвентарный номер", "Регистрационный номер"],
        "ar": ["رمز القسم", "رقم الوثيقة", "رقم مرجعي", "رمز المنطقة", "رقم الجرد", "رمز التتبع", "رقم التذكرة"],
    },
    "unresolved": {
        "en": ["Extra", "Metadata", "Details", "Value", "Note", "Unmapped field", "Unknown field", "Unspecified value", "Miscellaneous data", "Unclassified value"],
        "ru": ["Дополнительно", "Данные", "Примечание", "Значение", "Неизвестное поле", "Поле без категории", "Неопределенное значение"],
        "ar": ["إضافي", "بيانات", "ملاحظات", "قيمة", "حقل مجهول", "قيمة غير محددة", "بيانات متنوعة"],
    },
}

# These phrases are excluded from training. The OOD test checks whether the
# classifier learned field meaning instead of memorizing a short alias list.
OOD_ALIASES = {
    "display_name": {
        "en": ["Account holder", "Owner", "Registrant"],
        "ru": ["Владелец записи", "Зарегистрированное лицо"],
        "ar": ["مالك السجل", "صاحب الملف"],
    },
    "account_name": {
        "en": ["Workspace label", "Account caption"],
        "ru": ["Название профиля", "Подпись аккаунта"],
        "ar": ["تسمية الحساب", "اسم مساحة العمل"],
    },
    "username": {
        "en": ["Sign-in name", "User handle", "Authentication name"],
        "ru": ["Имя авторизации", "Идентификатор входа"],
        "ar": ["معرف تسجيل الدخول", "اسم التعريف"],
    },
    "phone": {
        "en": ["Cell", "Contact number", "Subscriber line"],
        "ru": ["Контактный номер", "Абонентский номер"],
        "ar": ["رقم الاتصال", "خط المشترك"],
    },
    "email": {
        "en": ["Mailbox", "Electronic address"],
        "ru": ["Почтовый адрес", "Электронный адрес"],
        "ar": ["عنوان المراسلة", "صندوق البريد"],
    },
    "password": {
        "en": ["Credential", "Secret key", "Authentication code"],
        "ru": ["Учетный секрет", "Ключ доступа"],
        "ar": ["بيانات الاعتماد", "المفتاح السري"],
    },
    "platform_id": {
        "en": ["Member reference", "External identifier"],
        "ru": ["Внешний идентификатор", "Номер участника"],
        "ar": ["المعرف الخارجي", "رقم العضوية"],
    },
    "url": {
        "en": ["Profile address", "Public page"],
        "ru": ["Адрес профиля", "Публичная страница"],
        "ar": ["عنوان الملف", "الصفحة العامة"],
    },
    "website_url": {
        "en": ["Web property", "Root site", "Public website"],
        "ru": ["Веб-ресурс", "Адрес веб-страницы"],
        "ar": ["عنوان النطاق", "الموقع العام"],
    },
    "admin_url": {
        "en": ["Back office", "Management console", "Operator interface"],
        "ru": ["Служебная консоль", "Интерфейс управления"],
        "ar": ["واجهة المشرف", "بوابة التحكم"],
    },
    "platform": {
        "en": ["Provider", "Application", "Network name"],
        "ru": ["Поставщик", "Приложение", "Название сети"],
        "ar": ["مزود الخدمة", "اسم التطبيق"],
    },
    "ip_address": {
        "en": ["Node address", "Network address"],
        "ru": ["Сетевой адрес", "Адрес узла"],
        "ar": ["عنوان العقدة", "عنوان الشبكة"],
    },
    "port": {
        "en": ["TCP endpoint", "Listener", "Socket"],
        "ru": ["Сетевой порт", "Точка подключения"],
        "ar": ["نقطة الاتصال", "منفذ الخدمة"],
    },
    "role": {
        "en": ["Privilege group", "Permission class"],
        "ru": ["Группа полномочий", "Уровень привилегий"],
        "ar": ["مجموعة الصلاحيات", "رتبة الوصول"],
    },
    "server": {
        "en": ["Machine", "Node", "Endpoint host"],
        "ru": ["Машина", "Узел", "Сетевой узел"],
        "ar": ["الجهاز المضيف", "العقدة"],
    },
    "other": {
        "en": ["Batch reference", "Inventory tag"],
        "ru": ["Учетная метка", "Регистрационный код"],
        "ar": ["وسم السجل", "رمز التصنيف"],
    },
    "unresolved": {
        "en": ["Unmapped item", "Unclassified field"],
        "ru": ["Неопознанное поле", "Без категории"],
        "ar": ["عنصر غير مصنف", "حقل غير معروف"],
    },
}

# A second, disjoint synonym set is used only for confidence calibration.
# The final OOD test uses OOD_ALIASES, so its phrases never appear in calibration.
OOD_VALIDATION_ALIASES = {
    "display_name": {"en": ["Registered person", "Profile owner"], "ru": ["Человек в записи", "Владелец профиля"], "ar": ["الشخص المسجل", "مالك الملف"]},
    "account_name": {"en": ["Workspace title", "Account heading"], "ru": ["Заголовок аккаунта", "Имя рабочего пространства"], "ar": ["عنوان مساحة العمل", "رأس الحساب"]},
    "username": {"en": ["Authentication user", "Login identifier"], "ru": ["Пользователь для входа", "Логин-идентификатор"], "ar": ["مستخدم المصادقة", "معرف الدخول"]},
    "phone": {"en": ["Telephone contact", "Subscriber phone"], "ru": ["Телефон для связи", "Телефон абонента"], "ar": ["هاتف التواصل", "هاتف المشترك"]},
    "email": {"en": ["Electronic mailbox", "Contact mailbox"], "ru": ["Электронный ящик", "Контактный ящик"], "ar": ["صندوق البريد الإلكتروني", "بريد جهة الاتصال"]},
    "password": {"en": ["Access credential", "Login secret"], "ru": ["Секрет входа", "Пароль доступа"], "ar": ["سر الدخول", "رمز المصادقة السري"]},
    "platform_id": {"en": ["Member code", "Record identifier"], "ru": ["Код участника", "Идентификатор записи"], "ar": ["رمز العضوية", "معرف السجل"]},
    "url": {"en": ["Personal page address", "Profile web address"], "ru": ["Веб-адрес профиля", "Адрес личной страницы"], "ar": ["عنوان صفحة المستخدم", "عنوان الملف على الويب"]},
    "website_url": {"en": ["Web domain", "Main web address"], "ru": ["Домен сайта", "Основной веб-адрес"], "ar": ["نطاق الويب", "عنوان الموقع الرئيسي"]},
    "admin_url": {"en": ["Back-end portal", "Admin console URL"], "ru": ["Портал управления", "URL панели управления"], "ar": ["بوابة الإدارة الخلفية", "عنوان وحدة تحكم المدير"]},
    "platform": {"en": ["Software provider", "Hosted service"], "ru": ["Поставщик программного сервиса", "Размещенный сервис"], "ar": ["مزود البرنامج", "الخدمة المستضافة"]},
    "ip_address": {"en": ["Machine network IP", "IPv4 node"], "ru": ["IP узла машины", "Сетевой IPv4"], "ar": ["عنوان IP للجهاز", "عنوان العقدة IPv4"]},
    "port": {"en": ["Listening port", "TCP port"], "ru": ["Порт прослушивания", "Порт TCP"], "ar": ["منفذ الاستماع", "منفذ TCP"]},
    "role": {"en": ["User privilege", "Access group"], "ru": ["Привилегия пользователя", "Группа доступа"], "ar": ["امتياز المستخدم", "مجموعة الوصول"]},
    "server": {"en": ["Compute host", "Machine hostname"], "ru": ["Вычислительный узел", "Имя машины"], "ar": ["مضيف المعالجة", "اسم جهاز الخادم"]},
    "other": {"en": ["Ledger code", "Record tracking code"], "ru": ["Код учета", "Код отслеживания записи"], "ar": ["رمز دفتر السجل", "رمز تتبع البيانات"]},
    "unresolved": {"en": ["Uncategorized detail", "Unmapped property"], "ru": ["Свойство без категории", "Неотнесенные данные"], "ar": ["تفصيل غير مصنف", "خاصية غير مرتبطة"]},
}

FIRST_NAMES = ["Ivan", "Elena", "Maksim", "Sara", "Nadia", "Omar", "Lina", "Alex", "Mila", "Daniel"]
LAST_NAMES = ["Example", "Sample", "Demo", "Testov", "Fiction", "Mock"]
AR_NAMES = ["سامي تجريبي", "ليلى اختبار", "عمر افتراضي", "نورا مثال"]
RU_NAMES = ["Иван Примеров", "Елена Тестова", "Максим Образцов", "Анна Учебная"]
PLATFORMS = ["Telegram", "VK", "Instagram", "DemoForum", "ExampleNet", "MatrixDemo"]
ROLES = ["admin", "administrator", "root", "moderator", "support", "operator", "member", "user", "viewer"]
SEPARATORS = [": ", " = ", " -> ", " : ", "\t", " :: ", " => ", " - ", " | "]
RECORD_FORMATS = ["plain", "ini", "jsonish", "pipe", "tab", "multiline", "mixed"]
# These record wrappers are never used as target layouts during training.
OOD_RECORD_FORMATS = ["csvish", "yaml", "bracket", "xmlish", "arrow", "logfield"]
ROW_JOINERS = [" | ", " ; ", "\t", "\n", "    ", "  /  "]
ADMIN_PATHS = [
    "/admin", "/admin/", "/admin.php", "/administrator",
    "/wp-admin", "/control", "/panel/login", "/manage/console",
    "/backend/sign-in", "/cpanel", "/operator",
]
WEBSITE_PATHS = ["/", "/home", "/about", "/shop", "/portal", "/catalog", "/news"]
PROFILE_PATHS = ["/profile/demo", "/users/sample", "/u/example", "/account/view"]


def choose_language(rng: random.Random) -> str:
    roll = rng.random()
    total = 0.0
    for language, weight in LANGUAGE_WEIGHTS:
        total += weight
        if roll < total:
            return language
    return "ar"


def _aliases(field: str, language: str, ood: bool = False) -> list[str]:
    table = OOD_VALIDATION_ALIASES if ood == "validation" else (OOD_ALIASES if ood else TRAIN_ALIASES)
    aliases = table[field].get(language) or table[field]["en"]
    return aliases


def make_value(rng: random.Random, field: str, index: int) -> str:
    if field == "display_name":
        if rng.random() < 0.30:
            return rng.choice(FIRST_NAMES + AR_NAMES + RU_NAMES)
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
    if field == "account_name":
        return rng.choice(["Demo", "Sample", "Training", "Example"]) + f" account {index % 100000:05d}"
    if field == "username":
        return rng.choice(["demo_user", "sample_login", "test.operator", "account"]) + f"_{index % 100000:05d}"
    if field == "phone":
        digits = rng.randint(10000000, 99999999)
        style = rng.randrange(4)
        if style == 0:
            return f"+999 {digits:08d}"
        if style == 1:
            return f"+999-{digits:04d}-{digits % 10000:04d}"
        if style == 2:
            return f"00999{digits:08d}"
        return f"+999 ({digits:04d}) {digits % 10000:04d}"
    if field == "email":
        local = rng.choice(["person", "contact", "demo.user", "sample", "admin.demo"])
        return f"{local}{index % 100000:05d}@example.invalid"
    if field == "password":
        # Keep numeric-only secrets common enough to challenge numeric IDs.
        return rng.choice([
            f"{rng.randint(10000000, 99999999)}",
            f"{rng.randint(100000, 999999)}",
            f"QWE{rng.randint(1000, 9999)}ZZ",
            f"DemoOnly-{rng.randint(10000, 99999)}!",
            f"ZX{rng.randint(100000, 999999)}",
            f"Mock!{rng.randint(100, 999)}-{rng.randint(100, 999)}",
        ])
    if field == "platform_id":
        return rng.choice([
            f"{rng.randint(10000000, 99999999)}",
            f"UID-{rng.randint(100000, 999999)}",
            f"ACCT{rng.randint(100000, 999999)}",
        ])
    if field == "url":
        return f"https://social.example.invalid{rng.choice(PROFILE_PATHS)}/{index % 100000:05d}"
    if field == "website_url":
        host = rng.choice(["portal", "shop", "account", "www", "service"])
        path = rng.choice(WEBSITE_PATHS)
        return f"https://{host}-{index % 97:02d}.example.invalid{path}"
    if field == "admin_url":
        host = rng.choice(["admin", "manage", "console", "control"])
        path = rng.choice(ADMIN_PATHS)
        return rng.choice([
            f"https://{host}.example.invalid{path}",
            f"https://site-{index % 97:02d}.example.invalid:8443{path}",
            f"http://192.0.2.{rng.randint(1, 254)}:8080{path}",
            path,
        ])
    if field == "platform":
        return rng.choice(PLATFORMS)
    if field == "ip_address":
        block = rng.choice(["192.0.2", "198.51.100", "203.0.113"])
        return f"{block}.{rng.randint(1, 254)}"
    if field == "port":
        return str(rng.choice([22, 80, 443, 8080, 8443, 3000, 3306, 5432, 27017, rng.randint(1000, 65000)]))
    if field == "role":
        return rng.choice(ROLES)
    if field == "server":
        return rng.choice([
            f"srv-{index % 500:03d}.example.invalid",
            f"node-{index % 500:03d}.internal.invalid",
            f"host-{index % 300:03d}",
        ])
    if field == "other":
        return rng.choice([
            f"{rng.randint(100000, 999999)}",
            f"REF-{rng.randint(1000, 9999)}",
            f"DOC-{rng.randint(100000, 999999)}",
            "Example District",
        ])
    if field == "unresolved":
        # Unknown/miscellaneous numeric values must also appear beside real
        # numeric fields so abstention is learned from context, not shape.
        if rng.random() < 0.45:
            return f"{rng.randint(100000, 999999)}"
        return rng.choice(["unlabelled sample", "UNKNOWN-DEMO-17", "Admin"])
    raise ValueError(f"Unknown field: {field}")


def render_pair(
    rng: random.Random,
    field: str,
    index: int,
    language: str,
    ood_alias: bool = False,
    target: bool = False,
    format_name: str | None = None,
) -> tuple[str, str]:
    alias = rng.choice(_aliases(field, language, ood_alias))
    value = make_value(rng, field, index)
    shown = f"{TARGET_OPEN}{value}{TARGET_CLOSE}" if target else value
    format_name = format_name or rng.choice(RECORD_FORMATS)
    if format_name == "jsonish":
        return f'"{alias}": "{shown}"', value
    if format_name == "ini":
        return f"[record] {alias} = {shown}", value
    if format_name == "pipe":
        return f"{alias} | {shown}", value
    if format_name == "tab":
        return f"{alias}\t{shown}", value
    if format_name == "multiline":
        return f"{alias}\n  {shown}", value
    if format_name == "csvish":
        return f'"{alias}","{shown}"', value
    if format_name == "yaml":
        return f'{alias}: "{shown}"  # record-field', value
    if format_name == "bracket":
        return f'[{alias}] {shown}', value
    if format_name == "xmlish":
        return f'<item key="{alias}">{shown}</item>', value
    if format_name == "arrow":
        return f'{alias} => {shown}', value
    if format_name == "logfield":
        return f'FIELD[{alias}]={shown}', value
    if format_name == "mixed":
        return f"{alias}{rng.choice(SEPARATORS)}{shown}", value
    return alias + rng.choice(SEPARATORS) + shown, value


def _make_admin_composite(rng: random.Random, index: int, language: str, ood_alias: bool) -> dict:
    # The same file contains public-site URLs and management URLs; the model
    # must use field context instead of classifying every URL as one category.
    selected = [
        "website_url", "admin_url", "username", "password",
        "ip_address", "port", "role", "email", "platform_id",
    ]
    target_field = selected[index % len(selected)]
    pairs = []
    target_value = ""
    for field in selected:
        line, value = render_pair(
            rng, field, index + rng.randint(0, 9999), language,
            ood_alias=ood_alias and field == target_field,
            target=field == target_field,
            format_name=rng.choice(OOD_RECORD_FORMATS),
        )
        pairs.append(line)
        if field == target_field:
            target_value = value
    rng.shuffle(pairs)
    text = rng.choice(["\n", " | ", "\t", " ; "]).join(pairs)
    return {
        "text": text,
        "label": target_field,
        "target_value": target_value,
        "language": language,
        "schema_version": SCHEMA_VERSION,
        "case": "website-admin-server-composite",
        "ood_alias": ood_alias,
    }


NUMERIC_COLLISION_FIELDS = {"phone", "password", "platform_id", "port", "other", "unresolved"}


def _make_numeric_collision_sample(
    rng: random.Random,
    index: int,
    split: str,
    target_field: str,
    language: str,
) -> dict:
    """Place similarly shaped numeric candidates together in one record."""
    alias_mode = "validation" if split == "ood_validation" else split == "ood"
    fields = [
        "display_name", "phone", "password", "platform_id", "port",
        "other", "unresolved", "ip_address", "username", "email", "email",
        "website_url", "admin_url", "role",
    ]
    pairs = []
    target_value = ""
    format_pool = OOD_RECORD_FORMATS if split in {"test", "ood", "ood_validation"} else RECORD_FORMATS
    for position, field_name in enumerate(fields):
        pair, value = render_pair(
            rng,
            field_name,
            index + position * 7919,
            language,
            ood_alias=(alias_mode if field_name == target_field else False),
            target=field_name == target_field and not any(
                prior == target_field for prior in fields[:position]
            ),
            format_name=rng.choice(format_pool),
        )
        pairs.append(pair)
        if field_name == target_field and not target_value:
            target_value = value

    rng.shuffle(pairs)
    text = rng.choice(["\n", " | ", " ; ", "\t", " || "]).join(pairs)
    return {
        "text": text,
        "label": target_field,
        "target_value": target_value,
        "language": language,
        "schema_version": SCHEMA_VERSION,
        "case": "numeric-collision-composite",
        "ood_alias": bool(alias_mode),
    }


def make_sample(rng: random.Random, index: int, split: str, field: str) -> dict:
    language = choose_language(rng)
    if field in NUMERIC_COLLISION_FIELDS and rng.random() < 0.72:
        return _make_numeric_collision_sample(rng, index, split, field, language)
    ood_alias = "validation" if split == "ood_validation" else split == "ood"
    if split in {"test", "validation"} and rng.random() < 0.18:
        return _make_admin_composite(rng, index, language, ood_alias=(split == "test" and rng.random() < 0.5))

    target_format = rng.choice(OOD_RECORD_FORMATS if split in {"test", "ood", "ood_validation"} else RECORD_FORMATS)
    target_pair, value = render_pair(
        rng, field, index, language,
        ood_alias=ood_alias,
        target=True,
        format_name=target_format,
    )

    neighbor_count = rng.randint(2, 7) if split in {"test", "ood"} else rng.randint(1, 5)
    other_fields = [name for name in LABELS if name != field]
    neighbors = []
    for neighbor_index in range(neighbor_count):
        neighbor_field = rng.choice(other_fields)
        neighbor_language = language if rng.random() < 0.82 else choose_language(rng)
        pair, _ = render_pair(
            rng, neighbor_field, index + rng.randint(1, 90000),
            neighbor_language,
            ood_alias=False,
            target=False,
        )
        neighbors.append(pair)

    position = rng.randrange(len(neighbors) + 1)
    parts = neighbors[:position] + [target_pair] + neighbors[position:]
    if split in {"test", "ood"}:
        joiner = rng.choice(["\n", " | ", "\t", " ; ", " || ", "    "])
    else:
        joiner = rng.choice(ROW_JOINERS)
    text = joiner.join(parts)

    # Add realistic noise and a few unlabeled fragments, without changing
    # which exact candidate is annotated as the training target.
    if rng.random() < 0.25:
        text += rng.choice(["\nStatus: active", " ; source=synthetic", " | imported=true", "\n---"])
    if field == "email" and rng.random() < 0.35:
        extra_email = f"alternate{index % 100000:05d}@example.invalid"
        insert_at = text.find(TARGET_CLOSE) + len(TARGET_CLOSE)
        text = text[:insert_at] + rng.choice([" ; ", ", ", " | "]) + extra_email + text[insert_at:]

    return {
        "text": text,
        "label": field,
        "target_value": value,
        "language": language,
        "schema_version": SCHEMA_VERSION,
        "case": "synthetic-multilingual-context",
        "ood_alias": ood_alias,
    }


def generate_samples(count: int, seed: int, split: str) -> list[dict]:
    if split not in {"train", "validation", "test", "ood", "ood_validation"}:
        raise ValueError(f"Unknown split: {split}")
    rng = random.Random(seed)
    fields = LABELS * ((count + len(LABELS) - 1) // len(LABELS))
    rng.shuffle(fields)
    samples = [
        make_sample(rng, seed * 100000 + i, split, fields[i])
        for i in range(count)
    ]
    rng.shuffle(samples)
    return samples


def write_jsonl(samples: list[dict], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for sample in samples:
            handle.write(json.dumps(sample, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, default=24000)
    parser.add_argument("--validation", type=int, default=3400)
    parser.add_argument("--test", type=int, default=5100)
    parser.add_argument("--ood", type=int, default=5100)
    parser.add_argument("--ood-validation", type=int, default=1700)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--output", type=Path, default=Path("artifacts/data"))
    args = parser.parse_args()

    splits = {
        "train": generate_samples(args.train, args.seed, "train"),
        "validation": generate_samples(args.validation, args.seed + 1, "validation"),
        "test": generate_samples(args.test, args.seed + 2, "test"),
        "ood_validation": generate_samples(args.ood_validation, args.seed + 3, "ood_validation"),
        "ood": generate_samples(args.ood, args.seed + 4, "ood"),
    }
    for name, samples in splits.items():
        write_jsonl(samples, args.output / f"{name}.jsonl")
        counts = {}
        languages = {}
        for sample in samples:
            counts[sample["label"]] = counts.get(sample["label"], 0) + 1
            languages[sample["language"]] = languages.get(sample["language"], 0) + 1
        print(f"{name}: {len(samples)} candidates; languages={json.dumps(languages)}; labels={json.dumps(counts)}")


if __name__ == "__main__":
    main()
