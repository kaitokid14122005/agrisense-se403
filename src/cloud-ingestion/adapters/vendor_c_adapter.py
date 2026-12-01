"""
Vendor C Adapter (LoRaWAN Compact Payload -> AgriSense CDM v1)
Chứng minh thuộc tính Modifiability / Interoperability (QAS-04):
- Tích hợp thêm nhà cung cấp mới (nhiệt độ Kelvin, pin mV, độ ẩm đất 0..1000‰)
- 0 dòng code phải sửa đổi ở Stream Processor, TSDB hay Device Shadow.
"""
import time
from typing import Dict, Any


def can_handle_vendor_c(raw_data: Dict[str, Any]) -> bool:
    return raw_data.get("vendor") == "vendor_c" or "lora_eui" in raw_data


def adapt_vendor_c_to_cdm_v1(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    """Chuyển đổi payload LoRaWAN của Vendor C về AgriSense CDM v1."""
    device_id = str(raw_data.get("lora_eui", "unknown_lora"))
    seq_num = int(raw_data.get("fcnt", 0))
    ts = float(raw_data.get("rx_epoch", time.time()))
    msg_id = str(raw_data.get("frame_uid", f"c_{device_id}_{seq_num}_{int(ts)}"))

    # Nhiệt độ Kelvin -> Celsius
    temp_k = float(raw_data.get("temp_k", 301.15))
    temp_c = round(temp_k - 273.15, 1)

    # Độ ẩm đất thang 0..1000 (permille) -> 0..100%
    vwc_permille = float(raw_data.get("vwc_permille", 500.0))
    moist_pct = round(max(0.0, min(100.0, vwc_permille / 10.0)), 1)

    # Pin mV (3000mV = 0%, 4200mV = 100%) -> %
    vbat_mv = float(raw_data.get("vbat_mv", 4080.0))
    bat_pct = round(max(0.0, min(100.0, ((vbat_mv - 3000.0) / 1200.0) * 100.0)), 1)

    hum_pct = float(raw_data.get("rh_pct", 70.0))
    light_lux = float(raw_data.get("par_lux", raw_data.get("light_lux", 0.0)))
    zone = str(raw_data.get("plot_id", "Zone_Default"))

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
        "vendor": "vendor_c",
        "schema_version": "1.0",
    }
