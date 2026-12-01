"""
Unit Test: Khử trùng lặp (Dedup) bằng message_id & Thứ tự Tuần tự
"""
import sys
import os
import unittest
import tempfile
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "cloud-ingestion")))

from tsdb.tsdb_storage import TSDBStorage

class TestDedupAndOrdering(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_tsdb.db")
        self.tsdb = TSDBStorage(db_path=self.db_path)

    def tearDown(self):
        try:
            os.remove(self.db_path)
            os.rmdir(self.temp_dir)
        except Exception:
            pass

    def test_idempotent_dedup_on_same_message_id(self):
        """Chèn lặp cùng một message_id nhiều lần -> TSDB chỉ lưu duy nhất 1 bản ghi."""
        telemetry = {
            "message_id": "msg_duplicate_001",
            "device_id": "sensor_0001",
            "seq_num": 101,
            "timestamp": time.time(),
            "soil_moisture": 45.0,
            "temperature": 28.5,
            "humidity": 70.0,
            "battery_pct": 98.0,
            "zone": "Zone_A"
        }

        # Lần 1: Chèn mới thành công
        inserted_1 = self.tsdb.insert_telemetry(telemetry)
        self.assertTrue(inserted_1)
        self.assertEqual(self.tsdb.count_messages(), 1)

        # Lần 2: Giả lập xả đệm lặp lại -> Bỏ qua
        inserted_2 = self.tsdb.insert_telemetry(telemetry)
        self.assertFalse(inserted_2)
        self.assertEqual(self.tsdb.count_messages(), 1)

        # Lần 3: Thử lại lần nữa -> Vẫn là 1
        inserted_3 = self.tsdb.insert_telemetry(telemetry)
        self.assertFalse(inserted_3)
        self.assertEqual(self.tsdb.count_messages(), 1)

    def test_different_messages_are_saved(self):
        """Các bản tin khác message_id đều được lưu đầy đủ."""
        for i in range(1, 6):
            data = {
                "message_id": f"msg_unique_{i}",
                "device_id": "sensor_0001",
                "seq_num": i,
                "timestamp": time.time() + i,
                "soil_moisture": 40.0 + i,
                "temperature": 28.0,
                "humidity": 70.0,
                "battery_pct": 95.0,
                "zone": "Zone_A"
            }
            self.tsdb.insert_telemetry(data)

        self.assertEqual(self.tsdb.count_messages(), 5)

if __name__ == "__main__":
    unittest.main()
