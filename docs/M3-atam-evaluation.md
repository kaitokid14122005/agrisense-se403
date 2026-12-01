# M3 — Đánh giá Kiến trúc theo ATAM (Tóm tắt Điều hướng)

> **Lưu ý Tài liệu Nguồn Sự thật Duy nhất:** Báo cáo đánh giá ATAM rút gọn đầy đủ, chi tiết (bao gồm Utility Tree 7 kịch bản `QAS-01`..`QAS-06`, Sensitivity Points, Trade-off Points thật, Risks/Non-Risks, Unverified Assumptions và Benchmark v1 vs v2) được lưu tại [06-atam.md](06-atam.md).

## 1. Cây Tiện ích (Utility Tree — Tóm tắt)
- **Availability (High, High) — QAS-01:** Hoạt động độc lập tại biên (Local Rule Engine) và Store-and-Forward SQLite WAL 0% mất tin trong 24h mất WAN.
- **Scalability (High, High) — QAS-02A:** Chịu tải 5.000 → 50.000 cảm biến (167 → 1.667 msg/s chuẩn) và chống xung Thundering Herd.
- **Performance (High, Medium) — QAS-02B:** Độ trễ lệnh điều khiển van App → Thiết bị biên p99 ≤ 3 giây.
- **Security (High, Medium) — QAS-03:** Xác thực thiết bị, ký lệnh Ed25519 + Nonce + TTL, OTA ký số (0/500 tấn công lọt).
- **Modifiability / Interoperability (Medium, Medium) — QAS-04:** Hỗ trợ ≥ 2 nhà cung cấp (MQTT + HTTP) qua Anti-Corruption Layer với 0 dòng sửa ở core.
- **Alert Timeliness (High, Medium) — QAS-05:** Cảnh báo vượt ngưỡng & mất tín hiệu (45s) tới Zalo ZNS ≤ 60s, phân biệt Gateway LWT offline vs Sensor offline.
- **Traceability (Medium, Medium) — QAS-06:** Nhật ký canh tác bất biến SHA-256 Hash-chain Read-Only cho đơn vị thu mua.

## 2. Điểm Nhạy cảm, Đánh đổi & Rủi ro Trọng tâm
| Quyết định Kiến trúc | Sensitivity Point | Trade-off Point | ADR Liên kết |
| :--- | :--- | :--- | :--- |
| **Store-and-Forward tại Edge Gateway (SQLite WAL)** | `buffer_max_size_mb`, `PRAGMA synchronous`, `replay_batch_size` | Tăng **Availability** tại biên nhưng đánh đổi **Eventual Consistency** và hao mòn bộ nhớ Flash | [ADR-002](../adr/ADR-002-edge-rule-engine-sqlite-wal.md), [ADR-012](../adr/ADR-012-v2-edge-group-commit-flash-wear.md), [ADR-014](../adr/ADR-014-thundering-herd-mitigation.md) |
| **Device Shadow Pattern (`desired` / `reported` / OCC)** | `expected_version`, `command_ttl_seconds` | Tách biệt UX khỏi độ trễ WAN nhưng tăng phức tạp hòa giải xung đột khi reconnect | [ADR-005](../adr/ADR-005-device-shadow-pattern.md) |
| **MQTT Broker + Kafka + TimescaleDB (v2)** | `qos_level`, `kafka_partitions`, `chunk_time_interval` | Chịu tải 50.000 thiết bị & replay lịch sử nhưng tăng chi phí hạ tầng/vận hành | [ADR-001](../adr/ADR-001-mqtt-protocol.md), [ADR-003](../adr/ADR-003-kappa-architecture.md), [ADR-011](../adr/ADR-011-v2-distributed-kafka-ingestion.md), [ADR-013](../adr/ADR-013-v2-emqx-cluster-50k-connections.md) |

- **Risk R1 (Xung đột trạng thái khi offline):** Lệnh `desired` trên Cloud có thể xung đột với `Local Rule Engine` tại biên.
- **Mitigation:** Áp dụng Monotonic Version (`expected_version` OCC), `command_ttl_seconds = 900s` và **Edge Local Safety Override** (`override_reason`) theo [ADR-005](../adr/ADR-005-device-shadow-pattern.md) (đã cài đặt trong `src/device-shadow-svc/shadow_manager.py`).
