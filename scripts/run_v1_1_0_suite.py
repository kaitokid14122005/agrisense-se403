#!/usr/bin/env python3
"""
Orchestrator script to run QAS-02A Benchmarks for Architecture v1.1-0
(Persistent Connection, PRAGMA synchronous=FULL, per-message commit)
Records COUNT(*) and DB size before/after every run.
Outputs results to prototype/data/qas02a_v1_1_0_results.jsonl.
Evaluates stop criteria on Ramp-up steps.
"""
import subprocess
import sys
import os
import json
import time
import sqlite3

CWD = os.path.abspath("prototype").replace("\\", "/")
DATA_DIR = os.path.join(CWD, "data")
DB_PATH = os.path.join(DATA_DIR, "cloud_tsdb.db")
RESULTS_FILE = os.path.join(DATA_DIR, "qas02a_v1_1_0_results.jsonl")
META_LOG_FILE = os.path.join(DATA_DIR, "qas02a_v1_1_0_run_metadata.jsonl")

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
        print(f"[!] Error reading container DB metrics: {e}")
        return 0, 0

def run_container_benchmark(cmd_args: list) -> bool:
    docker_cmd = [
        "docker", "run", "--rm",
        "--network", "agrisense-cloud-net",
        "--name", "agrisense-load-gen",
        "-v", f"{CWD}:/app",
        "-v", "prototype_cloud-data:/data",
        "prototype-cloud-ingestion",
        "python3", "-u", "/app/scripts/qas02a_load.py"
    ] + cmd_args + ["--results-file", "/app/data/qas02a_v1_1_0_results.jsonl"]

    print(f"\n=======================================================")
    print(f"[*] EXECUTING v1.1-0 BENCHMARK: {' '.join(cmd_args)}")
    print(f"=======================================================")
    p = subprocess.Popen(docker_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in iter(p.stdout.readline, ''):
        print(line, end='', flush=True)
    p.stdout.close()
    returncode = p.wait()
    return returncode == 0

def get_latest_result(run_id: str) -> dict:
    if not os.path.exists(RESULTS_FILE):
        return {}
    with open(RESULTS_FILE, "r", encoding="utf-8") as f:
        for line in reversed(f.readlines()):
            if not line.strip():
                continue
            data = json.loads(line)
            if data.get("run_id") == run_id:
                return data
    return {}

def record_run(run_id: str, mode: str, rate: float, duration: int, gateways: int):
    cnt_before, size_before = get_db_metrics()
    print(f"\n[METRICS BEFORE {run_id}] TSDB COUNT: {cnt_before} | DB Size: {size_before} bytes ({size_before/(1024*1024):.2f} MB)")

    success = run_container_benchmark([
        "--mode", mode,
        "--rate", str(rate),
        "--duration", str(duration),
        "--run-id", run_id,
        "--gateways", str(gateways)
    ])

    cnt_after, size_after = get_db_metrics()
    print(f"[METRICS AFTER {run_id}] TSDB COUNT: {cnt_after} (delta: {cnt_after - cnt_before}) | DB Size: {size_after} bytes (delta: {size_after - size_before} bytes)")

    meta = {
        "run_id": run_id,
        "timestamp": time.time(),
        "cnt_before": cnt_before,
        "cnt_after": cnt_after,
        "cnt_delta": cnt_after - cnt_before,
        "size_before": size_before,
        "size_after": size_after,
        "size_delta": size_after - size_before,
        "success": success
    }
    with open(META_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(meta) + "\n")

    return success

def main():
    part = sys.argv[1] if len(sys.argv) > 1 else "all"

    # Clean previous v1.1-0 results if starting fresh
    if part == "clean":
        if os.path.exists(RESULTS_FILE):
            os.remove(RESULTS_FILE)
        if os.path.exists(META_LOG_FILE):
            os.remove(META_LOG_FILE)
        print("[*] Cleaned previous v1.1-0 results.")
        return

    # 1. Kịch bản 1 (167 msg/s x 120s x 3 reps = 20,040 msgs each)
    if part in ["all", "scen1"]:
        for rep in [1, 2, 3]:
            run_id = f"v110_scen1_rep{rep}"
            print(f"\n>>> BẮT ĐẦU v1.1-0 KỊCH BẢN 1 - LẦN {rep} ({run_id}) <<<")
            record_run(run_id, mode="stream", rate=167, duration=120, gateways=50)
            time.sleep(10)

    # 2. Ramp-up steps (120, 140, 160, 180, 200, 300, 400, 500, 600 msg/s, 60s each)
    if part in ["all", "ramp"]:
        ramp_rates = [120, 140, 160, 180, 200, 300, 400, 500, 600]
        for rate in ramp_rates:
            run_id = f"v110_ramp_{rate}"
            print(f"\n>>> BẮT ĐẦU v1.1-0 RAMP-UP BƯỚC: {rate} msg/s ({run_id}) <<<")
            success = record_run(run_id, mode="stream", rate=rate, duration=60, gateways=50)

            res = get_latest_result(run_id)
            dropped = res.get("dropped_diff", 0)
            tsdb_rate = res.get("tsdb_rate", 0)
            missing = res.get("missing", 0)

            stop = False
            reasons = []
            if dropped > 0:
                stop = True
                reasons.append(f"Broker dropped = {dropped} > 0")
            if tsdb_rate < 0.8 * rate:
                stop = True
                reasons.append(f"TSDB rate = {tsdb_rate:.2f} < 80% của {rate} ({0.8*rate:.1f} msg/s)")
            if not success:
                stop = True
                reasons.append("Container crash / exit code non-zero")

            if stop:
                print(f"\n[!] TIÊU CHÍ DỪNG ĐÃ KÍCH HOẠT TẠI {rate} msg/s: {'; '.join(reasons)}")
                print(f"[!] Dừng chuỗi ramp-up ngay lập tức!")
                break
            else:
                print(f"[OK] Ramp-up {rate} msg/s ĐẠT, tiếp tục bước sau...")
            time.sleep(10)

    # 3. Kịch bản 2 (1667 msg/s x 60s x 3 reps = 100,020 msgs each)
    if part in ["all", "scen2"]:
        for rep in [1, 2, 3]:
            run_id = f"v110_scen2_rep{rep}"
            print(f"\n>>> BẮT ĐẦU v1.1-0 KỊCH BẢN 2 - LẦN {rep} ({run_id}) <<<")
            record_run(run_id, mode="stream", rate=1667, duration=60, gateways=50)
            time.sleep(10)

if __name__ == "__main__":
    main()
