import os
import re

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def generate_keypair() -> tuple[str, str]:
    """Return the private seed and public key as 32-byte hex values."""
    key = Ed25519PrivateKey.generate()
    return key.private_bytes_raw().hex(), key.public_key().public_bytes_raw().hex()


def sign_raw_payload(raw_payload: bytes) -> str:
    private_hex = os.getenv("ED25519_PRIVATE_KEY_HEX", "")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", private_hex):
        raise ValueError("ED25519_PRIVATE_KEY_HEX must contain a 32-byte private seed")
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))
    public_hex = os.getenv("ED25519_PUBLIC_KEY_HEX", "")
    if public_hex and public_hex.lower() != key.public_key().public_bytes_raw().hex():
        raise ValueError("ED25519_PUBLIC_KEY_HEX does not match the signing key")
    return key.sign(raw_payload).hex()
