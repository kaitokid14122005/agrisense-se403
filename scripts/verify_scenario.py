import sqlite3
import sys

run_id = sys.argv[1] if len(sys.argv) > 1 else "scen1_167"
conn = sqlite3.connect("/data/cloud_tsdb.db")
c = conn.cursor()

c.execute("SELECT COUNT(*) FROM telemetry_tsdb WHERE message_id LIKE ?", (f"msg_load_{run_id}_%",))
total = c.fetchone()[0]

c.execute("""
    SELECT device_id, COUNT(*), MIN(seq_num), MAX(seq_num)
    FROM telemetry_tsdb
    WHERE message_id LIKE ?
    GROUP BY device_id
""", (f"msg_load_{run_id}_%",))
rows = c.fetchall()

missing_devs = 0
total_missing_msgs = 0
for d, cnt, s_min, s_max in rows:
    expected = s_max - s_min + 1
    if cnt != expected or s_min != 1:
        missing_devs += 1
        total_missing_msgs += (expected - cnt)

print(f"Run ID: {run_id}")
print(f"Total TSDB records: {total}")
print(f"Total devices: {len(rows)}")
print(f"Missing sequences: {total_missing_msgs} messages across {missing_devs} devices")
