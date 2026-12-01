#!/usr/bin/env python3
"""
Inspect exact timings, spans, and metrics for v1, v1 rerun, and v1.1-0.
"""
import sqlite3
import json
import os

DB_PATH = "prototype/data/cloud_tsdb.db"
RESULTS_V1 = "prototype/data/qas02a_results.jsonl"
RESULTS_V1_RERUN = "prototype/data/qas02a_v1_rerun_results.jsonl"
RESULTS_V110 = "prototype/data/qas02a_v1_1_0_results.jsonl"

def load_jsonl(path):
    data = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    d = json.loads(line.strip())
                    data[d["run_id"]] = d
    return data

d_v1 = load_jsonl(RESULTS_V1)
d_v1_rerun = load_jsonl(RESULTS_V1_RERUN)
d_v110 = load_jsonl(RESULTS_V110)

print("=" * 120)
print("1. TRÍCH XUẤT THÔ CÁC GIÁ TRỊ TỪ FILE JSONL CHO BẢNG MỤC 2.3")
print("=" * 120)

print("\n--- A. KỊCH BẢN 1 (TẢI DANH ĐỊNH 167 msg/s) ---")
print("Kiến trúc v1 GỐC (prototype/data/qas02a_results.jsonl):")
for r in ["scen1_rep1", "scen1_rep2", "scen1_rep3"]:
    d = d_v1[r]
    p50_s = d["p50_lag_ms"] / 1000.0
    p95_s = d["p95_lag_ms"] / 1000.0
    print(f"  {r}: TSDB Rate = {d['tsdb_rate']:6.2f} msg/s | p50 = {d['p50_lag_ms']:9.3f} ms ({p50_s:6.2f}s) | p95 = {d['p95_lag_ms']:9.3f} ms ({p95_s:6.2f}s) | Max = {d['max_lag_ms']/1000:6.2f}s")

print("\nKiến trúc v1 RERUN (prototype/data/qas02a_v1_rerun_results.jsonl):")
for r in ["v1_rerun_scen1_rep1", "v1_rerun_scen1_rep2", "v1_rerun_scen1_rep3"]:
    d = d_v1_rerun[r]
    p50_s = d["p50_lag_ms"] / 1000.0
    p95_s = d["p95_lag_ms"] / 1000.0
    print(f"  {r}: TSDB Rate = {d['tsdb_rate']:6.2f} msg/s | p50 = {d['p50_lag_ms']:9.3f} ms ({p50_s:6.2f}s) | p95 = {d['p95_lag_ms']:9.3f} ms ({p95_s:6.2f}s) | Max = {d['max_lag_ms']/1000:6.2f}s")

print("\nKiến trúc v1.1-0 (prototype/data/qas02a_v1_1_0_results.jsonl):")
for r in ["v110_scen1_rep1", "v110_scen1_rep2", "v110_scen1_rep3"]:
    d = d_v110[r]
    print(f"  {r}: TSDB Rate = {d['tsdb_rate']:6.2f} msg/s | p50 = {d['p50_lag_ms']:9.3f} ms | p95 = {d['p95_lag_ms']:9.3f} ms | Max = {d['max_lag_ms']:9.3f} ms ({d['max_lag_ms']/1000:6.2f}s)")

print("\n--- B. KỊCH BẢN 2 (TẢI ĐỈNH 1.667 msg/s) ---")
print("Kiến trúc v1 GỐC (prototype/data/qas02a_results.jsonl):")
for r in ["scen2_rep1", "scen2_rep2", "scen2_rep3"]:
    d = d_v1[r]
    p50_s = d["p50_lag_ms"] / 1000.0
    p95_s = d["p95_lag_ms"] / 1000.0
    drop_pct = (d['dropped_diff'] / d['publish_calls']) * 100
    print(f"  {r}: TSDB Rate = {d['tsdb_rate']:6.2f} msg/s | Drop = {d['dropped_diff']:5d} ({drop_pct:5.2f}%) | p50 = {d['p50_lag_ms']:10.3f} ms ({p50_s:6.2f}s) | p95 = {d['p95_lag_ms']:10.3f} ms ({p95_s:6.2f}s)")

print("\nKiến trúc v1.1-0 (prototype/data/qas02a_v1_1_0_results.jsonl):")
for r in ["v110_scen2_rep1", "v110_scen2_rep2", "v110_scen2_rep3"]:
    d = d_v110[r]
    p50_s = d["p50_lag_ms"] / 1000.0
    p95_s = d["p95_lag_ms"] / 1000.0
    drop_pct = (d['dropped_diff'] / d['publish_calls']) * 100
    print(f"  {r}: TSDB Rate = {d['tsdb_rate']:6.2f} msg/s | Drop = {d['dropped_diff']:5d} ({drop_pct:5.2f}%) | p50 = {d['p50_lag_ms']:10.3f} ms ({p50_s:6.2f}s) | p95 = {d['p95_lag_ms']:10.3f} ms ({p95_s:6.2f}s)")

print("\n" + "=" * 120)
print("2. CHI TIẾT TIMING CỦA v110_scen1_rep1 (GIẢI THÍCH 157.00 msg/s)")
print("=" * 120)

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()
for rid in ["v110_scen1_rep1", "v110_scen1_rep2", "v110_scen1_rep3"]:
    c.execute("SELECT MIN(timestamp), MAX(timestamp), MIN(ingested_at), MAX(ingested_at), COUNT(*) FROM telemetry_tsdb WHERE message_id LIKE ?;", (f"msg_load_{rid}_%",))
    min_ts, max_ts, min_ing, max_ing, cnt = c.fetchone()
    ts_span = max_ts - min_ts
    ing_span = max_ing - min_ing
    print(f"{rid}:")
    print(f"  Count: {cnt}")
    print(f"  min(timestamp)   = {min_ts:.6f}")
    print(f"  max(timestamp)   = {max_ts:.6f} | Span phát (timestamp):  {ts_span:.3f} s -> Tốc độ phát thực tế = {cnt/ts_span:.2f} msg/s")
    print(f"  min(ingested_at) = {min_ing:.6f}")
    print(f"  max(ingested_at) = {max_ing:.6f} | Span ghi (ingested_at): {ing_span:.3f} s -> Tốc độ ghi TSDB      = {cnt/ing_span:.2f} msg/s")
    print(f"  Chênh lệch giữa thời gian ghi và thời gian phát: {ing_span - ts_span:.4f} s")
    print()
conn.close()
