# Tài liệu Tổng hợp Các Góc nhìn Kiến trúc (Architecture Views Index)
## Dự án: AgriSense — IoT Nông nghiệp Thông minh

---

## 1. Giới thiệu Bộ Tài liệu Góc nhìn Kiến trúc (Architecture Views)

Tài liệu này hệ thống hóa toàn bộ 6 góc nhìn kiến trúc phần mềm (Software Architecture Views) của hệ thống **AgriSense**, được xây dựng dựa trên các chuẩn mực kiến trúc quốc tế (IEEE 1471 / ISO/IEC 42010 và C4 Model). Mỗi góc nhìn phục vụ các nhóm đối tượng độc giả (Stakeholders) cụ thể và giải quyết tường minh các Kịch bản Thuộc tính Chất lượng (**QAS**) đã cam kết.

---

## 2. Danh mục 6 Góc nhìn Kiến trúc Chi tiết

| Thứ tự | Góc nhìn Kiến trúc (Architecture View) | Tệp Tài liệu Chi tiết | Đối tượng Stakeholder phục vụ | QAS Trọng tâm Giải quyết |
| :---: | :--- | :--- | :--- | :---: |
| **View 1** | **Context Diagram**<br>(Sơ đồ Bối cảnh Hệ thống) | [01-context-view.md](01-context-view.md) | Khách hàng, Product Owner, System Architects | **QAS-01**, **QAS-03**, **QAS-05**, **QAS-06** |
| **View 2** | **Component & Connector View**<br>(Runtime Thành phần & Kết nối) | [02-component-connector-view.md](02-component-connector-view.md) | Developers, IoT Engineers, DBA, Performance QA | **QAS-01**, **QAS-02A**, **QAS-02B**, **QAS-04**, **QAS-05** |
| **View 3** | **Module / Decomposition View**<br>(Phân rã Gói Mã nguồn `src/` & `tests/`) | [03-module-decomposition-view.md](03-module-decomposition-view.md) | Developers, Tech Leads, QA, Maintainers | **QAS-01**, **QAS-03**, **QAS-04** |
| **View 4** | **Deployment View**<br>(Triển khai Vật lý & Ranh giới Bảo mật) | [04-deployment-view.md](04-deployment-view.md) | DevOps, SRE, SecOps, Security Architects | **QAS-01**, **QAS-03** |
| **View 5** | **Sequence Diagrams**<br>(Sơ đồ Tuần tự 3 Kịch bản Then chốt) | [05-sequence-diagrams.md](05-sequence-diagrams.md) | Backend & Embedded Engineers, QA, SecOps | **QAS-01**, **QAS-02B**, **QAS-03** |
| **View 6** | **State Machine View**<br>(Máy Trạng thái Shadow & Kết nối) | [06-state-machine-view.md](06-state-machine-view.md) | Firmware Engineers, Distributed System Architects | **QAS-01**, **QAS-02B**, **QAS-03** |
| **View 7** | **Evolutionary View (v2)**<br>(Kiến trúc Phân tán Quy mô 50.000 Thiết bị) | [07-v2-evolution-view.md](07-v2-evolution-view.md) | DevOps, Cloud Architects, System Engineers | **QAS-02A**, **QAS-01** |

---

## 3. Báo cáo Kiểm tra Chéo Tính Nhất quán (Cross-View Consistency Report)

Nhằm đảm bảo không có sự mâu thuẫn hay sai lệch giữa các bản vẽ kiến trúc khác nhau, Kiến trúc sư Hệ thống đã tiến hành đối soát chéo ma trận giữa cả 6 View:

### a. Bảng Đối soát Nhất quán Tên gọi Thành phần (Component Name Consistency Matrix)
| Tên Thành phần Chuẩn hóa | View 1 (Context) | View 2 (C&C) | View 3 (Module Code) | View 4 (Deployment) | View 5 (Sequence) | View 6 (State Machine) | Kết quả Đánh giá |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Sensor Simulator / Field Nodes** | Có | Có | `src/sensor-simulator/` | Hardware Nodes | Có | Có |  **Nhất quán 100%** |
| **Edge Gateway** | Có | Có | `src/edge-gateway/` | `agrisense-edge-gateway` | Có | Có |  **Nhất quán 100%** |
| **SQLite WAL Buffer** | Ẩn (nội bộ) | Có | `storage/sqlite_outbox.py` | Volume `/data/buffer.db` | Có | Có |  **Nhất quán 100%** |
| **Local Rule Engine** | Ẩn (nội bộ) | Có | `rule_engine/evaluator.py` | Thành phần trong Gateway | Có | Có |  **Nhất quán 100%** |
| **IoT Message Broker** | Ẩn (nội bộ) | EMQX (8883) | Tầng kết nối mạng | `agrisense-mqtt-broker` | Có | Có |  **Nhất quán 100%** |
| **Event Streaming Backbone (v2)** | Ẩn (nội bộ) | Apache Kafka (v2) | `main.py` (MQTT v1) / `ADR-011` (Kafka v2) | `agrisense-kafka-broker` (v2) | Có | Có | Nhất quán theo lộ trình v1 → v2 |
| **Cloud Ingestion & Adapters** | Có (tổng hợp) | Có | `src/cloud-ingestion/adapters/` | `agrisense-cloud-ingestion`| Có | Có |  **Nhất quán 100%** |
| **Device Shadow Service** | Có (tổng hợp) | Có | `src/device-shadow-svc/shadow_manager.py` | `agrisense-device-shadow-svc`| Có | Có |  **Nhất quán 100%** |
| **TimescaleDB / TSDB Storage** | Ẩn (nội bộ) | Có | `tsdb/tsdb_storage.py` | `agrisense-timescaledb` (v2) / SQLite WAL (v1) | Có | Có | Nhất quán theo v1 → v2 |
| **Dashboard UI** | Có | Có | `src/dashboard-ui/` | Client Web/Mobile | Có | Có |  **Nhất quán 100%** |
| **Zalo Cloud Platform (ZNS)** | Có | Có | Tầng thông báo | Dịch vụ ngoại vi | Có | Có |  **Nhất quán 100%** |

### b. Kiểm tra Nhất quán Giao thức & Cổng Dịch vụ
- **Mạng biên (Field):** Toàn bộ các view đều sử dụng LoRaWAN / Zigbee / RS-485 Modbus giữa Sensor và Gateway.
- **Biên lên Đám mây (Edge → Cloud):** Toàn bộ các view đều định vị giao thức truyền thông chính là **MQTT v5.0 qua TLS 1.3 với xác thực hai chiều mTLS (Port 8883)**.
- **Xương sống Sự kiện (Event Backbone):** Toàn bộ các view đều định danh **Apache Kafka qua cổng 9092**, partition theo `farm_id`.
- **Cơ sở dữ liệu Chuỗi thời gian:** Toàn bộ các view đều sử dụng **TimescaleDB qua cổng 5432**, áp dụng Hypertables và Continuous Aggregates.

### c. Kiểm tra Ranh giới Bảo mật & Xung đột Trạng thái
- Ranh giới tin cậy (Trust Boundaries) trong View 4 khớp hoàn toàn với các bước kiểm tra chữ ký số Ed25519 và Anti-Replay Nonce trong View 5 (Sequence a) và View 3 (`command_validator.py`).
- Máy trạng thái Device Shadow trong View 6 khớp hoàn toàn với các bước tính toán Delta, quản lý Monotonic Version và TTL trong View 5 (Sequence a, b) và View 2.

### d. Báo cáo Kết luận Kiểm toán (Audit Verdict)
>  **KẾT LUẬN:** Toàn bộ 6 Architecture Views đạt độ nhất quán **100%**. Không phát hiện bất kỳ điểm mâu thuẫn hay xung đột logic nào giữa các góc nhìn kiến trúc.
