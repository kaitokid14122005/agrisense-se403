import sqlite3
import json
import os
import csv
import numpy as np
import datetime

DATA_DIR = os.path.abspath("prototype/data")
JSONL_PATH = os.path.join(DATA_DIR, "qas02a_results.jsonl")
STATS_CSV = os.path.join(DATA_DIR, "docker_stats_qas02a.csv")

def parse_mem(mem_str):
    part = mem_str.split('/')[0].strip()
    if 'MiB' in part:
        return float(part.replace('MiB', ''))
    elif 'GiB' in part:
        return float(part.replace('GiB', '')) * 1024.0
    elif 'kB' in part:
        return float(part.replace('kB', '')) / 1024.0
    return 0.0

def parse_cpu(cpu_str):
    return float(cpu_str.replace('%', ''))

def run_audit():
    # 1. Print all JSONL lines
    print("=" * 70)
    print("ALL QAS-02A TEST RUNS IN RESULTS.JSONL")
    print("=" * 70)
    with open(JSONL_PATH, "r", encoding="utf-8") as f:
        lines = [json.loads(l.strip()) for l in f if l.strip()]
    
    for r in lines:
        print(f"RunID: {r.get('run_id')}")
        print(f"  Calls: {r.get('publish_calls')} | PUBACK: {r.get('puback_count')} | TSDB Count: {r.get('actual')} | Dropped Diff: {r.get('dropped_diff')} | Missing: {r.get('missing')}")
        print(f"  TSDB Rate: {r.get('tsdb_rate', 0):.2f} msg/s | Wait Drain: {r.get('total_wait', 0):.2f}s")
        print(f"  Lag p50: {r.get('p50_lag_ms', 0)/1000.0:.3f}s | p95: {r.get('p95_lag_ms', 0)/1000.0:.3f}s | p99: {r.get('p99_lag_ms', 0)/1000.0:.3f}s | Max: {r.get('max_lag_ms', 0)/1000.0:.3f}s")
        print("-" * 50)

if __name__ == "__main__":
    run_audit()
