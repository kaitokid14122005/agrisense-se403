"""
Sensor Simulator (AgriSense IoT)
- Giả lập 1.000 cảm biến truyền dữ liệu định kỳ 30s (+/- Jitter ngẫu nhiên)
- Nhóm 1 (MQTT - Vendor A): 950 cảm biến truyền qua Edge MQTT Broker nội bộ (dùng 1 kết nối TCP đa kênh để tối ưu hóa tài nguyên thử nghiệm)
- Nhóm 2 (HTTP - Vendor B): 50 cảm biến truyền qua HTTP Webhook tại Edge Gateway
- Dị thường: Pin yếu (< 15%), Nhiệt độ cao (> 40°C), Đất khô hạn (< 35%)
- Tích hợp HTTP Server nội bộ (Port 5002) cung cấp API đối soát số liệu xuất bản (/status, /stop)
"""
import os
import sys
import time
import json
import random
import threading
import uuid
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any

import paho.mqtt.client as mqtt
import requests

SENSOR_COUNT = int(os.getenv("SENSOR_COUNT", "1000"))
SEND_INTERVAL = float(os.getenv("SEND_INTERVAL_SEC", "30.0"))
MQTT_HOST = os.getenv("TARGET_MQTT_HOST", "edge-broker")
MQTT_PORT = int(os.getenv("TARGET_MQTT_PORT", "1883"))
GATEWAY_HTTP_URL = os.getenv("GATEWAY_HTTP_URL", "http://edge-gateway:5001/api/v1/vendor-b/telemetry")
SIMULATOR_PORT = int(os.getenv("SIMULATOR_PORT", "5002"))

# Tỷ lệ phân chia: 95% MQTT (950 sensors), 5% HTTP Vendor B (50 sensors)
HTTP_SENSOR_COUNT = max(10, int(SENSOR_COUNT * 0.05))
MQTT_SENSOR_COUNT = SENSOR_COUNT - HTTP_SENSOR_COUNT

# Tên vùng chuẩn theo bối cảnh HTX Quảng Nam (rau, dưa lưới trong nhà màng)
zones = ["Zone_A_Rau", "Zone_B_DuaLuoi", "Zone_C_RauNhaMang", "Zone_D_DuaLuoi2"]

# Biến theo dõi bộ đếm thống kê
stats_lock = threading.Lock()
is_running = True
published_stats = {
    "total_published": 0,
    "mqtt_published": 0,
    "http_published": 0,
    "start_time": time.time(),
    "devices": {}
}

# Khởi tạo bộ đếm từng sensor
for i in range(1, SENSOR_COUNT + 1):
    dev_id = f"sensor_{i:04d}"
    published_stats["devices"][dev_id] = {
        "count": 0,
        "min_seq": None,
        "max_seq": None
    }

def record_publish(dev_id: str, seq: int, is_http: bool = False):
    with stats_lock:
        published_stats["total_published"] += 1
        if is_http:
            published_stats["http_published"] += 1
        else:
            published_stats["mqtt_published"] += 1
        
        d = published_stats["devices"][dev_id]
        d["count"] += 1
        if d["min_seq"] is None or seq < d["min_seq"]:
            d["min_seq"] = seq
        if d["max_seq"] is None or seq > d["max_seq"]:
            d["max_seq"] = seq

def generate_sensor_reading(device_id: str, seq_num: int, is_vendor_b: bool = False) -> Dict[str, Any]:
    """Sinh số liệu cảm biến kèm khả năng chèn dị thường."""
    dev_num = int(device_id.split("_")[-1]) if "_" in device_id else 1
    zone = zones[dev_num % len(zones)]

    # Mặc định thông số ổn định
    moisture = round(random.uniform(45.0, 65.0), 1)
    temperature = round(random.uniform(26.0, 32.0), 1)
    humidity = round(random.uniform(60.0, 80.0), 1)
    light_lux = round(random.uniform(12000.0, 55000.0), 1)
    battery = round(random.uniform(70.0, 100.0), 1)

    # 1. Chèn dị thường đất khô (< 35%) cho một cụm cảm biến để kích hoạt van tưới
    if dev_num in [42, 105, 210, 315, 550, 777]:
        moisture = round(random.uniform(28.0, 36.0), 1)

    # 2. Chèn dị thường pin yếu (< 15%) cho 5% cảm biến
    if dev_num % 20 == 0:
        battery = round(random.uniform(8.0, 14.5), 1)

    # 3. Chèn dị thường nhiệt độ cao (> 40°C) cho 2% cảm biến
    if dev_num % 50 == 0:
        temperature = round(random.uniform(41.0, 44.5), 1)

    msg_id = f"msg_{device_id}_{seq_num}_{uuid.uuid4().hex[:8]}"

    if is_vendor_b:
        # Cấu trúc payload dị biệt của Vendor B (nhiệt độ Fahrenheit, tỷ lệ ẩm 0.0-1.0)
        temp_f = round(temperature * 1.8 + 32, 1)
        return {
            "station_code": device_id,
            "packet_id": msg_id,
            "sequence": seq_num,
            "timestamp": time.time(),
            "temp_f": temp_f,
            "moist_ratio": round(moisture / 100.0, 3),
            "air_hum_pct": humidity,
            "solar_lux": light_lux,
            "battery_level": battery,
            "farm_zone": zone,
            "vendor": "vendor_b"
        }
    else:
        # Cấu trúc chuẩn của Vendor A
        return {
            "message_id": msg_id,
            "device_id": device_id,
            "seq_num": seq_num,
            "timestamp": time.time(),
            "soil_moisture": moisture,
            "temperature": temperature,
            "humidity": humidity,
            "light_lux": light_lux,
            "battery_pct": battery,
            "zone": zone,
            "vendor": "vendor_a"
        }

def mqtt_worker():
    """Luồng giả lập gửi tin qua MQTT Broker nội bộ tại Biên."""
    print(f"[Sim MQTT] Kết nối Edge Broker {MQTT_HOST}:{MQTT_PORT} (1 TCP socket đa kênh cho {MQTT_SENSOR_COUNT} sensor)...")
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sim_mqtt_master_{random.randint(100, 999)}")
    except Exception:
        client = mqtt.Client(client_id=f"sim_mqtt_master_{random.randint(100, 999)}")
    
    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
            client.loop_start()
            print(f"[Sim MQTT] Kết nối thành công tới Edge Broker! Đang kích hoạt {MQTT_SENSOR_COUNT} sensor...")
            break
        except Exception as e:
            print(f"[Sim MQTT Warning] Đang thử kết nối lại Edge broker ({e})...")
            time.sleep(2)

    seq_counters = {f"sensor_{i:04d}": 0 for i in range(1, MQTT_SENSOR_COUNT + 1)}

    while is_running:
        cycle_start = time.time()
        for i in range(1, MQTT_SENSOR_COUNT + 1):
            if not is_running:
                break
            dev_id = f"sensor_{i:04d}"
            seq_counters[dev_id] += 1
            reading = generate_sensor_reading(dev_id, seq_counters[dev_id], is_vendor_b=False)
            topic = f"agrisense/telemetry/raw/{reading['zone']}/{dev_id}"
            client.publish(topic, json.dumps(reading), qos=1)
            record_publish(dev_id, seq_counters[dev_id], is_http=False)

            if i % 100 == 0:
                time.sleep(0.01)

        elapsed = time.time() - cycle_start
        sleep_time = max(0.5, (SEND_INTERVAL + random.uniform(-2.0, 2.0)) - elapsed)
        time.sleep(sleep_time)

def http_vendor_worker():
    """Luồng giả lập Vendor B gửi qua HTTP Webhook tại Edge Gateway."""
    print(f"[Sim HTTP] Khởi động {HTTP_SENSOR_COUNT} cảm biến Vendor B qua Webhook: {GATEWAY_HTTP_URL}...")
    time.sleep(3)
    seq_counters = {f"sensor_{i:04d}": 0 for i in range(MQTT_SENSOR_COUNT + 1, SENSOR_COUNT + 1)}

    while is_running:
        cycle_start = time.time()
        for i in range(MQTT_SENSOR_COUNT + 1, SENSOR_COUNT + 1):
            if not is_running:
                break
            dev_id = f"sensor_{i:04d}"
            seq_counters[dev_id] += 1
            reading = generate_sensor_reading(dev_id, seq_counters[dev_id], is_vendor_b=True)
            try:
                res = requests.post(GATEWAY_HTTP_URL, json=reading, timeout=3.0)
                if res.status_code == 200:
                    record_publish(dev_id, seq_counters[dev_id], is_http=True)
            except Exception:
                pass

            if i % 10 == 0:
                time.sleep(0.02)

        elapsed = time.time() - cycle_start
        sleep_time = max(0.5, (SEND_INTERVAL + random.uniform(-2.0, 2.0)) - elapsed)
        time.sleep(sleep_time)

# ─────────────────────────────────────────────────────────────
# HTTP STATS & CONTROL SERVER (Port 5002)
# ─────────────────────────────────────────────────────────────
class SimStatsHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Không in log truy vấn định kỳ để giữ terminal sạch

    def do_GET(self):
        global is_running
        if self.path == "/status":
            with stats_lock:
                copy_stats = dict(published_stats)
                copy_stats["is_running"] = is_running
                copy_stats["uptime"] = round(time.time() - published_stats["start_time"], 1)
            resp = json.dumps(copy_stats, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(resp)
        elif self.path == "/stop":
            is_running = False
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status": "STOPPED", "message": "Simulator halted"}')
        else:
            self.send_response(404)
            self.end_headers()

def start_http_server():
    server = HTTPServer(("0.0.0.0", SIMULATOR_PORT), SimStatsHandler)
    server.serve_forever()

def main():
    print(f"============================================================")
    print(f"  AGRISENSE SENSOR SIMULATOR ({SENSOR_COUNT} SENSORS)")
    print(f"  - Edge MQTT Broker: {MQTT_HOST}:{MQTT_PORT} (950 sensors)")
    print(f"  - Edge HTTP Webhook: {GATEWAY_HTTP_URL} (50 sensors)")
    print(f"  - Chu kỳ đo:         {SEND_INTERVAL}s (+/- Jitter)")
    print(f"  - HTTP Stats Server: Port {SIMULATOR_PORT}")
    print(f"============================================================")

    t_srv = threading.Thread(target=start_http_server, daemon=True)
    t_srv.start()

    t1 = threading.Thread(target=mqtt_worker, daemon=True)
    t2 = threading.Thread(target=http_vendor_worker, daemon=True)

    t1.start()
    t2.start()

    while is_running:
        time.sleep(2)
    print("[Simulator] Đã nhận lệnh DỪNG! Toàn bộ luồng phát cảm biến kết thúc.")

if __name__ == "__main__":
    main()
