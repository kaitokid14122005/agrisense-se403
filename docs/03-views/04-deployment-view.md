# View 4: Deployment View (Sơ đồ Triển khai Vật lý & Ranh giới Bảo mật)

## 1. Mục đích & Phạm vi của View
- **Đối tượng Stakeholder phục vụ:** Kỹ sư Vận hành & Hạ tầng (DevOps/SRE), Chuyên gia An toàn Thông tin (SecOps / Security Architects), Kỹ sư Triển khai Hiện trường (Field Deployment Engineers).
- **Thuộc tính Chất lượng (QAS) trả lời:**
  - **QAS-01 (Availability):** Cơ chế độc lập phần cứng giữa Nông trại (Edge Gateway) và Máy chủ Đám mây (Cloud Datacenter).
  - **QAS-03 (Security):** Tách bạch rõ ràng các **Ranh giới Tin cậy (Trust Boundaries)** và **Vùng Mạng (Network Zones)** để ngăn chặn xâm nhập và cô lập nguy cơ tấn công mạng.

---

## 2. Sơ đồ Triển khai & Ranh giới Tin cậy (Deployment Diagram)

```mermaid
flowchart TB
    %% ==========================================
    %% TRUST BOUNDARY 1: FIELD PHYSICAL NETWORK (UNTRUSTED)
    %% ==========================================
    subgraph TB1["  TRUST BOUNDARY 1: FIELD NETWORK (Không tin cậy - Môi trường Mở Ngoài đồng)  "]
        subgraph NetField[" Mạng Cảm biến Nội bộ: LoRaWAN 923MHz / Zigbee Pro 2.4GHz / RS-485 Modbus "]
            PhysicalSensors[" <b>Hardware: IoT Sensor Nodes</b><br>- Vi điều khiển ESP32 / STM32 Low-Power<br>- Pin Lithium + Pin Mặt Trời<br>- Mã hóa liên kết phần cứng AES-128-CCM "]
            PhysicalActuators[" <b>Hardware: Irrigation Solenoid Valves</b><br>- Van điện từ 24VDC / Máy bơm 3 pha<br>- Rơ-le bảo vệ quá tải, cảm biến áp lực dòng "]
        end
    end

    %% ==========================================
    %% TRUST BOUNDARY 2: GATEWAY SECURE PERIMETER
    %% ==========================================
    subgraph TB2["  TRUST BOUNDARY 2: GATEWAY SECURE PERIMETER (Tin cậy Cao tại Nông trại)  "]
        subgraph HardwareGateway[" Thiết bị Phần cứng: Industrial Edge Gateway (Raspberry Pi 4 / IPC Advantech) "]
            subgraph GatewayOS[" Hệ điều hành: Linux Debian Embedded / Alpine Linux "]
                subgraph ContainerGateway[" Docker Container: agrisense-edge-gateway "]
                    GWCollector[" Ingestion Collector (MQTT/HTTP) "]
                    GWRule[" Local Rule Engine "]
                    GWWorker[" Jittered Sync Worker "]
                    GWActuator[" Valve Actuator Controller "]
                end
                GatewayStorage[(" Local Storage: High-Endurance eMMC/microSD<br><b>Volume Mount: /data/buffer.db (SQLite WAL)</b> ")]
                GatewaySecureKey[(" Secure Element / Key Vault<br>- Device Private Key (ECDSA)<br>- Cloud Public Key (Ed25519) ")]
            end
        end
    end

    %% ==========================================
    %% WAN / INTERNET TRANSIT
    %% ==========================================
    subgraph NetWAN[" Mạng Viễn thông Trung chuyển: Public Internet / 4G LTE Private APN "]
        WANLink[" <b>Đường truyền WAN (Bảo mật mTLS v1.3 qua Cổng 8883 & 443)</b><br><i>(Dễ bị đứt mạng, chập chờn, rớt gói)</i> "]
    end

    %% ==========================================
    %% TRUST BOUNDARY 3: CLOUD DMZ / INGESTION PERIMETER
    %% ==========================================
    subgraph TB3["  TRUST BOUNDARY 3: CLOUD DMZ / EDGE INGESTION PERIMETER (Vùng Đệm Công cộng)  "]
        subgraph CloudDMZ[" Cloud VPC: Public Subnet (DMZ) "]
            ReverseProxy[" <b>Cloudflare / NGINX Ingress Controller</b><br>- Chống DDoS, Rate-Limiting<br>- SSL/TLS Termination (HTTPS :443) "]
            EMQXCluster[" <b>Docker Container: agrisense-mqtt-broker</b><br>(EMQX Cluster Port 8883)<br>- Xác thực mTLS 2 chiều (X.509 Device Cert)<br>- Bridging sang Kafka Backbone "]
        end
    end

    %% ==========================================
    %% TRUST BOUNDARY 4: CLOUD SECURE CORE
    %% ==========================================
    subgraph TB4["  TRUST BOUNDARY 4: CLOUD SECURE CORE (Vùng Lõi Riêng tư Tuyệt đối)  "]
        subgraph CloudPrivateSubnet[" Cloud VPC: Private Isolated Subnet (Không mở cổng ra Internet) "]
            KafkaCluster[" <b>Container: agrisense-kafka-broker</b><br>(Apache Kafka Cluster :9092)<br>- Topic: agrisense.telemetry.v1<br>- Phân vùng theo farm_id "]
            
            subgraph AppServices[" Các Dịch vụ Xử lý Ứng dụng (Application Microservices) "]
                CloudIngestApp[" <b>Container: agrisense-cloud-ingestion</b><br>- Protocol Adapters (ACL)<br>- Normalizer CDM v1<br>- CEP Engine (Hysteresis Filter) "]
                ShadowApp[" <b>Container: agrisense-device-shadow-svc</b><br>- State Engine (Desired/Reported)<br>- Ed25519 Command Signer "]
                AlertApp[" <b>Container: agrisense-alert-service</b><br>- Token-Bucket Rate Limiter "]
            end

            subgraph CloudDatabases[" Cụm Cơ sở Dữ liệu & Lưu trữ (Persistence Cluster) "]
                TSDBNode[(" <b>Container: agrisense-timescaledb</b><br>- Port 5432 (Hypertables)<br>- Continuous Aggregates<br>- Nén Columnar 90% ")]
                PostgresRelational[(" <b>Container: agrisense-postgres-meta</b><br>- RBAC Permissions, Users<br>- Crop Activity Ledger (SHA-256 Chain) ")]
            end
        end
    end

    %% CLIENT APPLICATIONS
    subgraph ClientZone[" Thiết bị Đầu cuối Người dùng (Clients) "]
        MobileFarmer[" <b>Điện thoại Nông dân</b><br>(React Native App / Zalo App) "]
        WebAdmin[" <b>Trình duyệt Web Quản trị</b><br>(React Dashboard SPA) "]
    end

    %% PHYSICAL TO GATEWAY
    PhysicalSensors -->|"Sóng LoRa / Zigbee / Dây RS485"| GWCollector
    GWActuator -->|"Tín hiệu rơ-le số GPIO"| PhysicalActuators
    ContainerGateway <-->|"I/O Read-Write"| GatewayStorage
    GWActuator <-->|"Đọc khóa xác thực"| GatewaySecureKey

    %% GATEWAY TO WAN TO DMZ
    GWWorker -->|"MQTT v5.0 mTLS (Port 8883)"| WANLink
    WANLink -->|"Bảo mật mã hóa 2 chiều"| EMQXCluster

    %% CLIENT TO DMZ
    MobileFarmer -->|"HTTPS / WSS (Port 443)"| ReverseProxy
    WebAdmin -->|"HTTPS / WSS (Port 443)"| ReverseProxy

    %% DMZ TO PRIVATE CORE
    ReverseProxy -->|"Internal Reverse Proxy"| CloudIngestApp
    ReverseProxy -->|"Internal Reverse Proxy"| ShadowApp
    EMQXCluster -->|"TCP Port 9092"| KafkaCluster

    %% INNER PRIVATE CORE CONNECTIONS
    KafkaCluster <-->|"Stream Consumer / Producer"| CloudIngestApp
    CloudIngestApp -->|"Bulk Insert asyncpg"| TSDBNode
    CloudIngestApp -->|"Trigger Alert"| AlertApp
    ShadowApp <-->|"State Sync / Mutation"| PostgresRelational
    ShadowApp -->|"Push Delta Command"| EMQXCluster
```

---

## 3. Chú giải Sơ đồ & Phân tích Ranh giới Tin cậy (Trust Boundary Legend)

| Ranh giới Tin cậy | Vùng Mạng (Network Zone) | Mức độ Tin cậy & Biện pháp Kiểm soát An ninh |
| :--- | :--- | :--- |
| **Trust Boundary 1** | **Field Sensor Network (LAN/PAN)** | **Không tin cậy (Untrusted):** Cảm biến đặt ngoài đồng ruộng mở, có nguy cơ bị can thiệp vật lý. Toàn bộ gói tin được mã hóa mức liên kết **AES-128-CCM** trước khi gửi về Gateway. |
| **Trust Boundary 2** | **Gateway Perimeter (Farm Edge)** | **Tin cậy cao tại Biên (Edge Trusted):** Gateway đặt trong hộp tủ điện công nghiệp có khóa. Lưu trữ SQLite được bảo vệ bằng quyền người dùng hệ điều hành; khóa bí mật lưu trong vùng nhớ cách ly (Secure Element/Hardware Keystore). |
| **Đường truyền WAN** | **Public Internet / Cellular 4G** | **Trung gian không an toàn (Transit Network):** Thường xuyên đứt kết nối, có nguy cơ bị nghe lén hoặc tấn công Man-in-the-Middle. Mọi luồng dữ liệu bắt buộc đóng gói qua **TLS 1.3** và xác thực hai chiều (**mTLS**). |
| **Trust Boundary 3** | **Cloud DMZ (Public Subnet)** | **Vùng đệm kiểm soát (Controlled Perimeter):** Chỉ mở 2 cổng công khai duy nhất: Port 443 (HTTPS Web/App) và Port 8883 (MQTT mTLS). Tích hợp Cloudflare WAF chống tấn công từ chối dịch vụ (DDoS). |
| **Trust Boundary 4** | **Cloud Private Core (Private Subnet)** | **Tuyệt đối an toàn (Isolated Core):** Hoàn toàn không có địa chỉ IP công khai (No Public IP). Cơ sở dữ liệu TimescaleDB, PostgreSQL và Apache Kafka chỉ giao tiếp nội bộ trong mạng ảo VPC thông qua Security Groups nghiêm ngặt. |

---

## 4. Tóm tắt Biện luận Kiến trúc cho View này
1. **Nguyên tắc Phòng thủ Chiều sâu (Defense-in-Depth - QAS-03):** Nếu kẻ tấn công chiếm được một cảm biến ngoài đồng (TB1), chúng chỉ có thể gửi dữ liệu giả của cảm biến đó chứ không thể xâm nhập vào Gateway (TB2) nhờ tầng kiểm soát giao thức nghiêm ngặt; nếu kẻ tấn công tấn công vào Cloud DMZ (TB3), chúng vẫn bị chặn lại trước lớp Firewall VPC của Private Subnet (TB4).
2. **Đảm bảo Vận hành Độc lập (Fault Isolation - QAS-01):** Sự cố mất kết nối trên đường truyền WAN chỉ ảnh hưởng tới việc hiển thị Dashboard thời gian thực trên Cloud, toàn bộ hệ sinh thái phần cứng tại TB1 và TB2 vẫn duy trì hoạt động tưới tự động 100% không bị gián đoạn.
