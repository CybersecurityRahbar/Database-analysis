"""Label schema shared by the compact candidate classifier."""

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
    "platform",
    "other",
]
LABEL_TO_ID = {name: index for index, name in enumerate(LABELS)}
ID_TO_LABEL = {index: name for name, index in LABEL_TO_ID.items()}
SCHEMA_VERSION = 2
PAD_BYTE_ID = 0
BYTE_OFFSET = 1
VOCAB_SIZE = 257
TARGET_OPEN = "<VALUE>"
TARGET_CLOSE = "</VALUE>"
