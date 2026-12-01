# M5 — Tài liệu Kiến trúc Phần mềm Hoàn chỉnh (Final Software Architecture Document - SAD)

> **Hệ thống:** AgriSense — Nền tảng IoT Giám sát và Tưới tiêu Thông minh (Đề tài 5, SE-403)  
> **Bối cảnh:** Hợp tác xã nông nghiệp Quảng Nam (~300 nông hộ rau, dưa lưới nhà màng; ~5.000 thiết bị, lộ trình mở rộng 50.000 thiết bị; kết nối 3G/4G chập chờn).  
> **Bộ tài liệu chi tiết:**
> - **M1 (Architectural Drivers & 7 QAS):** [M1-architectural-drivers.md](M1-architectural-drivers.md)
> - **M2 (Design Rationale & Biện luận 7 Thách thức):** [02-design-rationale.md](02-design-rationale.md)
> - **M3 (ATAM Rút gọn & Cải tiến v2):** [06-atam.md](06-atam.md)
> - **Architecture Views (7 Views):** [03-views/README.md](03-views/README.md)
> - **Kiểm chứng QA & Đối chiếu Sai lệch:** [05-qa-results.md](05-qa-results.md), [known-discrepancies.md](known-discrepancies.md)

---

## 1. Tổng quan Kiến trúc (Architecture Overview)
AgriSense áp dụng mô hình **Hybrid Edge-Gateway-Cloud IoT Architecture** kết hợp **Kappa Stream Processing**, phân tách rõ trách nhiệm giữa tầng Biên (`edge-gateway`) và tầng Đám mây (`cloud-ingestion`, `device-shadow-svc`, `dashboard-ui`), tách rời đường truyền dữ liệu cảm biến (Data Path) và đường truyền lệnh điều khiển van ký số (Control Path).

---

## 2. Ánh xạ 1-1 giữa C4 Container View và Mã nguồn (`src/`)

| Container (C4 Level 2) | Thư mục mã nguồn (`src/`) | Công nghệ thực thi (Prototype v1) | Trách nhiệm cốt lõi |
| :--- | :--- | :--- | :--- |
| **Sensor Simulator** | `src/sensor-simulator/` | Python + `paho-mqtt` + `requests` + `http.server` | Giả lập ≥ 1.000 cảm biến (950 MQTT Vendor A + 50 HTTP Vendor B) đo độ ẩm đất, nhiệt độ, độ ẩm không khí, ánh sáng (`light_lux`), pin mỗi 30s (± Jitter). |
| **Edge Gateway** | `src/edge-gateway/` | Python + FastAPI + `paho-mqtt` + SQLite WAL | Local Rule Engine tự trị (< 40% mở 10p, hysteresis 40%–50%, cooldown 60s), SQLite WAL Outbox Store-and-Forward (Group Commit), xác thực lệnh Ed25519 + Nonce + TTL, xác minh OTA, MQTT LWT. |
| **Cloud Ingestion** | `src/cloud-ingestion/` | Python + FastAPI + Eclipse Mosquitto 2 + SQLite WAL (mô phỏng TSDB) | ACL chuẩn hóa đa vendor (`adapters/`), TSDB Idempotent + Seasonal Report + Hash-chain Ledger (`tsdb/`), CEP cảnh báo vượt ngưỡng + missed-heartbeat 45s + chống bão Gateway LWT + Token-Bucket ZNS/FCM (`alert_engine/`). |
| **Device Shadow Service** | `src/device-shadow-svc/` | Python + FastAPI + `paho-mqtt` + `cryptography` (Ed25519) | Quản lý `desired`/`reported`/`delta`, OCC `expected_version`, Edge Safety Override (`shadow_manager.py`), ký lệnh Ed25519 (`security/`), ký OTA (`ota_server/`), đăng ký thiết bị mới. |
| **Dashboard UI** | `src/dashboard-ui/` | Nginx + Vanilla HTML/CSS/JS + REST/Fetch | Giám sát chỉ số theo khu vực (độ ẩm, nhiệt độ, ánh sáng, pin), xem luồng cảnh báo và điều khiển van thủ công qua Shadow API. |

---

## 3. Danh mục Quyết định Kiến trúc (14 ADRs chuẩn MADR)
- [ADR-001: Sử dụng MQTT v5.0 làm Giao thức Truyền thông IoT Chính](../adr/ADR-001-mqtt-protocol.md) *(`Superseded v1 broker by ADR-013`)*
- [ADR-002: Triển khai Local Rule Engine và SQLite WAL Outbox Buffer tại Edge Gateway](../adr/ADR-002-edge-rule-engine-sqlite-wal.md) *(`Superseded v1 unbatched write by ADR-012`)*
- [ADR-003: Lựa chọn Kiến trúc Xử lý Luồng Kappa thay vì Lambda](../adr/ADR-003-kappa-architecture.md) *(`Superseded v1 single-node by ADR-011`)*
- [ADR-004: Chọn TimescaleDB làm Cơ sở Dữ liệu Chuỗi thời gian (TSDB)](../adr/ADR-004-timescaledb-selection.md)
- [ADR-005: Quản lý Trạng thái Thiết bị bằng Mẫu Device Shadow](../adr/ADR-005-device-shadow-pattern.md)
- [ADR-006: Bảo mật Lệnh Điều khiển Van bằng Ký số và Chống Tấn công Phát lại](../adr/ADR-006-command-signing-anti-replay.md)
- [ADR-007: Cập nhật Phần mềm Từ xa An toàn (Secure OTA via Ed25519 & Dual A/B Partition)](../adr/ADR-007-secure-ota-ed25519.md)
- [ADR-008: Tích hợp Đa Nhà cung cấp qua Anti-Corruption Layer (ACL) và Canonical Data Model (CDM)](../adr/ADR-008-multi-vendor-adapter-acl.md)
- [ADR-009: Xây dựng Đường ống Cảnh báo Đa kênh Thời gian thực (Zalo ZNS & FCM)](../adr/ADR-009-realtime-alert-pipeline-zalo.md)
- [ADR-010: Sổ cái Canh tác Bất biến bằng Cryptographic Hash Chain cho Traceability](../adr/ADR-010-immutable-traceability-hashchain.md)
- [ADR-011: [v2] Kiến trúc Ingestion Phân Tán qua Apache Kafka & TimescaleDB Bulk Batch Ingestion](../adr/ADR-011-v2-distributed-kafka-ingestion.md)
- [ADR-012: [v2] Cơ Chế Group Commit & In-Memory WAL Ring Buffer Giảm Hao Mòn Flash Tại Edge Gateway](../adr/ADR-012-v2-edge-group-commit-flash-wear.md)
- [ADR-013: [v2] Triển Khai Cụm EMQX Distributed Cluster Chịu Tải 50.000 Kết Nối Đồng Thời](../adr/ADR-013-v2-emqx-cluster-50k-connections.md)
- [ADR-014: Chiến lược Kiểm soát Thundering Herd bằng Exponential Backoff with Full Jitter và Rate-Limited Batching](../adr/ADR-014-thundering-herd-mitigation.md)

---

## 4. Tóm tắt Kiểm chứng Thực nghiệm & Giới hạn Prototype v1
- **Unit Tests (`python -m unittest discover -s tests -p "test_*.py" -v`):** Bao gồm Rule Engine, Dedup/Ordering, Vendor C Pipeline, CEP Suppression/Missed-Heartbeat/ZNS Quota, Shadow OCC/Override, Light Sensor, Traceability Hash-Chain, và Ed25519 Security & Crypto (`cryptography`).
- **QA Benchmark Suite (`python tests/qa/run_all_qa.py`):** Đo tự động QAS-01 (0% mất tin khi ngắt mạng + Local Rule tự chạy), QAS-02B (in-process p99 = 3,24 ms), QAS-02A (1K–10K SQLite WAL + v2 batch `insert_batch_telemetry` đạt 28.872,6 msg/s), QAS-03 (500/500 vector tấn công bị từ chối).
- **Demo Offline Resilience:** `scripts/demo_offline.py` (in-process) và `scripts/demo_docker_offline_live.py` (ngắt `agrisense-cloud-net` trên Docker 300 giây).
- **Giới hạn minh bạch của Prototype v1:** TSDB sử dụng SQLite WAL cục bộ mô phỏng TimescaleDB; Broker v1 dùng Mosquitto đơn node; tích hợp Zalo ZNS / FCM dừng ở bộ điều phối mô phỏng `NotificationDispatcher` (chưa gọi API bên thứ ba); quy trình đo Docker E2E chính thức xem tại [TODO-e2e.md](../TODO-e2e.md).
