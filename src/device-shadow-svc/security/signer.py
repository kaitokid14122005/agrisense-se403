"""
Ed25519 Command Signer (Cloud KMS Simulator)
- Ký lệnh điều khiển bằng Private Key của Cloud
- Sinh Nonce ngẫu nhiên & đính kèm Timestamp UTC, TTL 900s
"""
import time
import json
import uuid
from typing import Dict, Any
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

class CommandSigner:
    def __init__(self, private_key_path: str):
        self.private_key_path = private_key_path
        self.private_key = None
        self._load_private_key()

    def _load_private_key(self):
        try:
            with open(self.private_key_path, "rb") as f:
                self.private_key = serialization.load_pem_private_key(f.read(), password=None)
            print(f"[Signer] Đã nạp Cloud Private Key từ: {self.private_key_path}")
        except Exception as e:
            print(f"[Signer Warning] Không nạp được Private Key ({self.private_key_path}): {e}")

    @staticmethod
    def canonical_bytes(payload: Dict[str, Any]) -> bytes:
        signable_dict = {
            "cmd_id": str(payload.get("cmd_id", "")),
            "target": str(payload.get("target", "")),
            "action": str(payload.get("action", "")),
            "duration_sec": int(payload.get("duration_sec", 600)),
            "timestamp": int(payload.get("timestamp", 0)),
            "nonce": str(payload.get("nonce", "")),
            "ttl_seconds": int(payload.get("ttl_seconds", 900))
        }
        canonical_str = json.dumps(signable_dict, sort_keys=True, separators=(',', ':'))
        return canonical_str.encode("utf-8")

    def create_signed_command(self, target: str, action: str, duration_sec: int = 600, ttl_seconds: int = 900) -> Dict[str, Any]:
        """Tạo lệnh điều khiển van hoàn chỉnh có chữ ký số Ed25519."""
        cmd_id = f"cmd_{uuid.uuid4().hex[:12]}"
        nonce = f"nonce_{uuid.uuid4().hex}"
        now_ts = int(time.time())

        cmd_payload = {
            "cmd_id": cmd_id,
            "target": target,
            "action": action,
            "duration_sec": duration_sec,
            "timestamp": now_ts,
            "nonce": nonce,
            "ttl_seconds": ttl_seconds
        }

        if not self.private_key:
            cmd_payload["signature"] = "UNSIGNED_KEY_MISSING"
            return cmd_payload

        signable_bytes = self.canonical_bytes(cmd_payload)
        sig_bytes = self.private_key.sign(signable_bytes)
        cmd_payload["signature"] = sig_bytes.hex()
        return cmd_payload
