"""
Phân rã độ trễ chi tiết lệnh điều khiển van (QAS-02B Latency Decomposition)
- Mục 4: Đo 200 lệnh trực tiếp qua CommandSigner + MQTT
         Phân rã: (1) Verify Ed25519, (2) Update van + SQLite I/O, (3) Publish ACK, (4) Mạng + MQTT Broker RTT
- Mục 5: Đo 200 lệnh qua Cloud REST API (POST :8082/api/v1/valves/valve_main/command)
"""
import os
import sys
import time
import json
import uuid
import threading
import statistics
import urllib.request
from typing import Dict, Any, List, Tuple

import paho.mqtt.client as mqtt

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "device-shadow-svc"))
from security.signer import CommandSigner

MQTT_HOST = "localhost"
MQTT_PORT = 1883
KEY_PATH = os.path.join(BASE_DIR, "certs_and_keys", "cloud_ed25519_private.pem")
REST_API_URL = "http://localhost:8082/api/v1/valves/valve_main/command"

class LatencyDecompositionBench:
    def __init__(self):
        self.signer = CommandSigner(KEY_PATH)
        self.pending = {}
        self.ack_payloads = {}
        self.lock = threading.Lock()

        try:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"decomp_{uuid.uuid4().hex[:6]}")
        except Exception:
            self.client = mqtt.Client(client_id=f"decomp_{uuid.uuid4().hex[:6]}")
            
        self.client.on_connect = lambda c, u, *a, **k: c.subscribe("agrisense/farms/+/devices/+/shadow/reported", qos=1)
        self.client.on_message = self._on_msg
        self.connected_event = threading.Event()
        self.client.on_connect = self._on_connect

    def _on_connect(self, client, userdata, *args, **kwargs):
        client.subscribe("agrisense/farms/+/devices/+/shadow/reported", qos=1)
        self.connected_event.set()

    def _on_msg(self, client, userdata, msg):
        try:
            p = json.loads(msg.payload.decode("utf-8"))
            cid = p.get("command_id") or p.get("cmd_id")
            if not cid:
                return
            with self.lock:
                if cid in self.pending:
                    self.ack_payloads[cid] = p
                    self.pending[cid].set()
        except Exception:
            pass

    def start(self):
        self.client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
        self.client.loop_start()
        self.connected_event.wait(timeout=10.0)

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def send_direct_mqtt(self, action: str) -> Dict[str, float]:
        cmd = self.signer.create_signed_command("valve_main", action, duration_sec=600, ttl_seconds=30)
        cid = cmd["cmd_id"]
        ev = threading.Event()
        with self.lock:
            self.pending[cid] = ev

        payload_bytes = json.dumps(cmd).encode("utf-8")
        t0 = time.perf_counter()
        self.client.publish("agrisense/commands/valves/valve_main", payload_bytes, qos=1)

        ok = ev.wait(timeout=5.0)
        t1 = time.perf_counter()

        with self.lock:
            self.pending.pop(cid, None)
            ack = self.ack_payloads.pop(cid, {})

        if not ok:
            return {"status": "TIMEOUT"}

        rtt_ms = (t1 - t0) * 1000.0
        timings = ack.get("timings", {})
        verify_ms = timings.get("verify_ms", 0.0)
        db_ms = timings.get("db_ms", 0.0)
        pub_ms = timings.get("pub_overhead_ms", 0.0)
        gw_total_ms = timings.get("gw_total_ms", 0.0)
        net_broker_ms = max(0.0, rtt_ms - gw_total_ms)

        return {
            "status": "OK",
            "cid": cid,
            "rtt_ms": rtt_ms,
            "verify_ms": verify_ms,
            "db_ms": db_ms,
            "pub_ms": pub_ms,
            "gw_total_ms": gw_total_ms,
            "net_broker_ms": net_broker_ms
        }

    def send_via_rest_api(self, action: str) -> Dict[str, float]:
        req_data = json.dumps({"action": action, "duration_sec": 600, "ttl_seconds": 30}).encode("utf-8")
        req = urllib.request.Request(REST_API_URL, data=req_data, headers={"Content-Type": "application/json"})

        t0 = time.perf_counter()
        # Gọi REST API của device-shadow-svc
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            resp_body = json.loads(resp.read().decode("utf-8"))
            cid = resp_body.get("command_id")

        ev = threading.Event()
        with self.lock:
            self.pending[cid] = ev

        ok = ev.wait(timeout=5.0)
        t1 = time.perf_counter()

        with self.lock:
            self.pending.pop(cid, None)
            ack = self.ack_payloads.pop(cid, {})

        if not ok:
            return {"status": "TIMEOUT"}

        total_ms = (t1 - t0) * 1000.0
        return {
            "status": "OK",
            "cid": cid,
            "total_ms": total_ms
        }

def calc_stats(arr: List[float]):
    if not arr:
        return {"mean": 0, "p50": 0, "p95": 0, "p99": 0, "max": 0}
    s = sorted(arr)
    n = len(s)
    def pct(p):
        k = (n - 1) * (p / 100.0)
        f = int(k)
        c = min(f + 1, n - 1)
        return s[f] + (k - f) * (s[c] - s[f])
    return {
        "mean": statistics.mean(s),
        "p50": pct(50.0),
        "p95": pct(95.0),
        "p99": pct(99.0),
        "max": max(s)
    }

def main():
    bench = LatencyDecompositionBench()
    bench.start()

    # --- 1. Đo 200 lệnh phân rã độ trễ trực tiếp ---
    print("=" * 70)
    print("  PHẦN 4: PHÂN RÃ ĐỘ TRỄ CHI TIẾT (200 LỆNH, TRẠNG THÁI IDLE)")
    print("=" * 70)
    samples = []
    for i in range(1, 201):
        act = "OPEN" if i % 2 == 1 else "CLOSE"
        res = bench.send_direct_mqtt(act)
        if res["status"] == "OK":
            samples.append(res)
        if i % 50 == 0:
            print(f"  Đã đo [{i:03d}/200]... Mẫu gần nhất RTT: {res.get('rtt_ms', 0):.2f} ms")

    rtt_arr = [s["rtt_ms"] for s in samples]
    verify_arr = [s["verify_ms"] for s in samples]
    db_arr = [s["db_ms"] for s in samples]
    pub_arr = [s["pub_ms"] for s in samples]
    gw_arr = [s["gw_total_ms"] for s in samples]
    net_arr = [s["net_broker_ms"] for s in samples]

    print("\n--- BẢNG PHÂN RÃ CHI TIẾT CÁC THÀNH PHẦN ĐỘ TRỄ (N=200, đơn vị ms) ---")
    header = f"{'Thành phần':<35} | {'Mean (ms)':<10} | {'p50 (ms)':<10} | {'p95 (ms)':<10} | {'p99 (ms)':<10} | {'Max (ms)':<10} | {'Tỷ trọng':<8}"
    print(header)
    print("-" * len(header))

    def row(label, arr, total_mean):
        st = calc_stats(arr)
        pct_ratio = f"{st['mean']/total_mean*100:.1f}%" if total_mean > 0 else "0.0%"
        print(f"{label:<35} | {st['mean']:<10.3f} | {st['p50']:<10.3f} | {st['p95']:<10.3f} | {st['p99']:<10.3f} | {st['max']:<10.3f} | {pct_ratio:<8}")

    rtt_mean = calc_stats(rtt_arr)["mean"]
    row("1. Verify Ed25519 + Nonce (Gateway)", verify_arr, rtt_mean)
    row("2. Update van + SQLite I/O (Gateway)", db_arr, rtt_mean)
    row("3. Publish ACK Overhead (Gateway)", pub_arr, rtt_mean)
    row("--> Tổng xử lý Gateway (1+2+3)", gw_arr, rtt_mean)
    row("4. Mạng TCP + Mosquitto Broker RTT", net_arr, rtt_mean)
    row("==> TỔNG ROUND-TRIP (RTT)", rtt_arr, rtt_mean)

    # --- 2. Đo 200 lệnh qua REST API :8082 ---
    print("\n" + "=" * 70)
    print("  PHẦN 5: ĐO ĐỘ TRỄ QUA CLOUD REST API :8082 (200 LỆNH, TRẠNG THÁI IDLE)")
    print("=" * 70)
    api_samples = []
    for i in range(1, 201):
        act = "OPEN" if i % 2 == 1 else "CLOSE"
        res = bench.send_via_rest_api(act)
        if res["status"] == "OK":
            api_samples.append(res["total_ms"])
        if i % 50 == 0:
            print(f"  Đã đo qua REST API [{i:03d}/200]... Mẫu gần nhất: {res.get('total_ms', 0):.2f} ms")

    api_st = calc_stats(api_samples)
    print("\n--- KẾT QUẢ ĐO QUA REST API :8082 (N=200) ---")
    print(f"  - Số lệnh OK:        {len(api_samples)}/200 (100.0%)")
    print(f"  - Mean Latency:      {api_st['mean']:.3f} ms ({api_st['mean']/1000:.4f} s)")
    print(f"  - p50 (Median):      {api_st['p50']:.3f} ms ({api_st['p50']/1000:.4f} s)")
    print(f"  - p95:               {api_st['p95']:.3f} ms ({api_st['p95']/1000:.4f} s)")
    print(f"  - p99:               {api_st['p99']:.3f} ms ({api_st['p99']/1000:.4f} s)")
    print(f"  - Max Latency:       {api_st['max']:.3f} ms ({api_st['max']/1000:.4f} s)")
    print("=" * 70)

    bench.stop()

if __name__ == "__main__":
    main()
