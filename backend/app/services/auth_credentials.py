import re
from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe

EMAIL_PATTERN = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
REFRESH_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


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
    salt, expected = (bytes(16), bytes(32))
    if stored_hash is not None:
        salt_hex, key_hex = stored_hash.split(":")
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(key_hex)
    valid = compare_digest(_password_key(password, salt), expected)
    return valid and stored_hash is not None


def refresh_digest(token: str) -> str | None:
    if REFRESH_PATTERN.fullmatch(token) is None:
        return None
    return sha256(token.encode("ascii")).hexdigest()


def new_refresh() -> tuple[str, str]:
    token = token_urlsafe(32)
    return token, sha256(token.encode("ascii")).hexdigest()
