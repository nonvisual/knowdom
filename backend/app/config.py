import os
import re


def database_url() -> str:
    port = os.environ.get("KNOWDOM_POSTGRES_PORT", "55432")
    return os.environ.get(
        "KNOWDOM_DATABASE_URL",
        f"postgresql://knowdom:knowdom@127.0.0.1:{port}/knowdom",
    )


def parent_auth_key() -> bytes | None:
    value = os.environ.get("KNOWDOM_PARENT_AUTH_KEY")
    if value is None:
        return None
    if re.fullmatch(r"[a-fA-F0-9]{64}", value) is None:
        raise ValueError("KNOWDOM_PARENT_AUTH_KEY must contain exactly 64 hexadecimal characters.")
    return bytes.fromhex(value)
