import subprocess
import sys

def get_gw_buffer_counts():
    script = """
import sqlite3
conn = sqlite3.connect('/data/buffer.db')
c = conn.cursor()
c.execute("SELECT (SELECT COUNT(*) FROM outbox_telemetry WHERE status='PENDING'), COUNT(*) FROM outbox_telemetry")
r = c.fetchone()
print(f"{r[0]} {r[1]}")
conn.close()
"""
    res = subprocess.run(["docker", "exec", "agrisense-edge-gateway", "python3", "-c", script], capture_output=True, text=True)
    out = res.stdout.strip()
    if out:
        parts = out.split()
        return int(parts[0]), int(parts[1])
    return 0, 0

def get_real_db_counts():
    script = """
import sqlite3
conn = sqlite3.connect('/data/cloud_tsdb.db')
c = conn.cursor()
c.execute("SELECT COUNT(*), COUNT(DISTINCT message_id), COALESCE(MAX(ingested_at), 0.0) FROM telemetry_tsdb")
r = c.fetchone()
print(f"{r[0]} {r[1]} {r[2]}")
conn.close()
"""
    res = subprocess.run(["docker", "exec", "agrisense-cloud-ingestion", "python3", "-c", script], capture_output=True, text=True)
    out = res.stdout.strip()
    if out:
        parts = out.split()
        return int(parts[0]), int(parts[1]), float(parts[2])
    return 0, 0, 0.0

if __name__ == "__main__":
    print("GW:", get_gw_buffer_counts())
    print("TSDB:", get_real_db_counts())
