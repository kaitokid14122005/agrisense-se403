"""
Benchmark Script cho QAS-02B: Command Latency (Lệnh điều khiển van an toàn)
- Chuẩn ký số: Ed25519 (Cloud Private Key) + Nonce + Timestamp UTC + TTL 30s
- Đường ký: Sử dụng trực tiếp class CommandSigner của device-shadow-svc
- Đo đạc: t0 = ngay sau khi ký và publish MQTT lệnh điều khiển
          t1 = khi nhận được State ACK có command_id khớp từ Gateway
          cùng một tiến trình, sử dụng time.perf_counter_ns()
- Cơ chế: Gửi tuần tự (chờ ACK trước khi gửi lệnh tiếp theo)
          Timeout 5.0s mỗi lệnh (ghi nhận trạng thái TIMEOUT)
- Quy trình:
  1. Warm-up 50 lệnh (loại khỏi thống kê)
  2. Đo N = 1.000 lệnh chính thức
  3. Ghi file CSV chi tiết
  4. Xuất bảng thống kê: N, ok, timeout, p50, p95, p99, max, mean, stdev
"""
import os
import sys
import time
import json
import uuid
import threading
import statistics
import argparse
from typing import Dict, Any, List, Tuple

import paho.mqtt.client as mqtt

# Nạp signer từ device-shadow-svc
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHADOW_SVC_DIR = os.path.join(BASE_DIR, "device-shadow-svc")
sys.path.insert(0, SHADOW_SVC_DIR)

from security.signer import CommandSigner

# Cấu hình mặc định
MQTT_HOST = os.getenv("CLOUD_MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("CLOUD_MQTT_PORT", "1883"))
PRIVATE_KEY_PATH = os.getenv("CLOUD_PRIVATE_KEY_PATH", os.path.join(BASE_DIR, "certs_and_keys", "cloud_ed25519_private.pem"))

import socket

class CommandLatencyBenchmark:
    def __init__(self, host: str, port: int, key_path: str, target_valve: str = "valve_main", split_conn: bool = False, tcp_nodelay: bool = False):
        self.host = host
        self.port = port
        self.target_valve = target_valve
        self.signer = CommandSigner(private_key_path=key_path)
        self.split_conn = split_conn
        self.tcp_nodelay = tcp_nodelay
        
        self.pending_events: Dict[str, threading.Event] = {}
        self.ack_data: Dict[str, dict] = {}
        self.lock = threading.Lock()

        # Subscriber client
        try:
            self.sub_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"bench_sub_{uuid.uuid4().hex[:8]}")
        except Exception:
            self.sub_client = mqtt.Client(client_id=f"bench_sub_{uuid.uuid4().hex[:8]}")
            
        self.sub_client.on_connect = self._on_sub_connect
        self.sub_client.on_message = self._on_message
        self.connected_event = threading.Event()

        # Publisher client (nếu split_conn=True, dùng client riêng; ngược lại dùng chung sub_client)
        if self.split_conn:
            try:
                self.pub_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"bench_pub_{uuid.uuid4().hex[:8]}")
            except Exception:
                self.pub_client = mqtt.Client(client_id=f"bench_pub_{uuid.uuid4().hex[:8]}")
            self.pub_connected_event = threading.Event()
            self.pub_client.on_connect = lambda c, u, *a, **k: self._on_pub_connect()
        else:
            self.pub_client = self.sub_client

    def _apply_nodelay(self, client):
        if self.tcp_nodelay:
            try:
                s = client.socket()
                if s:
                    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    print(f"[*] TCP_NODELAY applied on {client}")
            except Exception as e:
                print(f"[!] Cannot set TCP_NODELAY: {e}")

    def _on_sub_connect(self, client, userdata, *args, **kwargs):
        self._apply_nodelay(client)
        client.subscribe("agrisense/farms/+/devices/+/shadow/reported", qos=1)
        self.connected_event.set()

    def _on_pub_connect(self):
        self._apply_nodelay(self.pub_client)
        self.pub_connected_event.set()

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            cmd_id = payload.get("command_id") or payload.get("cmd_id")
            if not cmd_id:
                return
            with self.lock:
                if cmd_id in self.pending_events:
                    self.ack_data[cmd_id] = payload
                    self.pending_events[cmd_id].set()
        except Exception as e:
            pass

    def start(self):
        self.sub_client.connect(self.host, self.port, keepalive=60)
        self.sub_client.loop_start()
        if not self.connected_event.wait(timeout=10.0):
            raise TimeoutError("Không thể kết nối Subscriber tới Cloud MQTT Broker trong 10s!")

        if self.split_conn:
            self.pub_client.connect(self.host, self.port, keepalive=60)
            self.pub_client.loop_start()
            if not self.pub_connected_event.wait(timeout=10.0):
                raise TimeoutError("Không thể kết nối Publisher tới Cloud MQTT Broker trong 10s!")

    def stop(self):
        self.sub_client.loop_stop()
        self.sub_client.disconnect()
        if self.split_conn:
            self.pub_client.loop_stop()
            self.pub_client.disconnect()

    def send_command_sync(self, action: str, ttl_seconds: int = 30, timeout_sec: float = 5.0) -> Tuple[str, float, str]:
        cmd = self.signer.create_signed_command(
            target=self.target_valve,
            action=action,
            duration_sec=600,
            ttl_seconds=ttl_seconds
        )
        cmd_id = cmd["cmd_id"]
        
        event = threading.Event()
        with self.lock:
            self.pending_events[cmd_id] = event

        topic = f"agrisense/commands/valves/{self.target_valve}"
        payload_bytes = json.dumps(cmd).encode("utf-8")

        # t0 = ngay khi Cloud ký xong và publish
        t0 = time.perf_counter_ns()
        self.pub_client.publish(topic, payload_bytes, qos=1)

        # Chờ State ACK
        signaled = event.wait(timeout=timeout_sec)
        t1 = time.perf_counter_ns()

        with self.lock:
            self.pending_events.pop(cmd_id, None)
            ack_info = self.ack_data.pop(cmd_id, None)

        if signaled:
            latency_s = (t1 - t0) / 1e9
            status = "OK"
        else:
            latency_s = timeout_sec
            status = "TIMEOUT"

        return cmd_id, latency_s, status

def calculate_percentile(data: List[float], p: float) -> float:
    """Tính phân vị p (0.0 đến 100.0) bằng phương pháp tuyến tính."""
    if not data:
        return 0.0
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_data) - 1)
    d = k - f
    return sorted_data[f] + d * (sorted_data[c] - sorted_data[f])

def run_benchmark(output_csv: str, n_samples: int = 1000, n_warmup: int = 50, split_conn: bool = False, tcp_nodelay: bool = False):
    bench = CommandLatencyBenchmark(
        host=MQTT_HOST,
        port=MQTT_PORT,
        key_path=PRIVATE_KEY_PATH,
        target_valve="valve_main",
        split_conn=split_conn,
        tcp_nodelay=tcp_nodelay
    )
    bench.start()
    print(f"[*] Đã kết nối Cloud MQTT Broker ({MQTT_HOST}:{MQTT_PORT})")
    print(f"[*] Đã nạp Private Key: {PRIVATE_KEY_PATH}")
    print(f"[*] Mục tiêu van: valve_main | TTL: 30s | Timeout: 5.0s")

    # 1. Warm-up
    print(f"\n[1] Bắt đầu Warm-up {n_warmup} lệnh (loại khỏi kết quả thống kê)...")
    for i in range(1, n_warmup + 1):
        action = "OPEN" if i % 2 == 1 else "CLOSE"
        cmd_id, lat, status = bench.send_command_sync(action=action, ttl_seconds=30, timeout_sec=5.0)
        if i % 10 == 0 or i == n_warmup:
            print(f"    Warm-up [{i:02d}/{n_warmup}] -> {cmd_id}: {lat*1000:.2f} ms ({status})")

    # 2. Đo chính thức
    print(f"\n[2] Bắt đầu đo chính thức N = {n_samples} lệnh tuần tự...")
    results = [] # list of (i, cmd_id, lat, status)
    
    t_start_total = time.time()
    for i in range(1, n_samples + 1):
        action = "OPEN" if i % 2 == 1 else "CLOSE"
        cmd_id, lat, status = bench.send_command_sync(action=action, ttl_seconds=30, timeout_sec=5.0)
        results.append((i, cmd_id, lat, status))

        if i % 100 == 0 or i == n_samples:
            print(f"    Tiến độ: [{i:4d}/{n_samples}] - Lệnh vừa đo: {cmd_id} | {lat*1000:.2f} ms ({status})")

    total_duration = time.time() - t_start_total
    bench.stop()

    # 3. Ghi file CSV
    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)
    with open(output_csv, "w", encoding="utf-8") as f:
        f.write("i,command_id,latency_s,status\n")
        for r in results:
            f.write(f"{r[0]},{r[1]},{r[2]:.6f},{r[3]}\n")
    print(f"\n[*] Đã lưu toàn bộ kết quả đo thô vào: {output_csv}")

    # 4. Tính toán thống kê
    latencies = [r[2] for r in results]
    ok_count = sum(1 for r in results if r[3] == "OK")
    timeout_count = sum(1 for r in results if r[3] == "TIMEOUT")

    p50 = calculate_percentile(latencies, 50.0)
    p95 = calculate_percentile(latencies, 95.0)
    p99 = calculate_percentile(latencies, 99.0)
    max_lat = max(latencies)
    min_lat = min(latencies)
    mean_lat = statistics.mean(latencies)
    stdev_lat = statistics.stdev(latencies) if len(latencies) > 1 else 0.0

    print("\n" + "=" * 70)
    print(f"  KẾT QUẢ THỐNG KÊ COMMAND LATENCY (QAS-02B) - N = {n_samples}")
    print("=" * 70)
    print(f"  - Tổng số lệnh đo (N):       {n_samples}")
    print(f"  - Số lệnh thành công (OK):    {ok_count} ({ok_count/n_samples*100:.2f}%)")
    print(f"  - Số lệnh Timeout:            {timeout_count} ({timeout_count/n_samples*100:.2f}%)")
    print(f"  - Thời gian chạy toàn bộ:     {total_duration:.2f} giây (~{n_samples/total_duration:.1f} cmds/s)")
    print(f"  - Min Latency:                {min_lat*1000:.3f} ms")
    print(f"  - Mean Latency:               {mean_lat*1000:.3f} ms")
    print(f"  - StdDev Latency:             {stdev_lat*1000:.3f} ms")
    print(f"  - p50 (Median):               {p50*1000:.3f} ms ({p50:.4f} s)")
    print(f"  - p95:                        {p95*1000:.3f} ms ({p95:.4f} s)")
    print(f"  - p99 (Tiêu chí QAS-02B):    {p99*1000:.3f} ms ({p99:.4f} s)")
    print(f"  - Max Latency:                {max_lat*1000:.3f} ms ({max_lat:.4f} s)")
    print("=" * 70)
    if p99 <= 3.0 and timeout_count == 0:
        print(f"  KẾT LUẬN: ĐẠT MỤC TIÊU QAS-02B (p99 = {p99:.4f}s <= 3.0s, 0 timeouts)")
    else:
        print(f"  KẾT LUẬN: KHÔNG ĐẠT (p99 = {p99:.4f}s, timeouts = {timeout_count})")
    print("=" * 70)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="QAS-02B Benchmark")
    parser.add_argument("--csv", default="prototype/data/qas02b_benchmark.csv", help="Đường dẫn file CSV kết quả")
    parser.add_argument("-n", "--samples", type=int, default=1000, help="Số lượng mẫu đo chính thức")
    parser.add_argument("-w", "--warmup", type=int, default=50, help="Số lượng mẫu warm-up")
    parser.add_argument("--split-conn", action="store_true", help="Tách riêng 2 kết nối MQTT cho Publisher và Subscriber")
    parser.add_argument("--tcp-nodelay", action="store_true", help="Bật TCP_NODELAY trên socket")
    args = parser.parse_args()

    run_benchmark(output_csv=args.csv, n_samples=args.samples, n_warmup=args.warmup, split_conn=args.split_conn, tcp_nodelay=args.tcp_nodelay)
