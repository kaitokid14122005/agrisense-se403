# Danh mục Quyết định Kiến trúc Phần mềm (Architectural Decision Records - ADR)
## Dự án: AgriSense — IoT Nông nghiệp Thông minh

---

## 1. Giới thiệu & Định dạng Tài liệu
Toàn bộ các quyết định kiến trúc trong dự án AgriSense được biên soạn theo chuẩn quốc tế **MADR v3.0 (Markdown Architectural Decision Records)**. Mỗi ADR phản ánh một quyết định kỹ thuật then chốt, trình bày đầy đủ: Bối cảnh, Yếu tố Thúc đẩy (Decision Drivers), Các Phương án Xem xét, Quyết định Cuối cùng kèm Hệ quả & Đánh đổi, và **bắt buộc liên kết trực tiếp với các Kịch bản Thuộc tính Chất lượng (QAS)**.

---

## 2. Bảng Tra cứu ADR Toàn diện & Ánh xạ QAS

| Mã ADR | Tiêu đề Quyết định Kiến trúc (MADR) | Trạng thái | Thuộc tính Chất lượng (QAS) Giải quyết | Thành phần Chịu tác động |
| :---: | :--- | :---: | :--- | :--- |
| **[ADR-001](ADR-001-mqtt-protocol.md)** | **Sử dụng MQTT v5.0 làm Giao thức Truyền thông IoT Chính** | `Superseded (v1 broker) by ADR-013` | **QAS-02A** (Scalability)<br>**QAS-02B** (Command Latency)<br>**QAS-04** (Interoperability) | `edge-gateway`, `emqx-broker`, Sensor Nodes |
| **[ADR-002](ADR-002-edge-rule-engine-sqlite-wal.md)** | **Triển khai Local Rule Engine và SQLite WAL Outbox Buffer tại Edge Gateway** | `Superseded (v1 unbatched write) by ADR-012` | **QAS-01** (Availability / Resilience)<br>**QAS-02A** (Scalability) | `edge-gateway` (`rule_engine`, `storage`) |
| **[ADR-003](ADR-003-kappa-architecture.md)** | **Lựa chọn Kiến trúc Xử lý Luồng Kappa thay vì Lambda** | `Superseded (v1 single-node) by ADR-011` | **QAS-02A** (Scalability)<br>**QAS-05** (Alert Timeliness) | `cloud-ingestion`, `kafka-cluster` |
| **[ADR-004](ADR-004-timescaledb-selection.md)** | **Chọn TimescaleDB làm Cơ sở Dữ liệu Chuỗi thời gian (TSDB)** | `Accepted` | **QAS-02A** (Scalability)<br>**QAS-06** (Traceability) | `timescale-db`, `dashboard-ui` |
| **[ADR-005](ADR-005-device-shadow-pattern.md)** | **Quản lý Trạng thái Thiết bị bằng Mẫu Device Shadow (Desired/Reported/TTL)** | `Amended` | **QAS-01** (Availability / Resilience)<br>**QAS-02B** (Command Latency)<br>**QAS-03** (Security & Trust) | `device-shadow-svc`, `edge-gateway` |
| **[ADR-006](ADR-006-command-signing-anti-replay.md)** | **Bảo mật Lệnh Điều khiển Van bằng Ký số và Chống Tấn công Phát lại** | `Accepted` | **QAS-03** (Security & Trust)<br>**QAS-02B** (Command Latency) | `device-shadow-svc`, `edge-gateway` |
| **[ADR-007](ADR-007-secure-ota-ed25519.md)** | **Cập nhật Phần mềm Từ xa An toàn (Secure OTA via Ed25519 & Dual A/B)** | `Accepted` | **QAS-03** (Security & Trust)<br>**QAS-01** (Availability / Resilience) | `edge-gateway` (Bootloader), `ota-manager` |
| **[ADR-008](ADR-008-multi-vendor-adapter-acl.md)** | **Tích hợp Đa Nhà cung cấp qua Anti-Corruption Layer (ACL) và CDM v1** | `Accepted` | **QAS-04** (Modifiability / Interoperability) | `cloud-ingestion` (`adapters`, `normalizer`) |
| **[ADR-009](ADR-009-realtime-alert-pipeline-zalo.md)** | **Xây dựng Đường ống Cảnh báo Đa kênh Thời gian thực (Zalo ZNS & FCM)** | `Accepted` | **QAS-05** (Alert Timeliness & Noise Control)<br>**QAS-01** (Availability) | `alert-service`, `zalo-connector` |
| **[ADR-010](ADR-010-immutable-traceability-hashchain.md)** | **Sổ cái Canh tác Bất biến bằng Cryptographic Hash Chain cho Traceability** | `Accepted` | **QAS-06** (Data Integrity & Traceability)<br>**QAS-03** (Security & Trust) | `crop-ledger-db`, `qr-portal` |
| **[ADR-011](ADR-011-v2-distributed-kafka-ingestion.md)** | **[v2] Ingestion Phân tán qua Apache Kafka 16 Partitions & TSDB Bulk Batching** | `Approved (v2)` | **QAS-02A** (Scalability — Ingestion) | `kafka-cluster`, `tsdb-ingestion-workers` |
| **[ADR-012](ADR-012-v2-edge-group-commit-flash-wear.md)** | **[v2] Group Commit & In-Memory WAL Ring Buffer Giảm Mòn Flash tại Gateway** | `Approved (v2)` | **QAS-01** (Availability), **QAS-02A** (Scalability) | `edge-gateway` (`sqlite_outbox`, RAM Ring) |
| **[ADR-013](ADR-013-v2-emqx-cluster-50k-connections.md)** | **[v2] Cụm EMQX Distributed Cluster Chịu Tải 50.000 Kết Nối MQTT TCP** | `Approved (v2)` | **QAS-02A** (Scalability), **QAS-01** (Availability) | `emqx-cluster`, Load Balancer |
| **[ADR-014](ADR-014-thundering-herd-mitigation.md)** | **Kiểm soát Thundering Herd bằng Exponential Backoff with Full Jitter & Batching** | `Accepted` | **QAS-02A** (Scalability — Ingestion), **QAS-01** (Availability) | `edge-gateway` (`sync_worker`), `emqx-broker` |

---

## 3. Quy tắc Biên tập & Quản lý Thay đổi (ADR Lifecycle)
1. **Tính Bất biến của ADR đã Duyệt:** Một ADR đã ở trạng thái `Accepted` sẽ không bị sửa đổi nội dung cốt lõi. Nếu có quyết định kỹ thuật mới thay thế, một ADR mới sẽ được tạo ra với trạng thái `Accepted` và ADR cũ sẽ chuyển sang trạng thái `Superseded by ADR-xxx`.
2. **Quy tắc Gắn kết QAS:** Mọi ADR đề xuất mới đều phải chỉ ra ít nhất một Kịch bản Thuộc tính Chất lượng làm căn cứ đánh giá kỹ thuật.
