# View 3: Module/Decomposition View (Phân rã Gói Mã nguồn & Phân tầng Prototype)

## 1. Mục đích & Phạm vi của View
- **Đối tượng Stakeholder phục vụ:** Đội ngũ Phát triển Phần mềm (Developers), Trưởng nhóm Kỹ thuật (Technical Leads), Chuyên viên Kiểm thử (QA Engineers), Đội ngũ Bảo trì & Nâng cấp (Maintenance Engineers).
- **Thuộc tính Chất lượng (QAS) trả lời:**
  - **QAS-04 (Modifiability):** Mã nguồn được phân tách module hóa độc lập, dễ dàng thay thế hoặc bổ sung Adapter mới mà không ảnh hưởng tới các gói lõi khác.
  - **QAS-01 (Resilience):** Module `edge-gateway` phân tách rạch ròi giữa tầng nhận tin, tầng ra quyết định cục bộ và tầng đệm bền vững SQLite.
  - **QAS-03 (Security):** Tách riêng module mật mã (Crypto & Auth) kiểm soát chữ ký số Ed25519 và xác minh anti-replay.

---

## 2. Sơ đồ Cấu trúc Phân rã Module Mã nguồn (Mermaid Decomposition Diagram)

Sơ đồ ánh xạ trực tiếp **1-1** với cấu trúc thư mục và tệp mã nguồn thực tế trong `src/`, `tests/` và `scripts/` của dự án:

```mermaid
flowchart TD
    subgraph RepoRoot[" Thư mục Gốc Dự án: agrisense-se403/ "]

        %% MODULE 1: SENSOR SIMULATOR
        subgraph ModSensorSim[" 1. src/sensor-simulator/ (Bộ Giả lập Cảm biến) "]
            SimMain["main.py (MQTT 950 + HTTP 50 sensors + Stats HTTP :5002)"]
        end

        %% MODULE 2: EDGE GATEWAY
        subgraph ModEdgeGateway[" 2. src/edge-gateway/ (Cổng biên Thông minh) "]
            EdgeMain["main.py (MQTT Edge/Cloud, HTTP Webhook :5001, Sync Dispatcher)"]

            subgraph EdgeRulePkg[" rule_engine/ "]
                ThresholdEvaluator["evaluator.py (Hysteresis 40%-50%, 600s, Cooldown 60s)"]
            end

            subgraph EdgeStoragePkg[" storage/ "]
                SQLiteOutbox["sqlite_outbox.py (SQLite WAL Outbox + Group Commit + Valve Log)"]
            end

            subgraph EdgeActuatorPkg[" actuator/ "]
                CommandValidator["command_validator.py (Verify Ed25519, Nonce & TTL)"]
            end

            subgraph EdgeOTAPkg[" ota/ "]
                OTAVerifier["ota_verifier.py (Verify SHA-256 + Ed25519 Firmware)"]
            end
        end

        %% MODULE 3: CLOUD INGESTION
        subgraph ModCloudIngestion[" 3. src/cloud-ingestion/ (Đón nhận & Xử lý Luồng) "]
            IngestMain["main.py (FastAPI :8081, MQTT Subscriber, Heartbeat Monitor, WebSocket)"]

            subgraph IngestAdaptersPkg[" adapters/ (Anti-Corruption Layer) "]
                ACLNormalizer["acl_normalizer.py (Chuẩn hóa Vendor A/B -> CDM v1)"]
                VendorCAdapter["vendor_c_adapter.py (Mở rộng LoRaWAN Vendor C)"]
            end

            subgraph IngestAlertPkg[" alert_engine/ "]
                CEPEngineCore["cep_detector.py (CEP Ngưỡng, Missed-Heartbeat 45s, LWT & ZNS/FCM)"]
            end

            subgraph IngestTSDBPkg[" tsdb/ "]
                TSDBStorage["tsdb_storage.py (Idempotent TSDB, Seasonal Report, Hash-Chain Ledger)"]
            end
        end

        %% MODULE 4: DEVICE SHADOW SERVICE
        subgraph ModDeviceShadow[" 4. src/device-shadow-svc/ (Dịch vụ Trạng thái Số) "]
            ShadowMain["main.py (FastAPI :8082 + MQTT Shadow Sync)"]
            ShadowMgr["shadow_manager.py (Desired/Reported/Delta, OCC, Safety Override, Registry)"]

            subgraph ShadowSecurityPkg[" security/ "]
                Ed25519Signer["signer.py (Ký số lệnh Ed25519 + Nonce + TTL)"]
            end

            subgraph ShadowOTAPkg[" ota_server/ "]
                OTASigner["ota_signer.py (Ký số gói Firmware OTA Ed25519)"]
            end
        end

        %% MODULE 5: DASHBOARD UI
        subgraph ModDashboardUI[" 5. src/dashboard-ui/ (Giao diện Giám sát) "]
            UIIndex["index.html (Realtime Zones, Light/Moisture/Temp/Battery, Valve Control, Alerts)"]
        end

        %% MODULE 6: TESTS & DEMO SCRIPTS
        subgraph ModTests[" 6. tests/ & scripts/ (Kiểm thử & Benchmark) "]
            UnitSuite["tests/test_*.py (Rule Engine, Dedup, Security, Vendor C, CEP/Heartbeat, Shadow/Ledger)"]
            QABench["tests/qa/run_all_qa.py (qa_availability, qa_performance, qa_scalability, qa_security, v2_bench)"]
            DemoScripts["scripts/demo_offline.py & demo_docker_offline_live.py (Demo ngắt mạng 5 phút)"]
        end
    end

    %% DEPENDENCY RELATIONS BETWEEN PACKAGES
    SimMain -->|"MQTT/HTTP"| EdgeMain
    EdgeMain --> EdgeRulePkg
    EdgeMain --> EdgeStoragePkg
    EdgeMain --> EdgeActuatorPkg
    EdgeMain --> EdgeOTAPkg

    EdgeMain -->|"MQTT QoS 1 + LWT"| IngestMain
    IngestMain --> IngestAdaptersPkg
    IngestMain --> IngestAlertPkg
    IngestMain --> IngestTSDBPkg

    ShadowMain --> ShadowMgr
    ShadowMain --> ShadowSecurityPkg
    ShadowMain --> ShadowOTAPkg
    ShadowMain -->|"Signed Command (MQTT)"| EdgeMain
    EdgeMain -->|"Reported / Override (MQTT)"| ShadowMain

    UIIndex -->|"REST / WS"| IngestMain
    UIIndex -->|"REST Command"| ShadowMain
```

---

## 3. Chú giải Sơ đồ & Trách nhiệm Từng Gói (Layer Responsibilities)

| Gói Mã nguồn (Package) | Lớp Kiến trúc (Architectural Layer) | Trách nhiệm Cụ thể |
| :--- | :--- | :--- |
| `src/sensor-simulator/main.py` | **Simulated Physical Layer** | Giả lập ≥ 1.000 cảm biến (950 MQTT + 50 HTTP) phát dữ liệu định kỳ 30s (độ ẩm, nhiệt độ, ánh sáng `light_lux`, pin). |
| `src/edge-gateway/main.py` | **Edge Orchestrator & Egress** | Tiếp nhận MQTT/HTTP tại biên, chạy Group Commit outbox, đồng bộ Store-and-Forward (ADR-014), phát MQTT LWT. |
| `src/edge-gateway/rule_engine/evaluator.py` | **Edge Autonomy Layer** | Thực thi logic tưới tự trị (< 40% mở 10 phút, Hysteresis 40%–50%, Cooldown 60s). |
| `src/edge-gateway/storage/sqlite_outbox.py` | **Edge Persistence Layer** | Quản lý SQLite WAL Outbox (`outbox_telemetry`) và nhật ký van (`valve_history`). |
| `src/edge-gateway/actuator/command_validator.py` | **Edge Actuator Security** | Xác thực chữ ký số Ed25519, đối soát Nonce 15 phút, Timestamp ±300s và TTL lệnh. |
| `src/edge-gateway/ota/ota_verifier.py` | **Edge Firmware Security** | Xác minh SHA-256 và chữ ký số Ed25519 cho gói cập nhật OTA. |
| `src/cloud-ingestion/adapters/` | **Anti-Corruption Layer (ACL)** | Chuẩn hóa payload dị biệt từ Vendor A, B, C về Canonical Data Model (CDM v1). |
| `src/cloud-ingestion/alert_engine/cep_detector.py` | **Stream Alert & CEP Layer** | Phát hiện vượt ngưỡng, theo dõi missed-heartbeat (45s), phân biệt Gateway LWT offline, và điều phối ZNS/FCM có giới hạn hạn ngạch. |
| `src/cloud-ingestion/tsdb/tsdb_storage.py` | **TSDB, Analytics & Ledger** | Lưu chuỗi thời gian idempotent, tổng hợp báo cáo mùa vụ, và lưu sổ cái canh tác SHA-256 hash-chain. |
| `src/device-shadow-svc/shadow_manager.py` | **Digital Twin & Registry Core** | Duy trì `desired`/`reported`/`delta`, OCC `expected_version`, Edge Safety Override và đăng ký thiết bị. |
| `src/device-shadow-svc/security/` & `ota_server/` | **Cloud Cryptography Layer** | Ký số lệnh điều khiển van và gói firmware OTA bằng Ed25519 Private Key. |
| `src/dashboard-ui/index.html` | **Presentation Layer** | Hiển thị chỉ số vùng trồng, danh sách cảnh báo và nút điều khiển van thủ công. |

---

## 4. Tóm tắt Biện luận Kiến trúc cho View này
1. **Khả năng Bảo trì & Tiến hóa (Modifiability - QAS-04):** Khi tích hợp một loại cảm biến mới (Vendor C), kỹ sư chỉ cần tạo tệp `src/cloud-ingestion/adapters/vendor_c_adapter.py` và đăng ký 4 dòng trong `acl_normalizer.py`; lõi `tsdb_storage.py`, `cep_detector.py` và `shadow_manager.py` không cần sửa đổi.
2. **Khả năng Kiểm thử Độc lập (Testability):** Bộ unit tests `tests/test_*.py` kiểm chứng cô lập từng module (Rule Engine, TSDB Dedup/Hash-chain, Ed25519 Crypto, Vendor C ACL, CEP/Missed-Heartbeat, Shadow OCC), còn `tests/qa/run_all_qa.py` và `scripts/demo_offline.py` kiểm chứng các chỉ số QA tổng hợp.
