# pyright: reportMissingImports=false
# -*- coding: utf-8 -*-
"""
AgriSense Offline Resilience & Zero-Loss Demonstration Script.
Simulates a WAN network partition between Edge Gateway and Cloud Ingestion:
1. Online baseline ingestion.
2. WAN connection severed (5 minutes / configurable).
3. Injected dry soil event (< 40%) -> Gateway Local Rule Engine triggers local irrigation valve.
4. Telemetry buffered reliably in Gateway SQLite WAL Outbox buffer.
5. WAN connection restored -> Store-and-Forward sync replays buffered telemetry.
6. Verifies 0% message loss (Generated count == Ingested count in TSDB).
"""

import os
import sys
import time
import argparse

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "edge-gateway"))
sys.path.insert(0, os.path.join(REPO_DIR, "src", "cloud-ingestion"))

from storage.sqlite_outbox import SQLiteOutboxBuffer  # type: ignore
from rule_engine.evaluator import LocalRuleEngine      # type: ignore
from tsdb.tsdb_storage import TSDBStorage              # type: ignore

def run_offline_demo(duration_sec: int = 10, num_sensors: int = 50):
    print("=" * 70)
    print("DEMO: EDGE GATEWAY OFFLINE RESILIENCE & STORE-AND-FORWARD")
    print(f"  - Simulated WAN Cut Duration: {duration_sec} seconds")
    print(f"  - Active Sensor Count:        {num_sensors}")
    print("=" * 70)

    gw_db = os.path.join(REPO_DIR, "data", "demo_gw_outbox.db")
    cloud_db = os.path.join(REPO_DIR, "data", "demo_cloud_tsdb.db")
    os.makedirs(os.path.dirname(gw_db), exist_ok=True)

    # Clean existing demo dbs
    for p in [gw_db, cloud_db]:
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass

    gw_buffer = SQLiteOutboxBuffer(db_path=gw_db)
    rule_engine = LocalRuleEngine(trigger_threshold=40.0, clear_threshold=50.0, irrigation_duration_sec=600.0)
    cloud_tsdb = TSDBStorage(db_path=cloud_db)

    # Phase 1: Online Baseline
    print("\n[PHASE 1] System ONLINE - Streaming baseline telemetry to Cloud...")
    online_msgs = 50
    for i in range(1, online_msgs + 1):
        msg = {
            "message_id": f"msg_online_{i:04d}",
            "device_id": f"sensor_node_{i % num_sensors:03d}",
            "seq_num": i,
            "timestamp": time.time(),
            "soil_moisture": 52.0 + (i % 5),
            "temperature": 27.5,
            "humidity": 68.0,
            "battery_pct": 98.0,
            "zone": "Zone_North"
        }
        gw_buffer.save_telemetry(msg["message_id"], msg["device_id"], msg["seq_num"], msg)
        cloud_tsdb.insert_telemetry(msg)
        gw_buffer.mark_sent([i])
    print(f"  -> Delivered {online_msgs} telemetry packets directly to Cloud TSDB.")

    # Phase 2: Sever Network & Offline Autonomous Rule Execution
    print(f"\n[PHASE 2] !!! NETWORK DISCONNECTED (WAN FAILURE) FOR {duration_sec}s !!!")
    print("  -> Cloud is unreachable. All edge telemetry redirected to SQLite WAL Outbox buffer.")

    offline_generated = 0
    t_start = time.time()
    valve_actuations = []

    # Emulate sensor reporting during outage
    cycle = 0
    while time.time() - t_start < duration_sec:
        cycle += 1
        dev_id = f"sensor_node_{cycle % num_sensors:03d}"
        
        # Inject dry soil event at cycle 3
        moisture = 33.5 if cycle % 5 == 3 else 55.0

        msg = {
            "message_id": f"msg_offline_{cycle:04d}",
            "device_id": dev_id,
            "seq_num": 100 + cycle,
            "timestamp": time.time(),
            "soil_moisture": moisture,
            "temperature": 31.0,
            "humidity": 62.0,
            "battery_pct": 95.0,
            "zone": "Zone_North"
        }

        # 1. Edge Buffer Store
        gw_buffer.save_telemetry(msg["message_id"], msg["device_id"], msg["seq_num"], msg)
        offline_generated += 1

        # 2. Local Rule Engine Execution
        action, reason = rule_engine.evaluate_telemetry(dev_id, moisture)
        if action == "OPEN":
            valve_actuations.append({
                "time_offset": round(time.time() - t_start, 1),
                "device_id": dev_id,
                "moisture": moisture,
                "reason": reason
            })
            gw_buffer.log_valve_action("valve_zone_1", "OPEN", "LOCAL_RULE_OFFLINE", reason)
            print(f"  [OFFLINE TRIGGER @ t+{time.time() - t_start:.1f}s] Sensor {dev_id} moisture={moisture}% < 40%! Gateway local rule opened irrigation valve for 10 min!")

        time.sleep(0.5)

    pending_in_buffer = gw_buffer.get_pending_count()
    print(f"  -> Total messages buffered during outage: {pending_in_buffer}")
    print(f"  -> Autonomous local valve triggers executed while offline: {len(valve_actuations)}")

    # Phase 3: Network Restored & Store-and-Forward Replay
    print("\n[PHASE 3] *** NETWORK RESTORED! Triggering Store-and-Forward Dispatcher ***")
    t_replay_start = time.perf_counter()

    replayed_count = 0
    duplicates_filtered = 0
    sample_batch_for_dedup = []

    while True:
        batch = gw_buffer.get_pending_batch(batch_size=50)
        if not batch:
            break
        if not sample_batch_for_dedup and len(batch) >= 5:
            sample_batch_for_dedup = batch[:5]
        acked_ids = []
        for rec in batch:
            is_new = cloud_tsdb.insert_telemetry(rec["payload"])
            if not is_new:
                duplicates_filtered += 1
            acked_ids.append(rec["id"])
            replayed_count += 1
        gw_buffer.mark_sent(acked_ids)

    # Thử nghiệm gửi lặp lại 5 bản tin (mô phỏng mạng 4G chập chờn gây gửi trùng QoS 1)
    if sample_batch_for_dedup:
        print("  -> Mô phỏng gửi lặp 5 bản tin do trễ ACK đường truyền 4G (QoS 1 Duplication)...")
        for rec in sample_batch_for_dedup:
            is_new = cloud_tsdb.insert_telemetry(rec["payload"])
            if not is_new:
                duplicates_filtered += 1

    t_replay_end = time.perf_counter()
    replay_duration = round(t_replay_end - t_replay_start, 3)

    # Verification: Audit Data Loss
    total_expected = online_msgs + offline_generated
    total_in_cloud = cloud_tsdb.count_messages()
    lost_count = total_expected - total_in_cloud
    loss_rate = (lost_count / total_expected) * 100.0

    print("\n" + "=" * 70)
    print("VERIFICATION & AUDIT REPORT:")
    print(f"  - Total Messages Generated:       {total_expected}")
    print(f"  - Total Stored in Cloud TSDB:     {total_in_cloud}")
    print(f"  - Duplicates Filtered / Dropped:  {duplicates_filtered}")
    print(f"  - Messages Lost:                  {lost_count}")
    print(f"  - Packet Loss Rate:               {loss_rate:.2f}%")
    print(f"  - Replay Duration:                {replay_duration}s ({replayed_count / max(0.001, replay_duration):.1f} msg/s)")
    print(f"  - Offline Rule Autonomy:          {'VERIFIED (Rules ran offline)' if len(valve_actuations) > 0 else 'NOT TRIGGERED'}")
    print(f"  - Offline Rule Actuation Count:   {len(valve_actuations)} valve operations")
    print("=" * 70)

    if loss_rate == 0.0 and len(valve_actuations) > 0:
        print(">>> RESULT: SUCCESS! ZERO-LOSS STORE-AND-FORWARD CONFIRMED! <<<")
    else:
        print(">>> RESULT: FAILED! DATA LOSS OR RULE FAILURE DETECTED! <<<")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=int, default=10, help="Offline duration in seconds")
    parser.add_argument("--sensors", type=int, default=50, help="Number of sensors")
    args = parser.parse_args()
    run_offline_demo(duration_sec=args.duration, num_sensors=args.sensors)
