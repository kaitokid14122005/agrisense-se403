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

def main():
    print("=== 1. JSONL RESULTS SUMMARY ===")
    if os.path.exists(JSONL_PATH):
        with open(JSONL_PATH, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]
        print(f"Total results recorded: {len(lines)}")
        for l in lines:
            d = json.loads(l)
            print(f"{d.get('run_id'):15s}: calls={d.get('publish_calls'):6d} | ack={d.get('puback_count'):6d} | actual={d.get('actual'):6d} | drop={d.get('dropped_diff'):6d} | miss={d.get('missing'):6d} | rate={d.get('tsdb_rate', 0):6.2f} msg/s | p95={d.get('p95_lag_ms', 0)/1000.0:7.2f}s | max={d.get('max_lag_ms', 0)/1000.0:7.2f}s")

if __name__ == "__main__":
    main()
