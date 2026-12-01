"""
Unit Test: Kiểm chứng đường ống Vendor C (QAS-04 Modifiability / Interoperability)
Chứng minh payload LoRaWAN của Vendor C đi qua Anti-Corruption Layer (normalize_to_cdm_v1),
được lưu đúng chuẩn CDM v1 vào TSDBStorage (idempotent) và phát hiện cảnh báo bởi CEPAlertDetector
mà không cần sửa đổi bất kỳ dòng code nào ở Stream Processor, TSDB hay Device Shadow.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "cloud-ingestion")))

from adapters.acl_normalizer import normalize_to_cdm_v1
from tsdb.tsdb_storage import TSDBStorage
from alert_engine.cep_detector import CEPAlertDetector


class TestVendorCPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "vendor_c_tsdb.db")
        self.tsdb = TSDBStorage(db_path=self.db_path)
        self.cep = CEPAlertDetector(suppression_sec=0.0)

    def tearDown(self):
        for ext in ("", "-wal", "-shm"):
            p = self.db_path + ext
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        try:
            os.rmdir(self.tmp_dir)
        except OSError:
            pass

    def test_vendor_c_normalizes_stores_in_tsdb_and_triggers_alert(self):
        raw_vendor_c = {
            "lora_eui": "LORA-C-0042",
            "fcnt": 108,
            "rx_epoch": 1795075000.0,
            "frame_uid": "msg_lora_c_0042_108",
            "temp_k": 315.65,        # 42.5°C (> 40°C -> HIGH_TEMP alert)
            "vwc_permille": 325.0,   # 32.5% soil moisture
            "vbat_mv": 3150.0,       # 12.5% battery (< 15% -> LOW_BATTERY alert)
            "rh_pct": 64.0,
            "plot_id": "Zone_C_CaPhe",
        }

        # 1. Normalize via ACL
        cdm = normalize_to_cdm_v1(raw_vendor_c)
        self.assertEqual(cdm["vendor"], "vendor_c")
        self.assertEqual(cdm["schema_version"], "1.0")
        self.assertEqual(cdm["device_id"], "LORA-C-0042")
        self.assertEqual(cdm["temperature"], 42.5)
        self.assertEqual(cdm["soil_moisture"], 32.5)
        self.assertEqual(cdm["battery_pct"], 12.5)

        # 2. Insert into TSDB (and verify idempotency on duplicate)
        self.assertTrue(self.tsdb.insert_telemetry(cdm))
        self.assertFalse(self.tsdb.insert_telemetry(cdm))
        self.assertEqual(self.tsdb.count_messages(), 1)

        stored = self.tsdb.get_recent_readings(limit=1)[0]
        self.assertEqual(stored["device_id"], "LORA-C-0042")
        self.assertEqual(stored["vendor"], "vendor_c")
        self.assertAlmostEqual(stored["temperature"], 42.5, places=1)
        self.assertAlmostEqual(stored["battery_pct"], 12.5, places=1)

        # 3. Pass through CEP Alert Engine without any modification to CEP
        alerts = self.cep.check_telemetry(cdm)
        alert_types = {a["alert_type"] for a in alerts}
        self.assertIn("LOW_BATTERY", alert_types)
        self.assertIn("HIGH_TEMPERATURE", alert_types)


if __name__ == "__main__":
    unittest.main()
