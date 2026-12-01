import os
import csv
import numpy as np

files = [
    ("1A Baseline (Linux)", "prototype/data/qas02b_linux_1000.csv", "s"),
    ("1A có tải nền (Windows)", "prototype/data/qas02b_load.csv", "s"),
    ("1B TCP_NODELAY", "prototype/data/qas02b_tcp_nodelay.csv", "s"),
    ("1C Split Conn", "prototype/data/qas02b_split_conn.csv", "s"),
    ("REST API (Windows :8082)", "prototype/data/qas02b_rest_1000.csv", "ms")
]

print("=" * 105)
print(f"{'Biến thể':<28} | {'N':<5} | {'p50 (ms)':<10} | {'p95 (ms)':<10} | {'p99 (ms)':<10} | {'Max (ms)':<10} | {'Mean (ms)':<10}")
print("-" * 105)

for label, fpath, unit in files:
    latencies = []
    with open(fpath, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            if unit == "s":
                val = float(r["latency_s"]) * 1000.0
            else:
                val = float(r["latency_ms"])
            latencies.append(val)

    p50 = np.percentile(latencies, 50)
    p95 = np.percentile(latencies, 95)
    p99 = np.percentile(latencies, 99)
    max_l = max(latencies)
    mean_l = np.mean(latencies)

    print(f"{label:<28} | {len(latencies):<5} | {p50:<10.3f} | {p95:<10.3f} | {p99:<10.3f} | {max_l:<10.3f} | {mean_l:<10.3f}")

print("=" * 105)
