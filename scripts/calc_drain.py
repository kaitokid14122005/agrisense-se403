import sqlite3
import sys

run_id = sys.argv[1] if len(sys.argv) > 1 else "thundering_batch50"
conn = sqlite3.connect("/data/cloud_tsdb.db")
c = conn.cursor()

c.execute("SELECT MIN(ingested_at), MAX(ingested_at), MIN(timestamp), MAX(timestamp), COUNT(*) FROM telemetry_tsdb WHERE message_id LIKE ?", (f"msg_load_{run_id}_%",))
min_ing, max_ing, min_ts, max_ts, cnt = c.fetchone()
dur = max_ing - min_ing if max_ing and min_ing else 1.0
print(f"Run ID: {run_id}")
print(f"Total TSDB records: {cnt}")
print(f"Drain Ingest Duration: {dur:.2f}s")
print(f"Average Ingest Rate: {cnt / dur:.2f} msg/s")
print(f"Max Stream Lag: {max_ing - min_ts:.2f}s")
