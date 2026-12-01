"""
Xác thực Chữ ký Lệnh Điều khiển Van & Chống Replay (Ed25519)
- Xác thực chữ ký số bằng Public Key của Cloud.
- Kiểm tra Nonce trượt 15 phút (Anti-Replay).
- Kiểm tra Timestamp Window (300s) & TTL quá hạn.
"""
import time
import json
from typing import Dict, Any, Tuple, Optional
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature

class CommandValidator:
    def __init__(self, public_key_path: str):
        self.public_key_path = public_key_path
        self.public_key: Optional[ed25519.Ed25519PublicKey] = None
        self._load_public_key()
        # Bộ đệm Nonce: {nonce: expiration_timestamp}
        self.nonce_cache: Dict[str, float] = {}
        self.nonce_retention_sec: float = 900.0  # 15 phút

    def _load_public_key(self):
        try:
            with open(self.public_key_path, "rb") as f:
                self.public_key = serialization.load_pem_public_key(f.read())
            print(f"[Actuator] Đã nạp Cloud Public Key từ: {self.public_key_path}")
        except Exception as e:
            print(f"[Actuator Warning] Không nạp được Public Key ({self.public_key_path}): {e}")

    def _clean_expired_nonces(self, now: float):
        expired = [n for n, exp in self.nonce_cache.items() if exp <= now]
        for n in expired:
            del self.nonce_cache[n]

    @staticmethod
    def canonical_bytes(payload: Dict[str, Any]) -> bytes:
        """Tạo chuỗi bytes chuẩn tắc để ký và xác minh chữ ký."""
        # Chỉ ký các trường nội dung cốt lõi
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

    def validate_command(self, cmd: Dict[str, Any], current_time: Optional[float] = None) -> Tuple[bool, str]:
        """
        Xác minh tính hợp lệ của lệnh điều khiển van.
        Trả về: (is_valid, reason)
        """
        now = current_time if current_time is not None else time.time()
        self._clean_expired_nonces(now)

        # 1. Kiểm tra cấu trúc bản tin
        required_fields = ["cmd_id", "target", "action", "timestamp", "nonce", "ttl_seconds", "signature"]
        for rf in required_fields:
            if rf not in cmd:
                return False, f"Missing required field: {rf}"

        cmd_ts = float(cmd["timestamp"])
        nonce = str(cmd["nonce"])
        ttl_sec = float(cmd["ttl_seconds"])
        sig_hex = str(cmd["signature"])

        # 2. Kiểm tra Timestamp Window (chênh lệch tối đa 300 giây)
        if abs(now - cmd_ts) > 300.0:
            return False, f"Timestamp out of 300s window (drift={abs(now - cmd_ts):.1f}s)"

        # 3. Kiểm tra Command TTL (Nếu mạng phục hồi sau khi lệnh đã quá hạn)
        if now - cmd_ts > ttl_sec:
            return False, f"Command expired by TTL ({now - cmd_ts:.1f}s > {ttl_sec}s)"

        # 4. Kiểm tra Nonce chống Replay Attack
        if nonce in self.nonce_cache:
            return False, f"REPLAY_ATTACK_DETECTED: Nonce {nonce} already processed"

        # 5. Xác minh Chữ ký số Ed25519
        if not self.public_key:
            return False, "Public key not initialized"

        try:
            sig_bytes = bytes.fromhex(sig_hex)
            signable_bytes = self.canonical_bytes(cmd)
            self.public_key.verify(sig_bytes, signable_bytes)
        except (InvalidSignature, ValueError) as e:
            return False, f"INVALID_SIGNATURE: Cryptographic verification failed ({e})"

        # Ghi nhận Nonce hợp lệ vào cache trượt 15 phút
        self.nonce_cache[nonce] = now + self.nonce_retention_sec
        return True, "VALID_COMMAND"
