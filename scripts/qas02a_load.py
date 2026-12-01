"""
AgriSense QAS-02A Scalability & Ingestion Load Generator (Phiên bản v2)
Chạy trong container riêng nối mạng agrisense-cloud-net.
Đặc tính:
- Đếm PUBACK (on_publish) so khớp với số lần gọi publish().
- Chờ in-flight/hàng đợi cục bộ về 0 trước khi thoát.
- Đo dropped broker ($SYS/broker/publish/messages/dropped) trước và sau bài đo.
- Đếm TSDB sau khi chờ xả: vòng lặp kiểm tra COUNT(*) mỗi 2s cho đến khi count không đổi 30s liên tiếp.
- Phân tích chi tiết: publish calls, PUBACK, TSDB records, lag percentiles, dropped, missing sequence.
"""
import os
import sys
import time
import json
import uuid
import random
import sqlite3
import argparse
import threading
import statistics
import subprocess
from typing import Dict, Any, List, Tuple

import paho.mqtt.client as mqtt

MQTT_HOST = os.getenv("CLOUD_MQTT_HOST", "cloud-broker")
MQTT_PORT = int(os.getenv("CLOUD_MQTT_PORT", "1883"))
TSDB_PATH = os.getenv("TSDB_PATH", "/data/cloud_tsdb.db")

def get_broker_dropped() -> int:
    """Truy vấn số bản tin dropped từ broker $SYS."""
    res_val = None
    def on_msg(c, u, m):
        nonlocal res_val
        try:
            res_val = int(m.payload.decode().strip())
        except Exception:
            pass

    try:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"chk_drop_{uuid.uuid4().hex[:6]}")
    except Exception:
        c = mqtt.Client(client_id=f"chk_drop_{uuid.uuid4().hex[:6]}")
    c.on_message = on_msg
    try:
        c.connect(MQTT_HOST, MQTT_PORT, keepalive=10)
        c.subscribe("$SYS/broker/publish/messages/dropped", qos=0)
        c.loop_start()
        t0 = time.time()
        while res_val is None and time.time() - t0 < 3.0:
            time.sleep(0.1)
        c.loop_stop()
        c.disconnect()
    except Exception:
        pass
    return res_val if res_val is not None else 0

def get_broker_stored() -> int:
    """Truy vấn số bản tin stored trong hàng đợi broker."""
    res_val = None
    def on_msg(c, u, m):
        nonlocal res_val
        try:
            res_val = int(m.payload.decode().strip())
        except Exception:
            pass

    try:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"chk_store_{uuid.uuid4().hex[:6]}")
    except Exception:
        c = mqtt.Client(client_id=f"chk_store_{uuid.uuid4().hex[:6]}")
    c.on_message = on_msg
    try:
        c.connect(MQTT_HOST, MQTT_PORT, keepalive=10)
        c.subscribe("$SYS/broker/messages/stored", qos=0)
        c.loop_start()
        t0 = time.time()
        while res_val is None and time.time() - t0 < 3.0:
            time.sleep(0.1)
        c.loop_stop()
        c.disconnect()
    except Exception:
        pass
    return res_val if res_val is not None else 0

class StreamLoadGenerator:
    def __init__(self, target_rate: float, duration_sec: int, run_id: str, n_gateways: int = 50):
        self.target_rate = target_rate
        self.duration_sec = duration_sec
        self.run_id = run_id
        self.n_gateways = n_gateways
        
        self.publish_calls = 0
        self.puback_count = 0
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        
        self.num_conns = min(10, max(2, int(target_rate / 100) + 1))
        self.clients: List[mqtt.Client] = []

    def _on_publish(self, client, userdata, mid, reason_codes=None, properties=None):
        with self.lock:
            self.puback_count += 1

    def start_clients(self):
        for i in range(self.num_conns):
            try:
                c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gen_pool_{self.run_id}_{i}")
            except Exception:
                c = mqtt.Client(client_id=f"gen_pool_{self.run_id}_{i}")
            c.max_inflight_messages_set(2000)
            c.on_publish = self._on_publish
            c.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
            c.loop_start()
            self.clients.append(c)
        print(f"[*] Đã khởi tạo {self.num_conns} kết nối MQTT tới {MQTT_HOST}:{MQTT_PORT} (max_inflight=2000)")

    def stop_clients(self):
        for c in self.clients:
            c.loop_stop()
            c.disconnect()

    def run(self) -> Tuple[int, int, dict]:
        self.start_clients()
        print(f"[*] Bắt đầu phát Stream: Mục tiêu = {self.target_rate} msg/s, Thời gian = {self.duration_sec}s, RunID = {self.run_id}")
        
        start_time = time.time()
        gw_sequences = {f"gw_{i:03d}": 0 for i in range(self.n_gateways)}
        gw_keys = list(gw_sequences.keys())

        sec_start = time.time()
        sec_count = 0
        total_target_msgs = int(self.target_rate * self.duration_sec)

        interval = 1.0 / self.target_rate if self.target_rate > 0 else 0.01
        next_send_time = time.perf_counter()

        msg_idx = 0
        while msg_idx < total_target_msgs and not self.stop_event.is_set():
            now_perf = time.perf_counter()
            if now_perf < next_send_time:
                diff = next_send_time - now_perf
                if diff > 0.0005:
                    time.sleep(diff)
                continue

            gw_id = gw_keys[msg_idx % self.n_gateways]
            gw_sequences[gw_id] += 1
            seq = gw_sequences[gw_id]

            payload = {
                "message_id": f"msg_load_{self.run_id}_{gw_id}_{seq:06d}",
                "device_id": gw_id,
                "seq_num": seq,
                "timestamp": time.time(),
                "soil_moisture": 65.0,
                "temperature": 28.0,
                "humidity": 70.0,
                "battery_pct": 95.0,
                "zone": "Zone_A",
                "vendor": "vendor_a",
                "replayed": False
            }
            payload_str = json.dumps(payload, ensure_ascii=False)
            client = self.clients[msg_idx % self.num_conns]
            client.publish("agrisense/telemetry/ingest", payload_str, qos=1)

            self.publish_calls += 1
            sec_count += 1
            msg_idx += 1
            next_send_time += interval

            cur_time = time.time()
            if cur_time - sec_start >= 1.0:
                elapsed = cur_time - start_time
                with self.lock:
                    ack = self.puback_count
                if int(elapsed) % 10 == 0 or msg_idx == total_target_msgs:
                    print(f"    [t+{int(elapsed):03d}s] publish() calls: {self.publish_calls}/{total_target_msgs} | PUBACK: {ack} | Rate giây qua: {sec_count} msg/s")
                sec_count = 0
                sec_start = cur_time

        self.stop_event.set()
        total_pub_time = time.time() - start_time
        print(f"[*] Hoàn thành gọi publish(): {self.publish_calls} cuộc gọi trong {total_pub_time:.2f}s (~{self.publish_calls/total_pub_time:.2f} msg/s)")

        # Chờ nhận nốt PUBACK từ broker
        t_wait_start = time.time()
        print("[*] Đang chờ hoàn tất nhận toàn bộ PUBACK...")
        while time.time() - t_wait_start < 15.0:
            with self.lock:
                if self.puback_count >= self.publish_calls:
                    break
            time.sleep(0.2)

        with self.lock:
            final_ack = self.puback_count
        print(f"[*] Kết thúc phát: publish() calls = {self.publish_calls} | PUBACK nhận được = {final_ack} (Tỷ lệ ACK: {final_ack/max(1, self.publish_calls)*100:.2f}%)")

        self.stop_clients()
        return self.publish_calls, final_ack, gw_sequences


class FlushLoadGenerator:
    """Mô phỏng 300 Gateway ảo xả đệm Thundering Herd theo đúng thuật toán Gateway thật."""
    def __init__(self, run_id: str, n_gateways: int = 300, backlog_per_gw: int = 510, batch_size: int = 50, interval_sec: float = 1.0):
        self.run_id = run_id
        self.n_gateways = n_gateways
        self.backlog_per_gw = backlog_per_gw
        self.batch_size = batch_size
        self.interval_sec = interval_sec
        self.publish_calls = 0
        self.puback_count = 0
        self.lock = threading.Lock()

    def _on_publish(self, client, userdata, mid, reason_codes=None, properties=None):
        with self.lock:
            self.puback_count += 1

    def run(self) -> Tuple[int, int, dict]:
        total_backlog = self.n_gateways * self.backlog_per_gw
        print(f"[*] Bắt đầu Thundering Herd: {self.n_gateways} Gateway ảo, mỗi GW = {self.backlog_per_gw} msgs (Tổng backlog = {total_backlog} msgs)")
        print(f"[*] Cấu hình: batch_size = {self.batch_size}, interval = {self.interval_sec}s, RunID = {self.run_id}")

        gw_sequences = {f"v_gw_{i:03d}": self.backlog_per_gw for i in range(self.n_gateways)}
        start_time = time.time()
        
        num_clients = 30
        clients = []
        for i in range(num_clients):
            try:
                c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"flush_pool_{self.run_id}_{i}")
            except Exception:
                c = mqtt.Client(client_id=f"flush_pool_{self.run_id}_{i}")
            c.max_inflight_messages_set(2000)
            c.on_publish = self._on_publish
            c.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
            c.loop_start()
            clients.append(c)

        def gateway_worker(gw_idx: int):
            gw_id = f"v_gw_{gw_idx:03d}"
            client = clients[gw_idx % num_clients]
            remaining = self.backlog_per_gw
            curr_seq = 0
            backoff_attempt = 0

            while remaining > 0:
                time.sleep(self.interval_sec)
                cur_batch_size = min(remaining, self.batch_size)
                batch_msgs = []
                for _ in range(cur_batch_size):
                    curr_seq += 1
                    payload = {
                        "message_id": f"msg_load_{self.run_id}_{gw_id}_{curr_seq:06d}",
                        "device_id": gw_id,
                        "seq_num": curr_seq,
                        "timestamp": time.time(),
                        "soil_moisture": 65.0,
                        "temperature": 28.0,
                        "humidity": 70.0,
                        "battery_pct": 95.0,
                        "zone": "Zone_A",
                        "vendor": "vendor_a",
                        "replayed": True
                    }
                    batch_msgs.append(json.dumps(payload, ensure_ascii=False))

                try:
                    for p_str in batch_msgs:
                        client.publish("agrisense/telemetry/ingest", p_str, qos=1)
                    with self.lock:
                        self.publish_calls += cur_batch_size
                    remaining -= cur_batch_size
                    backoff_attempt = 0
                except Exception as e:
                    backoff_attempt += 1
                    jitter_sleep = random.uniform(0.5, min(10.0, 0.5 * (2 ** backoff_attempt)))
                    time.sleep(jitter_sleep)

        threads = []
        for i in range(self.n_gateways):
            t = threading.Thread(target=gateway_worker, args=(i,))
            threads.append(t)
            t.start()

        self.peak_rate = 0.0
        prev_pub = 0
        while any(t.is_alive() for t in threads):
            time.sleep(1.0)
            elapsed = time.time() - start_time
            with self.lock:
                pub = self.publish_calls
                ack = self.puback_count
            delta_sec = pub - prev_pub
            if delta_sec > self.peak_rate:
                self.peak_rate = delta_sec
            prev_pub = pub
            print(f"    [t+{int(elapsed):02d}s] Đã gọi publish: {pub}/{total_backlog} | Tốc độ giây qua: {delta_sec} msg/s | PUBACK: {ack}")

        for t in threads:
            t.join()

        flush_time = time.time() - start_time
        print(f"[*] Hoàn thành gửi toàn bộ: publish() calls = {self.publish_calls} trong {flush_time:.2f}s (~{self.publish_calls/flush_time:.1f} msg/s, Peak: {self.peak_rate} msg/s)")

        # Chờ PUBACK
        t_wait = time.time()
        while time.time() - t_wait < 15.0:
            with self.lock:
                if self.puback_count >= self.publish_calls:
                    break
            time.sleep(0.2)

        with self.lock:
            final_ack = self.puback_count
        print(f"[*] Tổng PUBACK nhận được: {final_ack}/{self.publish_calls}")

        for c in clients:
            c.loop_stop()
            c.disconnect()
        return self.publish_calls, final_ack, gw_sequences


def wait_until_tsdb_drained(run_id: str, max_wait_sec: int = 600) -> Tuple[int, float]:
    """
    Theo dõi TSDB liên tục mỗi 2s cho đến khi COUNT(*) không đổi trong 30 giây liên tiếp.
    Trả về (final_count, total_wait_time).
    """
    print(f"\n[*] Bắt đầu theo dõi TSDB xả đệm cho run_id: {run_id} (chờ ổn định 30s liên tiếp)...")
    conn = sqlite3.connect(TSDB_PATH, timeout=30.0)
    c = conn.cursor()

    t_start = time.time()
    last_count = -1
    stable_seconds = 0
    
    while time.time() - t_start < max_wait_sec:
        c.execute("SELECT COUNT(*) FROM telemetry_tsdb WHERE message_id LIKE ?", (f"msg_load_{run_id}_%",))
        cnt = c.fetchone()[0]
        cur_stored = get_broker_stored()

        if cnt == last_count and cnt > 0:
            stable_seconds += 2
        else:
            stable_seconds = 0
            last_count = cnt

        elapsed = time.time() - t_start
        print(f"    [Xả đệm t+{int(elapsed):03d}s] TSDB Count: {cnt} | Broker Stored: {cur_stored} | Ổn định: {stable_seconds}/30s")

        if stable_seconds >= 30:
            print(f"[*] TSDB đã hoàn toàn ổn định (không đổi trong 30s liên tiếp).")
            break
        time.sleep(2.0)

    total_wait = time.time() - t_start
    conn.close()
    return last_count, total_wait


def audit_tsdb_final(run_id: str, publish_calls: int, puback_count: int, gw_sequences: dict, dropped_diff: int, total_wait: float):
    """Tính toán toàn bộ số liệu thống kê cuối cùng cho bài đo."""
    print("\n" + "=" * 70)
    print(f"  BÁO CÁO THỰC NGHIỆM ĐỐI SOÁT CUỐI CÙNG: {run_id}")
    print("=" * 70)
    conn = sqlite3.connect(TSDB_PATH, timeout=30.0)
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM telemetry_tsdb WHERE message_id LIKE ?", (f"msg_load_{run_id}_%",))
    actual_count = c.fetchone()[0]
    expected_total = sum(gw_sequences.values())

    print(f"  - Tổng số lệnh publish() gọi:   {publish_calls}")
    print(f"  - Tổng số PUBACK nhận được:     {puback_count}")
    print(f"  - Số bản ghi ghi vào TSDB:      {actual_count}")
    print(f"  - Tỷ lệ nhận cuối cùng:         {actual_count/max(1, expected_total)*100:.2f}%")
    print(f"  - Hiệu số Dropped trên Broker:   {dropped_diff}")
    print(f"  - Tổng thời gian chờ xả:        {total_wait:.2f} giây")

    # Tính độ trễ xử lý luồng (chỉ trên các tin đã vào TSDB)
    c.execute("""
        SELECT (ingested_at - timestamp) * 1000.0 as lag_ms
        FROM telemetry_tsdb
        WHERE message_id LIKE ?
    """, (f"msg_load_{run_id}_%",))
    lags = [row[0] for row in c.fetchall()]

    if lags:
        s_lags = sorted(lags)
        n = len(s_lags)
        def pct(p):
            k = (n - 1) * (p / 100.0)
            f = int(k)
            c_idx = min(f + 1, n - 1)
            return s_lags[f] + (k - f) * (s_lags[c_idx] - s_lags[f])

        mean_lag = statistics.mean(s_lags)
        p50_lag = pct(50.0)
        p95_lag = pct(95.0)
        p99_lag = pct(99.0)
        max_lag = max(s_lags)
        min_lag = min(s_lags)

        c.execute("""
            SELECT MIN(ingested_at), MAX(ingested_at)
            FROM telemetry_tsdb
            WHERE message_id LIKE ?
        """, (f"msg_load_{run_id}_%",))
        min_ingest, max_ingest = c.fetchone()
        ingest_duration = max(0.001, max_ingest - min_ingest) if min_ingest and max_ingest else 1.0
        tsdb_rate = actual_count / ingest_duration

        print(f"  - Tốc độ ghi TSDB thực tế:      {tsdb_rate:.2f} msg/s (trong {ingest_duration:.2f}s)")
        print(f"  - Lag Min:                      {min_lag:.3f} ms")
        print(f"  - Lag Mean:                     {mean_lag:.3f} ms")
        print(f"  - Lag p50:                      {p50_lag:.3f} ms ({p50_lag/1000.0:.4f} s)")
        print(f"  - Lag p95:                      {p95_lag:.3f} ms ({p95_lag/1000.0:.4f} s)")
        print(f"  - Lag p99:                      {p99_lag:.3f} ms ({p99_lag/1000.0:.4f} s)")
        print(f"  - Lag Max:                      {max_lag:.3f} ms ({max_lag/1000.0:.4f} s)")
    else:
        tsdb_rate = mean_lag = p50_lag = p95_lag = p99_lag = max_lag = min_lag = 0.0

    # Sequence audit
    c.execute("""
        SELECT device_id, COUNT(*) as cnt, MIN(seq_num) as min_seq, MAX(seq_num) as max_seq
        FROM telemetry_tsdb
        WHERE message_id LIKE ?
        GROUP BY device_id
    """, (f"msg_load_{run_id}_%",))
    gw_stats = c.fetchall()

    missing_total = 0
    for row in gw_stats:
        d_id, cnt, min_s, max_s = row
        expected_cnt = gw_sequences.get(d_id, 0)
        if cnt != expected_cnt:
            missing_total += abs(expected_cnt - cnt)
    found_devs = {r[0] for r in gw_stats}
    for d_id, exp_cnt in gw_sequences.items():
        if d_id not in found_devs:
            missing_total += exp_cnt

    print(f"  - Số bản tin Missing theo Audit: {missing_total}")
    conn.close()

    return {
        "run_id": run_id,
        "publish_calls": publish_calls,
        "puback_count": puback_count,
        "expected": expected_total,
        "actual": actual_count,
        "dropped_diff": dropped_diff,
        "missing": missing_total,
        "tsdb_rate": tsdb_rate,
        "p50_lag_ms": p50_lag,
        "p95_lag_ms": p95_lag,
        "p99_lag_ms": p99_lag,
        "max_lag_ms": max_lag
    }


def main():
    parser = argparse.ArgumentParser(description="QAS-02A Load Benchmark v2")
    parser.add_argument("--mode", choices=["stream", "flush"], default="stream")
    parser.add_argument("--rate", type=float, default=167.0)
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument("--run-id", default=f"run_{int(time.time())}")
    parser.add_argument("--gateways", type=int, default=50)
    parser.add_argument("--backlog", type=int, default=510)
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--results-file", default=os.getenv("RESULTS_FILE", "/app/data/qas02a_results.jsonl"))
    args = parser.parse_args()

    # 1. Đọc dropped trước khi chạy
    dropped_before = get_broker_dropped()
    print(f"[*] Broker dropped TRƯỚC bài đo: {dropped_before}")

    # 2. Chạy generator
    if args.mode == "stream":
        gen = StreamLoadGenerator(
            target_rate=args.rate,
            duration_sec=args.duration,
            run_id=args.run_id,
            n_gateways=args.gateways
        )
        pub_calls, pubacks, gw_seqs = gen.run()
    else:
        gen = FlushLoadGenerator(
            run_id=args.run_id,
            n_gateways=args.gateways,
            backlog_per_gw=args.backlog,
            batch_size=args.batch_size,
            interval_sec=args.interval
        )
        pub_calls, pubacks, gw_seqs = gen.run()

    # 3. Đọc dropped sau khi chạy (chờ >= 20s để broker cập nhật $SYS hoàn toàn)
    print("[*] Đang chờ 20 giây để Broker làm mới $SYS interval...")
    time.sleep(20.0)
    dropped_after = get_broker_dropped()
    dropped_diff = max(0, dropped_after - dropped_before)
    print(f"[*] Broker dropped SAU bài đo: {dropped_after} (Hiệu số: {dropped_diff})")

    # 4. Chờ TSDB xả sạch cho đến khi count không đổi 30s liên tiếp
    final_count, total_wait = wait_until_tsdb_drained(args.run_id)

    # 5. Audit toàn diện
    res = audit_tsdb_final(args.run_id, pub_calls, pubacks, gw_seqs, dropped_diff, total_wait)
    try:
        with open(args.results_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
        print(f"[*] Đã ghi kết quả vào {args.results_file}")
    except Exception as e:
        print(f"[!] Không thể ghi kết quả ra {args.results_file}: {e}")

if __name__ == "__main__":
    main()
