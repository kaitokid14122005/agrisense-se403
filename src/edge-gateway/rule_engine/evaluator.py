"""
Local Rule Engine với Hysteresis & Anti-Flap Mechanism
- Quy tắc cốt lõi: Độ ẩm đất < 40.0% -> Mở van tưới trong 10 phút (600s).
- Dải trễ (Hysteresis): Sau khi mở van, ngưỡng giải trừ an toàn là > 50.0%.
- Tự động đóng van sau khi hết thời lượng 10 phút.
"""
import time
from typing import Dict, Any, Tuple, Optional

class LocalRuleEngine:
    def __init__(self, 
                 trigger_threshold: float = 40.0,
                 clear_threshold: float = 50.0,
                 irrigation_duration_sec: float = 600.0,
                 min_run_time_sec: float = 60.0,
                 cooldown_sec: float = 60.0):
        self.trigger_threshold = trigger_threshold  # Ngưỡng kích hoạt mở van (< 40%)
        self.clear_threshold = clear_threshold      # Ngưỡng giải trừ đóng van (> 50%)
        self.duration_sec = irrigation_duration_sec # Thời lượng tưới định mức 10 phút (600s)
        self.min_run_time_sec = min_run_time_sec   # Thời gian tưới tối thiểu trước khi cho phép ngắt sớm (60s)
        self.cooldown_sec = cooldown_sec            # Thời gian nghỉ chống rung rơ-le (60s)

        # Trạng thái van cục bộ
        self.valve_state: str = "CLOSED"  # OPEN hoặc CLOSED
        self.opened_at: Optional[float] = None
        self.auto_close_at: Optional[float] = None
        self.last_closed_at: Optional[float] = None
        self.last_trigger_moisture: Optional[float] = None

    def evaluate_telemetry(self, device_id: str, moisture: float, current_time: Optional[float] = None) -> Tuple[str, str]:
        """
        Đánh giá chỉ số độ ẩm đất từ cảm biến.
        Quy tắc thống nhất:
        1. Kích hoạt mở: Khi độ ẩm < 40%, mở van theo lịch 10 phút (600s).
        2. Đóng van: (a) Đóng an toàn khi hết 10 phút; HOẶC (b) Đóng sớm sau tối thiểu 60s tưới nếu độ ẩm đã phục hồi > 50%.
        3. Nghỉ cooldown 60s sau khi đóng van để triệt tiêu rung lắc rơ-le.
        """
        now = current_time if current_time is not None else time.time()

        # 1. Kiểm tra van đang mở:
        if self.valve_state == "OPEN":
            # (a) Hết thời hạn 10 phút -> Đóng van an toàn (Timeout Safety)
            if self.auto_close_at and now >= self.auto_close_at:
                self.valve_state = "CLOSED"
                self.last_closed_at = now
                self.opened_at = None
                self.auto_close_at = None
                return "CLOSE", f"Completed 10-minute irrigation schedule (moisture={moisture:.1f}%)"

            # (b) Ngắt sớm nếu đất đã ngấm nước > 50% (sau khi đã tưới tối thiểu 60s)
            if self.opened_at and (now - self.opened_at >= self.min_run_time_sec) and (moisture >= self.clear_threshold):
                self.valve_state = "CLOSED"
                self.last_closed_at = now
                self.opened_at = None
                self.auto_close_at = None
                return "CLOSE", f"Moisture recovered above {self.clear_threshold}% after minimum run time (current={moisture:.1f}%)"

            remaining_sec = max(0, int(self.auto_close_at - now)) if self.auto_close_at else 0
            return "MAINTAIN", f"Valve remaining OPEN in 10-minute cycle (ends in {remaining_sec}s)"

        # 2. Kiểm tra van đang đóng:
        if self.valve_state == "CLOSED":
            # Chống rung lắc: van phải nghỉ đủ cooldown
            if self.last_closed_at and (now - self.last_closed_at < self.cooldown_sec):
                return "MAINTAIN", "In cooldown period after recent valve cycle"

            # Ngưỡng kích hoạt mở van: độ ẩm < 40.0%
            if moisture < self.trigger_threshold:
                self.valve_state = "OPEN"
                self.opened_at = now
                self.auto_close_at = now + self.duration_sec
                self.last_trigger_moisture = moisture
                return "OPEN", f"Soil moisture {moisture:.1f}% below {self.trigger_threshold}% threshold -> Activated 10-min irrigation"

        return "MAINTAIN", f"Normal condition (moisture={moisture:.1f}%)"

    def force_close(self, reason: str = "MANUAL_OR_SAFETY"):
        self.valve_state = "CLOSED"
        self.opened_at = None
        self.auto_close_at = None
        self.last_closed_at = time.time()
        return "CLOSE", reason

    def force_open(self, duration_sec: float = 600.0, reason: str = "CLOUD_COMMAND"):
        now = time.time()
        self.valve_state = "OPEN"
        self.opened_at = now
        self.auto_close_at = now + duration_sec
        return "OPEN", reason

    def get_status(self) -> Dict[str, Any]:
        return {
            "state": self.valve_state,
            "opened_at": self.opened_at,
            "auto_close_at": self.auto_close_at,
            "remaining_sec": max(0, int(self.auto_close_at - time.time())) if self.auto_close_at else 0,
            "trigger_threshold": self.trigger_threshold,
            "clear_threshold": self.clear_threshold,
            "duration_sec": self.duration_sec
        }
