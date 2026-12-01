"""
Unit Test: Bảo mật, Chữ ký số Ed25519, Chống Replay Nonce & TTL
"""
import sys
import os
import unittest
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "edge-gateway")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "device-shadow-svc")))

from actuator.command_validator import CommandValidator
from security.signer import CommandSigner
from ota.ota_verifier import OTAVerifier
from ota_server.ota_signer import OTASigner

KEY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "certs_and_keys"))
PRIV_KEY = os.path.join(KEY_DIR, "cloud_ed25519_private.pem")
PUB_KEY = os.path.join(KEY_DIR, "cloud_ed25519_public.pem")

class TestSecurityAndCrypto(unittest.TestCase):
    def setUp(self):
        self.signer = CommandSigner(private_key_path=PRIV_KEY)
        self.validator = CommandValidator(public_key_path=PUB_KEY)
        self.ota_signer = OTASigner(private_key_path=PRIV_KEY)
        self.ota_verifier = OTAVerifier(public_key_path=PUB_KEY)

    def test_valid_command_signature_verifies_ok(self):
        """Lệnh hợp lệ do Cloud ký phải được Gateway xác nhận thành công."""
        cmd = self.signer.create_signed_command(
            target="valve_zone_1",
            action="OPEN",
            duration_sec=600,
            ttl_seconds=900
        )
        is_valid, reason = self.validator.validate_command(cmd, current_time=time.time())
        self.assertTrue(is_valid)
        self.assertEqual(reason, "VALID_COMMAND")

    def test_tampered_command_fails_verification(self):
        """Lệnh bị kẻ xấu sửa đổi tham số (ví dụ đổi action hoặc target) phải bị TỪ CHỐI."""
        cmd = self.signer.create_signed_command(target="valve_zone_1", action="OPEN")
        # Kẻ tấn công sửa action thành CLOSE nhưng không có Private Key để ký lại
        cmd["action"] = "CLOSE"
        is_valid, reason = self.validator.validate_command(cmd, current_time=time.time())
        self.assertFalse(is_valid)
        self.assertIn("INVALID_SIGNATURE", reason)

    def test_replay_attack_rejected(self):
        """Gói tin cũ bị phát lại (cùng nonce) phải bị chặn bởi Nonce Cache."""
        cmd = self.signer.create_signed_command(target="valve_zone_1", action="OPEN")
        now = time.time()

        # Lần 1: Chấp nhận
        ok1, _ = self.validator.validate_command(cmd, current_time=now)
        self.assertTrue(ok1)

        # Lần 2: Kẻ tấn công phát lại cùng bản tin đó 10 giây sau
        ok2, reason2 = self.validator.validate_command(cmd, current_time=now + 10.0)
        self.assertFalse(ok2)
        self.assertIn("REPLAY_ATTACK_DETECTED", reason2)

    def test_expired_ttl_command_rejected(self):
        """Lệnh bị trễ mạng quá hạn TTL (ví dụ sau 120s > 60s TTL) phải bị TỰ ĐỘNG HỦY."""
        now = time.time()
        cmd = self.signer.create_signed_command(target="valve_zone_1", action="OPEN", ttl_seconds=60)
        cmd["timestamp"] = now

        # Thử xác minh sau 120 giây (trong window 300s nhưng đã quá TTL 60s)
        is_valid, reason = self.validator.validate_command(cmd, current_time=now + 120.0)
        self.assertFalse(is_valid)
        self.assertIn("Command expired by TTL", reason)

    def test_ota_firmware_signing_and_verification(self):
        """Firmware ký bằng Private Key phải được xác nhận; firmware giả mạo phải bị từ chối."""
        firmware_bytes = b"print('AgriSense Firmware v2.1.0-release')"
        ota_pkg = self.ota_signer.sign_firmware(firmware_bytes, version="v2.1.0")

        # 1. Xác minh firmware xịn
        ok, msg = self.ota_verifier.verify_firmware(firmware_bytes, ota_pkg["signature_hex"])
        self.assertTrue(ok)
        self.assertIn("FIRMWARE_VERIFIED_OK", msg)

        # 2. Xác minh firmware bị sửa 1 ký tự
        tampered_firmware = b"print('AgriSense Firmware v2.1.0-HACKED!!')"
        ok_tampered, msg_tampered = self.ota_verifier.verify_firmware(tampered_firmware, ota_pkg["signature_hex"])
        self.assertFalse(ok_tampered)
        self.assertIn("FIRMWARE_SIGNATURE_INVALID", msg_tampered)

if __name__ == "__main__":
    unittest.main()
