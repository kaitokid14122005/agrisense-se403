#!/usr/bin/env python3
"""
Re-run Scenario 1 x 3 on Architecture v1-baseline (non-persistent connection, connection-per-insert)
on the exact same database.
Records COUNT(*) and DB size before and after each run.
Outputs results to prototype/data/qas02a_v1_rerun_results.jsonl.
"""
import subprocess
import os
import sys
import time
import json

CWD = os.path.abspath("prototype").replace("\\", "/")
DATA_DIR = os.path.join(CWD, "data")
RESULTS_FILE = os.path.join(DATA_DIR, "qas02a_v1_rerun_results.jsonl")

def get_db_metrics():
    try:
        cmd = [
            "docker", "exec", "agrisense-cloud-ingestion",
            "python", "-c",
            "import sqlite3, os; "
            "size = os.path.getsize('/data/cloud_tsdb.db'); "
            "conn = sqlite3.connect('/data/cloud_tsdb.db'); "
            "cnt = conn.execute('SELECT count(*) FROM telemetry_tsdb;').fetchone()[0]; "
            "conn.close(); "
            "print(f'{cnt},{size}')"
        ]
        out = subprocess.check_output(cmd, text=True).strip()
        parts = out.split(",")
        return int(parts[0]), int(parts[1])
    except Exception as e:
        print(f"[!] Error reading DB metrics: {e}")
        return 0, 0

def run_scen1(rep_id: str):
    print(f"\n=======================================================")
    print(f">>> BẮT ĐẦU v1-BASELINE KỊCH BẢN 1 - {rep_id} <<<")
    cnt_before, size_before = get_db_metrics()
    print(f"[METRICS BEFORE {rep_id}] TSDB COUNT: {cnt_before} | DB Size: {size_before} bytes ({size_before/(1024*1024):.2f} MB)")
    
    cmd = [
        "docker", "run", "--rm",
        "--network", "agrisense-cloud-net",
        "--name", "agrisense-load-gen",
        "-v", f"{CWD}:/app",
        "-v", "prototype_cloud-data:/data",
        "prototype-cloud-ingestion",
        "python3", "-u", "/app/scripts/qas02a_load.py",
        "--mode", "stream",
        "--rate", "167",
        "--duration", "120",
        "--run-id", rep_id,
        "--gateways", "50",
        "--results-file", "/app/data/qas02a_v1_rerun_results.jsonl"
    ]
    subprocess.run(cmd, check=True)
    
    cnt_after, size_after = get_db_metrics()
    print(f"[METRICS AFTER {rep_id}] TSDB COUNT: {cnt_after} (delta: {cnt_after - cnt_before}) | DB Size: {size_after} bytes (delta: {size_after - size_before} bytes)")

def main():
    print("[*] Bắt đầu chuỗi chạy lại v1-baseline Kịch bản 1 x 3...")
    for rep in ["v1_rerun_scen1_rep1", "v1_rerun_scen1_rep2", "v1_rerun_scen1_rep3"]:
        run_scen1(rep)
        time.sleep(5)
    print("\n[*] Hoàn tất 3 lần đo v1-baseline Kịch bản 1!")

if __name__ == "__main__":
    main()
