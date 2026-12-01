"""
OTA Firmware Signer (Cloud Build Server)
- Ký mã băm SHA-256 của file nhị phân firmware bằng Private Key Ed25519
"""
import hashlib
from typing import Dict, Any, Tuple
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

class OTASigner:
    def __init__(self, private_key_path: str):
        self.private_key_path = private_key_path
        self.private_key = None
        self._load_private_key()

    def _load_private_key(self):
        try:
            with open(self.private_key_path, "rb") as f:
                self.private_key = serialization.load_pem_private_key(f.read(), password=None)
        except Exception as e:
            print(f"[OTA Signer] Error loading private key: {e}")

    def sign_firmware(self, binary_data: bytes, version: str) -> Dict[str, Any]:
        sha256_hash = hashlib.sha256(binary_data).digest()
        sha256_hex = hashlib.sha256(binary_data).hexdigest()

        if not self.private_key:
            raise RuntimeError("Private key not loaded")

        sig_bytes = self.private_key.sign(sha256_hash)
        return {
            "version": version,
            "binary_size": len(binary_data),
            "sha256": sha256_hex,
            "signature_hex": sig_bytes.hex()
        }
