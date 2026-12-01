import os
import sys
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src", "cloud-ingestion")))
from alert_engine.cep_detector import CEPAlertDetector, NotificationDispatcher


class TestCEPSuppressionAndHeartbeat(unittest.TestCase):
    def test_cep_zone_suppression(self):
        detector = CEPAlertDetector(suppression_sec=1800.0)
        zone = "Zone_B_DuaLuoi"
        alerts_triggered = []

        t0 = time.perf_counter()
        # Giả lập 250 cảm biến trong cùng Zone đồng loạt gửi độ ẩm nguy cấp 25.0%
        for i in range(250):
            data = {
                "device_id": f"sensor_{i:04d}",
                "zone": zone,
                "soil_moisture": 25.0,
                "temperature": 28.0,
                "battery_pct": 80.0,
            }
            res = detector.check_telemetry(data)
            if res:
                alerts_triggered.extend(res)
        t_elapsed = (time.perf_counter() - t0) * 1000.0
        self.assertGreaterEqual(t_elapsed, 0.0)
        self.assertEqual(len(alerts_triggered), 1)
        self.assertEqual(alerts_triggered[0]["alert_type"], "CRITICAL_DROUGHT")

    def test_missed_heartbeat_detects_sensor_offline(self):
        detector = CEPAlertDetector(suppression_sec=1800.0)
        t0 = 1000.0
        detector.record_heartbeat("sensor_0001", zone="Zone_A_Rau", gateway_id="gw_quangnam_01", timestamp=t0)
        # Tại t0 + 30s chưa vượt ngưỡng 45s
        self.assertEqual(detector.check_missed_heartbeats(timeout_sec=45.0, now=t0 + 30.0), [])
        # Tại t0 + 46s vượt ngưỡng 45s -> phát cảnh báo SENSOR_OFFLINE
        alerts = detector.check_missed_heartbeats(timeout_sec=45.0, now=t0 + 46.0)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["alert_type"], "SENSOR_OFFLINE")
        self.assertEqual(alerts[0]["device_id"], "sensor_0001")

    def test_gateway_lwt_offline_suppresses_sensor_alert_storm(self):
        detector = CEPAlertDetector(suppression_sec=1800.0)
        t0 = 2000.0
        for i in range(1, 21):
            detector.record_heartbeat(f"sensor_{i:04d}", zone="Zone_A_Rau", gateway_id="gw_quangnam_01", timestamp=t0)
        # Gateway mất WAN theo MQTT LWT
        detector.set_gateway_status("gw_quangnam_01", is_online=False, timestamp=t0 + 10.0)
        alerts = detector.check_missed_heartbeats(timeout_sec=45.0, now=t0 + 60.0)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["alert_type"], "GATEWAY_OFFLINE")

    def test_notification_dispatcher_zns_quota_degrades_to_fcm(self):
        dispatcher = NotificationDispatcher(daily_zns_limit=3)
        alert = {"alert_type": "CRITICAL_DROUGHT", "severity": "CRITICAL", "device_id": "sensor_0001"}
        channels = [dispatcher.dispatch(alert, farm_id="quangnam_01", now=1795000000.0 + i)["channel"] for i in range(4)]
        self.assertEqual(channels[:3], ["ZALO_ZNS_AND_FCM"] * 3)
        self.assertEqual(channels[3], "FCM_PUSH")


if __name__ == "__main__":
    unittest.main()
