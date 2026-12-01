#!/usr/bin/env python3
"""
AgriSense Micro-profiling (No Connect/Close per message)
Measures pure Parse+Normalize, Execute, and Commit(FULL) with a persistent connection.
Target: N = 10,000 samples.
Operates on temporary DB /data/profile_temp_noconn.db.
"""
import os
import sys
import time
import json
import sqlite3
import statistics
import resource

def read_stat_delayacct():
    """Reads utime, stime, delayacct_blkio_ticks from /proc/self/stat."""
    try:
        with open("/proc/self/stat", "r") as f:
            fields = f.read().split()
            utime = int(fields[13])
            stime = int(fields[14])
            blkio_ticks = int(fields[41]) if len(fields) >= 42 else 0
            return utime, stime, blkio_ticks
    except Exception:
        return 0, 0, 0

def read_proc_io():
    io_data = {}
    if os.path.exists("/proc/self/io"):
        try:
            with open("/proc/self/io", "r") as f:
                for line in f:
                    parts = line.strip().split(":")
                    if len(parts) == 2:
                        io_data[parts[0].strip()] = int(parts[1].strip())
        except Exception:
            pass
    return io_data

def get_normalizer():
    for p in ["/app", "prototype/cloud-ingestion", "cloud-ingestion"]:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
    try:
        from adapters.acl_normalizer import normalize_to_cdm_v1
        return normalize_to_cdm_v1
    except ImportError:
        def fallback_normalizer(raw_data: dict) -> dict:
            return {
                "message_id": str(raw_data.get("message_id", f"a_{time.time()}")),
                "device_id": str(raw_data.get("device_id", "unknown")),
                "seq_num": int(raw_data.get("seq_num", 0)),
                "timestamp": float(raw_data.get("timestamp", time.time())),
                "soil_moisture": float(raw_data.get("soil_moisture", 50.0)),
                "temperature": float(raw_data.get("temperature", 28.0)),
                "humidity": float(raw_data.get("humidity", 70.0)),
                "battery_pct": float(raw_data.get("battery_pct", 100.0)),
                "zone": str(raw_data.get("zone", "Zone_Default")),
                "vendor": "vendor_a",
                "schema_version": "1.0"
            }
        return fallback_normalizer

def percentile(sorted_list, pct):
    if not sorted_list:
        return 0.0
    k = (len(sorted_list) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_list) - 1)
    d0 = sorted_list[f] * (c - k)
    d1 = sorted_list[c] * (k - f)
    return d0 + d1

def main():
    normalizer = get_normalizer()
    n_samples = int(os.getenv("PROFILE_N", "10000"))
    db_path = "/data/profile_temp_noconn.db" if os.path.isdir("/data") else "profile_temp_noconn.db"

    print("=" * 75)
    print("AGRISENSE MICRO-PROFILING: PERSISTENT CONNECTION (NO CONNECT/CLOSE)")
    print(f"Target Samples: N = {n_samples}")
    print(f"Temporary DB Path: {os.path.abspath(db_path)}")
    print("=" * 75)

    # Clean existing temp DB
    for ext in ["", "-wal", "-shm"]:
        fpath = db_path + ext
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception:
                pass

    # Open persistent connection
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = FULL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS telemetry_tsdb (
            message_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            seq_num INTEGER NOT NULL,
            timestamp REAL NOT NULL,
            soil_moisture REAL NOT NULL,
            temperature REAL NOT NULL,
            humidity REAL NOT NULL,
            battery_pct REAL NOT NULL,
            zone TEXT NOT NULL,
            vendor TEXT NOT NULL,
            ingested_at REAL NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tsdb_zone_time ON telemetry_tsdb(zone, timestamp);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tsdb_device_time ON telemetry_tsdb(device_id, timestamp);")
    conn.commit()

    sync_mode = conn.execute("PRAGMA synchronous;").fetchone()[0]
    journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    print(f"PRAGMA synchronous = {sync_mode} (FULL), journal_mode = {journal_mode}")

    # Pre-generate JSON payloads
    raw_payloads = [
        json.dumps({
            "message_id": f"prof_msg_{i:07d}",
            "device_id": f"sensor_node_{i % 50:03d}",
            "seq_num": i,
            "timestamp": 1700000000.0 + (i * 0.1),
            "soil_moisture": 45.2 + (i % 20) * 0.1,
            "temperature": 28.5 + (i % 15) * 0.1,
            "humidity": 65.0 - (i % 10) * 0.2,
            "battery_pct": 98.0 - (i % 5) * 0.5,
            "zone": f"Zone_{(i % 4) + 1}",
            "vendor": "vendor_a"
        })
        for i in range(n_samples)
    ]

    times_parse_norm = []
    times_execute = []
    times_commit = []
    times_total = []

    insert_sql = """
        INSERT INTO telemetry_tsdb (
            message_id, device_id, seq_num, timestamp,
            soil_moisture, temperature, humidity, battery_pct,
            zone, vendor, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(message_id) DO NOTHING;
    """

    # Baseline resource stats
    io_before = read_proc_io()
    rusage_before = resource.getrusage(resource.RUSAGE_SELF)
    _, _, blkio_before = read_stat_delayacct()
    wall_start = time.perf_counter()

    for i in range(n_samples):
        t_msg_start = time.perf_counter_ns()

        # Step 1: Parse + Normalize
        t0 = time.perf_counter_ns()
        raw_dict = json.loads(raw_payloads[i])
        cdm = normalizer(raw_dict)
        t1 = time.perf_counter_ns()

        # Step 2: Execute INSERT
        now = time.time()
        params = (
            cdm["message_id"], cdm["device_id"], cdm["seq_num"],
            cdm["timestamp"], cdm["soil_moisture"], cdm["temperature"],
            cdm["humidity"], cdm["battery_pct"], cdm["zone"],
            cdm.get("vendor", "vendor_a"), now
        )
        t2 = time.perf_counter_ns()
        conn.execute(insert_sql, params)
        t3 = time.perf_counter_ns()

        # Step 3: Commit (synchronous=FULL fsync)
        t4 = time.perf_counter_ns()
        conn.commit()
        t5 = time.perf_counter_ns()

        t_msg_end = time.perf_counter_ns()

        times_parse_norm.append((t1 - t0) / 1000.0)
        times_execute.append((t3 - t2) / 1000.0)
        times_commit.append((t5 - t4) / 1000.0)
        times_total.append((t_msg_end - t_msg_start) / 1000.0)

    wall_end = time.perf_counter()
    rusage_after = resource.getrusage(resource.RUSAGE_SELF)
    _, _, blkio_after = read_stat_delayacct()
    io_after = read_proc_io()

    wall_duration = wall_end - wall_start
    overall_throughput = n_samples / wall_duration

    # Verify count
    count = conn.execute("SELECT count(*) FROM telemetry_tsdb;").fetchone()[0]
    conn.close()

    # Clean up temp DB
    for ext in ["", "-wal", "-shm"]:
        fpath = db_path + ext
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception:
                pass

    def calc_stats(arr):
        s_arr = sorted(arr)
        return {
            "mean": statistics.mean(arr),
            "p50": percentile(s_arr, 50),
            "p95": percentile(s_arr, 95),
            "p99": percentile(s_arr, 99),
            "max": max(arr)
        }

    s_parse = calc_stats(times_parse_norm)
    s_exec = calc_stats(times_execute)
    s_commit = calc_stats(times_commit)
    s_total = calc_stats(times_total)

    sum_parse_ms = sum(times_parse_norm) / 1000.0
    sum_exec_ms = sum(times_execute) / 1000.0
    sum_commit_ms = sum(times_commit) / 1000.0
    sum_total_ms = sum(times_total) / 1000.0

    print("\n" + "=" * 75)
    print("MICRO-BENCHMARK RESULTS (PERSISTENT CONNECTION, N = 10,000)")
    print("=" * 75)
    print(f"Records successfully inserted: {count} / {n_samples}")
    print(f"Total Wall Time: {wall_duration:.4f} s")
    print(f"Overall Ingestion Throughput: {overall_throughput:.2f} msg/s (So sánh với 126 - 141 msg/s)")

    print("\n--- STAGE LATENCY BREAKDOWN (ms) ---")
    print(f"{'Stage':<25} | {'Mean (ms)':<10} | {'P50 (ms)':<10} | {'P95 (ms)':<10} | {'P99 (ms)':<10} | {'Max (ms)':<10} | {'Share %':<8}")
    print("-" * 92)
    print(f"{'1. Parse + Normalize':<25} | {s_parse['mean']/1000:<10.3f} | {s_parse['p50']/1000:<10.3f} | {s_parse['p95']/1000:<10.3f} | {s_parse['p99']/1000:<10.3f} | {s_parse['max']/1000:<10.3f} | {sum_parse_ms/sum_total_ms*100:<7.2f}%")
    print(f"{'2. Execute (INSERT)':<25} | {s_exec['mean']/1000:<10.3f} | {s_exec['p50']/1000:<10.3f} | {s_exec['p95']/1000:<10.3f} | {s_exec['p99']/1000:<10.3f} | {s_exec['max']/1000:<10.3f} | {sum_exec_ms/sum_total_ms*100:<7.2f}%")
    print(f"{'3. Commit (fsync FULL)':<25} | {s_commit['mean']/1000:<10.3f} | {s_commit['p50']/1000:<10.3f} | {s_commit['p95']/1000:<10.3f} | {s_commit['p99']/1000:<10.3f} | {s_commit['max']/1000:<10.3f} | {sum_commit_ms/sum_total_ms*100:<7.2f}%")
    print("-" * 92)
    print(f"{'TOTAL per Message':<25} | {s_total['mean']/1000:<10.3f} | {s_total['p50']/1000:<10.3f} | {s_total['p95']/1000:<10.3f} | {s_total['p99']/1000:<10.3f} | {s_total['max']/1000:<10.3f} | 100.00%")

    user_cpu_s = rusage_after.ru_utime - rusage_before.ru_utime
    sys_cpu_s = rusage_after.ru_stime - rusage_before.ru_stime
    total_cpu_s = user_cpu_s + sys_cpu_s
    non_cpu_s = max(0.0, wall_duration - total_cpu_s)
    vol_csw = rusage_after.ru_nvcsw - rusage_before.ru_nvcsw
    invol_csw = rusage_after.ru_nivcsw - rusage_before.ru_nivcsw

    pct_user = (user_cpu_s / wall_duration) * 100.0
    pct_sys = (sys_cpu_s / wall_duration) * 100.0
    pct_non_cpu = (non_cpu_s / wall_duration) * 100.0

    print("\n--- CPU & KHÔNG CHẠY CPU ANALYSIS ---")
    print(f"User CPU Time:                     {user_cpu_s:.4f} s ({pct_user:.2f}%)")
    print(f"System CPU Time:                   {sys_cpu_s:.4f} s ({pct_sys:.2f}%)")
    print(f"Thời gian không chạy CPU (= wall - user - sys): {non_cpu_s:.4f} s ({pct_non_cpu:.2f}%)")
    print(f"Total Wall Duration:               {wall_duration:.4f} s (100.00%)")
    print(f"Voluntary CSW (chờ I/O, lock):     {vol_csw} ({vol_csw / n_samples:.2f} per msg)")
    print(f"Involuntary CSW (preemption):       {invol_csw} ({invol_csw / n_samples:.2f} per msg)")

    delta_blkio = blkio_after - blkio_before
    clk_tck = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    blkio_seconds = delta_blkio / clk_tck
    print(f"Linux delayacct_blkio_ticks (Field 42): {delta_blkio} ticks ({blkio_seconds:.4f} s)")

    if io_before and io_after:
        syscr_diff = io_after.get("syscr", 0) - io_before.get("syscr", 0)
        syscw_diff = io_after.get("syscw", 0) - io_before.get("syscw", 0)
        write_bytes_diff = io_after.get("write_bytes", 0) - io_before.get("write_bytes", 0)
        print("\n--- LINUX /PROC/SELF/IO STATS ---")
        print(f"Read Syscalls (syscr):             {syscr_diff}")
        print(f"Write Syscalls (syscw):            {syscw_diff} ({syscw_diff / n_samples:.2f} per msg)")
        print(f"Physical Write Bytes:              {write_bytes_diff} ({write_bytes_diff / (1024*1024):.2f} MB)")

    print("\n--- KẾT LUẬN ---")
    print(f"commit chiếm {sum_commit_ms / sum_total_ms * 100:.1f}% thời gian trong bài vi đo; chưa có A/B")

if __name__ == "__main__":
    main()
