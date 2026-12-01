import urllib.request
import json
import time
import subprocess

def get_stats():
    res = json.loads(urllib.request.urlopen("http://localhost:5001/status").read().decode())
    return res["stats"]["telemetry_received"]

print("[1] Lấy telemetry_received ban đầu...")
init_count = get_stats()
print(f"    Initial telemetry_received: {init_count}")

print("[2] Khởi động container agrisense-sensor-simulator...")
subprocess.run(["docker", "start", "agrisense-sensor-simulator"], check=True)
t0 = time.time()
print(f"    Started at {time.strftime('%H:%M:%S', time.localtime(t0))} (ts: {t0:.3f})")

print("[3] Chạy thu thập trong 300 giây (10 chu kỳ 30s)...")
prev_count = init_count
for elapsed in range(30, 301, 30):
    time.sleep(30.0)
    current_count = get_stats()
    interval_delta = current_count - prev_count
    cum_total = current_count - init_count
    prev_count = current_count
    print(f"    [t+{elapsed:03d}s] telemetry_received: {current_count} (Tích lũy từ t0: {cum_total}, Delta_30s: {interval_delta}, Rate: {cum_total/elapsed:.2f} msg/s)")

t1 = time.time()
final_count = get_stats()
print(f"[4] Thu thập xong tại {time.strftime('%H:%M:%S', time.localtime(t1))} (ts: {t1:.3f})")
print(f"    Final telemetry_received: {final_count}")

print("[5] Dừng container agrisense-sensor-simulator...")
subprocess.run(["docker", "stop", "agrisense-sensor-simulator"], check=True)

duration = t1 - t0
delta_msgs = final_count - init_count
actual_rate = delta_msgs / duration

print("=" * 65)
print("  KẾT QUẢ ĐO TỐC ĐỘ INGEST THỰC TẾ TRÊN CỬA SỔ 300 GIÂY")
print("=" * 65)
print(f"  - Thời gian đo:              {duration:.2f} giây")
print(f"  - Số bản tin tiếp nhận thêm: {delta_msgs} bản tin")
print(f"  - Tốc độ Ingest thực tế:     {actual_rate:.2f} msg/s")
print("=" * 65)
