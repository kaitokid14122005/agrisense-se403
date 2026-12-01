"""
Anti-Corruption Layer (ACL) & Canonical Normalizer
- Chuẩn hóa payload dị biệt từ Vendor A và Vendor B về AgriSense CDM v1 Schema.
- Tự động chuyển đổi đơn vị đo (Fahrenheit -> Celsius, ratio -> percent).
"""
import time
from typing import Dict, Any, Optional
from adapters.vendor_c_adapter import can_handle_vendor_c, adapt_vendor_c_to_cdm_v1

def normalize_to_cdm_v1(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    """Chuyển đổi dữ liệu thô từ bất kỳ vendor nào về chuẩn CDM v1."""
    vendor = raw_data.get("vendor", "vendor_a")

    if can_handle_vendor_c(raw_data):
        return adapt_vendor_c_to_cdm_v1(raw_data)

    if vendor == "vendor_b" or "station_code" in raw_data:
        # Vendor B payload format
        device_id = str(raw_data.get("station_code", "unknown"))
        msg_id = str(raw_data.get("packet_id", f"b_{time.time()}"))
        seq_num = int(raw_data.get("sequence", 0))
        ts = float(raw_data.get("timestamp", time.time()))

        # Chuyển đổi nhiệt độ: °F -> °C: (F - 32) * 5/9
        temp_f = float(raw_data.get("temp_f", 77.0))
        temp_c = round((temp_f - 32.0) * 5.0 / 9.0, 1)

        # Chuyển đổi độ ẩm: ratio 0.0-1.0 -> percent %
        moist_ratio = float(raw_data.get("moist_ratio", 0.5))
        moist_pct = round(moist_ratio * 100.0, 1)

        hum_pct = float(raw_data.get("air_hum_pct", 70.0))
        bat_pct = float(raw_data.get("battery_level", 90.0))
        light_lux = float(raw_data.get("solar_lux", raw_data.get("light_lux", 0.0)))
        zone = str(raw_data.get("farm_zone", "Zone_Default"))

        return {
            "message_id": msg_id,
            "device_id": device_id,
            "seq_num": seq_num,
            "timestamp": ts,
            "soil_moisture": moist_pct,
            "temperature": temp_c,
            "humidity": hum_pct,
            "light_lux": light_lux,
            "battery_pct": bat_pct,
            "zone": zone,
            "vendor": "vendor_b",
            "schema_version": "1.0"
        }
    else:
        # Vendor A / Standard CDM v1 format
        return {
            "message_id": str(raw_data.get("message_id", f"a_{time.time()}")),
            "device_id": str(raw_data.get("device_id", "unknown")),
            "seq_num": int(raw_data.get("seq_num", 0)),
            "timestamp": float(raw_data.get("timestamp", time.time())),
            "soil_moisture": float(raw_data.get("soil_moisture", 50.0)),
            "temperature": float(raw_data.get("temperature", 28.0)),
            "humidity": float(raw_data.get("humidity", 70.0)),
            "light_lux": float(raw_data.get("light_lux", 0.0)),
            "battery_pct": float(raw_data.get("battery_pct", 100.0)),
            "zone": str(raw_data.get("zone", "Zone_Default")),
            "vendor": "vendor_a",
            "schema_version": "1.0"
        }
