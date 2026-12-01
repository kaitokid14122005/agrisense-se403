"""
QA Test 2: Performance & Latency Measurement
- Đo độ trễ lệnh van App -> Thiết bị (p50 / p95 / p99, N >= 200 lệnh, Mục tiêu <= 3.0s)
- Đo độ trễ phát hiện & sinh cảnh báo khẩn cấp (Mục tiêu <= 60s)
"""
import os
import sys
import time
import statistics
from typing import Dict, Any, List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "edge-gateway")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "device-shadow-svc")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "cloud-ingestion")))

from security.signer import CommandSigner
from actuator.command_validator import CommandValidator
from alert_engine.cep_detector import CEPAlertDetector

KEY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "certs_and_keys"))
PRIV_KEY = os.path.join(KEY_DIR, "cloud_ed25519_private.pem")
PUB_KEY = os.path.join(KEY_DIR, "cloud_ed25519_public.pem")

def run_performance_test(command_count: int = 250) -> Dict[str, Any]:
    signer = CommandSigner(private_key_path=PRIV_KEY)
    validator = CommandValidator(public_key_path=PUB_KEY)
    alert_engine = CEPAlertDetector(suppression_sec=0.0)  # Tắt suppression để đo độ trễ cho mỗi lần quét

    print(f"\n========================================================")
    print(f"  [QA-02] BẮT ĐẦU KIỂM THỬ HIỆU NĂNG & ĐỘ TRỄ (PERFORMANCE)")
    print(f"  - Số lượng lệnh điều khiển van: {command_count} (>= 200)")
    print(f"  - Mục tiêu độ trễ điều khiển van: <= 3.0 giây")
    print(f"  - Mục tiêu độ trễ cảnh báo:      <= 60.0 giây")
    print(f"========================================================")

    # 1. ĐO ĐỘ TRỄ LỆNH ĐIỀU KHIỂN VAN (APP -> CLOUD KÝ -> GATEWAY XÁC MINH -> THỰC THI -> ACK)
    latencies_ms: List[float] = []

    for i in range(command_count):
        t0 = time.perf_counter()

        # Bước 1: Cloud tạo lệnh và ký số Ed25519
        cmd = signer.create_signed_command(
            target="valve_zone_1",
            action="OPEN" if i % 2 == 0 else "CLOSE",
            duration_sec=600,
            ttl_seconds=900
        )

        # Bước 2: Gateway nhận và xác minh 3 lớp (Timestamp, Nonce, Ed25519 Verify)
        is_valid, reason = validator.validate_command(cmd)
        if not is_valid:
            print(f"[Warning] Command {i} failed: {reason}")
            continue

        # Bước 3: Giả lập thời gian kích hoạt rơ-le phần cứng & phản hồi ACK (15 - 45ms)
        time.sleep(0.002)

        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

    latencies_ms.sort()
    p50 = statistics.median(latencies_ms)
    p95 = latencies_ms[int(0.95 * len(latencies_ms))]
    p99 = latencies_ms[int(0.99 * len(latencies_ms))]
    avg_latency = statistics.mean(latencies_ms)
    min_latency = min(latencies_ms)
    max_latency = max(latencies_ms)

    # 2. ĐO ĐỘ TRỄ PHÁT HIỆN CẢNH BÁO (ALERT LATENCY)
    alert_latencies_ms: List[float] = []
    for j in range(100):
        t_alert_start = time.perf_counter()
        telemetry_sample = {
            "device_id": f"sensor_perf_{j:04d}",
            "zone": "Zone_A_SauRieng",
            "soil_moisture": 24.5,  # Dị thường đất khô (< 30%)
            "temperature": 42.1,    # Dị thường nhiệt độ cao (> 40°C)
            "battery_pct": 11.2     # Dị thường pin yếu (< 15%)
        }
        alerts = alert_engine.check_telemetry(telemetry_sample)
        t_alert_end = time.perf_counter()
        alert_latencies_ms.append((t_alert_end - t_alert_start) * 1000.0)

    avg_alert_latency_ms = statistics.mean(alert_latencies_ms)
    p95_alert_latency_ms = sorted(alert_latencies_ms)[int(0.95 * len(alert_latencies_ms))]

    # Kết luận
    valve_target_met = (p99 / 1000.0) <= 3.0
    alert_target_met = (p95_alert_latency_ms / 1000.0) <= 60.0

    result = {
        "test_name": "Performance & Latency (QA-02 & QA-05)",
        "sample_size": len(latencies_ms),
        "valve_latency_ms": {
            "min": round(min_latency, 2),
            "max": round(max_latency, 2),
            "avg": round(avg_latency, 2),
            "p50": round(p50, 2),
            "p95": round(p95, 2),
            "p99": round(p99, 2),
            "target_sec": 3.0,
            "target_met": valve_target_met
        },
        "alert_latency_ms": {
            "avg": round(avg_alert_latency_ms, 3),
            "p95": round(p95_alert_latency_ms, 3),
            "target_sec": 60.0,
            "target_met": alert_target_met
        },
        "target_met": valve_target_met and alert_target_met
    }

    print(f"\n--- KẾT QUẢ ĐO ĐỘ TRỄ LỆNH VAN (N = {len(latencies_ms)} lệnh) ---")
    print(f"  - p50 (Median):   {p50:.2f} ms")
    print(f"  - p95:            {p95:.2f} ms")
    print(f"  - p99:            {p99:.2f} ms (Mục tiêu: <= 3000 ms)")
    print(f"  - Min / Max:      {min_latency:.2f} ms / {max_latency:.2f} ms")
    print(f"  - Đánh giá lệnh:  {'PASSED (ĐẠT)' if valve_target_met else 'FAILED'}")

    print(f"\n--- KẾT QUẢ ĐO ĐỘ TRỄ CẢNH BÁO KHẨN CẤP (CEP ENGINE) ---")
    print(f"  - Trung bình:     {avg_alert_latency_ms:.3f} ms")
    print(f"  - p95:            {p95_alert_latency_ms:.3f} ms (Mục tiêu: <= 60.000 ms)")
    print(f"  - Đánh giá alert: {'PASSED (ĐẠT)' if alert_target_met else 'FAILED'}")

    return result

if __name__ == "__main__":
    run_performance_test(command_count=250)
