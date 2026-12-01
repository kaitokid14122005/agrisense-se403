import sqlite3
import numpy as np

conn = sqlite3.connect('prototype/data/cloud_tsdb.db')
c = conn.cursor()

runs = [
    'scen1_rep1', 'scen1_rep2', 'scen1_rep3',
    'scen2_rep1', 'scen2_rep2', 'scen2_rep3',
    'ramp_120', 'ramp_140', 'ramp_160', 'ramp_180',
    'scen3_batch50', 'scen3_batch25'
]

print("=" * 130)
print(f"{'Run ID':<15} | {'TSDB Count':<10} | {'Gen Dur (s)':<12} | {'Gen Rate':<10} | {'Ing Dur (s)':<12} | {'Ing Rate':<10} | {'p50 (s)':<9} | {'p95 (s)':<9} | {'p99 (s)':<9} | {'Max (s)':<9}")
print("-" * 130)

for run in runs:
    c.execute('SELECT timestamp, ingested_at FROM telemetry_tsdb WHERE message_id LIKE ? ORDER BY ingested_at ASC;', (f'msg_load_{run}_%',))
    rows = c.fetchall()
    if not rows:
        continue
    timestamps = [r[0] for r in rows]
    ingested_ats = [r[1] for r in rows]
    lags = [ing - ts for ts, ing in rows]

    gen_dur = max(timestamps) - min(timestamps)
    gen_rate = len(rows) / gen_dur if gen_dur > 0 else 0
    ing_dur = max(ingested_ats) - min(ingested_ats)
    ing_rate = len(rows) / ing_dur if ing_dur > 0 else 0

    p50 = np.percentile(lags, 50)
    p95 = np.percentile(lags, 95)
    p99 = np.percentile(lags, 99)
    max_l = max(lags)

    print(f"{run:<15} | {len(rows):<10} | {gen_dur:<12.2f} | {gen_rate:<10.2f} | {ing_dur:<12.2f} | {ing_rate:<10.2f} | {p50:<9.3f} | {p95:<9.3f} | {p99:<9.3f} | {max_l:<9.3f}")

print("=" * 130)
conn.close()
