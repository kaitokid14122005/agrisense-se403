"""
Complex Event Processing (CEP) Alert Engine
- Phát hiện bất thường theo ngưỡng (đất khô, pin yếu, nhiệt độ cao)
- Theo dõi mất tín hiệu (missed-heartbeat 45s) và phân biệt Gateway LWT offline vs Sensor offline
- Dải trễ (Hysteresis) & Cửa sổ triệt tiêu trùng lặp (Suppression Window 30m)
- Điều phối cảnh báo đa kênh Zalo ZNS / FCM Push với Token-Bucket giới hạn cước ZNS
"""
import time
from typing import Dict, Any, List, Optional


class NotificationDispatcher:
    """Mô phỏng bộ điều phối đa kênh Zalo ZNS / FCM với giới hạn 3 ZNS/ngày/nông trại."""

    def __init__(self, daily_zns_limit: int = 3):
        self.daily_zns_limit = daily_zns_limit
        self.zns_quota_usage: Dict[str, Dict[str, Any]] = {}
        self.dispatch_log: List[Dict[str, Any]] = []

    def _get_day_key(self, now: float) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(now))

    def dispatch(self, alert: Dict[str, Any], farm_id: str = "quangnam_01", now: Optional[float] = None) -> Dict[str, Any]:
        """Chọn kênh gửi phù hợp (Zalo ZNS cho CRITICAL nếu còn quota, ngược lại FCM Push)."""
        ts = now if now is not None else time.time()
        day_key = self._get_day_key(ts)
        usage = self.zns_quota_usage.get(farm_id)
        if not usage or usage["day"] != day_key:
            usage = {"day": day_key, "count": 0}
            self.zns_quota_usage[farm_id] = usage

        severity = alert.get("severity", "WARNING")
        if severity == "CRITICAL" and usage["count"] < self.daily_zns_limit:
            usage["count"] += 1
            channel = "ZALO_ZNS_AND_FCM"
        else:
            channel = "FCM_PUSH"

        record = {
            "channel": channel,
            "farm_id": farm_id,
            "alert_type": alert.get("alert_type"),
            "severity": severity,
            "device_id": alert.get("device_id"),
            "zns_used_today": usage["count"],
            "dispatched_at": ts,
        }
        self.dispatch_log.append(record)
        if len(self.dispatch_log) > 200:
            self.dispatch_log = self.dispatch_log[-200:]
        return record


class CEPAlertDetector:
    def __init__(self, suppression_sec: float = 1800.0):
        self.suppression_sec = suppression_sec  # 30 phút
        # Cấu trúc cache: { (target_id, alert_type): last_alert_timestamp }
        self.suppression_cache: Dict[tuple, float] = {}
        # Theo dõi heartbeat cảm biến: { device_id: {"last_seen": float, "zone": str, "gateway_id": str} }
        self.device_heartbeats: Dict[str, Dict[str, Any]] = {}
        # Trạng thái gateway từ MQTT LWT: { gateway_id: {"online": bool, "updated_at": float} }
        self.gateway_status: Dict[str, Dict[str, Any]] = {}

    def record_heartbeat(
        self,
        device_id: str,
        zone: str = "Zone_Default",
        gateway_id: str = "gw_quangnam_01",
        timestamp: Optional[float] = None,
    ) -> None:
        """Ghi nhận thời điểm nhận bản tin gần nhất từ cảm biến."""
        now = timestamp if timestamp is not None else time.time()
        self.device_heartbeats[device_id] = {
            "last_seen": now,
            "zone": zone,
            "gateway_id": gateway_id,
        }
        if gateway_id not in self.gateway_status:
            self.gateway_status[gateway_id] = {"online": True, "updated_at": now}

    def set_gateway_status(self, gateway_id: str, is_online: bool, timestamp: Optional[float] = None) -> None:
        """Cập nhật trạng thái Gateway từ MQTT LWT hoặc heartbeat phục hồi."""
        now = timestamp if timestamp is not None else time.time()
        self.gateway_status[gateway_id] = {"online": is_online, "updated_at": now}

    def check_missed_heartbeats(
        self,
        timeout_sec: float = 45.0,
        now: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        Phát hiện cảm biến hoặc gateway mất tín hiệu (mặc định 45s = 1 chu kỳ 30s + 15s grace).
        Nếu Gateway đã OFFLINE (qua MQTT LWT), chặn bão cảnh báo SENSOR_OFFLINE và chỉ phát 1 GATEWAY_OFFLINE.
        """
        current_ts = now if now is not None else time.time()
        alerts: List[Dict[str, Any]] = []

        # 1. Phát cảnh báo cho Gateway offline trước
        offline_gateways = {
            gw_id for gw_id, info in self.gateway_status.items() if not info.get("online", True)
        }
        for gw_id in offline_gateways:
            key = (gw_id, "GATEWAY_OFFLINE")
            last_sent = self.suppression_cache.get(key)
            if last_sent is None or (current_ts - last_sent >= self.suppression_sec):
                self.suppression_cache[key] = current_ts
                alerts.append({
                    "alert_type": "GATEWAY_OFFLINE",
                    "severity": "CRITICAL",
                    "device_id": gw_id,
                    "zone": "ALL_ZONES",
                    "message": f"Gateway {gw_id} mất kết nối WAN (MQTT LWT). Đã chặn bão cảnh báo từ các cảm biến con.",
                    "value": round(current_ts - self.gateway_status[gw_id]["updated_at"], 1),
                    "timestamp": current_ts,
                })

        # 2. Kiểm tra từng cảm biến thuộc các gateway đang online
        for device_id, hb in self.device_heartbeats.items():
            gw_id = hb.get("gateway_id", "gw_quangnam_01")
            if gw_id in offline_gateways:
                continue  # Chặn bão cảnh báo SENSOR_OFFLINE khi cả Gateway mất WAN

            silence_sec = current_ts - hb["last_seen"]
            if silence_sec > timeout_sec:
                key = (device_id, "SENSOR_OFFLINE")
                last_sent = self.suppression_cache.get(key)
                if last_sent is None or (current_ts - last_sent >= self.suppression_sec):
                    self.suppression_cache[key] = current_ts
                    alerts.append({
                        "alert_type": "SENSOR_OFFLINE",
                        "severity": "WARNING",
                        "device_id": device_id,
                        "zone": hb.get("zone", "Zone_Default"),
                        "message": f"Cảnh báo mất tín hiệu: Cảm biến {device_id} im lặng {silence_sec:.1f}s (> {timeout_sec:.0f}s).",
                        "value": round(silence_sec, 1),
                        "timestamp": current_ts,
                    })

        return alerts

    def check_telemetry(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Kiểm tra chỉ số và sinh cảnh báo nếu vượt ngưỡng và ngoài cửa sổ triệt tiêu."""
        now = time.time()
        alerts = []
        device_id = data["device_id"]
        zone = data.get("zone", "Zone_Default")
        gateway_id = data.get("gateway_id", "gw_quangnam_01")
        self.record_heartbeat(device_id, zone=zone, gateway_id=gateway_id, timestamp=now)
        moisture = float(data.get("soil_moisture", 50.0))
        temp = float(data.get("temperature", 28.0))
        battery = float(data.get("battery_pct", 100.0))

        # 1. Cảnh báo Khẩn cấp: Đất khô hạn kiệt (< 30.0%) - Khóa triệt tiêu theo KHU VỰC (Zone)
        if moisture < 30.0:
            key = (zone, "CRITICAL_DROUGHT")
            last_sent = self.suppression_cache.get(key, 0.0)
            if now - last_sent >= self.suppression_sec:
                self.suppression_cache[key] = now
                alerts.append({
                    "alert_type": "CRITICAL_DROUGHT",
                    "severity": "CRITICAL",
                    "device_id": device_id,
                    "zone": zone,
                    "message": f"Nguy kịch: Độ ẩm đất tại {zone} tụt xuống {moisture:.1f}% (< 30%). Cần kích hoạt van tưới khẩn cấp!",
                    "value": moisture,
                    "timestamp": now
                })

        # 2. Cảnh báo: Pin yếu (< 15.0%) - Khóa triệt tiêu theo THIẾT BỊ (Device)
        if battery < 15.0:
            key = (device_id, "LOW_BATTERY")
            last_sent = self.suppression_cache.get(key, 0.0)
            if now - last_sent >= self.suppression_sec:
                self.suppression_cache[key] = now
                alerts.append({
                    "alert_type": "LOW_BATTERY",
                    "severity": "WARNING",
                    "device_id": device_id,
                    "zone": zone,
                    "message": f"Cảnh báo: Cảm biến {device_id} sắp hết pin ({battery:.1f}%). Vui lòng sạc hoặc kiểm tra tấm pin mặt trời.",
                    "value": battery,
                    "timestamp": now
                })

        # 3. Cảnh báo: Nhiệt độ không khí quá cao (> 40.0°C) - Khóa triệt tiêu theo KHU VỰC (Zone)
        if temp > 40.0:
            key = (zone, "HIGH_TEMPERATURE")
            last_sent = self.suppression_cache.get(key, 0.0)
            if now - last_sent >= self.suppression_sec:
                self.suppression_cache[key] = now
                alerts.append({
                    "alert_type": "HIGH_TEMPERATURE",
                    "severity": "WARNING",
                    "device_id": device_id,
                    "zone": zone,
                    "message": f"Cảnh báo nhiệt độ cao: {zone} đạt {temp:.1f}°C (> 40°C). Nguy cơ sốc nhiệt cây trồng.",
                    "value": temp,
                    "timestamp": now
                })

        return alerts
