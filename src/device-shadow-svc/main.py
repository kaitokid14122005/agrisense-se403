"""
Device Shadow & State Reconciliation Service (AgriSense Cloud)
- Quản lý trạng thái desired / reported / delta của thiết bị
- Bộ đếm Monotonic Version Counter
- Ký lệnh điều khiển van bằng Ed25519 (Private Key)
- REST API điều khiển van cho Dashboard & Mobile App
"""
import os
import time
import json
import random
import threading
from typing import Dict, Any, Optional

import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from security.signer import CommandSigner
from ota_server.ota_signer import OTASigner
from shadow_manager import ShadowManager

MQTT_HOST = os.getenv("MQTT_BROKER_HOST", "mqtt-broker")
MQTT_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
PORT = int(os.getenv("PORT", "8082"))
PRIVATE_KEY_PATH = os.getenv("CLOUD_PRIVATE_KEY_PATH", "/app/certs_and_keys/cloud_ed25519_private.pem")

app = FastAPI(title="AgriSense Device Shadow & Actuator Control Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

signer = CommandSigner(private_key_path=PRIVATE_KEY_PATH)
ota_signer = OTASigner(private_key_path=PRIVATE_KEY_PATH)
shadow_mgr = ShadowManager()

mqtt_client: Optional[mqtt.Client] = None

def on_mqtt_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[Shadow Service] Kết nối MQTT Broker {MQTT_HOST}:{MQTT_PORT} thành công")
        # Lắng nghe các bản tin reported từ Gateway gửi lên
        client.subscribe("agrisense/farms/+/devices/+/shadow/reported", qos=1)
    else:
        print(f"[Shadow Service Warning] MQTT connect rc={rc}")

def on_mqtt_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        valve_id = payload.get("valve_id", "valve_main")
        reported_state = payload.get("state", "CLOSED")
        expected_version = payload.get("expected_version")
        override_reason = payload.get("override_reason")
        status = payload.get("status")

        res = shadow_mgr.apply_reported_state(
            valve_id=valve_id,
            reported_state=reported_state,
            expected_version=expected_version,
            override_reason=override_reason,
            status=status,
        )
        if not res["accepted"]:
            print(f"[Shadow Conflict] Từ chối reported cho {valve_id}: {res['reason']} (expected={expected_version}, current={res['current_version']})")
        else:
            print(f"[Shadow State Sync] {res['reconciled']} {valve_id} -> {reported_state} (v{res['shadow']['version']})")
    except Exception as e:
        print(f"[Shadow Sync Error] {e}")

def start_mqtt_client():
    global mqtt_client
    while True:
        try:
            client = mqtt.Client(client_id=f"shadow_svc_{random.randint(100, 999)}")
            client.on_connect = on_mqtt_connect
            client.on_message = on_mqtt_message
            client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
            mqtt_client = client
            client.loop_forever()
        except Exception:
            time.sleep(2)

# ─────────────────────────────────────────────────────────────
# REST APIS
# ─────────────────────────────────────────────────────────────
@app.get("/api/v1/shadow/{valve_id}")
async def get_device_shadow(valve_id: str):
    sh = shadow_mgr.get_shadow(valve_id)
    if sh is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return {"device_id": valve_id, "shadow": sh}

@app.get("/api/v1/valves")
async def list_valves():
    return {"valves": shadow_mgr.list_shadows()}

@app.post("/api/v1/devices/register")
async def register_device(payload: Dict[str, Any]):
    """Đăng ký thiết bị mới vào hệ thống AgriSense."""
    device_id = payload.get("device_id")
    if not device_id:
        raise HTTPException(status_code=400, detail="device_id is required")
    record = shadow_mgr.register_device(
        device_id=str(device_id),
        device_type=str(payload.get("device_type", "SOIL_MULTI_SENSOR")),
        zone=str(payload.get("zone", "Zone_A_Rau")),
        vendor=str(payload.get("vendor", "vendor_a")),
        farm_id=str(payload.get("farm_id", "quangnam_01")),
    )
    return {"status": "REGISTERED", "device": record}

@app.get("/api/v1/devices")
async def list_registered_devices():
    return {"devices": shadow_mgr.list_devices()}

@app.post("/api/v1/valves/{valve_id}/command")
async def send_valve_command(valve_id: str, payload: Dict[str, Any]):
    """
    API gửi lệnh điều khiển van:
    1. Ký số Ed25519 bằng Cloud Private Key
    2. Cập nhật Desired State trên Shadow
    3. Đẩy Signed Command qua MQTT Delta Topic
    """
    action = payload.get("action", "").upper()
    if action not in ["OPEN", "CLOSE"]:
        raise HTTPException(status_code=400, detail="Action must be OPEN or CLOSE")

    duration_sec = int(payload.get("duration_sec", 600))
    ttl_sec = int(payload.get("ttl_seconds", 900))

    # 1. Ký số lệnh điều khiển
    signed_cmd = signer.create_signed_command(
        target=valve_id,
        action=action,
        duration_sec=duration_sec,
        ttl_seconds=ttl_sec
    )

    # 2. Cập nhật Shadow Desired
    sh = shadow_mgr.set_desired_state(valve_id, action)

    # 3. Đẩy Signed Command qua MQTT
    if mqtt_client:
        topic = f"agrisense/commands/valves/{valve_id}"
        mqtt_client.publish(topic, json.dumps(signed_cmd), qos=1)

    return {
        "status": "COMMAND_DISPATCHED",
        "command_id": signed_cmd["cmd_id"],
        "target": valve_id,
        "action": action,
        "signature": signed_cmd["signature"][:20] + "...",
        "ttl_seconds": ttl_sec,
        "shadow_version": sh["version"]
    }

@app.post("/api/v1/ota/release")
async def release_ota_update(payload: Dict[str, Any]):
    """Tạo gói OTA firmware có chữ ký số Ed25519."""
    raw_code = payload.get("firmware_code", "print('AgriSense Firmware v2.0')")
    version = payload.get("version", "v2.0.0")
    bin_data = raw_code.encode("utf-8")

    ota_info = ota_signer.sign_firmware(bin_data, version)
    ota_info["binary_hex"] = bin_data.hex()
    return {"status": "FIRMWARE_SIGNED", "package": ota_info}

def main():
    print(f"[Shadow Service] Khởi động Device Shadow Service trên port {PORT}...")
    t = threading.Thread(target=start_mqtt_client, daemon=True)
    t.start()
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")

if __name__ == "__main__":
    main()
