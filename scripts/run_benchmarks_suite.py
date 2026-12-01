#!/usr/bin/env python3
"""
Orchestrator script to run QAS-02A benchmarks sequentially via isolated docker containers.
Evaluates stop criteria for ramp-up steps and captures all results.
"""
import subprocess
import sys
import os
import json
import time

CWD = os.path.abspath("prototype").replace("\\", "/")
DATA_DIR = os.path.join(CWD, "data")
RESULTS_FILE = os.path.join(DATA_DIR, "qas02a_results.jsonl")

def run_container_benchmark(cmd_args: list) -> bool:
    docker_cmd = [
        "docker", "run", "--rm",
        "--network", "agrisense-cloud-net",
        "--name", "agrisense-load-gen",
        "-v", f"{CWD}:/app",
        "-v", "prototype_cloud-data:/data",
        "prototype-cloud-ingestion",
        "python3", "-u", "/app/scripts/qas02a_load.py"
    ] + cmd_args

    print(f"\n=======================================================")
    print(f"[*] EXECUTING: {' '.join(cmd_args)}")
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

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"

    # 1. Scenario 2 (1667 msg/s x 60s x 3 reps)
    if mode in ["all", "scen2"]:
        for rep in [1, 2, 3]:
            run_id = f"scen2_rep{rep}"
            print(f"\n>>> BẮT ĐẦU KỊCH BẢN 2 - LẦN {rep} ({run_id}) <<<")
            success = run_container_benchmark([
                "--mode", "stream",
                "--rate", "1667",
                "--duration", "60",
                "--run-id", run_id,
                "--gateways", "50"
            ])
            if not success:
                print(f"[!] Lỗi khi chạy {run_id}")
            time.sleep(5)

    # 2. Ramp-up steps (120, 140, 160, 180 msg/s, 60s each)
    if mode in ["all", "ramp"]:
        ramp_rates = [120, 140, 160, 180]
        for rate in ramp_rates:
            run_id = f"ramp_{rate}"
            print(f"\n>>> BẮT ĐẦU RAMP-UP BƯỚC: {rate} msg/s ({run_id}) <<<")
            success = run_container_benchmark([
                "--mode", "stream",
                "--rate", str(rate),
                "--duration", "60",
                "--run-id", run_id,
                "--gateways", "50"
            ])
            res = get_latest_result(run_id)
            print(f"\n[+] Kết quả Ramp-up {rate} msg/s: {res}")
            
            # Check stop criteria:
            # - dropped > 0
            # - throughput < 80% of publish rate
            # - crash / missing > 0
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
            if missing > 0:
                stop = True
                reasons.append(f"Missing messages = {missing} > 0")
            if not success:
                stop = True
                reasons.append("Container crash / exit code non-zero")

            if stop:
                print(f"\n[!] TIÊU CHÍ DỪNG ĐÃ KÍCH HOẠT TẠI {rate} msg/s: {'; '.join(reasons)}")
                print(f"[!] Dừng chuỗi ramp-up ngay lập tức!")
                break
            else:
                print(f"[OK] Ramp-up {rate} msg/s ĐẠT, tiếp tục bước sau...")
            time.sleep(5)

    # 3. Scenario 3 (Thundering Herd: 300 gw x 510 msgs = 153,000 msgs)
    if mode in ["all", "scen3"]:
        # Biến thể (i): batch_size = 50
        print(f"\n>>> BẮT ĐẦU KỊCH BẢN 3 - BIẾN THỂ 1: batch_size = 50 <<<")
        run_container_benchmark([
            "--mode", "flush",
            "--gateways", "300",
            "--backlog", "510",
            "--batch-size", "50",
            "--interval", "1.0",
            "--run-id", "scen3_batch50"
        ])
        time.sleep(5)

        # Biến thể (ii): batch_size = 25
        print(f"\n>>> BẮT ĐẦU KỊCH BẢN 3 - BIẾN THỂ 2: batch_size = 25 <<<")
        run_container_benchmark([
            "--mode", "flush",
            "--gateways", "300",
            "--backlog", "510",
            "--batch-size", "25",
            "--interval", "1.0",
            "--run-id", "scen3_batch25"
        ])

if __name__ == "__main__":
    main()
