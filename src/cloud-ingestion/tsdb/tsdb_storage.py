"""
TSDB Storage Module (AgriSense Cloud)
- Lưu trữ chuỗi thời gian telemetry với tính bất biến và Dedup (Idempotent Ingestion)
- Lưu trữ SQLite WAL / TimescaleDB engine
- Đảm bảo 0% trùng lặp khi xả đệm sau khi kết nối lại
- [v1.1-0]: Sử dụng kết nối ghi lâu dài (persistent connection) theo từng luồng (thread-local), PRAGMA synchronous = FULL
"""
import hashlib
import json
import os
import sqlite3
import time
import threading
from typing import Dict, Any, List, Optional

class TSDBStorage:
    def __init__(self, db_path: str = "/data/cloud_tsdb.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        self._local = threading.local()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000;")
        if not getattr(self, "_logged_pragma", False):
            self._logged_pragma = True
            sync_val = conn.execute("PRAGMA synchronous;").fetchone()[0]
            jm_val = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            print(f"[Cloud TSDB PRAGMA] synchronous={sync_val}, journal_mode={jm_val}")
        return conn

    def _get_write_connection(self) -> sqlite3.Connection:
        """[v1.1-0] Kết nối ghi lâu dài (persistent connection) theo từng luồng."""
        if not hasattr(self._local, "conn") or self._local.conn is None:
            conn = sqlite3.connect(self.db_path, timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 5000;")
            conn.execute("PRAGMA synchronous = FULL;")
            self._local.conn = conn
            sync_val = conn.execute("PRAGMA synchronous;").fetchone()[0]
            jm_val = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            print(f"[Cloud TSDB PRAGMA] synchronous={sync_val}, journal_mode={jm_val} (persistent connection established in thread {threading.get_ident()})")
        return self._local.conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS telemetry_tsdb (
                    message_id TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL,
                    seq_num INTEGER NOT NULL,
                    timestamp REAL NOT NULL,
                    soil_moisture REAL NOT NULL,
                    temperature REAL NOT NULL,
                    humidity REAL NOT NULL,
                    light_lux REAL NOT NULL DEFAULT 0.0,
                    battery_pct REAL NOT NULL,
                    zone TEXT NOT NULL,
                    vendor TEXT NOT NULL,
                    ingested_at REAL NOT NULL
                );
            """)
            # Di trú an toàn cho DB cũ chưa có cột light_lux
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(telemetry_tsdb);").fetchall()}
            if "light_lux" not in cols:
                conn.execute("ALTER TABLE telemetry_tsdb ADD COLUMN light_lux REAL NOT NULL DEFAULT 0.0;")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tsdb_zone_time ON telemetry_tsdb(zone, timestamp);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tsdb_device_time ON telemetry_tsdb(device_id, timestamp);")

            # Bảng lưu trữ cảnh báo
            conn.execute("""
                CREATE TABLE IF NOT EXISTS alerts_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_type TEXT NOT NULL,
                    severity TEXT NOT NULL,  -- CRITICAL, WARNING, INFO
                    device_id TEXT NOT NULL,
                    zone TEXT NOT NULL,
                    message TEXT NOT NULL,
                    value REAL NOT NULL,
                    timestamp REAL NOT NULL
                );
            """)

            # Bảng sổ cái canh tác bất biến nối chuỗi băm SHA-256 (ADR-010 / QAS-06)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS crop_activity_ledger (
                    ledger_index INTEGER PRIMARY KEY AUTOINCREMENT,
                    batch_id TEXT NOT NULL,
                    farm_id TEXT NOT NULL,
                    activity_type TEXT NOT NULL,
                    details TEXT NOT NULL,
                    recorded_at REAL NOT NULL,
                    actor_id TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    record_hash TEXT NOT NULL
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ledger_batch ON crop_activity_ledger(batch_id, ledger_index);")

    def insert_telemetry(self, data: Dict[str, Any]) -> bool:
        """[v1.1-0] Chèn bản tin telemetry có kiểm soát trùng lặp qua persistent connection."""
        now = time.time()
        try:
            conn = self._get_write_connection()
            cursor = conn.execute(
                """
                INSERT INTO telemetry_tsdb (
                    message_id, device_id, seq_num, timestamp,
                    soil_moisture, temperature, humidity, light_lux, battery_pct,
                    zone, vendor, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO NOTHING;
                """,
                (
                    data["message_id"], data["device_id"], data["seq_num"],
                    data["timestamp"], data["soil_moisture"], data["temperature"],
                    data["humidity"], float(data.get("light_lux", 0.0)),
                    data["battery_pct"], data["zone"],
                    data.get("vendor", "vendor_a"), now
                )
            )
            conn.commit()
            # rowcount > 0: bản tin mới; rowcount == 0: đã tồn tại (dedup thành công)
            return cursor.rowcount > 0
        except Exception as e:
            print(f"[TSDB Error] Failed to insert {data.get('message_id')}: {e}")
            return False

    def insert_batch_telemetry(self, batch_data: List[Dict[str, Any]]) -> int:
        """
        [Kiến trúc v2 - Cải tiến hiệu năng nạp]
        Chèn một lô telemetry theo kỹ thuật Bulk Transaction / Executemany.
        Giảm thiểu số lần context-switch và disk fsync từ O(N) xuống O(1).
        """
        if not batch_data:
            return 0
        now = time.time()
        params = [
            (
                d["message_id"], d["device_id"], d["seq_num"],
                d["timestamp"], d["soil_moisture"], d["temperature"],
                d["humidity"], float(d.get("light_lux", 0.0)),
                d["battery_pct"], d["zone"],
                d.get("vendor", "vendor_a"), now
            )
            for d in batch_data
        ]
        try:
            conn = self._get_write_connection()
            cursor = conn.executemany(
                """
                INSERT INTO telemetry_tsdb (
                    message_id, device_id, seq_num, timestamp,
                    soil_moisture, temperature, humidity, light_lux, battery_pct,
                    zone, vendor, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO NOTHING;
                """,
                params
            )
            conn.commit()
            return cursor.rowcount
        except Exception as e:
            print(f"[TSDB Error] Batch insert failed: {e}")
            return 0

    def insert_alert(self, alert_type: str, severity: str, device_id: str, zone: str, message: str, value: float):
        try:
            conn = self._get_write_connection()
            conn.execute(
                """
                INSERT INTO alerts_log (alert_type, severity, device_id, zone, message, value, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (alert_type, severity, device_id, zone, message, value, time.time())
            )
            conn.commit()
        except Exception as e:
            print(f"[TSDB Error] Failed to log alert: {e}")

    def count_messages(self) -> int:
        with self._get_connection() as conn:
            row = conn.execute("SELECT count(*) as cnt FROM telemetry_tsdb;").fetchone()
            return int(row["cnt"]) if row else 0

    def get_stats_summary(self) -> Dict[str, Any]:
        with self._get_connection() as conn:
            row = conn.execute("""
                SELECT 
                    COUNT(*) as total_count,
                    COUNT(DISTINCT message_id) as distinct_count,
                    COALESCE(MAX(ingested_at), 0.0) as last_ingested_at
                FROM telemetry_tsdb;
            """).fetchone()
            return {
                "total_count": int(row["total_count"]) if row else 0,
                "distinct_count": int(row["distinct_count"]) if row else 0,
                "last_ingested_at": float(row["last_ingested_at"]) if row else 0.0
            }

    def get_recent_readings(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM telemetry_tsdb ORDER BY timestamp DESC LIMIT ?;",
                (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_zone_summary(self) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT zone, 
                       count(DISTINCT device_id) as active_devices,
                       round(avg(soil_moisture), 1) as avg_moisture,
                       round(avg(temperature), 1) as avg_temperature,
                       round(avg(light_lux), 0) as avg_light_lux,
                       round(avg(battery_pct), 1) as avg_battery,
                       min(soil_moisture) as min_moisture,
                       max(temperature) as max_temperature
                FROM telemetry_tsdb
                WHERE timestamp >= ?
                GROUP BY zone;
                """,
                (time.time() - 3600,)  # Trong 1 giờ qua
            ).fetchall()
            return [dict(r) for r in rows]

    def get_seasonal_report(self, days: int = 30) -> List[Dict[str, Any]]:
        """Tổng hợp xu hướng theo ngày & khu vực phục vụ báo cáo mùa vụ."""
        since_ts = time.time() - (max(1, days) * 86400)
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT date(timestamp, 'unixepoch') as day_utc,
                       zone,
                       count(*) as readings_count,
                       round(avg(soil_moisture), 1) as avg_moisture,
                       round(min(soil_moisture), 1) as min_moisture,
                       round(avg(temperature), 1) as avg_temperature,
                       round(max(temperature), 1) as max_temperature,
                       round(avg(light_lux), 0) as avg_light_lux
                FROM telemetry_tsdb
                WHERE timestamp >= ?
                GROUP BY day_utc, zone
                ORDER BY day_utc DESC, zone ASC;
                """,
                (since_ts,),
            ).fetchall()
            return [dict(r) for r in rows]

    @staticmethod
    def _compute_ledger_hash(
        previous_hash: str,
        batch_id: str,
        farm_id: str,
        activity_type: str,
        details_json: str,
        recorded_at: float,
        actor_id: str,
    ) -> str:
        raw = f"{previous_hash}|{batch_id}|{farm_id}|{activity_type}|{details_json}|{recorded_at:.6f}|{actor_id}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def append_ledger_event(
        self,
        batch_id: str,
        farm_id: str,
        activity_type: str,
        details: Dict[str, Any],
        actor_id: str,
        recorded_at: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Ghi nhận sự kiện canh tác vào chuỗi băm bất biến SHA-256 (QAS-06)."""
        ts = recorded_at if recorded_at is not None else time.time()
        details_json = json.dumps(details, sort_keys=True, ensure_ascii=False)
        conn = self._get_write_connection()
        last_row = conn.execute(
            "SELECT record_hash FROM crop_activity_ledger ORDER BY ledger_index DESC LIMIT 1;"
        ).fetchone()
        previous_hash = last_row["record_hash"] if last_row else "0" * 64
        record_hash = self._compute_ledger_hash(
            previous_hash, batch_id, farm_id, activity_type, details_json, ts, actor_id
        )
        cursor = conn.execute(
            """
            INSERT INTO crop_activity_ledger (
                batch_id, farm_id, activity_type, details,
                recorded_at, actor_id, previous_hash, record_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (batch_id, farm_id, activity_type, details_json, ts, actor_id, previous_hash, record_hash),
        )
        conn.commit()
        return {
            "ledger_index": cursor.lastrowid,
            "batch_id": batch_id,
            "farm_id": farm_id,
            "activity_type": activity_type,
            "details": details,
            "recorded_at": ts,
            "actor_id": actor_id,
            "previous_hash": previous_hash,
            "record_hash": record_hash,
        }

    def get_ledger_by_batch(self, batch_id: str) -> List[Dict[str, Any]]:
        """Truy xuất chỉ đọc nhật ký canh tác theo lô hàng cho đơn vị thu mua."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM crop_activity_ledger WHERE batch_id = ? ORDER BY ledger_index ASC;",
                (batch_id,),
            ).fetchall()
            result = []
            for r in rows:
                item = dict(r)
                item["details"] = json.loads(item["details"])
                result.append(item)
            return result

    def verify_ledger_chain(self, batch_id: Optional[str] = None) -> Dict[str, Any]:
        """Kiểm tra toàn vẹn chuỗi băm SHA-256 toàn cục (và lọc kết quả theo batch nếu cần)."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM crop_activity_ledger ORDER BY ledger_index ASC;"
            ).fetchall()

        expected_prev = "0" * 64
        broken_indices: List[int] = []
        checked = 0
        for r in rows:
            recomputed = self._compute_ledger_hash(
                r["previous_hash"],
                r["batch_id"],
                r["farm_id"],
                r["activity_type"],
                r["details"],
                float(r["recorded_at"]),
                r["actor_id"],
            )
            if r["previous_hash"] != expected_prev or r["record_hash"] != recomputed:
                broken_indices.append(int(r["ledger_index"]))
            expected_prev = r["record_hash"]
            if batch_id is None or r["batch_id"] == batch_id:
                checked += 1

        return {
            "valid": len(broken_indices) == 0,
            "checked_records": checked,
            "broken_indices": broken_indices,
            "head_hash": expected_prev,
        }

    def get_recent_alerts(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts_log ORDER BY timestamp DESC LIMIT ?;",
                (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
