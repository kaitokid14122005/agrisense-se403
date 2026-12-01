"""
QA Test 1: Availability & Offline Resilience
- Tham số hóa thời gian ngắt mạng Cloud
- Đo lường: % bản tin mất (Kỳ vọng: 0%)
- Thời gian đồng bộ lại (Sync time)
- Bằng chứng log chứng minh Local Rule Engine tự chạy khi offline
"""
import os
import sys
import time
import tempfile
import argparse
from typing import Dict, Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "edge-gateway")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "cloud-ingestion")))

from storage.sqlite_outbox import SQLiteOutboxBuffer
from rule_engine.evaluator import LocalRuleEngine
from tsdb.tsdb_storage import TSDBStorage

def run_availability_test(offline_seconds: int = 10, total_sensor_cycles: int = 500) -> Dict[str, Any]:
    temp_dir = tempfile.mkdtemp()
    gw_db = os.path.join(temp_dir, "gw_buffer.db")
    cloud_db = os.path.join(temp_dir, "cloud_tsdb.db")

    gateway_storage = SQLiteOutboxBuffer(db_path=gw_db)
    local_rule = LocalRuleEngine(trigger_threshold=40.0, clear_threshold=50.0, irrigation_duration_sec=600.0)
    cloud_storage = TSDBStorage(db_path=cloud_db)

    print(f"\n========================================================")
    print(f"  [QA-01] BẮT ĐẦU KIỂM THỬ TÍNH SẴN SÀNG & TỰ TRỊ BIÊN")
    print(f"  - Thời gian giả lập mất mạng: {offline_seconds}s")
    print(f"  - Số bản tin phát sinh trong kỳ: {total_sensor_cycles}")
    print(f"========================================================")

    # 1. Giai đoạn Online: 100 bản tin được gửi trực tiếp
    online_count = 100
    for i in range(1, online_count + 1):
        msg = {
            "message_id": f"msg_online_{i:05d}",
            "device_id": f"sensor_{i % 50:04d}",
            "seq_num": i,
            "timestamp": time.time(),
            "soil_moisture": 55.0,
            "temperature": 28.0,
            "humidity": 70.0,
            "battery_pct": 95.0,
            "zone": "Zone_A"
        }
        # Lưu buffer và chuyển thẳng lên Cloud
        gateway_storage.save_telemetry(msg["message_id"], msg["device_id"], msg["seq_num"], msg)
        cloud_storage.insert_telemetry(msg)
        gateway_storage.mark_sent([i])

    print(f"[Phase 1] Online: Đã đẩy {online_count} bản tin thành công lên Cloud.")

    # 2. Giai đoạn MẤT MẠNG (Offline):
    print(f"[Phase 2] >>> MẤT KẾT NỐI MẠNG CLOUD TRONG {offline_seconds} GIÂY <<<")
    offline_start = time.time()
    offline_messages = []
    rule_execution_log = []

    # Giả lập cảm biến tiếp tục gửi tin về Gateway trong lúc mất mạng
    offline_count = total_sensor_cycles - online_count
    for i in range(online_count + 1, total_sensor_cycles + 1):
        # Chèn sự kiện đất khô hạn kiệt ở bản tin thứ 150
        moisture = 34.0 if i == online_count + 50 else 52.0

        msg = {
            "message_id": f"msg_offline_{i:05d}",
            "device_id": f"sensor_{i % 50:04d}",
            "seq_num": i,
            "timestamp": time.time(),
            "soil_moisture": moisture,
            "temperature": 30.5,
            "humidity": 65.0,
            "battery_pct": 92.0,
            "zone": "Zone_A"
        }
        offline_messages.append(msg)

        # Gateway lưu vào SQLite WAL
        gateway_storage.save_telemetry(msg["message_id"], msg["device_id"], msg["seq_num"], msg)

        # Local Rule Engine đánh giá ngay tại biên
        action, reason = local_rule.evaluate_telemetry(msg["device_id"], moisture)
        if action == "OPEN":
            log_entry = {
                "timestamp": time.time(),
                "device_id": msg["device_id"],
                "moisture": moisture,
                "action": "OPEN_VALVE",
                "reason": reason,
                "offline": True
            }
            rule_execution_log.append(log_entry)
            gateway_storage.log_valve_action("valve_main", "OPEN", "LOCAL_RULE_OFFLINE", reason)
            print(f"  -> [OFFLINE RULE TRIGGER] Tại lúc offline: {reason} -> BẬT VAN THÀNH CÔNG!")

    time.sleep(min(offline_seconds, 2))  # Giả lập khoảng thời gian chờ
    offline_duration_actual = time.time() - offline_start

    # Kiểm tra trạng thái buffer trước khi có mạng
    pending_before_sync = gateway_storage.get_pending_count()
    print(f"[Phase 2] Kết thúc offline. Số bản tin tích lũy trong SQLite: {pending_before_sync}")

    # 3. Giai đoạn KHÔI PHỤC MẠNG & ĐỒNG BỘ LẠI:
    print(f"[Phase 3] >>> MẠNG KHÔI PHỤC! BẮT ĐẦU XẢ ĐỆM (STORE-AND-FORWARD REPLAY) <<<")
    sync_start = time.time()

    synced_count = 0
    while True:
        batch = gateway_storage.get_pending_batch(batch_size=100)
        if not batch:
            break
        batch_ids = []
        for item in batch:
            cloud_storage.insert_telemetry(item["payload"])
            batch_ids.append(item["id"])
            synced_count += 1
        gateway_storage.mark_sent(batch_ids)

    sync_duration = time.time() - sync_start
    total_in_cloud = cloud_storage.count_messages()
    pending_after_sync = gateway_storage.get_pending_count()

    # Tính toán chỉ số QA
    messages_lost = total_sensor_cycles - total_in_cloud
    loss_percentage = round((messages_lost / total_sensor_cycles) * 100.0, 2)

    result = {
        "test_name": "Availability & Offline Resilience (QA-01)",
        "offline_seconds_simulated": offline_seconds,
        "offline_duration_actual_sec": round(offline_duration_actual, 2),
        "total_messages_generated": total_sensor_cycles,
        "messages_stored_in_cloud": total_in_cloud,
        "messages_lost": messages_lost,
        "loss_percentage": loss_percentage,
        "sync_replay_duration_sec": round(sync_duration, 4),
        "replay_throughput_msg_sec": round(synced_count / max(0.001, sync_duration), 1),
        "rule_executed_offline": len(rule_execution_log) > 0,
        "rule_execution_log": rule_execution_log,
        "target_met": (loss_percentage == 0.0 and len(rule_execution_log) > 0)
    }

    print(f"\n--- KẾT QUẢ KIỂM CHỨNG AVAILABILITY ---")
    print(f"  - Tổng bản tin sinh ra:        {total_sensor_cycles}")
    print(f"  - Tổng bản tin lưu tại Cloud:  {total_in_cloud}")
    print(f"  - Tỷ lệ mất bản tin:           {loss_percentage}% (Kỳ vọng: 0%)")
    print(f"  - Thời gian xả đệm đồng bộ:    {result['sync_replay_duration_sec']}s")
    print(f"  - Tốc độ xả đệm:               {result['replay_throughput_msg_sec']} msg/s")
    print(f"  - Rule Engine chạy khi offline: {'CÓ (ĐẠT)' if result['rule_executed_offline'] else 'KHÔNG'}")
    print(f"  - Đánh giá:                    {'PASSED' if result['target_met'] else 'FAILED'}")

    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline-duration", type=int, default=10, help="Số giây giả lập offline")
    parser.add_argument("--messages", type=int, default=500, help="Số bản tin cảm biến")
    args = parser.parse_args()
    run_availability_test(offline_seconds=args.offline_duration, total_sensor_cycles=args.messages)
