#!/usr/bin/env python3
"""
AgriSense SE-403: Ingestion Micro-profiling Script (N=10,000)
Measures the latency breakdown of individual stages in the ingestion pipeline:
1. Parse JSON + Normalize (ACL to CDM v1)
2. Database Connect & Close
3. SQL INSERT Execution
4. Commit (fsync with PRAGMA synchronous=FULL in SQLite WAL)
Also records process rusage: User CPU, System CPU, I/O wait / voluntary context switches.
Operates on a temporary database clone, without touching production data.
"""
import os
import sys
import time
import json
import sqlite3
import statistics

# Check if resource module is available (Linux)
try:
    import resource
    HAS_RESOURCE = True
except ImportError:
    HAS_RESOURCE = False

def read_proc_io():
    """Reads /proc/self/io if on Linux."""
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

def normalize_payload_inline(raw_data: dict) -> dict:
    """Fallback CDM normalizer if adapters module is not in path."""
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

def get_normalizer():
    try:
        from adapters.acl_normalizer import normalize_to_cdm_v1
        return normalize_to_cdm_v1
    except ImportError:
        # try adding /app or prototype/cloud-ingestion
        for p in ["/app", "prototype/cloud-ingestion", "cloud-ingestion"]:
            if os.path.isdir(p) and p not in sys.path:
                sys.path.insert(0, p)
        try:
            from adapters.acl_normalizer import normalize_to_cdm_v1
            return normalize_to_cdm_v1
        except ImportError:
            return normalize_payload_inline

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
    db_path = os.getenv("PROFILE_DB_PATH", "")

    if not db_path:
        if os.path.isdir("/data"):
            db_path = "/data/profile_temp.db"
        elif os.path.isdir("prototype/data"):
            db_path = "prototype/data/profile_temp.db"
        else:
            db_path = "profile_temp.db"

    print("=" * 70)
    print("AGRISENSE MICRO-PROFILING: INGESTION STAGES DECOMPOSITION")
    print(f"Target Samples: N = {n_samples}")
    print(f"Temporary DB Path: {os.path.abspath(db_path)}")
    print("=" * 70)

    # Clean existing temporary files
    for ext in ["", "-wal", "-shm"]:
        fpath = db_path + ext
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception as e:
                print(f"Warning: could not remove {fpath}: {e}")

    # Initialize schema
    init_conn = sqlite3.connect(db_path, timeout=10.0)
    init_conn.execute("PRAGMA journal_mode = WAL;")
    # Verify default connection synchronous setting
    init_conn.execute("PRAGMA synchronous = FULL;")
    init_conn.execute("""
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
    init_conn.execute("CREATE INDEX IF NOT EXISTS idx_tsdb_zone_time ON telemetry_tsdb(zone, timestamp);")
    init_conn.execute("CREATE INDEX IF NOT EXISTS idx_tsdb_device_time ON telemetry_tsdb(device_id, timestamp);")
    init_conn.commit()
    init_conn.close()

    # Pre-generate JSON payloads to avoid measuring string synthesis overhead during test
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

    # Metrics storage (in microseconds)
    times_parse_norm = []
    times_connect = []
    times_execute = []
    times_commit = []
    times_close = []
    times_total = []

    insert_sql = """
        INSERT INTO telemetry_tsdb (
            message_id, device_id, seq_num, timestamp,
            soil_moisture, temperature, humidity, battery_pct,
            zone, vendor, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(message_id) DO NOTHING;
    """

    # Baseline resource usage
    io_before = read_proc_io()
    rusage_before = resource.getrusage(resource.RUSAGE_SELF) if HAS_RESOURCE else None
    wall_start = time.perf_counter()

    # Run profiling loop
    for i in range(n_samples):
        t_msg_start = time.perf_counter_ns()

        # Step 1: Parse JSON string & Normalize ACL -> CDM v1
        t0 = time.perf_counter_ns()
        raw_dict = json.loads(raw_payloads[i])
        cdm = normalizer(raw_dict)
        t1 = time.perf_counter_ns()

        # Step 2: Database Connection
        t2 = time.perf_counter_ns()
        conn = sqlite3.connect(db_path, timeout=10.0)
        conn.execute("PRAGMA busy_timeout = 5000;")
        # Note: PRAGMA synchronous defaults to FULL (2) per connection
        t3 = time.perf_counter_ns()

        # Step 3: SQL Execution
        now = time.time()
        params = (
            cdm["message_id"], cdm["device_id"], cdm["seq_num"],
            cdm["timestamp"], cdm["soil_moisture"], cdm["temperature"],
            cdm["humidity"], cdm["battery_pct"], cdm["zone"],
            cdm.get("vendor", "vendor_a"), now
        )
        t4 = time.perf_counter_ns()
        conn.execute(insert_sql, params)
        t5 = time.perf_counter_ns()

        # Step 4: Database Commit (Disk fsync in WAL mode with synchronous=FULL)
        t6 = time.perf_counter_ns()
        conn.commit()
        t7 = time.perf_counter_ns()

        # Step 5: Close connection
        t8 = time.perf_counter_ns()
        conn.close()
        t9 = time.perf_counter_ns()

        t_msg_end = time.perf_counter_ns()

        # Store in microseconds
        times_parse_norm.append((t1 - t0) / 1000.0)
        times_connect.append((t3 - t2) / 1000.0)
        times_execute.append((t5 - t4) / 1000.0)
        times_commit.append((t7 - t6) / 1000.0)
        times_close.append((t9 - t8) / 1000.0)
        times_total.append((t_msg_end - t_msg_start) / 1000.0)

    wall_end = time.perf_counter()
    rusage_after = resource.getrusage(resource.RUSAGE_SELF) if HAS_RESOURCE else None
    io_after = read_proc_io()

    wall_duration = wall_end - wall_start
    overall_throughput = n_samples / wall_duration

    # Verify record count
    check_conn = sqlite3.connect(db_path)
    count = check_conn.execute("SELECT count(*) FROM telemetry_tsdb;").fetchone()[0]
    sync_mode = check_conn.execute("PRAGMA synchronous;").fetchone()[0]
    journal_mode = check_conn.execute("PRAGMA journal_mode;").fetchone()[0]
    check_conn.close()

    # Clean up temporary DB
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
    s_conn = calc_stats(times_connect)
    s_exec = calc_stats(times_execute)
    s_commit = calc_stats(times_commit)
    s_close = calc_stats(times_close)
    s_total = calc_stats(times_total)

    sum_parse_ms = sum(times_parse_norm) / 1000.0
    sum_conn_ms = sum(times_connect) / 1000.0
    sum_exec_ms = sum(times_execute) / 1000.0
    sum_commit_ms = sum(times_commit) / 1000.0
    sum_close_ms = sum(times_close) / 1000.0
    sum_total_ms = sum(times_total) / 1000.0

    print("\n" + "=" * 70)
    print("INGESTION MICRO-BENCHMARK RESULTS (N = 10,000)")
    print("=" * 70)
    print(f"SQLite PRAGMA Settings: synchronous = {sync_mode} (FULL), journal_mode = {journal_mode}")
    print(f"Records successfully inserted: {count} / {n_samples}")
    print(f"Total Wall Time: {wall_duration:.4f} s")
    print(f"Overall Ingestion Throughput: {overall_throughput:.2f} msg/s")

    print("\n--- STAGE LATENCY BREAKDOWN (microseconds - us) ---")
    print(f"{'Stage':<25} | {'Mean (us)':<10} | {'P50 (us)':<10} | {'P95 (us)':<10} | {'P99 (us)':<10} | {'Max (us)':<10} | {'Share %':<8}")
    print("-" * 92)
    print(f"{'1. Parse + Normalize':<25} | {s_parse['mean']:<10.2f} | {s_parse['p50']:<10.2f} | {s_parse['p95']:<10.2f} | {s_parse['p99']:<10.2f} | {s_parse['max']:<10.2f} | {sum_parse_ms/sum_total_ms*100:<7.2f}%")
    print(f"{'2. Connect DB':<25} | {s_conn['mean']:<10.2f} | {s_conn['p50']:<10.2f} | {s_conn['p95']:<10.2f} | {s_conn['p99']:<10.2f} | {s_conn['max']:<10.2f} | {sum_conn_ms/sum_total_ms*100:<7.2f}%")
    print(f"{'3. Execute (INSERT)':<25} | {s_exec['mean']:<10.2f} | {s_exec['p50']:<10.2f} | {s_exec['p95']:<10.2f} | {s_exec['p99']:<10.2f} | {s_exec['max']:<10.2f} | {sum_exec_ms/sum_total_ms*100:<7.2f}%")
    print(f"{'4. Commit (fsync FULL)':<25} | {s_commit['mean']:<10.2f} | {s_commit['p50']:<10.2f} | {s_commit['p95']:<10.2f} | {s_commit['p99']:<10.2f} | {s_commit['max']:<10.2f} | {sum_commit_ms/sum_total_ms*100:<7.2f}%")
    print(f"{'5. Close DB':<25} | {s_close['mean']:<10.2f} | {s_close['p50']:<10.2f} | {s_close['p95']:<10.2f} | {s_close['p99']:<10.2f} | {s_close['max']:<10.2f} | {sum_close_ms/sum_total_ms*100:<7.2f}%")
    print("-" * 92)
    print(f"{'TOTAL per Message':<25} | {s_total['mean']:<10.2f} | {s_total['p50']:<10.2f} | {s_total['p95']:<10.2f} | {s_total['p99']:<10.2f} | {s_total['max']:<10.2f} | 100.00%")

    print("\n--- STAGE LATENCY BREAKDOWN (milliseconds - ms) ---")
    print(f"{'Stage':<25} | {'Mean (ms)':<10} | {'P50 (ms)':<10} | {'P95 (ms)':<10} | {'P99 (ms)':<10} | {'Max (ms)':<10}")
    print("-" * 75)
    print(f"{'1. Parse + Normalize':<25} | {s_parse['mean']/1000:<10.3f} | {s_parse['p50']/1000:<10.3f} | {s_parse['p95']/1000:<10.3f} | {s_parse['p99']/1000:<10.3f} | {s_parse['max']/1000:<10.3f}")
    print(f"{'2. Connect DB':<25} | {s_conn['mean']/1000:<10.3f} | {s_conn['p50']/1000:<10.3f} | {s_conn['p95']/1000:<10.3f} | {s_conn['p99']/1000:<10.3f} | {s_conn['max']/1000:<10.3f}")
    print(f"{'3. Execute (INSERT)':<25} | {s_exec['mean']/1000:<10.3f} | {s_exec['p50']/1000:<10.3f} | {s_exec['p95']/1000:<10.3f} | {s_exec['p99']/1000:<10.3f} | {s_exec['max']/1000:<10.3f}")
    print(f"{'4. Commit (fsync FULL)':<25} | {s_commit['mean']/1000:<10.3f} | {s_commit['p50']/1000:<10.3f} | {s_commit['p95']/1000:<10.3f} | {s_commit['p99']/1000:<10.3f} | {s_commit['max']/1000:<10.3f}")
    print(f"{'5. Close DB':<25} | {s_close['mean']/1000:<10.3f} | {s_close['p50']/1000:<10.3f} | {s_close['p95']/1000:<10.3f} | {s_close['p99']/1000:<10.3f} | {s_close['max']/1000:<10.3f}")
    print("-" * 75)
    print(f"{'TOTAL per Message':<25} | {s_total['mean']/1000:<10.3f} | {s_total['p50']/1000:<10.3f} | {s_total['p95']/1000:<10.3f} | {s_total['p99']/1000:<10.3f} | {s_total['max']/1000:<10.3f}")

    if HAS_RESOURCE and rusage_before and rusage_after:
        user_cpu_s = rusage_after.ru_utime - rusage_before.ru_utime
        sys_cpu_s = rusage_after.ru_stime - rusage_before.ru_stime
        total_cpu_s = user_cpu_s + sys_cpu_s
        iowait_idle_s = max(0.0, wall_duration - total_cpu_s)
        vol_csw = rusage_after.ru_nvcsw - rusage_before.ru_nvcsw
        invol_csw = rusage_after.ru_nivcsw - rusage_before.ru_nivcsw

        pct_user = (user_cpu_s / wall_duration) * 100.0
        pct_sys = (sys_cpu_s / wall_duration) * 100.0
        pct_iowait = (iowait_idle_s / wall_duration) * 100.0

        print("\n--- CPU & I/O WAIT ANALYSIS (RUSAGE) ---")
        print(f"User CPU Time:        {user_cpu_s:.4f} s ({pct_user:.2f}%)")
        print(f"System CPU Time:      {sys_cpu_s:.4f} s ({pct_sys:.2f}%)")
        print(f"I/O Wait / Disk Sync: {iowait_idle_s:.4f} s ({pct_iowait:.2f}%)")
        print(f"Total Wall Duration:  {wall_duration:.4f} s (100.00%)")
        print(f"Voluntary CSW (I/O blockings): {vol_csw} ({vol_csw / n_samples:.2f} per msg)")
        print(f"Involuntary CSW (preemption):  {invol_csw} ({invol_csw / n_samples:.2f} per msg)")

    if io_before and io_after:
        syscr_diff = io_after.get("syscr", 0) - io_before.get("syscr", 0)
        syscw_diff = io_after.get("syscw", 0) - io_before.get("syscw", 0)
        write_bytes_diff = io_after.get("write_bytes", 0) - io_before.get("write_bytes", 0)
        print("\n--- LINUX /PROC/SELF/IO STATS ---")
        print(f"Read Syscalls (syscr):   {syscr_diff}")
        print(f"Write Syscalls (syscw):  {syscw_diff} ({syscw_diff / n_samples:.2f} per msg)")
        print(f"Physical Write Bytes:    {write_bytes_diff} ({write_bytes_diff / (1024*1024):.2f} MB)")

    print("\n--- CONCLUSION & HYPOTHESIS VALIDATION ---")
    dom_stage = "Commit (fsync FULL)" if sum_commit_ms > sum_parse_ms and sum_commit_ms > sum_exec_ms else "Other"
    print(f"Dominant Bottleneck Stage: {dom_stage} ({sum_commit_ms / sum_total_ms * 100:.2f}% of total latency)")
    if sum_commit_ms / sum_total_ms > 0.8:
        print("Hypothesis: CONFIRMED. The fsync overhead during commit() in synchronous=FULL is the primary bottleneck of Ingestion.")
    else:
        print("Hypothesis: NOT CONFIRMED by commit share alone.")

    # Save summary as json for reporting
    result_summary = {
        "n_samples": n_samples,
        "wall_duration_s": wall_duration,
        "overall_throughput_msg_s": overall_throughput,
        "stages_ms": {
            "parse_norm": {k: v / 1000.0 for k, v in s_parse.items()},
            "connect": {k: v / 1000.0 for k, v in s_conn.items()},
            "execute": {k: v / 1000.0 for k, v in s_exec.items()},
            "commit": {k: v / 1000.0 for k, v in s_commit.items()},
            "close": {k: v / 1000.0 for k, v in s_close.items()},
            "total": {k: v / 1000.0 for k, v in s_total.items()},
        },
        "shares_pct": {
            "parse_norm": sum_parse_ms / sum_total_ms * 100.0,
            "connect": sum_conn_ms / sum_total_ms * 100.0,
            "execute": sum_exec_ms / sum_total_ms * 100.0,
            "commit": sum_commit_ms / sum_total_ms * 100.0,
            "close": sum_close_ms / sum_total_ms * 100.0,
        }
    }
    os.makedirs("prototype/data", exist_ok=True); out_file = "prototype/data/profile_micro_results.json" if os.path.isdir("prototype/data") else "/tmp/profile_micro_results.json"; with open(out_file, "w") as f:
        json.dump(result_summary, f, indent=2)
    print("\nResults exported to prototype/data/profile_micro_results.json")

if __name__ == "__main__":
    main()

