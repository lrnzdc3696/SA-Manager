"""
Encrypts/decrypts the Grok API key before it touches the database, so a
database dump/backup file doesn't expose the key in plaintext.

Uses Fernet (symmetric encryption) with a key derived from Django's
SECRET_KEY. This is defense-in-depth, not a substitute for OS-level file
permissions on the .env file itself.
"""
import base64
import hashlib
from django.conf import settings
from cryptography.fernet import Fernet


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_value(plain_text: str) -> str:
    if not plain_text:
        return ""
    return _get_fernet().encrypt(plain_text.encode()).decode()


def decrypt_value(encrypted_text: str) -> str:
    if not encrypted_text:
        return ""
    return _get_fernet().decrypt(encrypted_text.encode()).decode()
