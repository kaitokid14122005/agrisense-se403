"""
OTA Firmware Verification Module (Ed25519 + SHA-256)
- Xác thực mã băm SHA-256 của file nhị phân firmware.
- Xác thực chữ ký số Ed25519 của Cloud KMS.
"""
import hashlib
from typing import Tuple
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature

class OTAVerifier:
    def __init__(self, public_key_path: str):
        self.public_key_path = public_key_path
        self.public_key = None
        self._load_public_key()

    def _load_public_key(self):
        try:
            with open(self.public_key_path, "rb") as f:
                self.public_key = serialization.load_pem_public_key(f.read())
        except Exception as e:
            print(f"[OTA] Cannot load public key: {e}")

    def verify_firmware(self, binary_data: bytes, signature_hex: str) -> Tuple[bool, str]:
        if not self.public_key:
            return False, "OTA Public Key not available"

        # 1. Tính mã băm SHA-256 của file firmware
        sha256_hash = hashlib.sha256(binary_data).digest()

        # 2. Xác minh chữ ký Ed25519 trên mã băm
        try:
            sig_bytes = bytes.fromhex(signature_hex)
            self.public_key.verify(sig_bytes, sha256_hash)
            return True, f"FIRMWARE_VERIFIED_OK: SHA256={hashlib.sha256(binary_data).hexdigest()[:16]}..."
        except (InvalidSignature, ValueError) as e:
            return False, f"FIRMWARE_SIGNATURE_INVALID: {e}"
