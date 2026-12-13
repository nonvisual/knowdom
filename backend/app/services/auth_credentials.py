import re
from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe

EMAIL_PATTERN = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
REFRESH_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
PASSWORD_HASH_PATTERN = re.compile(r"[a-f0-9]{32}:[a-f0-9]{64}")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def valid_email(email: str) -> bool:
    return len(email) <= 254 and EMAIL_PATTERN.fullmatch(email) is not None


def _password_key(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, dklen=32, maxmem=64 * 2**20)


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    return f"{salt.hex()}:{_password_key(password, salt).hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if stored_hash is None or PASSWORD_HASH_PATTERN.fullmatch(stored_hash) is None:
        _password_key(password, bytes(16))
        return False
    salt_hex, key_hex = stored_hash.split(":")
    return compare_digest(_password_key(password, bytes.fromhex(salt_hex)), bytes.fromhex(key_hex))


def refresh_digest(token: str) -> str | None:
    if REFRESH_PATTERN.fullmatch(token) is None:
        return None
    return sha256(token.encode("ascii")).hexdigest()


def new_refresh() -> tuple[str, str]:
    token = token_urlsafe(32)
    return token, sha256(token.encode("ascii")).hexdigest()
