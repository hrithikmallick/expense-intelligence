import hashlib
import hmac
import secrets

from cryptography.fernet import Fernet, InvalidToken

from app.config import oauth_token_key

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LENGTH = 32


def hash_password(password: str) -> str:
    """Returns a self-describing scrypt hash: scrypt$n$r$p$salt$key."""
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=KEY_LENGTH
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt, expected = bytes.fromhex(parts[4]), bytes.fromhex(parts[5])
    except ValueError:
        return False
    key = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=len(expected))
    return hmac.compare_digest(key, expected)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_fingerprint(token: str) -> str:
    """Only the fingerprint is stored, so a database leak cannot replay sessions."""
    return hashlib.sha256(token.encode()).hexdigest()


def token_cipher() -> Fernet:
    key = oauth_token_key()
    if not key:
        raise ValueError("OAUTH_TOKEN_KEY is required to store OAuth refresh tokens")
    return Fernet(key.encode())


def encrypt_token(token: str) -> str:
    """Stores refresh tokens encrypted at rest."""
    return token_cipher().encrypt(token.encode()).decode()


def decrypt_token(encrypted: str) -> str | None:
    try:
        return token_cipher().decrypt(encrypted.encode()).decode()
    except (InvalidToken, ValueError):
        return None
