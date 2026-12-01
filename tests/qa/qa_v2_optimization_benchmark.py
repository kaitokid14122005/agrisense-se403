"""
Benchmark: Đánh giá cải tiến kiến trúc v1 vs v2 cho Ingestion Throughput
- v1 (Hiện tại): Ghi từng bản tin đơn lẻ (Single-record commit), tốn O(N) disk sync
- v2 (Cải tiến): Gộp lô giao dịch (Group Commit / Executemany Batch Ingestion)
Đo đạc thực tế: Throughput (msg/s), Thời gian thực thi (s), Tỷ lệ tăng tốc (Speedup factor)
"""

import os
import sys
import time
import tempfile
from typing import Dict, Any, List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "cloud-ingestion")))
from tsdb.tsdb_storage import TSDBStorage

def generate_telemetry_batch(count: int) -> List[Dict[str, Any]]:
    batch = []
    base_time = time.time()
    for i in range(count):
        batch.append({
            "message_id": f"bench_{count}_{i}_{base_time}",
            "device_id": f"sensor_opt_{i % 500:04d}",
            "seq_num": i,
            "timestamp": base_time + (i * 0.01),
            "soil_moisture": 45.0,
            "temperature": 28.5,
            "humidity": 65.0,
            "battery_pct": 90.0,
            "zone": f"Zone_{i % 4}",
            "vendor": "vendor_a"
        })
    return batch

def run_v1_single_insert(storage: TSDBStorage, data: List[Dict[str, Any]]) -> float:
    t0 = time.perf_counter()
    for d in data:
        storage.insert_telemetry(d)
    t1 = time.perf_counter()
    return t1 - t0

def run_v2_batch_insert(storage: TSDBStorage, data: List[Dict[str, Any]], batch_size: int = 250) -> float:
    t0 = time.perf_counter()
    for i in range(0, len(data), batch_size):
        chunk = data[i : i + batch_size]
        storage.insert_batch_telemetry(chunk)
    t1 = time.perf_counter()
    return t1 - t0

def main():
    print("=" * 75)
    print("AGRISENSE ARCHITECTURAL OPTIMIZATION BENCHMARK: V1 vs V2")
    print("So sánh: Single-record Commit (v1) vs Group Commit Batch Ingest (v2)")
    print("=" * 75)

    test_sizes = [1000, 3000, 5000]
    comparison_results = []

    for size in test_sizes:
        print(f"\n[Benchmarking with N = {size:,} telemetry messages]...")
        dataset = generate_telemetry_batch(size)

        # 1. Đo v1 (Single insert)
        temp_dir_v1 = tempfile.mkdtemp()
        db_v1 = os.path.join(temp_dir_v1, "tsdb_v1.db")
        storage_v1 = TSDBStorage(db_path=db_v1)
        dur_v1 = run_v1_single_insert(storage_v1, dataset)
        tput_v1 = size / max(0.001, dur_v1)

        # 2. Đo v2 (Batch insert)
        temp_dir_v2 = tempfile.mkdtemp()
        db_v2 = os.path.join(temp_dir_v2, "tsdb_v2.db")
        storage_v2 = TSDBStorage(db_path=db_v2)
        dur_v2 = run_v2_batch_insert(storage_v2, dataset, batch_size=250)
        tput_v2 = size / max(0.001, dur_v2)

        speedup = tput_v2 / max(0.001, tput_v1)

        comparison_results.append({
            "size": size,
            "v1_duration_s": round(dur_v1, 3),
            "v1_throughput": round(tput_v1, 1),
            "v2_duration_s": round(dur_v2, 3),
            "v2_throughput": round(tput_v2, 1),
            "speedup_factor": round(speedup, 1)
        })

        print(f"  -> v1 (Single commit): {dur_v1:.3f}s | Throughput: {tput_v1:,.1f} msg/s")
        print(f"  -> v2 (Group commit):  {dur_v2:.3f}s | Throughput: {tput_v2:,.1f} msg/s")
        print(f"  -> HIỆU QUẢ TĂNG TỐC:  {speedup:.1f}x LẦN!")

        # Dọn dẹp
        try:
            os.remove(db_v1)
            os.remove(db_v2)
        except Exception:
            pass

    print("\n" + "=" * 75)
    print("BẢNG TỔNG KẾT SO SÁNH TRƯỚC / SAU CẢI TIẾN KIẾN TRÚC:")
    print(f"{'Quy mô (N)':<12} | {'v1 Throughput':<16} | {'v2 Throughput':<16} | {'Tăng tốc':<12}")
    print("-" * 75)
    for r in comparison_results:
        print(f"{r['size']:<12,d} | {r['v1_throughput']:<11,.1f} msg/s | {r['v2_throughput']:<11,.1f} msg/s | {r['speedup_factor']}x")
    print("=" * 75)

if __name__ == "__main__":
    main()
