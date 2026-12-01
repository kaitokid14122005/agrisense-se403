#!/usr/bin/env python3
"""
Generates side-by-side comparison between Architecture v1 (Baseline) and v1.1-0 (Persistent Connection)
Reads directly from prototype/data/cloud_tsdb.db, prototype/data/qas02a_results.jsonl, and prototype/data/qas02a_v1_1_0_results.jsonl.
"""
import sqlite3
import json
import os
import numpy as np

DB_PATH = "prototype/data/cloud_tsdb.db"
V1_JSONL = "prototype/data/qas02a_results.jsonl"
V110_JSONL = "prototype/data/qas02a_v1_1_0_results.jsonl"

v1_runs = [
    'scen1_rep1', 'scen1_rep2', 'scen1_rep3',
    'scen2_rep1', 'scen2_rep2', 'scen2_rep3',
    'ramp_120', 'ramp_140', 'ramp_160', 'ramp_180'
]

v110_runs = [
    'v110_scen1_rep1', 'v110_scen1_rep2', 'v110_scen1_rep3',
    'v110_scen2_rep1', 'v110_scen2_rep2', 'v110_scen2_rep3',
    'v110_ramp_120', 'v110_ramp_140', 'v110_ramp_160', 'v110_ramp_180',
    'v110_ramp_200', 'v110_ramp_300', 'v110_ramp_400', 'v110_ramp_500', 'v110_ramp_600'
]

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

def get_run_metrics(run_id, prefix="msg_load_"):
    c.execute('SELECT timestamp, ingested_at FROM telemetry_tsdb WHERE message_id LIKE ? ORDER BY ingested_at ASC;', (f'{prefix}{run_id}_%',))
    rows = c.fetchall()
    cnt = len(rows)
    if cnt == 0:
        return None
    timestamps = [r[0] for r in rows]
    ingested_ats = [r[1] for r in rows]
    lags = [ing - ts for ts, ing in rows]

    ts_span = max(timestamps) - min(timestamps) if cnt > 1 else 1.0
    ing_span = max(ingested_ats) - min(ingested_ats) if cnt > 1 else 1.0
    ing_rate = cnt / ing_span if ing_span > 0 else 0.0

    return {
        "cnt": cnt,
        "ts_span": ts_span,
        "ing_span": ing_span,
        "ing_rate": ing_rate,
        "p50_s": np.percentile(lags, 50),
        "p95_s": np.percentile(lags, 95),
        "p99_s": np.percentile(lags, 99),
        "max_s": max(lags)
    }

# Read JSONLs for audit info
v1_audit = {}
with open(V1_JSONL, "r", encoding="utf-8") as f:
    for line in f:
        if line.strip():
            d = json.loads(line)
            v1_audit[d["run_id"]] = d

v110_audit = {}
with open(V110_JSONL, "r", encoding="utf-8") as f:
    for line in f:
        if line.strip():
            d = json.loads(line)
            v110_audit[d["run_id"]] = d

print("=" * 155)
print("BẢNG KẾT QUẢ ĐO CHÍNH THỨC KIẾN TRÚC v1.1-0 (PERSISTENT CONNECTION, FULL SYNC)")
print("=" * 155)
print(f"{'Run ID':<18} | {'publish()':<9} | {'Tốc độ phát':<11} | {'PUBACK':<7} | {'TSDB':<7} | {'Ingest Rate (msg/s)':<19} | {'Drop':<7} | {'Miss':<7} | {'p50 (ms)':<9} | {'p95 (ms)':<9} | {'Max (ms)':<9}")
print("-" * 155)

for r in v110_runs:
    m = get_run_metrics(r)
    j = v110_audit.get(r, {})
    if not m:
        continue
    pub_calls = j.get("publish_calls", m["cnt"])
    pub_rate = pub_calls / m["ts_span"]
    puback = j.get("puback_count", 0)
    drop = j.get("dropped_diff", 0)
    miss = j.get("missing", 0)

    # In milliseconds for small lags, seconds for large
    p50_str = f"{m['p50_s']*1000.0:.2f}" if m['p50_s'] < 1.0 else f"{m['p50_s']:.2f}s"
    p95_str = f"{m['p95_s']*1000.0:.2f}" if m['p95_s'] < 1.0 else f"{m['p95_s']:.2f}s"
    max_str = f"{m['max_s']*1000.0:.2f}" if m['max_s'] < 1.0 else f"{m['max_s']:.2f}s"

    print(f"{r:<18} | {pub_calls:<9} | {pub_rate:<11.2f} | {puback:<7} | {m['cnt']:<7} | {m['ing_rate']:<19.2f} | {drop:<7} | {miss:<7} | {p50_str:<9} | {p95_str:<9} | {max_str:<9}")

print("=" * 155)

# Comparison table
print("\n" + "=" * 145)
print("SO SÁNH ĐỐI ĐẦU GIỮA v1 (BASELINE) VÀ v1.1-0 (PERSISTENT CONNECTION)")
print("=" * 145)
print(f"{'Kịch bản tương đương':<22} | {'Tốc độ ghi v1':<14} | {'Tốc độ ghi v1.1-0':<18} | {'p50 v1':<10} | {'p50 v1.1-0':<12} | {'p95 v1':<10} | {'p95 v1.1-0':<12} | {'Drop v1 -> v1.1-0':<18}")
print("-" * 145)

pairs = [
    ("scen1_rep1", "v110_scen1_rep1"),
    ("scen1_rep2", "v110_scen1_rep2"),
    ("scen1_rep3", "v110_scen1_rep3"),
    ("scen2_rep1", "v110_scen2_rep1"),
    ("scen2_rep2", "v110_scen2_rep2"),
    ("scen2_rep3", "v110_scen2_rep3"),
    ("ramp_120", "v110_ramp_120"),
    ("ramp_140", "v110_ramp_140"),
    ("ramp_160", "v110_ramp_160"),
    ("ramp_180", "v110_ramp_180"),
]

for r1, r2 in pairs:
    m1 = get_run_metrics(r1)
    m2 = get_run_metrics(r2)
    j1 = v1_audit.get(r1, {})
    j2 = v110_audit.get(r2, {})

    p50_1 = f"{m1['p50_s']:.2f}s" if m1['p50_s'] >= 1.0 else f"{m1['p50_s']*1000:.1f}ms"
    p50_2 = f"{m2['p50_s']:.2f}s" if m2['p50_s'] >= 1.0 else f"{m2['p50_s']*1000:.1f}ms"

    p95_1 = f"{m1['p95_s']:.2f}s" if m1['p95_s'] >= 1.0 else f"{m1['p95_s']*1000:.1f}ms"
    p95_2 = f"{m2['p95_s']:.2f}s" if m2['p95_s'] >= 1.0 else f"{m2['p95_s']*1000:.1f}ms"

    drop1 = j1.get("dropped_diff", 0)
    drop2 = j2.get("dropped_diff", 0)
    drop_str = f"{drop1} -> {drop2}"

    print(f"{r1:<22} | {m1['ing_rate']:<14.2f} | {m2['ing_rate']:<18.2f} | {p50_1:<10} | {p50_2:<12} | {p95_1:<10} | {p95_2:<12} | {drop_str:<18}")

print("=" * 145)
conn.close()
