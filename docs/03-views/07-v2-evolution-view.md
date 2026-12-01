# View 07: Sơ Đồ Kiến Trúc Phân Tán Tiến Hóa AgriSense v2 (Evolutionary View)

> **Mục đích:** Mô tả kiến trúc phân tán quy mô lớn của AgriSense v2 nhằm giải quyết bài toán tải đỉnh 50.000 thiết bị cảm biến và khắc phục triệt để các điểm nghẽn vật lý phát hiện trong đánh giá ATAM và thực nghiệm Giai đoạn 5.  
> **Stakeholders phục vụ:** DevOps Engineers, Cloud Infrastructure Architects, Kỹ sư Hệ thống Nhúng.  
> **Thuộc tính chất lượng (QAS) giải quyết:** **QAS-02A** (Scalability — Ingestion), **QAS-01** (Availability / Resilience).  
> **ADR tham chiếu:** [ADR-011](../../adr/ADR-011-v2-distributed-kafka-ingestion.md), [ADR-012](../../adr/ADR-012-v2-edge-group-commit-flash-wear.md), [ADR-013](../../adr/ADR-013-v2-emqx-cluster-50k-connections.md).

---

## 1. Sơ Đồ Kiến Trúc Thành Phần & Kết Nối v2 (Mermaid C&C)

```mermaid
flowchart TB
    subgraph Edge_Zone["Edge Zone (Nông Trại - N Cụm Farm)"]
        direction TB
        Sensors["📡 50.000 Sensor Nodes<br>(LoRa / Zigbee / RS-485)"]
        
        subgraph Gateway_Internal["Edge Gateway v2 (ARM Cortex / eMMC)"]
            LocalRule["⚙️ Local Rule Engine<br>(Hysteresis 40%-50%)"]
            RingBuf["🧠 In-Memory RAM Ring Buffer<br>(10.000 Slots - Zero Flash Wear)"]
            OutboxDB[("💾 SQLite WAL Outbox<br>(Group Commit every 5s)")]
            Dispatcher["📤 Adaptive Replay Dispatcher<br>(RTT Ping Network Sensing)"]
            
            RingBuf -->|"Threshold check"| LocalRule
            RingBuf -->|"Batch flush (5s)"| OutboxDB
            OutboxDB -->|"Bulk fetch"| Dispatcher
        end
        Sensors -->|"RS-485 / Modbus"| RingBuf
    end

    subgraph WAN_Network["Kênh Truyền Thông WAN (4G/LTE / Internet)"]
        Dispatcher -->|"MQTT over TLS (Port 8883)<br>Adaptive Batch Replay"| LB["⚖️ Cloud Load Balancer (HAProxy / NLB)"]
    end

    subgraph Cloud_Cluster["Cloud Infrastructure v2 (Kubernetes / Multi-Node Cluster)"]
        direction TB
        
        subgraph Broker_Cluster["EMQX Distributed Broker Cluster (3 Nodes) - ADR-013"]
            EMQX1["EMQX Broker Node 1"]
            EMQX2["EMQX Broker Node 2"]
            EMQX3["EMQX Broker Node 3"]
            EMQX1 <--> EMQX2 <--> EMQX3
        end
        LB -->|"Round-Robin TCP"| Broker_Cluster

        subgraph Event_Log["Apache Kafka Cluster (KRaft Mode) - ADR-011"]
            TopicTele["Topic: agrisense.telemetry.raw<br>16 Partitions (Key = farm_id)"]
        end
        Broker_Cluster -->|"Built-in Data Bridge<br>(Batched & Zero-Copy)"| TopicTele

        subgraph Ingestion_Pool["Scalable Ingestion Consumer Group"]
            Worker1["Worker Node 1"]
            Worker2["Worker Node 2"]
            Worker3["Worker Node 3"]
            Worker4["Worker Node N"]
        end
        TopicTele -->|"Partition 0..3"| Worker1
        TopicTele -->|"Partition 4..7"| Worker2
        TopicTele -->|"Partition 8..11"| Worker3
        TopicTele -->|"Partition 12..15"| Worker4

        subgraph TSDB_Layer["TimescaleDB Cluster on NVMe SSD RAID 10"]
            Hypertable[("TimescaleDB Hypertables<br>telemetry_readings<br>(Bulk Executemany / COPY)")]
            ContinuousAgg[("Continuous Aggregates<br>15m, 1h, 1d Rollups")]
            Hypertable --> ContinuousAgg
        end
        Worker1 & Worker2 & Worker3 & Worker4 -->|"Bulk Insert (executemany)<br>28.872 msg/s"| Hypertable

        subgraph Realtime_Alert["Stream Processing & CEP Engine"]
            CEP["⚡ CEP Alert Detector<br>(Sliding Window, Suppression 30m)"]
            ZaloOA["📲 Zalo OA / ZNS Notification"]
            CEP --> ZaloOA
        end
        TopicTele -->|"Realtime Stream"| CEP

        subgraph Device_Shadow_v2["Device Shadow v2 (ADR-005 Amended)"]
            ShadowSvc["Device Shadow Service<br>(Vector Clocks & Hierarchical Precedence)"]
            RedisCluster[("Redis State Cache")]
            ShadowSvc <--> RedisCluster
        end
        ShadowSvc -.->|"Signed Command (Ed25519)"| Broker_Cluster
    end

    subgraph Client_Layer["Người Dùng & Đơn Vị Thu Mua"]
        App["📱 Nông Dân App (iOS/Android)"]
        Buyer["🏢 Cổng Thu Mua (QR / Traceability)"]
        Dashboard["🖥️ Web Dashboard (SSE/WebSocket)"]
    end
    App & Buyer & Dashboard <-->|"REST / GraphQL / WSS"| Cloud_Cluster
```

---

## 2. Chú Giải & Phân Tích Đổi Mới Kiến Trúc v2

| Khối thành phần | Điểm mới trong v2 | Lý do & Giá trị mang lại |
| :--- | :--- | :--- |
| **In-Memory Ring Buffer tại Gateway** | Lưu trữ tạm trên RAM, gộp lô Group Commit | Giảm 99.4% số lần ghi đĩa vật lý, bảo vệ thẻ nhớ Flash khỏi hỏng hóc sau 6–12 tháng ở điều kiện nóng ẩm nông thôn ([ADR-012](../../adr/ADR-012-v2-edge-group-commit-flash-wear.md)). |
| **Adaptive Replay Dispatcher** | Tự đo RTT độ trễ mạng 4G để điều chỉnh kích thước lô xả đệm | Tránh làm nghẽn đường truyền 4G chập chờn sau bão, ưu tiên băng thông cho lệnh điều khiển van khẩn cấp. |
| **EMQX Distributed Cluster** | Cụm 3 nodes Erlang/OTP thay cho Mosquitto đơn node | Gánh tải ổn định 50.000 kết nối TCP thường trực, loại bỏ điểm nghẽn đơn lẻ SPOF ([ADR-013](../../adr/ADR-013-v2-emqx-cluster-50k-connections.md)). |
| **Apache Kafka 16 Partitions** | Phân vùng theo khóa `farm_id` | Đảm bảo tính tuần tự dữ liệu theo thời gian của từng nông trại; cho phép mở rộng ngang song song nhiều consumer workers ([ADR-011](../../adr/ADR-011-v2-distributed-kafka-ingestion.md)). |
| **TSDB Bulk Batch Ingestion** | Nạp lô qua `executemany` / `COPY` | Tăng thông lượng nạp từ 123 msg/s lên **28.872,6 msg/s (gấp 234.7 lần)**, đã kiểm chứng bằng thực nghiệm mã nguồn tại [06-atam.md](../06-atam.md). |
| **Device Shadow Vector Clocks** | Hòa giải xung đột bằng Vector Clocks và thứ bậc ưu tiên biên | Trao quyền tối cao cho Edge Rule Engine khi mất mạng: `Edge Local Override > Cloud Desired`, bảo đảm cây trồng không bị can thiệp sai khi reconnect. |
