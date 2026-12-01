"""
Smoke Test: Kiểm tra import và khởi tạo toàn bộ các thành phần microservice trong AgriSense
"""
import unittest
import os
import sys

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "cloud-ingestion"))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "edge-gateway"))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "device-shadow-svc"))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "sensor-simulator"))

# Tự động sinh cặp khóa nếu chưa tồn tại
pubkey_path = os.path.join(REPO_DIR, "certs_and_keys", "cloud_ed25519_public.pem")
privkey_path = os.path.join(REPO_DIR, "certs_and_keys", "cloud_ed25519_private.pem")
if not os.path.exists(pubkey_path) or not os.path.exists(privkey_path):
    sys.path.insert(0, os.path.join(REPO_DIR, "certs_and_keys"))
    import generate_keys
    generate_keys.generate_ed25519_keypair()

class SmokeTestComponents(unittest.TestCase):
    def test_01_cloud_ingestion_imports(self):
        """Smoke test: Cloud Ingestion module imports and initializes."""
        from adapters.acl_normalizer import normalize_to_cdm_v1
        from adapters.vendor_c_adapter import adapt_vendor_c_to_cdm_v1
        from alert_engine.cep_detector import CEPAlertDetector
        from tsdb.tsdb_storage import TSDBStorage

        cep = CEPAlertDetector(suppression_sec=1800.0)
        self.assertIsNotNone(cep)

        # Test normalize
        raw = {"vendor": "vendor_c", "lora_eui": "smoke_1", "fcnt": 1, "temp_k": 300.0}
        cdm = normalize_to_cdm_v1(raw)
        self.assertEqual(cdm["vendor"], "vendor_c")

    def test_02_edge_gateway_imports(self):
        """Smoke test: Edge Gateway components import and initialize."""
        from storage.sqlite_outbox import SQLiteOutboxBuffer
        from rule_engine.evaluator import LocalRuleEngine
        from actuator.command_validator import CommandValidator

        rule = LocalRuleEngine(trigger_threshold=40.0, clear_threshold=50.0)
        self.assertEqual(rule.valve_state, "CLOSED")

        pubkey_path = os.path.join(REPO_DIR, "certs_and_keys", "cloud_ed25519_public.pem")
        validator = CommandValidator(public_key_path=pubkey_path)
        self.assertIsNotNone(validator.public_key)

    def test_03_device_shadow_imports(self):
        """Smoke test: Device Shadow components import and initialize."""
        from security.signer import CommandSigner
        privkey_path = os.path.join(REPO_DIR, "certs_and_keys", "cloud_ed25519_private.pem")
        signer = CommandSigner(private_key_path=privkey_path)
        self.assertIsNotNone(signer.private_key)

    def test_04_sensor_simulator_imports(self):
        """Smoke test: Sensor simulator functions import."""
        from main import generate_sensor_reading
        reading = generate_sensor_reading("sensor_smoke_01", 1, is_vendor_b=False)
        self.assertEqual(reading["device_id"], "sensor_smoke_01")
        self.assertIn("soil_moisture", reading)

if __name__ == "__main__":
    unittest.main()
