import urllib.request
import json
import time
import subprocess

for i in range(1, 4):
    res = json.loads(urllib.request.urlopen('http://localhost:5001/status').read().decode())
    print(f"=== STATUS CHECK {i} ({time.strftime('%H:%M:%S')}) ===")
    print("status:", res['status'])
    print("cloud_connected:", res['cloud_connected'])
    print("buffer:", res['buffer'])
    print("stats:", res['stats'])
    if i < 3:
        time.sleep(10)

sql_cmd = """
import sqlite3
conn = sqlite3.connect('/data/buffer.db')
c = conn.cursor()
c.execute("SELECT status, COUNT(*) FROM outbox_telemetry GROUP BY status;")
print("SQL STATUS COUNTS:", c.fetchall())
c.execute("SELECT id, status, retry_count, created_at FROM outbox_telemetry WHERE status='PENDING' LIMIT 5;")
print("SAMPLE PENDING:", c.fetchall())
conn.close()
"""
res_sql = subprocess.run(['docker', 'exec', 'agrisense-edge-gateway', 'python3', '-c', sql_cmd], capture_output=True, text=True)
print("=== DIRECT SQL CHECK /data/buffer.db ===")
print(res_sql.stdout.strip())
