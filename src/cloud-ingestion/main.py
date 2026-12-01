"""
Cloud Ingestion & Stream Processor (AgriSense Cloud)
- Cổng tiếp nhận Telemetry tập trung qua MQTT & REST
- Anti-Corruption Layer (ACL) chuẩn hóa về CDM v1
- Lưu trữ chuỗi thời gian TSDB Idempotent
- CEP Alert Engine: Bắt sự kiện khẩn, chống lặp & phát WebSocket
"""
import os
import time
import json
import random
import threading
import asyncio
from typing import Dict, Any, List

import paho.mqtt.client as mqtt
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from adapters.acl_normalizer import normalize_to_cdm_v1
from tsdb.tsdb_storage import TSDBStorage
from alert_engine.cep_detector import CEPAlertDetector, NotificationDispatcher

MQTT_HOST = os.getenv("MQTT_BROKER_HOST", "mqtt-broker")
MQTT_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
PORT = int(os.getenv("PORT", "8081"))
TSDB_PATH = os.getenv("TSDB_PATH", "/data/cloud_tsdb.db")
HEARTBEAT_TIMEOUT_SEC = float(os.getenv("HEARTBEAT_TIMEOUT_SEC", "45.0"))

app = FastAPI(title="AgriSense Cloud Ingestion & Stream Processing Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

tsdb = TSDBStorage(db_path=TSDB_PATH)
alert_engine = CEPAlertDetector(suppression_sec=1800.0)
notifier = NotificationDispatcher(daily_zns_limit=3)

connected_websockets: List[WebSocket] = []
ws_lock = threading.Lock()

ingest_stats = {
    "total_received": 0,
    "total_inserted": 0,
    "total_duplicates_filtered": 0,
    "total_replayed": 0,
    "alerts_generated": 0,
    "start_time": time.time()
}

def broadcast_ws_message(msg_type: str, data: Any):
    """Phát tin nhắn thời gian thực tới toàn bộ Dashboard WebSockets."""
    payload = json.dumps({"type": msg_type, "data": data, "timestamp": time.time()})
    with ws_lock:
        dead_sockets = []
        for ws in connected_websockets:
            try:
                import asyncio
                # asyncio.run_coroutine_threadsafe if needed, or simple try
            except Exception:
                dead_sockets.append(ws)
        for ws in dead_sockets:
            if ws in connected_websockets:
                connected_websockets.remove(ws)

def process_ingest_message(raw_data: Dict[str, Any]):
    """Chuẩn hóa ACL -> Ghi TSDB -> Bắt cảnh báo CEP."""
    ingest_stats["total_received"] += 1
    if raw_data.get("replayed"):
        ingest_stats["total_replayed"] += 1

    # 1. Chuẩn hóa qua Anti-Corruption Layer (ACL)
    cdm_data = normalize_to_cdm_v1(raw_data)

    # 2. Ghi chèn Idempotent vào TSDB
    is_new = tsdb.insert_telemetry(cdm_data)
    if is_new:
        ingest_stats["total_inserted"] += 1
    else:
        ingest_stats["total_duplicates_filtered"] += 1

    # 3. Quét phát hiện cảnh báo CEP
    alerts = alert_engine.check_telemetry(cdm_data)
    for a in alerts:
        tsdb.insert_alert(
            a["alert_type"], a["severity"], a["device_id"],
            a["zone"], a["message"], a["value"]
        )
        dispatch_res = notifier.dispatch(a)
        ingest_stats["alerts_generated"] += 1
        t_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
        latency = round(time.time() - cdm_data["timestamp"], 3)
        print(f"[{t_str}] [ALERT TRIGGERED -> {dispatch_res['channel']}] [latency: {latency:.3f}s] [{a['severity']}] {a['message']}")

def on_mqtt_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[Cloud Ingest] Đã kết nối MQTT Broker {MQTT_HOST}:{MQTT_PORT}")
        client.subscribe("agrisense/telemetry/ingest", qos=1)
        client.subscribe("agrisense/telemetry/replay", qos=1)
        client.subscribe("agrisense/gateways/+/status", qos=1)
    else:
        print(f"[Cloud Ingest Error] MQTT connect code: {rc}")

def on_mqtt_message(client, userdata, msg):
    try:
        raw_payload = json.loads(msg.payload.decode("utf-8"))
        if msg.topic.startswith("agrisense/gateways/") and msg.topic.endswith("/status"):
            gw_id = raw_payload.get("gateway_id", msg.topic.split("/")[2])
            is_online = str(raw_payload.get("status", "ONLINE")).upper() == "ONLINE"
            alert_engine.set_gateway_status(gw_id, is_online=is_online)
            return
        process_ingest_message(raw_payload)
    except Exception as e:
        print(f"[Cloud Ingest Error] Parse error: {e}")

def heartbeat_monitor_worker():
    """Luồng nền kiểm tra mất tín hiệu (missed-heartbeat) và chặn bão cảnh báo khi Gateway LWT offline."""
    while True:
        time.sleep(5.0)
        try:
            missed_alerts = alert_engine.check_missed_heartbeats(timeout_sec=HEARTBEAT_TIMEOUT_SEC)
            for a in missed_alerts:
                tsdb.insert_alert(
                    a["alert_type"], a["severity"], a["device_id"],
                    a["zone"], a["message"], a["value"]
                )
                dispatch_res = notifier.dispatch(a)
                ingest_stats["alerts_generated"] += 1
                t_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
                print(f"[{t_str}] [HEARTBEAT ALERT -> {dispatch_res['channel']}] [{a['severity']}] {a['message']}")
        except Exception as e:
            print(f"[Heartbeat Monitor Error] {e}")

def start_mqtt_listener():
    while True:
        try:
            client = mqtt.Client(client_id=f"cloud_ingest_{random.randint(100, 999)}")
            client.on_connect = on_mqtt_connect
            client.on_message = on_mqtt_message
            client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
            client.loop_forever()
        except Exception as e:
            time.sleep(2)

# ─────────────────────────────────────────────────────────────
# REST & WEBSOCKET APIS
# ─────────────────────────────────────────────────────────────
@app.get("/api/v1/telemetry/stats")
async def get_stats():
    uptime = time.time() - ingest_stats["start_time"]
    summary = tsdb.get_stats_summary()
    return {
        "ingest_stats": ingest_stats,
        "tsdb_total_records": summary["total_count"],
        "tsdb_distinct_records": summary["distinct_count"],
        "last_ingested_at": summary["last_ingested_at"],
        "total_replayed": ingest_stats["total_replayed"],
        "throughput_avg_msg_per_sec": round(ingest_stats["total_received"] / max(1.0, uptime), 2),
        "uptime_seconds": round(uptime, 1)
    }

@app.get("/api/v1/telemetry/count")
async def get_message_count():
    """Endpoint phục vụ script kiểm thử đối soát số lượng bản tin."""
    return {
        "count": tsdb.count_messages(),
        "duplicates_filtered": ingest_stats["total_duplicates_filtered"]
    }

@app.get("/api/v1/telemetry/recent")
async def get_recent_telemetry(limit: int = 50):
    return {"data": tsdb.get_recent_readings(limit=limit)}

@app.get("/api/v1/zones/overview")
async def get_zones_overview():
    return {"zones": tsdb.get_zone_summary()}

@app.get("/api/v1/alerts")
async def get_alerts(limit: int = 20):
    return {"alerts": tsdb.get_recent_alerts(limit=limit)}

@app.get("/api/v1/notifications/stats")
async def get_notification_stats():
    return {
        "daily_zns_limit": notifier.daily_zns_limit,
        "zns_quota_usage": notifier.zns_quota_usage,
        "recent_dispatches": notifier.dispatch_log[-20:],
    }

@app.get("/api/v1/reports/seasonal")
async def get_seasonal_report(days: int = 30):
    """Báo cáo phân tích xu hướng theo mùa vụ (tổng hợp theo ngày và khu vực)."""
    return {"days": days, "trends": tsdb.get_seasonal_report(days=days)}

@app.post("/api/v1/traceability/events")
async def append_traceability_event(payload: Dict[str, Any]):
    """Ghi nhật ký canh tác bất biến vào chuỗi băm SHA-256."""
    record = tsdb.append_ledger_event(
        batch_id=str(payload.get("batch_id", "BATCH-QN-2026-01")),
        farm_id=str(payload.get("farm_id", "quangnam_01")),
        activity_type=str(payload.get("activity_type", "IRRIGATION_EVENT")),
        details=payload.get("details", {}),
        actor_id=str(payload.get("actor_id", "system")),
    )
    return {"status": "RECORDED", "record": record}

@app.get("/api/v1/traceability/{batch_id}")
async def get_traceability_ledger(batch_id: str):
    """Cổng tra cứu chỉ đọc cho đơn vị thu mua theo mã lô."""
    return {
        "batch_id": batch_id,
        "access_mode": "READ_ONLY",
        "events": tsdb.get_ledger_by_batch(batch_id),
        "verification": tsdb.verify_ledger_chain(batch_id=batch_id),
    }

@app.websocket("/ws/telemetry")
async def websocket_telemetry(websocket: WebSocket):
    await websocket.accept()
    with ws_lock:
        connected_websockets.append(websocket)
    try:
        while True:
            # Gửi định kỳ tóm tắt zone cho dashboard
            zones_data = tsdb.get_zone_summary()
            alerts_data = tsdb.get_recent_alerts(limit=5)
            await websocket.send_json({
                "type": "ZONE_UPDATE",
                "zones": zones_data,
                "recent_alerts": alerts_data,
                "stats": {
                    "total_records": tsdb.count_messages(),
                    "total_received": ingest_stats["total_received"]
                },
                "timestamp": time.time()
            })
            await asyncio.sleep(2.0)
    except (WebSocketDisconnect, asyncio.CancelledError, Exception):
        pass
    finally:
        with ws_lock:
            if websocket in connected_websockets:
                connected_websockets.remove(websocket)

def main():
    print(f"[Cloud Ingest] Khởi động Cloud Ingestion Service trên port {PORT}...")
    t_mqtt = threading.Thread(target=start_mqtt_listener, daemon=True)
    t_mqtt.start()
    t_hb = threading.Thread(target=heartbeat_monitor_worker, daemon=True)
    t_hb.start()
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")

if __name__ == "__main__":
    main()
