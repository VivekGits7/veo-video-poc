"""Encryption service using Fernet symmetric encryption for API keys."""

from cryptography.fernet import Fernet, InvalidToken

from config import settings
from logger import get_logger

logger = get_logger(__name__)

_fernet = None


def _get_fernet() -> Fernet:
    """Get Fernet instance (singleton)."""
    global _fernet
    if _fernet is None:
        if not settings.ENCRYPTION_KEY:
            raise RuntimeError(
                "ENCRYPTION_KEY not set. Generate one with: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        _fernet = Fernet(settings.ENCRYPTION_KEY.encode())
    return _fernet


def encrypt(plain_text: str) -> str:
    """Encrypt a string and return base64-encoded ciphertext."""
    f = _get_fernet()
    return f.encrypt(plain_text.encode()).decode()


def decrypt(cipher_text: str) -> str:
    """Decrypt a base64-encoded ciphertext and return plain string."""
    try:
        f = _get_fernet()
        return f.decrypt(cipher_text.encode()).decode()
    except InvalidToken:
        logger.error("Failed to decrypt value — invalid token or wrong ENCRYPTION_KEY")
        raise ValueError("Decryption failed. ENCRYPTION_KEY may have changed.")


def mask_api_key(key: str) -> str:
    """Mask an API key for display: show first 8 and last 4 chars."""
    if len(key) <= 12:
        return key[:4] + "***" + key[-2:]
    return key[:8] + "***" + key[-4:]
