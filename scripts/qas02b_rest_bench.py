"""
Benchmark độ trễ lệnh điều khiển van qua Cloud REST API (device-shadow-svc :8082)
Đường đo: REST POST :8082 -> Device Shadow ký & publish MQTT -> Edge Gateway thực thi & publish State ACK -> Đo đến khi nhận State ACK.
"""
import os
import sys
import time
import json
import uuid
import csv
import argparse
import threading
import statistics
import urllib.request
from typing import Dict, Any, List, Tuple

import paho.mqtt.client as mqtt

MQTT_HOST = os.getenv("CLOUD_MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("CLOUD_MQTT_PORT", "1883"))
REST_API_URL = os.getenv("REST_API_URL", "http://localhost:8082/api/v1/valves/valve_main/command")

class RestCommandBenchmark:
    def __init__(self, mqtt_host: str, mqtt_port: int, rest_url: str):
        self.mqtt_host = mqtt_host
        self.mqtt_port = mqtt_port
        self.rest_url = rest_url
        
        self.pending: Dict[str, threading.Event] = {}
        self.ack_payloads: Dict[str, dict] = {}
        self.lock = threading.Lock()

        try:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"bench_rest_{uuid.uuid4().hex[:6]}")
        except Exception:
            self.client = mqtt.Client(client_id=f"bench_rest_{uuid.uuid4().hex[:6]}")
            
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.connected_event = threading.Event()

    def _on_connect(self, client, userdata, *args, **kwargs):
        client.subscribe("agrisense/farms/+/devices/+/shadow/reported", qos=1)
        self.connected_event.set()

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            cid = payload.get("command_id")
            if not cid:
                state = payload.get("state", {})
                cid = state.get("last_command_id")
            if cid:
                with self.lock:
                    if cid in self.pending:
                        self.ack_payloads[cid] = payload
                        self.pending[cid].set()
        except Exception:
            pass

    def start(self):
        self.client.connect(self.mqtt_host, self.mqtt_port, keepalive=60)
        self.client.loop_start()
        if not self.connected_event.wait(timeout=10.0):
            raise TimeoutError("Không thể kết nối MQTT Broker để nghe State ACK!")

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def send_command(self, action: str, timeout_sec: float = 5.0) -> Tuple[str, float, str]:
        req_data = json.dumps({"action": action, "duration_sec": 600, "ttl_seconds": 30}).encode("utf-8")
        req = urllib.request.Request(self.rest_url, data=req_data, headers={"Content-Type": "application/json"})

        ev = threading.Event()
        t0 = time.perf_counter_ns()
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                resp_body = json.loads(resp.read().decode("utf-8"))
                cid = resp_body.get("command_id")
        except Exception as e:
            return "UNKNOWN", 0.0, f"HTTP_ERR_{e}"

        if not cid:
            return "UNKNOWN", 0.0, "NO_CMD_ID"

        with self.lock:
            self.pending[cid] = ev

        signaled = ev.wait(timeout=timeout_sec)
        t1 = time.perf_counter_ns()

        with self.lock:
            self.pending.pop(cid, None)
            self.ack_payloads.pop(cid, None)

        if signaled:
            latency_ms = (t1 - t0) / 1_000_000.0
            return cid, latency_ms, "OK"
        else:
            return cid, timeout_sec * 1000.0, "TIMEOUT"

def calculate_percentile(data: List[float], p: float) -> float:
    if not data:
        return 0.0
    sorted_data = sorted(data)
    n = len(sorted_data)
    k = (n - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, n - 1)
    d = k - f
    return sorted_data[f] + d * (sorted_data[c] - sorted_data[f])

def run_benchmark(output_csv: str, n_samples: int = 1000, n_warmup: int = 50):
    bench = RestCommandBenchmark(
        mqtt_host=MQTT_HOST,
        mqtt_port=MQTT_PORT,
        rest_url=REST_API_URL
    )
    bench.start()
    print(f"[*] Đã kết nối Cloud MQTT Broker ({MQTT_HOST}:{MQTT_PORT})")
    print(f"[*] Endpoint REST API: {REST_API_URL}")

    # 1. Warm-up
    print(f"\n[1] Bắt đầu Warm-up {n_warmup} lệnh (loại khỏi kết quả thống kê)...")
    for i in range(1, n_warmup + 1):
        action = "OPEN" if i % 2 == 1 else "CLOSE"
        cid, lat_ms, status = bench.send_command(action)
        if i % 10 == 0 or i == n_warmup:
            print(f"    Warm-up [{i:02d}/{n_warmup}] -> {cid}: {lat_ms:.2f} ms ({status})")

    # 2. Benchmark chính thức
    print(f"\n[2] Bắt đầu đo chính thức N = {n_samples} lệnh tuần tự...")
    results = []
    latencies = []
    timeouts = 0
    start_time = time.time()

    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)
    with open(output_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sample_idx", "cmd_id", "action", "latency_ms", "status"])

        for i in range(1, n_samples + 1):
            action = "OPEN" if i % 2 == 1 else "CLOSE"
            cid, lat_ms, status = bench.send_command(action)
            writer.writerow([i, cid, action, f"{lat_ms:.4f}", status])
            f.flush()

            if status == "OK":
                latencies.append(lat_ms)
            else:
                timeouts += 1

            if i % 100 == 0 or i == n_samples:
                print(f"    Tiến độ: [{i:4d}/{n_samples}] - Lệnh vừa đo: {cid} | {lat_ms:.2f} ms ({status})")

    total_time = time.time() - start_time
    bench.stop()

    print(f"\n[*] Đã lưu toàn bộ kết quả đo thô vào: {output_csv}")

    n_ok = len(latencies)
    mean_lat = statistics.mean(latencies) if latencies else 0.0
    stdev_lat = statistics.stdev(latencies) if len(latencies) > 1 else 0.0
    p50 = calculate_percentile(latencies, 50.0)
    p95 = calculate_percentile(latencies, 95.0)
    p99 = calculate_percentile(latencies, 99.0)
    max_lat = max(latencies) if latencies else 0.0
    min_lat = min(latencies) if latencies else 0.0

    print("\n" + "=" * 70)
    print(f"  KẾT QUẢ THỐNG KÊ COMMAND LATENCY QUA REST API :8082 - N = {n_samples}")
    print("=" * 70)
    print(f"  - Tổng số lệnh đo (N):       {n_samples}")
    print(f"  - Số lệnh thành công (OK):    {n_ok} ({n_ok/n_samples*100:.2f}%)")
    print(f"  - Số lệnh Timeout:            {timeouts} ({timeouts/n_samples*100:.2f}%)")
    print(f"  - Thời gian chạy toàn bộ:     {total_time:.2f} giây (~{n_samples/total_time:.1f} cmds/s)")
    print(f"  - Min Latency:                {min_lat:.3f} ms")
    print(f"  - Mean Latency:               {mean_lat:.3f} ms")
    print(f"  - StdDev Latency:             {stdev_lat:.3f} ms")
    print(f"  - p50 (Median):               {p50:.3f} ms ({p50/1000.0:.4f} s)")
    print(f"  - p95:                        {p95:.3f} ms ({p95/1000.0:.4f} s)")
    print(f"  - p99 (Tiêu chí QAS-02B):    {p99:.3f} ms ({p99/1000.0:.4f} s)")
    print(f"  - Max Latency:                {max_lat:.3f} ms ({max_lat/1000.0:.4f} s)")
    print("=" * 70)
    if p99 <= 3000.0 and timeouts == 0:
        print(f"  KẾT LUẬN: ĐẠT MỤC TIÊU QAS-02B (p99 = {p99/1000.0:.4f}s <= 3.0s, 0 timeouts)")
    else:
        print(f"  KẾT LUẬN: KHÔNG ĐẠT (p99 = {p99/1000.0:.4f}s > 3.0s hoặc có timeouts)")
    print("=" * 70)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QAS-02B REST API Latency Benchmark")
    parser.add_argument("--csv", default="prototype/data/qas02b_rest_1000.csv", help="Đường dẫn file CSV kết quả")
    parser.add_argument("-n", "--samples", type=int, default=1000, help="Số lượng mẫu đo chính thức")
    parser.add_argument("-w", "--warmup", type=int, default=50, help="Số lượng mẫu warm-up")
    args = parser.parse_args()

    run_benchmark(output_csv=args.csv, n_samples=args.samples, n_warmup=args.warmup)
