"""
SQLite WAL Store-and-Forward Outbox Buffer
- Kích hoạt PRAGMA journal_mode = WAL;
- Chống mất dữ liệu khi mất nguồn điện đột ngột
- Quản lý trạng thái: PENDING, SENT, FAILED
- Dedup bằng message_id, duy trì thứ tự chuỗi seq_num
"""
import os
import sqlite3
import json
import time
from typing import List, Dict, Any, Optional, Tuple

class SQLiteOutboxBuffer:
    def __init__(self, db_path: str = "/data/buffer.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000;")
        if not getattr(self, "_logged_pragma", False):
            self._logged_pragma = True
            sync_val = conn.execute("PRAGMA synchronous;").fetchone()[0]
            jm_val = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            print(f"[Edge Gateway DB PRAGMA] synchronous={sync_val}, journal_mode={jm_val}")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS outbox_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT NOT NULL UNIQUE,
                    device_id TEXT NOT NULL,
                    seq_num INTEGER NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',  -- PENDING, IN_FLIGHT, SENT
                    created_at REAL NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_status_id ON outbox_telemetry(status, id);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_device_seq ON outbox_telemetry(device_id, seq_num);")

            # Bảng nhật ký van tưới cục bộ
            conn.execute("""
                CREATE TABLE IF NOT EXISTS valve_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    valve_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    trigger_source TEXT NOT NULL,  -- LOCAL_RULE_OFFLINE, CLOUD_COMMAND
                    reason TEXT,
                    timestamp REAL NOT NULL
                );
            """)

    def save_telemetry(self, message_id: str, device_id: str, seq_num: int, payload: Dict[str, Any]) -> bool:
        """Ghi nhận bản tin vào buffer. Nếu message_id đã tồn tại -> bỏ qua (dedup)."""
        payload_str = json.dumps(payload, ensure_ascii=False)
        now = time.time()
        try:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO outbox_telemetry (message_id, device_id, seq_num, payload, status, created_at)
                    VALUES (?, ?, ?, ?, 'PENDING', ?)
                    ON CONFLICT(message_id) DO NOTHING;
                    """,
                    (message_id, device_id, seq_num, payload_str, now)
                )
            return True
        except Exception as e:
            print(f"[Buffer Error] Failed to save telemetry {message_id}: {e}")
            return False

    def save_telemetry_batch(self, items: List[Tuple[str, str, int, Dict[str, Any]]]) -> int:
        """Group Commit: Ghi nhận lô bản tin vào buffer bằng executemany trong 1 transaction duy nhất."""
        if not items:
            return 0
        now = time.time()
        records = [
            (msg_id, dev_id, seq, json.dumps(payload, ensure_ascii=False), now)
            for (msg_id, dev_id, seq, payload) in items
        ]
        try:
            with self._get_connection() as conn:
                conn.executemany(
                    """
                    INSERT INTO outbox_telemetry (message_id, device_id, seq_num, payload, status, created_at)
                    VALUES (?, ?, ?, ?, 'PENDING', ?)
                    ON CONFLICT(message_id) DO NOTHING;
                    """,
                    records
                )
            return len(records)
        except Exception as e:
            print(f"[Buffer Error] Failed to save batch: {e}")
            return 0

    def get_pending_batch(self, batch_size: int = 100) -> List[Dict[str, Any]]:
        """Lấy một lô bản tin PENDING theo thứ tự tạo tăng dần."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, message_id, device_id, seq_num, payload, created_at, retry_count
                FROM outbox_telemetry
                WHERE status = 'PENDING'
                ORDER BY id ASC
                LIMIT ?;
                """,
                (batch_size,)
            ).fetchall()

            result = []
            for r in rows:
                item = dict(r)
                try:
                    item["payload"] = json.loads(item["payload"])
                except Exception:
                    pass
                result.append(item)
            return result

    def mark_sent(self, ids: List[int]):
        """Đánh dấu lô bản tin đã gửi thành công lên Cloud."""
        if not ids:
            return
        placeholders = ",".join("?" * len(ids))
        with self._get_connection() as conn:
            conn.execute(
                f"UPDATE outbox_telemetry SET status = 'SENT' WHERE id IN ({placeholders});",
                ids
            )

    def log_valve_action(self, valve_id: str, action: str, source: str, reason: str = ""):
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO valve_history (valve_id, action, trigger_source, reason, timestamp) VALUES (?, ?, ?, ?, ?);",
                (valve_id, action, source, reason, time.time())
            )

    def get_pending_count(self) -> int:
        with self._get_connection() as conn:
            row = conn.execute("SELECT count(*) as cnt FROM outbox_telemetry WHERE status = 'PENDING';").fetchone()
            return int(row["cnt"]) if row else 0

    def get_total_count(self) -> int:
        with self._get_connection() as conn:
            row = conn.execute("SELECT count(*) as cnt FROM outbox_telemetry;").fetchone()
            return int(row["cnt"]) if row else 0

    def get_valve_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT id, valve_id, action, trigger_source, reason, timestamp FROM valve_history ORDER BY id DESC LIMIT ?;",
                (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
