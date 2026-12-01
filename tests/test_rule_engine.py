"""
Unit Test: Local Rule Engine (Ngưỡng 40%, Dải trễ Hysteresis, Thời lượng 10 phút)
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "edge-gateway")))

from rule_engine.evaluator import LocalRuleEngine

class TestLocalRuleEngine(unittest.TestCase):
    def setUp(self):
        self.engine = LocalRuleEngine(
            trigger_threshold=40.0,
            clear_threshold=50.0,
            irrigation_duration_sec=600.0,
            cooldown_sec=30.0
        )

    def test_moisture_below_threshold_triggers_open(self):
        """Độ ẩm 35.0% (< 40%) phải kích hoạt MỞ van tưới."""
        action, reason = self.engine.evaluate_telemetry("node_01", moisture=35.0, current_time=1000.0)
        self.assertEqual(action, "OPEN")
        self.assertEqual(self.engine.valve_state, "OPEN")
        self.assertEqual(self.engine.auto_close_at, 1600.0)

    def test_hysteresis_maintains_open_between_40_and_50(self):
        """Sau khi van mở, độ ẩm tăng lên 44.0% thì van vẫn phải DUY TRÌ MỞ."""
        self.engine.evaluate_telemetry("node_01", moisture=35.0, current_time=1000.0)
        # 2 phút sau, độ ẩm tăng lên 44.0%
        action, reason = self.engine.evaluate_telemetry("node_01", moisture=44.0, current_time=1120.0)
        self.assertEqual(action, "MAINTAIN")
        self.assertEqual(self.engine.valve_state, "OPEN")

    def test_hysteresis_closes_when_above_clear_threshold(self):
        """Khi độ ẩm đất hồi phục đạt 52.0% (> 50.0%), van phải TỰ ĐỘNG ĐÓNG."""
        self.engine.evaluate_telemetry("node_01", moisture=35.0, current_time=1000.0)
        action, reason = self.engine.evaluate_telemetry("node_01", moisture=52.0, current_time=1200.0)
        self.assertEqual(action, "CLOSE")
        self.assertEqual(self.engine.valve_state, "CLOSED")

    def test_duration_expiry_closes_valve(self):
        """Sau khi hết 600 giây (10 phút), van phải tự động ĐÓNG dù độ ẩm chưa đạt 50%."""
        self.engine.evaluate_telemetry("node_01", moisture=35.0, current_time=1000.0)
        # 601 giây sau (current_time = 1601.0)
        action, reason = self.engine.evaluate_telemetry("node_01", moisture=46.0, current_time=1601.0)
        self.assertEqual(action, "CLOSE")
        self.assertEqual(self.engine.valve_state, "CLOSED")

    def test_cooldown_prevents_flapping(self):
        """Trong thời gian cooldown 30s sau khi vừa đóng van, van không được bật lại."""
        self.engine.evaluate_telemetry("node_01", moisture=35.0, current_time=1000.0)
        self.engine.evaluate_telemetry("node_01", moisture=52.0, current_time=1200.0) # Đóng lúc t=1200
        # 10s sau (t=1210), độ ẩm lại giảm < 40% -> Đang cooldown nên không mở
        action, reason = self.engine.evaluate_telemetry("node_01", moisture=38.0, current_time=1210.0)
        self.assertEqual(action, "MAINTAIN")
        self.assertEqual(self.engine.valve_state, "CLOSED")

if __name__ == "__main__":
    unittest.main()
