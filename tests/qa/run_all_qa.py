"""
Unified QA Test Runner for AgriSense Edge-Cloud Architecture.
Executes all 4 QA verification modules:
  1. Availability & Offline Resilience (QA-01)
  2. Performance & Command/Alert Latency (QA-02)
  3. Scalability & Stress Ingestion (QA-03)
  4. Security & Cryptographic Attack Vector Rejection (QA-04)

Collects system environment specs and outputs aggregated benchmark results to JSON.
"""

import os
import sys
import time
import json
import platform
import psutil

# Set up pathing
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from qa_availability import run_availability_test
from qa_performance import run_performance_test
from qa_scalability import run_scalability_test
from qa_security import run_security_qa

def collect_machine_specs():
    cpu_freq = psutil.cpu_freq()
    mem = psutil.virtual_memory()
    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "machine_arch": platform.machine(),
        "processor": platform.processor(),
        "cpu_count_physical": psutil.cpu_count(logical=False),
        "cpu_count_logical": psutil.cpu_count(logical=True),
        "cpu_max_freq_mhz": round(cpu_freq.max, 1) if cpu_freq else "N/A",
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "ram_available_gb": round(mem.available / (1024**3), 2),
        "python_version": platform.python_version()
    }

def main():
    print("=" * 70)
    print("AGRISENSE SE-403 ARCHITECTURE VERIFICATION TEST HARNESS (QA-01 -> QA-04)")
    print("=" * 70)

    specs = collect_machine_specs()
    print("HARDWARE & TEST ENVIRONMENT:")
    print(f"  - OS:              {specs['os']} {specs['os_release']} ({specs['machine_arch']})")
    print(f"  - CPU:             {specs['processor']} ({specs['cpu_count_physical']} physical, {specs['cpu_count_logical']} logical cores)")
    print(f"  - RAM:             {specs['ram_total_gb']} GB Total ({specs['ram_available_gb']} GB Available)")
    print(f"  - Python Runtime:  {specs['python_version']}")
    print("=" * 70)

    t_start = time.time()

    # 1. Availability Test (5s WAN cut, 500 messages)
    print("\n>>> EXECUTING TEST 1/4: AVAILABILITY & OFFLINE RESILIENCE <<<")
    avail_result = run_availability_test(offline_seconds=5, total_sensor_cycles=500)

    # 2. Performance Test (250 commands, CEP alert latency)
    print("\n>>> EXECUTING TEST 2/4: PERFORMANCE & LATENCY (p50/p95/p99) <<<")
    perf_result = run_performance_test(command_count=250)

    # 3. Scalability Test (1K, 5K, 10K tiers + 50K extrapolation)
    print("\n>>> EXECUTING TEST 3/4: SCALABILITY & INGESTION STRESS <<<")
    scale_result = run_scalability_test()

    # 4. Security Test (5 attack vectors, 100 iterations each)
    print("\n>>> EXECUTING TEST 4/4: SECURITY & ATTACK VECTORS <<<")
    sec_result = run_security_qa(n_replays=100)

    t_end = time.time()
    total_duration = round(t_end - t_start, 2)

    aggregated = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total_duration_sec": total_duration,
        "machine_specs": specs,
        "availability": avail_result,
        "performance": perf_result,
        "scalability": scale_result,
        "security": sec_result
    }

    out_json = os.path.join(SCRIPT_DIR, "qa_benchmark_results.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(aggregated, f, indent=2, ensure_ascii=False)

    print("\n" + "=" * 70)
    print(f"ALL QA TESTS FINISHED IN {total_duration}s!")
    print(f"Benchmark results successfully exported to: {out_json}")
    print("=" * 70)

if __name__ == "__main__":
    main()
