# View 2: Component & Connector View (Runtime)

## 1. Mục đích & Phạm vi của View
- **Đối tượng Stakeholder phục vụ:** Kỹ sư Phát triển Hệ thống (Software Developers), Kỹ sư Tích hợp IoT (IoT Integration Engineers), Quản trị viên Cơ sở dữ liệu (DBA), Chuyên viên Kiểm thử Hiệu năng (Performance QA).
- **Thuộc tính Chất lượng (QAS) trả lời:**
  - **QAS-01 (Availability):** Đường ống Store-and-Forward tại Gateway đệm dữ liệu bền vững đủ **24h** *(mở rộng 72h, chưa kiểm chứng)* khi đứt kết nối mạng.
  - **QAS-02A (Scalability — Ingestion):** Mô hình Stream Processing mở rộng ngang chịu tải chuẩn 167 → 1.667 msg/s với p95 < 500 ms.
  - **QAS-02B (Performance — Command Latency):** Kênh điều khiển van trực tiếp qua MQTT đạt p99 ≤ 3 giây.
  - **QAS-04 (Modifiability / Interoperability):** Các Protocol Adapter (MQTT, HTTP) chuyển đổi dữ liệu đa vendor về Canonical Data Model (CDM).
  - **QAS-05 (Alert Timeliness & Noise Control):** Đường ống Complex Event Processing (CEP) xử lý và bắn cảnh báo sang Zalo ZNS API ≤ 60 giây.

---

## 2. Sơ đồ Thành phần & Kết nối Thời gian chạy (C&C View)

```mermaid
flowchart LR
    %% EDGE ENVIRONMENT
    subgraph EdgeDeviceZone[" 1. Tầng Thiết bị Biên (Field Nodes) "]
        SensorMQTT[" Cảm biến Vendor A<br>(Soil Moisture / Temp)<br><i>Protocol: MQTT Client</i>"]
        SensorHTTP[" Trạm thời tiết Vendor B<br>(Weather Station)<br><i>Protocol: HTTP Client</i>"]
        ValveRelay[" Van điện từ Actuator<br>(Solenoid Valve 24VDC)<br><i>Relay Driver</i>"]
    end

    %% GATEWAY ENVIRONMENT
    subgraph EdgeGatewayZone[" 2. Cổng biên Nông trại: edge-gateway (Raspberry Pi / Industrial IPC) "]
        Collector[" <b>Telemetry Collector</b><br>(MQTT Server / HTTP Webhook Endpoint)"]
        LocalRule[" <b>Local Rule Engine</b><br>(Đóng/mở van cục bộ khi khô hạn)"]
        SQLiteWAL[(" <b>SQLite Buffer</b><br>(WAL Mode, Outbox Table)<br><i>Dung lượng đủ 24h (mở rộng 72h)</i>")]
        Dispatcher[" <b>Sync Dispatcher Worker</b><br>(Jittered Backoff, Rate-limited Batching)"]
        ActuatorDriver[" <b>Actuator Controller</b><br>(Kiểm tra Nonce, TTL & kích hoạt Relay)"]
    end

    %% CLOUD INGESTION & BROKER
    subgraph CloudIngestionBroker[" 3. Tầng Đón nhận & Hàng đợi Sự kiện Đám mây "]
        EMQX[" <b>EMQX Cluster (IoT Broker)</b><br><i>Port 8883 (mTLS) & Port 8081 (HTTP)</i><br>- Xác thực Chứng chỉ Thiết bị X.509<br>- Quản lý Topic MQTT telemetry/shadow"]
        Kafka[" <b>Apache Kafka Cluster</b><br><i>Topic: agrisense.telemetry.v1</i><br>- Partition Key: farm_id<br>- Commit Log bất biến"]
    end

    %% STREAM PROCESSOR & ADAPTERS
    subgraph StreamLayer[" 4. Lớp Xử lý Luồng & Chuẩn hóa: cloud-ingestion "]
        Adapters[" <b>Protocol Adapters (ACL)</b><br>- MQTT Parser<br>- HTTP Webhook Parser"]
        Normalizer[" <b>Canonical Normalizer</b><br>(Ánh xạ về CDM v1 Schema)"]
        CEPEngine[" <b>CEP Rule & Alert Engine</b><br>(Dải trễ Hysteresis, Lọc nhiễu 30m)"]
        TSDBSink[" <b>TimescaleDB Writer</b><br>(Batch Ingestion Worker)"]
    end

    %% DATA STORES & SHADOW
    subgraph StorageAndShadow[" 5. Lưu trữ & Trạng thái Số (Data & Digital Twin) "]
        ShadowSvc[" <b>device-shadow-svc</b><br>- Quản lý desired / reported / delta<br>- Monotonic Version Counter<br>- Ký lệnh điều khiển Ed25519"]
        TimescaleDB[(" <b>TimescaleDB (TSDB)</b><br>- Hypertables partition theo farm_id<br>- Continuous Aggregates 15m/1d<br>- Nén Columnar 90%")]
        PostgresMeta[(" <b>PostgreSQL Relational DB</b><br>- RBAC Permissions, User, Farms<br>- Cryptographic Crop Activity Ledger")]
    end

    %% EXTERNAL NOTIFICATION & UI
    subgraph EgressAndPresentation[" 6. Cảnh báo Ngoại vi & Giao diện Người dùng "]
        AlertSvc[" <b>Alert Dispatcher</b><br>(Token-Bucket Rate Limiter)"]
        ZaloGateway[" <b>Zalo Cloud ZNS API</b><br><i>(Cảnh báo qua Zalo)</i>"]
        FCMGateway[" <b>Firebase Cloud Messaging</b><br><i>(Push Notification)</i>"]
        DashboardUI[" <b>dashboard-ui (Web/Mobile)</b><br>(React SPA / PWA Mobile)"]
    end

    %% CONNECTORS & PROTOCOLS (GHI RÕ GIAO THỨC)
    SensorMQTT -->|"1. LoRaWAN / Zigbee Payload"| Collector
    SensorHTTP -->|"2. HTTP POST REST / Webhook"| Collector
    Collector -->|"3. Gửi sự kiện tức thời"| LocalRule
    Collector -->|"4. SQL INSERT (ACID WAL)"| SQLiteWAL
    LocalRule -->|"5. Kích hoạt khẩn cấp khi mất mạng"| ActuatorDriver
    ActuatorDriver -->|"6. GPIO Signal / Modbus RTU"| ValveRelay

    SQLiteWAL -->|"7. SQL SELECT Pending Batches"| Dispatcher
    Dispatcher -->|"8. MQTT v5.0 over TLS 1.3 (mTLS ECDSA, Port 8883)"| EMQX
    
    EMQX -->|"9. Kafka Producer Protocol (TCP 9092, Partition by farm_id)"| Kafka
    Kafka -->|"10. Kafka Consumer Group (JSON CDM, TCP 9092)"| Adapters
    Adapters -->|"11. Internal Memory Pointer"| Normalizer
    Normalizer -->|"12. Publishes Normalized Stream"| CEPEngine
    Normalizer -->|"13. Stream Batches (500 records)"| TSDBSink
    
    TSDBSink -->|"14. PostgreSQL Wire Protocol / asyncpg (TCP 5432)"| TimescaleDB
    CEPEngine -->|"15. Event Alert Trigger (Kafka Topic: alerts)"| AlertSvc
    AlertSvc -->|"16. HTTPS REST POST (TLS 1.3, Port 443)"| ZaloGateway
    AlertSvc -->|"17. HTTPS REST POST (TLS 1.3, Port 443)"| FCMGateway

    Kafka -->|"18. Telemetry Delta Stream"| ShadowSvc
    ShadowSvc -->|"19. SQL Query/Mutation (TCP 5432)"| PostgresMeta
    ShadowSvc -->|"20. MQTT Delta Topic Publish (Port 8883)"| EMQX
    EMQX -->|"21. MQTT Subscribed Delta (Port 8883)"| Dispatcher
    Dispatcher -->|"22. Ký lệnh hợp lệ -> Chuyển van"| ActuatorDriver

    DashboardUI <-->|"23. HTTPS REST API (JWT Auth, Port 443)"| ShadowSvc
    DashboardUI <-->|"24. WebSocket Secure (WSS, Telemetry Push)"| EMQX
    DashboardUI -->|"25. SQL Read Queries (TimescaleDB Hypertables)"| TimescaleDB
```

---

## 3. Chú giải Sơ đồ & Đặc tả Giao thức Kết nối (Connector Legend)

| Số Connector | Điểm Kết nối | Giao thức & Bảo mật | Bản chất Luồng Dữ liệu (Payload) |
| :---: | :--- | :--- | :--- |
| **1** | Sensor Vendor A → Collector | **LoRaWAN / Zigbee Pro (AES-128)** | Gói tin nhị phân định dạng nhà sản xuất (Raw Sensor Payload). |
| **2** | Sensor Vendor B → Collector | **HTTP POST / JSON Webhook** | Bản tin HTTP REST gửi dữ liệu trạm thời tiết theo chu kỳ. |
| **4** | Collector → SQLite Buffer | **SQLite C-API / Transactional WAL** | Ghi chèn bền vững vào bảng `outbox_telemetry` với trạng thái `PENDING`. |
| **8** | Dispatcher → EMQX Broker | **MQTT v5.0 over TLS 1.3 (Port 8883)** | Xác thực 2 chiều bằng **mTLS (X.509 ECDSA)**, QoS 1 (At-least-once). |
| **9** | EMQX → Apache Kafka | **Kafka Wire Protocol (TCP Port 9092)** | Partition theo `farm_id` để bảo toàn tuyệt đối thứ tự xử lý của từng nông trại. |
| **14** | TSDBSink → TimescaleDB | **PostgreSQL Wire Protocol (asyncpg)** | Bulk Insert theo khối 500 bản ghi vào Hypertable, giảm thiểu overhead kết nối. |
| **16** | AlertSvc → Zalo ZNS API | **HTTPS REST POST (TLS 1.3, Port 443)** | Gọi webhook gửi tin ZNS có cấu trúc kèm mã OTP/Alert token. |
| **20 - 22**| ShadowSvc → Edge Actuator | **MQTT Signed Delta Command** | Chứa `action`, `timestamp`, `nonce`, `ttl_seconds` và chữ ký số Ed25519. |
| **23 - 25**| Dashboard UI → Cloud Backend | **HTTPS REST (Port 443) & WSS** | Xác thực JWT Bearer Token, tải biểu đồ phân tích và điều khiển van. |

---

## 4. Tóm tắt Biện luận Kiến trúc cho View này
1. **Phân tách trách nhiệm Ingestion vs. Stream Processing:** Việc đặt **EMQX** làm tầng đón nhận MQTT bên ngoài và chuyển tiếp vào **Apache Kafka** bên trong giúp cô lập hoàn toàn tải kết nối socket của hàng chục nghìn cảm biến khỏi logic xử lý nghiệp vụ, đảm bảo hệ thống đạt độ trễ p95 < 500 ms theo **QAS-02A**.
2. **Phi tập trung hóa điều khiển (Edge Autonomy):** Luồng điều khiển cục bộ (Collector → Local Rule Engine → Actuator Driver → Valve Relay) vận hành hoàn toàn trong bộ nhớ nội bộ của Gateway, đạt thời gian phản hồi < 2 giây mà không đi qua bất kỳ kết nối mạng ngoài nào (**QAS-01**).
