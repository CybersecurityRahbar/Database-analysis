"""Versioned label schema for compact multilingual record understanding."""

LABELS = [
    "unresolved",
    "display_name",
    "account_name",
    "username",
    "phone",
    "email",
    "password",
    "platform_id",
    "url",
    "website_url",
    "admin_url",
    "platform",
    "ip_address",
    "port",
    "role",
    "server",
    "other",
]
LABEL_TO_ID = {name: index for index, name in enumerate(LABELS)}
ID_TO_LABEL = {index: name for name, index in LABEL_TO_ID.items()}

# Incremented because the classifier now distinguishes website/admin links,
# host addresses, ports, and account roles.
SCHEMA_VERSION = 3

PAD_BYTE_ID = 0
BYTE_OFFSET = 1
TARGET_START_ID = 257
TARGET_END_ID = 258
VOCAB_SIZE = 259
TARGET_OPEN = "<VALUE>"
TARGET_CLOSE = "</VALUE>"
DEFAULT_CONFIDENCE_THRESHOLD = 0.78
MAX_SEQUENCE_BYTES = 1536
