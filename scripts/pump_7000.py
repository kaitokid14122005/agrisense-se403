import sqlite3
import json
import time

RUN_ID = "realgw_7000"
conn = sqlite3.connect("/data/buffer.db")
c = conn.cursor()

c.execute("DELETE FROM outbox_telemetry WHERE message_id LIKE 'msg_load_realgw_%'")
conn.commit()

now = time.time()
batch = []
for i in range(1, 7001):
    mid = f"msg_load_{RUN_ID}_gwreal_{i:06d}"
    payload = {
        "message_id": mid,
        "device_id": "real_gateway_01",
        "seq_num": i,
        "timestamp": now,
        "soil_moisture": 63.0,
        "temperature": 28.0,
        "humidity": 70.0,
        "battery_pct": 97.0,
        "zone": "Zone_Real",
        "vendor": "vendor_a"
    }
    batch.append((mid, "real_gateway_01", i, json.dumps(payload, ensure_ascii=False), "PENDING", now))

c.executemany("""
    INSERT INTO outbox_telemetry (message_id, device_id, seq_num, payload, status, created_at)
    VALUES (?, ?, ?, ?, ?, ?)
""", batch)
conn.commit()

c.execute("SELECT COUNT(*) FROM outbox_telemetry WHERE status='PENDING'")
print(f"Total PENDING in Gateway buffer.db: {c.fetchone()[0]}")
conn.close()
