"""
Unit Tests cho Device Shadow OCC / Local Safety Override, Cảm biến ánh sáng (light_lux),
Báo cáo mùa vụ và Sổ cái Hash-Chain bất biến (QAS-04, QAS-05, QAS-06).
"""
import os
import sqlite3
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "cloud-ingestion")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "device-shadow-svc")))

from adapters.acl_normalizer import normalize_to_cdm_v1
from tsdb.tsdb_storage import TSDBStorage
from shadow_manager import ShadowManager


class TestShadowAndExtendedFeatures(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "features_tsdb.db")
        self.tsdb = TSDBStorage(db_path=self.db_path)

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

    def test_shadow_occ_conflict_and_edge_safety_override(self):
        mgr = ShadowManager()
        mgr.register_device("sensor_0100", zone="Zone_B_DuaLuoi", farm_id="quangnam_01")
        self.assertIn("sensor_0100", mgr.list_devices())

        # Cloud đặt desired = OPEN (version 1 -> 2)
        sh = mgr.set_desired_state("valve_main", "OPEN")
        self.assertEqual(sh["version"], 2)
        self.assertEqual(sh["delta"], {"state": "OPEN"})

        # Cập nhật cũ với expected_version = 1 < 2 phải bị từ chối (OCC)
        conflict = mgr.apply_reported_state("valve_main", "CLOSED", expected_version=1)
        self.assertFalse(conflict["accepted"])
        self.assertEqual(conflict["reason"], "VERSION_CONFLICT")

        # Edge Local Safety Override phải ghi đè được desired về CLOSED và xóa delta
        reconciled = mgr.apply_reported_state(
            "valve_main",
            "CLOSED",
            override_reason="LOCAL_RAIN_SAFETY_INTERLOCK",
        )
        self.assertTrue(reconciled["accepted"])
        self.assertEqual(reconciled["reconciled"], "EDGE_SAFETY_OVERRIDE")
        self.assertEqual(reconciled["shadow"]["desired"]["state"], "CLOSED")
        self.assertIsNone(reconciled["shadow"]["delta"])

    def test_light_lux_normalization_and_seasonal_report(self):
        now = time.time()
        vendor_a = normalize_to_cdm_v1({
            "message_id": "msg_light_a1",
            "device_id": "sensor_0001",
            "seq_num": 1,
            "timestamp": now,
            "soil_moisture": 48.0,
            "temperature": 29.0,
            "humidity": 72.0,
            "light_lux": 32000.0,
            "battery_pct": 95.0,
            "zone": "Zone_A_Rau",
            "vendor": "vendor_a",
        })
        vendor_b = normalize_to_cdm_v1({
            "packet_id": "msg_light_b1",
            "station_code": "sensor_0951",
            "sequence": 1,
            "timestamp": now,
            "temp_f": 86.0,
            "moist_ratio": 0.52,
            "air_hum_pct": 68.0,
            "solar_lux": 40000.0,
            "battery_level": 90.0,
            "farm_zone": "Zone_A_Rau",
            "vendor": "vendor_b",
        })
        self.assertEqual(vendor_a["light_lux"], 32000.0)
        self.assertEqual(vendor_b["light_lux"], 40000.0)

        self.tsdb.insert_telemetry(vendor_a)
        self.tsdb.insert_telemetry(vendor_b)
        zones = self.tsdb.get_zone_summary()
        self.assertEqual(len(zones), 1)
        self.assertEqual(zones[0]["avg_light_lux"], 36000.0)

        report = self.tsdb.get_seasonal_report(days=7)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]["readings_count"], 2)
        self.assertEqual(report[0]["avg_light_lux"], 36000.0)

    def test_traceability_hash_chain_detects_tampering(self):
        self.tsdb.append_ledger_event(
            batch_id="BATCH-QN-2026-01",
            farm_id="quangnam_01",
            activity_type="IRRIGATION_EVENT",
            details={"liters": 120, "zone": "Zone_B_DuaLuoi"},
            actor_id="edge_gateway",
            recorded_at=1795000100.0,
        )
        self.tsdb.append_ledger_event(
            batch_id="BATCH-QN-2026-01",
            farm_id="quangnam_01",
            activity_type="HARVEST_READY",
            details={"phi_days_ok": True},
            actor_id="agronomist_01",
            recorded_at=1795000200.0,
        )
        ok_check = self.tsdb.verify_ledger_chain("BATCH-QN-2026-01")
        self.assertTrue(ok_check["valid"])
        self.assertEqual(ok_check["checked_records"], 2)

        # Giả lập sửa dữ liệu hồi tố trực tiếp trong DB
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE crop_activity_ledger SET details = '{\"liters\": 999}' WHERE ledger_index = 1;")
            conn.commit()

        tamper_check = self.tsdb.verify_ledger_chain("BATCH-QN-2026-01")
        self.assertFalse(tamper_check["valid"])
        self.assertIn(1, tamper_check["broken_indices"])


if __name__ == "__main__":
    unittest.main()
