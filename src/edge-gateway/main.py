"""
Edge Gateway — Cổng Biên Nông Trại Thông Minh (AgriSense)
- Độc lập mạng 2 phía:
  1. Mạng Biên (edge-net): Kết nối Edge MQTT Broker nội bộ (Port 1883) & HTTP Webhook (Port 5001) để thu thập 1.000 cảm biến.
  2. Mạng Đám mây (cloud-net): Kết nối Cloud Broker để xả đệm Outbox (Store-and-Forward) & nhận lệnh Actuator có chữ ký Ed25519.
- Bộ đệm Outbox SQLite WAL (Group Commit micro-batching) chống mất dữ liệu khi mất điện hoặc mất WAN.
- Local Rule Engine tự trị tại biên (Hysteresis 40% - 50%, Safety Timeout 10m, Cooldown 60s).
- Command Validator: Verify Ed25519 signature, Nonce chống replay, TTL check.
- Sync Dispatcher: Điều tiết tốc độ xả (ADR-014), gán cờ `replayed: True`.
"""
import os
import sys
import time
import json
import random
import threading
import queue
from typing import Dict, Any, Optional, List, Tuple

import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
import uvicorn

from storage.sqlite_outbox import SQLiteOutboxBuffer
from rule_engine.evaluator import LocalRuleEngine
from actuator.command_validator import CommandValidator
from ota.ota_verifier import OTAVerifier

# Cấu hình môi trường
DB_PATH = os.getenv("SQLITE_BUFFER_PATH", "/data/buffer.db")

# Edge MQTT Broker (nội bộ mạng farm edge-net)
EDGE_MQTT_HOST = os.getenv("EDGE_MQTT_HOST", "edge-broker")
EDGE_MQTT_PORT = int(os.getenv("EDGE_MQTT_PORT", "1883"))

# Cloud MQTT Broker (mạng viễn thông WAN cloud-net)
CLOUD_MQTT_HOST = os.getenv("CLOUD_MQTT_HOST", "cloud-broker")
CLOUD_MQTT_PORT = int(os.getenv("CLOUD_MQTT_PORT", "1883"))

PUBLIC_KEY_PATH = os.getenv("CLOUD_PUBLIC_KEY_PATH", "/app/certs_and_keys/cloud_ed25519_public.pem")
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "5001"))
FARM_ID = os.getenv("FARM_ID", "quangnam_01")
GATEWAY_ID = os.getenv("GATEWAY_ID", f"gw_{FARM_ID}")
SYNC_BATCH_SIZE = int(os.getenv("SYNC_BATCH_SIZE", "50"))
SYNC_INTERVAL_SEC = float(os.getenv("SYNC_INTERVAL_SEC", "1.0"))

# Khởi tạo các thành phần cốt lõi
storage = SQLiteOutboxBuffer(db_path=DB_PATH)
rule_engine = LocalRuleEngine(trigger_threshold=40.0, clear_threshold=50.0, irrigation_duration_sec=600.0)
validator = CommandValidator(public_key_path=PUBLIC_KEY_PATH)
ota_verifier = OTAVerifier(public_key_path=PUBLIC_KEY_PATH)

# Hàng đợi trung chuyển bất đồng bộ giải phóng luồng mạng MQTT
inbound_queue: queue.Queue = queue.Queue(maxsize=50000)

app = FastAPI(title="AgriSense Edge Gateway API")

# Biến theo dõi trạng thái mạng & kết nối
is_cloud_connected = False
cloud_mqtt_client: Optional[mqtt.Client] = None
stats_lock = threading.Lock()
gateway_stats = {
    "telemetry_received": 0,
    "telemetry_forwarded": 0,
    "local_rule_triggers": 0,
    "commands_executed": 0,
    "commands_rejected": 0,
    "reconnection_count": 0,
    "dropped_queue_full": 0
}

# ─────────────────────────────────────────────────────────────
# 1. LOCAL INGESTION & GROUP COMMIT WORKER
# ─────────────────────────────────────────────────────────────
def normalize_telemetry_payload(data: Dict[str, Any]) -> Tuple[str, str, int, float, Dict[str, Any]]:
    """Chuẩn hóa dữ liệu từ cả Vendor A và Vendor B trước khi vào Outbox & Rule Engine."""
    dev_id = data.get("device_id") or data.get("station_code") or "unknown_device"
    msg_id = data.get("message_id") or data.get("packet_id") or f"msg_{time.time()}_{random.randint(1000, 9999)}"
    seq_num = int(data.get("seq_num") or data.get("sequence") or 0)

    if "soil_moisture" in data:
        moisture = float(data["soil_moisture"])
    elif "moist_ratio" in data:
        moisture = round(float(data["moist_ratio"]) * 100.0, 1)
    else:
        moisture = 50.0

    return msg_id, dev_id, seq_num, moisture, data

def inbound_processor_worker():
    """Worker nền rút tin từ inbound_queue, gom micro-batch và thực hiện Group Commit vào SQLite WAL."""
    print("[Gateway Core] Khởi chạy luồng Inbound Queue Processor (Group Commit)...")
    while True:
        batch = []
        try:
            first_item = inbound_queue.get(timeout=0.1)
            batch.append(first_item)
            while len(batch) < 50:
                try:
                    batch.append(inbound_queue.get_nowait())
                except queue.Empty:
                    break
        except queue.Empty:
            continue

        db_records = []
        for raw_item in batch:
            msg_id, dev_id, seq_num, moisture, normalized_data = normalize_telemetry_payload(raw_item)
            db_records.append((msg_id, dev_id, seq_num, normalized_data))

            # Kích hoạt Rule Engine tự trị
            action, reason = rule_engine.evaluate_telemetry(dev_id, moisture)
            t_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
            if action == "OPEN":
                print(f"[{t_str}] [LOCAL RULE TRIGGER] Sensor {dev_id} moisture={moisture:.1f}% < 40.0% -> BẬT VAN TƯỚI CỤC BỘ (10 phút)")
                storage.log_valve_action("valve_main", "OPEN", "LOCAL_RULE_OFFLINE", f"Sensor {dev_id}: {reason}")
                with stats_lock:
                    gateway_stats["local_rule_triggers"] += 1
                if is_cloud_connected and cloud_mqtt_client:
                    cloud_mqtt_client.publish(
                        f"agrisense/farms/{FARM_ID}/devices/valve_main/shadow/reported",
                        json.dumps({
                            "valve_id": "valve_main",
                            "state": "OPEN",
                            "override_reason": "LOCAL_RULE_AUTONOMY",
                            "timestamp": time.time(),
                        }),
                        qos=1,
                    )
            elif action == "CLOSE":
                print(f"[{t_str}] [LOCAL RULE TRIGGER] Sensor {dev_id} -> {reason} -> ĐÓNG VAN TƯỚI CỤC BỘ")
                storage.log_valve_action("valve_main", "CLOSE", "LOCAL_RULE_OFFLINE", f"Sensor {dev_id}: {reason}")
                if is_cloud_connected and cloud_mqtt_client:
                    cloud_mqtt_client.publish(
                        f"agrisense/farms/{FARM_ID}/devices/valve_main/shadow/reported",
                        json.dumps({
                            "valve_id": "valve_main",
                            "state": "CLOSED",
                            "override_reason": "LOCAL_RULE_AUTONOMY",
                            "timestamp": time.time(),
                        }),
                        qos=1,
                    )

        # Group commit: 1 transaction duy nhất cho cả batch
        storage.save_telemetry_batch(db_records)
        with stats_lock:
            gateway_stats["telemetry_received"] += len(db_records)

        for _ in batch:
            inbound_queue.task_done()

# ─────────────────────────────────────────────────────────────
# 2. XỬ LÝ LỆNH ĐIỀU KHIỂN CLOUD (ED25519 + NONCE + TTL)
# ─────────────────────────────────────────────────────────────
def handle_signed_command(payload: Dict[str, Any]):
    """Xác thực và thực thi lệnh điều khiển van từ Cloud."""
    t_recv = time.perf_counter()
    is_valid, reason = validator.validate_command(payload)
    t_verified = time.perf_counter()

    cmd_id = payload.get("cmd_id", "unknown")
    action = payload.get("action", "UNKNOWN")
    target = payload.get("target", "valve_main")

    if not is_valid:
        print(f"[SECURITY ALERT] Lệnh {cmd_id} bị TỪ CHỐI: {reason}")
        with stats_lock:
            gateway_stats["commands_rejected"] += 1
        return

    if action == "OPEN":
        dur = payload.get("duration_sec", 600)
        rule_engine.force_open(duration_sec=dur, reason="CLOUD_SIGNED_COMMAND")
        storage.log_valve_action(target, "OPEN", "CLOUD_SIGNED_COMMAND", f"Duration {dur}s")
        print(f"[ACTUATOR] Đã thực thi mở van {target} theo lệnh Cloud có chữ ký (ID: {cmd_id})")
    elif action == "CLOSE":
        rule_engine.force_close(reason="CLOUD_SIGNED_COMMAND")
        storage.log_valve_action(target, "CLOSE", "CLOUD_SIGNED_COMMAND", "Manual close")
        print(f"[ACTUATOR] Đã đóng van {target} theo lệnh Cloud có chữ ký (ID: {cmd_id})")

    t_updated = time.perf_counter()
    with stats_lock:
        gateway_stats["commands_executed"] += 1

    if is_cloud_connected and cloud_mqtt_client:
        t_before_pub = time.perf_counter()
        reported_payload = {
            "valve_id": target,
            "command_id": cmd_id,
            "cmd_id": cmd_id,
            "state": rule_engine.valve_state,
            "timings": {
                "verify_ms": round((t_verified - t_recv) * 1000.0, 3),
                "db_ms": round((t_updated - t_verified) * 1000.0, 3),
                "pub_overhead_ms": round((time.perf_counter() - t_before_pub) * 1000.0, 3),
                "gw_total_ms": round((time.perf_counter() - t_recv) * 1000.0, 3)
            },
            "version": int(time.time()),
            "timestamp": time.time(),
            "source": "ACTUATOR_ACK"
        }
        cloud_mqtt_client.publish(
            f"agrisense/farms/{FARM_ID}/devices/{target}/shadow/reported",
            json.dumps(reported_payload),
            qos=1
        )

# ─────────────────────────────────────────────────────────────
# 3. EDGE MQTT CLIENT (KẾT NỐI EDGE BROKER TRÊN EDGE-NET)
# ─────────────────────────────────────────────────────────────
def on_edge_connect(client, userdata, *args, **kwargs):
    print(f"[MQTT Edge] Kết nối thành công tới Edge Broker {EDGE_MQTT_HOST}:{EDGE_MQTT_PORT}")
    client.subscribe("agrisense/telemetry/raw/#", qos=1)

def on_edge_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        inbound_queue.put_nowait(payload)
    except queue.Full:
        with stats_lock:
            gateway_stats["dropped_queue_full"] += 1
        t_str = time.strftime('%Y-%m-%d %H:%M:%S')
        print(f"[{t_str}] [DROP WARNING] Inbound queue full! Total dropped: {gateway_stats['dropped_queue_full']}")
    except Exception as e:
        pass

def start_edge_mqtt_client():
    while True:
        try:
            try:
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"edge_gw_local_{random.randint(100, 999)}")
            except Exception:
                client = mqtt.Client(client_id=f"edge_gw_local_{random.randint(100, 999)}")
            client.on_connect = on_edge_connect
            client.on_message = on_edge_message
            client.connect(EDGE_MQTT_HOST, EDGE_MQTT_PORT, keepalive=30)
            client.loop_forever()
        except Exception as e:
            print(f"[MQTT Edge Connect Error] {e}")
            time.sleep(2)

# ─────────────────────────────────────────────────────────────
# 4. CLOUD MQTT CLIENT (KẾT NỐI CLOUD BROKER TRÊN CLOUD-NET)
# ─────────────────────────────────────────────────────────────
def on_cloud_connect(client, userdata, *args, **kwargs):
    global is_cloud_connected
    is_cloud_connected = True
    print(f"[MQTT Cloud] Kết nối thành công tới Cloud Broker {CLOUD_MQTT_HOST}:{CLOUD_MQTT_PORT}")
    with stats_lock:
        gateway_stats["reconnection_count"] += 1
    client.publish(
        f"agrisense/gateways/{GATEWAY_ID}/status",
        json.dumps({"gateway_id": GATEWAY_ID, "farm_id": FARM_ID, "status": "ONLINE", "timestamp": time.time()}),
        qos=1,
        retain=True,
    )
    # Hòa giải trạng thái van thực tế sau khi kết nối lại (Edge Safety Override)
    client.publish(
        f"agrisense/farms/{FARM_ID}/devices/valve_main/shadow/reported",
        json.dumps({
            "valve_id": "valve_main",
            "state": rule_engine.valve_state,
            "override_reason": "EDGE_RECONNECT_RECONCILIATION",
            "timestamp": time.time(),
        }),
        qos=1,
    )
    client.subscribe("agrisense/commands/#", qos=1)
    client.subscribe("agrisense/farms/+/devices/+/shadow/delta", qos=1)

def on_cloud_disconnect(client, userdata, *args, **kwargs):
    global is_cloud_connected
    is_cloud_connected = False
    print(f"[MQTT Cloud] Mất kết nối tới Cloud Broker -> Chuyển chế độ Lưu Đệm Offline!")

def on_cloud_message(client, userdata, msg):
    try:
        topic = msg.topic
        payload = json.loads(msg.payload.decode("utf-8"))
        if "commands" in topic or "shadow/delta" in topic:
            handle_signed_command(payload)
    except Exception as e:
        print(f"[Cloud MQTT Message Error] {e}")

def start_cloud_mqtt_client():
    global cloud_mqtt_client
    while True:
        try:
            try:
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"edge_gw_cloud_{random.randint(100, 999)}")
            except Exception:
                client = mqtt.Client(client_id=f"edge_gw_cloud_{random.randint(100, 999)}")
            client.on_connect = on_cloud_connect
            client.on_disconnect = on_cloud_disconnect
            client.on_message = on_cloud_message
            client.will_set(
                f"agrisense/gateways/{GATEWAY_ID}/status",
                json.dumps({"gateway_id": GATEWAY_ID, "farm_id": FARM_ID, "status": "OFFLINE"}),
                qos=1,
                retain=True,
            )
            client.reconnect_delay_set(min_delay=1, max_delay=3)
            client.connect(CLOUD_MQTT_HOST, CLOUD_MQTT_PORT, keepalive=15)
            cloud_mqtt_client = client
            client.loop_forever()
        except Exception as e:
            global is_cloud_connected
            is_cloud_connected = False
            print(f"[MQTT Cloud Connect Error] {e}")
            time.sleep(2)

# ─────────────────────────────────────────────────────────────
# 5. DISPATCHER WORKER: JITTERED RETRY & BATCH FLUSHING (ADR-014)
# ─────────────────────────────────────────────────────────────
def sync_dispatcher_worker():
    """Luồng nền: Khi có mạng -> đọc batch PENDING từ SQLite -> xả lên Cloud có kiểm soát tốc độ (ADR-014)."""
    print(f"[Dispatcher] Khởi chạy luồng xả đệm Store-and-Forward (batch={SYNC_BATCH_SIZE}, interval={SYNC_INTERVAL_SEC}s)...")
    backoff_attempt = 0

    while True:
        time.sleep(SYNC_INTERVAL_SEC)
        if not is_cloud_connected or not cloud_mqtt_client:
            continue

        pending_batch = storage.get_pending_batch(batch_size=SYNC_BATCH_SIZE)
        if not pending_batch:
            backoff_attempt = 0
            continue

        try:
            sent_ids = []
            for item in pending_batch:
                payload = item["payload"]
                if isinstance(payload, dict):
                    # Gán cờ replayed cho bản tin phát lại từ outbox
                    payload["replayed"] = True
                    payload_str = json.dumps(payload, ensure_ascii=False)
                else:
                    payload_str = str(payload)

                cloud_mqtt_client.publish("agrisense/telemetry/ingest", payload_str, qos=1)
                sent_ids.append(item["id"])
                with stats_lock:
                    gateway_stats["telemetry_forwarded"] += 1

            storage.mark_sent(sent_ids)
            backoff_attempt = 0
        except Exception as e:
            backoff_attempt += 1
            jitter_sleep = random.uniform(0.5, min(10.0, 0.5 * (2 ** backoff_attempt)))
            print(f"[Dispatcher Error] Gửi lô thất bại: {e}. Thử lại sau {jitter_sleep:.2f}s")
            time.sleep(jitter_sleep)

# ─────────────────────────────────────────────────────────────
# 6. FASTAPI REST APIS CHO VENDOR B & QUẢN TRỊ
# ─────────────────────────────────────────────────────────────
@app.post("/api/v1/vendor-b/telemetry")
async def receive_vendor_b_telemetry(request: Request):
    """Tiếp nhận dữ liệu từ cảm biến Vendor B qua HTTP Webhook."""
    try:
        data = await request.json()
        try:
            inbound_queue.put_nowait(data)
        except queue.Full:
            with stats_lock:
                gateway_stats["dropped_queue_full"] += 1
            t_str = time.strftime('%Y-%m-%d %H:%M:%S')
            print(f"[{t_str}] [DROP WARNING] Inbound queue full (HTTP)! Total dropped: {gateway_stats['dropped_queue_full']}")
        return {"status": "SUCCESS", "stored_in_buffer": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/status")
@app.get("/api/v1/gateway/status")
async def get_gateway_status():
    """Truy vấn trạng thái tổng thể của Gateway."""
    with stats_lock:
        stats_copy = dict(gateway_stats)
    return {
        "status": "ONLINE" if is_cloud_connected else "OFFLINE_AUTONOMOUS",
        "cloud_connected": is_cloud_connected,
        "valve_state": rule_engine.get_status(),
        "buffer": {
            "pending_count": storage.get_pending_count(),
            "total_count": storage.get_total_count()
        },
        "nonce_cache_size": len(validator.nonce_cache),
        "queue_depth": inbound_queue.qsize(),
        "dropped_queue_full": stats_copy["dropped_queue_full"],
        "stats": stats_copy
    }

@app.get("/api/v1/gateway/valve-history")
async def get_valve_history():
    """Xem nhật ký điều khiển van (cả offline và cloud command)."""
    return {"history": storage.get_valve_history(limit=50)}

def main():
    print(f"[Gateway Core] Khởi động AgriSense Edge Gateway (Port {GATEWAY_PORT})...")
    # 1. Luồng xử lý inbound queue (Group Commit)
    t_inbound = threading.Thread(target=inbound_processor_worker, daemon=True)
    t_inbound.start()

    # 2. Luồng MQTT Edge Client (nội bộ edge-net)
    t_edge = threading.Thread(target=start_edge_mqtt_client, daemon=True)
    t_edge.start()

    # 3. Luồng MQTT Cloud Client (kết nối WAN cloud-net)
    t_cloud = threading.Thread(target=start_cloud_mqtt_client, daemon=True)
    t_cloud.start()

    # 4. Luồng Sync Dispatcher xả đệm
    t_disp = threading.Thread(target=sync_dispatcher_worker, daemon=True)
    t_disp.start()

    # 5. Chạy FastAPI HTTP Server
    uvicorn.run(app, host="0.0.0.0", port=GATEWAY_PORT, log_level="warning")

if __name__ == "__main__":
    main()
