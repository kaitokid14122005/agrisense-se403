"""
Đo lường thực tế xả backlog 7.000 bản tin trên 1 Gateway THẬT
- Bơm 7.000 bản tin vào SQLite /data/buffer.db của Gateway (status='PENDING', replayed=False)
- Khởi động Gateway thật để xả lên Cloud Ingestion
- Ghi nhận thời gian bắt đầu, thời gian kết thúc, tính tốc độ xả thực tế từ min/max ingested_at trong TSDB
"""
import os
import sys
import time
import json
import uuid
import sqlite3

RUN_ID = f"realgw_{int(time.time())}"
GATEWAY_DB = os.getenv("GATEWAY_DB_PATH", "prototype/data/buffer.db")
TSDB_PATH = os.getenv("TSDB_PATH", "prototype/data/cloud_tsdb.db")
NUM_MSGS = 7000

def pump_backlog():
    print(f"[*] Bơm {NUM_MSGS} bản tin backlog vào {GATEWAY_DB}...")
    conn = sqlite3.connect(GATEWAY_DB, timeout=30.0)
    c = conn.cursor()
    
    # Tạo bảng nếu chưa có
    c.execute("""
        CREATE TABLE IF NOT EXISTS outbox_telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id TEXT NOT NULL UNIQUE,
            device_id TEXT NOT NULL,
            seq_num INTEGER NOT NULL,
            payload TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at REAL NOT NULL,
            sent_at REAL
        );
    """)
    
    batch = []
    now = time.time()
    for i in range(1, NUM_MSGS + 1):
        mid = f"msg_load_{RUN_ID}_realgw_{i:06d}"
        payload = {
            "message_id": mid,
            "device_id": "real_gw_01",
            "seq_num": i,
            "timestamp": now,
            "soil_moisture": 62.5,
            "temperature": 27.5,
            "humidity": 68.0,
            "battery_pct": 98.0,
            "zone": "Zone_B",
            "vendor": "vendor_a"
        }
        batch.append((mid, "real_gw_01", i, json.dumps(payload, ensure_ascii=False), "PENDING", now))
    
    c.executemany("""
        INSERT INTO outbox_telemetry (message_id, device_id, seq_num, payload, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, batch)
    conn.commit()
    conn.close()
    print(f"[*] Đã bơm thành công {NUM_MSGS} bản tin vào {GATEWAY_DB}")

def main():
    pump_backlog()
    print(f"[*] RUN_ID: {RUN_ID}")
    print("[*] Sẵn sàng đo xả đệm Gateway thật.")

if __name__ == "__main__":
    main()
