"""
Device Shadow & Device Registry Manager (AgriSense Cloud)
- Quản lý trạng thái desired / reported / delta kèm Monotonic Version Counter
- Kiểm soát đồng thời lạc quan (OCC - expected_version)
- Ưu tiên an toàn biên (Edge Local Safety Override > Cloud Desired) theo ADR-005
- Đăng ký thiết bị mới (Device Registry) phục vụ quản lý vòng đời thiết bị
"""
import threading
import time
from typing import Any, Dict, Optional


class ShadowManager:
    def __init__(self):
        self._lock = threading.Lock()
        now = time.time()
        self.shadow_store: Dict[str, Dict[str, Any]] = {
            "valve_main": {
                "desired": {"state": "CLOSED"},
                "reported": {"state": "CLOSED"},
                "delta": None,
                "version": 1,
                "last_updated": now,
                "last_override_reason": None,
            },
            "valve_zone_1": {
                "desired": {"state": "CLOSED"},
                "reported": {"state": "CLOSED"},
                "delta": None,
                "version": 1,
                "last_updated": now,
                "last_override_reason": None,
            },
            "valve_zone_2": {
                "desired": {"state": "CLOSED"},
                "reported": {"state": "CLOSED"},
                "delta": None,
                "version": 1,
                "last_updated": now,
                "last_override_reason": None,
            },
        }
        self.device_registry: Dict[str, Dict[str, Any]] = {}

    def register_device(
        self,
        device_id: str,
        device_type: str = "SOIL_MULTI_SENSOR",
        zone: str = "Zone_A_Rau",
        vendor: str = "vendor_a",
        farm_id: str = "quangnam_01",
    ) -> Dict[str, Any]:
        with self._lock:
            record = {
                "device_id": device_id,
                "device_type": device_type,
                "zone": zone,
                "vendor": vendor,
                "farm_id": farm_id,
                "status": "REGISTERED",
                "registered_at": time.time(),
            }
            self.device_registry[device_id] = record
            if "valve" in device_type.lower() or device_id.startswith("valve_"):
                if device_id not in self.shadow_store:
                    self.shadow_store[device_id] = {
                        "desired": {"state": "CLOSED"},
                        "reported": {"state": "CLOSED"},
                        "delta": None,
                        "version": 1,
                        "last_updated": time.time(),
                        "last_override_reason": None,
                    }
            return dict(record)

    def list_devices(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self.device_registry.items()}

    def get_shadow(self, valve_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            sh = self.shadow_store.get(valve_id)
            return dict(sh) if sh is not None else None

    def list_shadows(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self.shadow_store.items()}

    def set_desired_state(self, valve_id: str, action: str) -> Dict[str, Any]:
        with self._lock:
            now = time.time()
            if valve_id not in self.shadow_store:
                self.shadow_store[valve_id] = {
                    "desired": {"state": action},
                    "reported": {"state": "CLOSED"},
                    "delta": {"state": action} if action != "CLOSED" else None,
                    "version": 1,
                    "last_updated": now,
                    "last_override_reason": None,
                }
            else:
                sh = self.shadow_store[valve_id]
                sh["desired"]["state"] = action
                sh["version"] += 1
                sh["last_updated"] = now
                sh["delta"] = {"state": action} if sh["desired"]["state"] != sh["reported"]["state"] else None
            return dict(self.shadow_store[valve_id])

    def apply_reported_state(
        self,
        valve_id: str,
        reported_state: str,
        expected_version: Optional[int] = None,
        override_reason: Optional[str] = None,
        status: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Cập nhật reported state từ Edge Gateway lên Cloud Shadow:
        1. Nếu có override_reason (Local Safety Override / Local Rule Autonomy):
           Edge được ưu tiên cao hơn -> đồng bộ desired = reported, xóa delta.
        2. Nếu status == EXPIRED_DROPPED: hủy desired đang chờ, đồng bộ lại theo thực tế biên.
        3. Nếu có expected_version < current version (khi không override):
           từ chối cập nhật do OCC version conflict để tránh ghi đè sai thứ tự.
        """
        with self._lock:
            now = time.time()
            if valve_id not in self.shadow_store:
                self.shadow_store[valve_id] = {
                    "desired": {"state": reported_state},
                    "reported": {"state": reported_state},
                    "delta": None,
                    "version": 1,
                    "last_updated": now,
                    "last_override_reason": override_reason,
                }
                return {"accepted": True, "reconciled": "INITIALIZED", "shadow": dict(self.shadow_store[valve_id])}

            sh = self.shadow_store[valve_id]

            if override_reason:
                sh["reported"]["state"] = reported_state
                sh["desired"]["state"] = reported_state
                sh["delta"] = None
                sh["version"] += 1
                sh["last_updated"] = now
                sh["last_override_reason"] = override_reason
                return {"accepted": True, "reconciled": "EDGE_SAFETY_OVERRIDE", "shadow": dict(sh)}

            if status == "EXPIRED_DROPPED":
                sh["reported"]["state"] = reported_state
                sh["desired"]["state"] = reported_state
                sh["delta"] = None
                sh["version"] += 1
                sh["last_updated"] = now
                sh["last_override_reason"] = "COMMAND_TTL_EXPIRED_DROPPED"
                return {"accepted": True, "reconciled": "EXPIRED_DROPPED", "shadow": dict(sh)}

            if expected_version is not None and int(expected_version) < sh["version"]:
                return {
                    "accepted": False,
                    "reason": "VERSION_CONFLICT",
                    "expected_version": int(expected_version),
                    "current_version": sh["version"],
                    "shadow": dict(sh),
                }

            sh["reported"]["state"] = reported_state
            sh["version"] += 1
            sh["last_updated"] = now
            sh["delta"] = (
                {"state": sh["desired"]["state"]}
                if sh["desired"]["state"] != sh["reported"]["state"]
                else None
            )
            return {"accepted": True, "reconciled": "NORMAL_SYNC", "shadow": dict(sh)}
