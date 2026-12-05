"""Field-level encryption for clinic records; equality indexes use deterministic AES-SIV."""

import base64
import hashlib
import os
from functools import lru_cache
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESSIV
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator


@lru_cache
def cipher():
    key = os.getenv("CLINIC_DATA_KEY")
    if key:
        return AESSIV(base64.urlsafe_b64decode(key))
    # Standalone demos keep one durable key next to the database.
    from database import engine

    if engine.url.get_backend_name() != "sqlite":
        raise RuntimeError(
            "Set CLINIC_DATA_KEY to a base64-encoded 64-byte key for this database"
        )
    location = Path(engine.url.database).resolve().parent / ".clinic-data.key"
    try:
        with location.open("xb") as target:
            target.write(os.urandom(64))
    except FileExistsError:
        pass
    return AESSIV(location.read_bytes())


class PrivateText(TypeDecorator):
    impl = Text
    cache_ok = True

    def __init__(self, field):
        super().__init__()
        self.field = field

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        encrypted = cipher().encrypt(value.encode(), [self.field.encode()])
        return "siv1." + base64.urlsafe_b64encode(encrypted).decode()

    def process_result_value(self, value, dialect):
        if value is None or not value.startswith("siv1."):
            return value
        data = base64.urlsafe_b64decode(value[5:])
        return cipher().decrypt(data, [self.field.encode()]).decode()
