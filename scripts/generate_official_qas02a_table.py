#!/usr/bin/env python3
"""
Official Table Generator for QAS-02A
Reads directly from prototype/data/cloud_tsdb.db and prototype/data/qas02a_results.jsonl.
Computes publish rate dynamically as: publish_calls / (max(timestamp) - min(timestamp)).
"""
import sqlite3
import json
import os
import numpy as np

DB_PATH = "prototype/data/cloud_tsdb.db"
JSONL_PATH = "prototype/data/qas02a_results.jsonl"

runs = [
    'scen1_rep1', 'scen1_rep2', 'scen1_rep3',
    'scen2_rep1', 'scen2_rep2', 'scen2_rep3',
    'ramp_120', 'ramp_140', 'ramp_160', 'ramp_180',
    'scen3_batch50', 'scen3_batch25'
]

jsonl_data = {}
with open(JSONL_PATH, "r", encoding="utf-8") as f:
    for line in f:
        if line.strip():
            d = json.loads(line.strip())
            jsonl_data[d["run_id"]] = d

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

print("=" * 165)
print(f"{'Kịch bản':<15} | {'publish()':<9} | {'Tốc độ phát (msg/s)':<19} | {'PUBACK':<7} | {'TSDB count':<10} | {'Span TSDB (s)':<13} | {'TSDB Ingest Rate':<16} | {'TSDB/span ts':<13} | {'$SYS Drop':<9} | {'Missing':<7} | {'p50 (s)':<8} | {'p95 (s)':<8} | {'p99 (s)':<8} | {'Max (s)':<8}")
print("-" * 165)

for run in runs:
    c.execute('SELECT timestamp, ingested_at FROM telemetry_tsdb WHERE message_id LIKE ? ORDER BY ingested_at ASC;', (f'msg_load_{run}_%',))
    rows = c.fetchall()
    cnt = len(rows)
    timestamps = [r[0] for r in rows]
    ingested_ats = [r[1] for r in rows]
    lags = [ing - ts for ts, ing in rows]

    j = jsonl_data.get(run, {})
    pub_calls = j.get("publish_calls", cnt)
    puback = j.get("puback_count", 0)
    drop_diff = j.get("dropped_diff", 0)
    missing = j.get("missing", 0)

    # Dynamic calculation of publish rate from min and max timestamp of publish calls
    ts_span = max(timestamps) - min(timestamps) if cnt > 0 else 0
    publish_rate = pub_calls / ts_span if ts_span > 0 else 0.0
    ts_span_rate = cnt / ts_span if ts_span > 0 else 0.0

    ing_span = max(ingested_ats) - min(ingested_ats) if cnt > 0 else 0
    ing_rate = cnt / ing_span if ing_span > 0 else 0.0

    p50 = np.percentile(lags, 50)
    p95 = np.percentile(lags, 95)
    p99 = np.percentile(lags, 99)
    max_l = max(lags)

    print(f"{run:<15} | {pub_calls:<9} | {publish_rate:<19.2f} | {puback:<7} | {cnt:<10} | {ing_span:<13.2f} | {ing_rate:<16.2f} | {ts_span_rate:<13.2f} | {drop_diff:<9} | {missing:<7} | {p50:<8.3f} | {p95:<8.3f} | {p99:<8.3f} | {max_l:<8.3f}")

print("=" * 165)
conn.close()
