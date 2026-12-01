# View 1: Context Diagram (Sơ đồ Bối cảnh Hệ thống)

## 1. Mục đích & Phạm vi của View
- **Đối tượng Stakeholder phục vụ:** Khách hàng (Chủ nông trại, Hợp tác xã), Giám đốc Sản phẩm (Product Owner), Quản lý Dự án, Kiến trúc sư Hệ thống (Enterprise/System Architect).
- **Thuộc tính Chất lượng (QAS) trả lời:**
  - **QAS-01 (Availability):** Khả năng tương tác với nông trại và van tưới cục bộ khi mất kết nối mạng bên ngoài.
  - **QAS-03 (Security):** Phân định ranh giới giữa người dùng nội bộ, tác nhân bên ngoài và các hệ thống bên thứ ba.
  - **QAS-05 (Alert Timeliness):** Tích hợp với kênh truyền thông ngoại vi Zalo Notification Service (ZNS) và Firebase Cloud Messaging (FCM) để gửi tin khẩn cấp ≤ 1 phút.
  - **QAS-06 (Traceability):** Cung cấp giao diện tra cứu dữ liệu mùa vụ minh bạch cho Đơn vị thu mua và Cơ quan kiểm định chất lượng (VietGAP/GlobalGAP).

---

## 2. Sơ đồ Bối cảnh Hệ thống (Mermaid Context Diagram)

```mermaid
flowchart TB
    %% STAKEHOLDERS
    subgraph UsersGroup[" Stakeholders / Tác nhân Con người "]
        Farmer[" Nông dân / Quản lý Nông trại<br><i>(Giám sát ẩm độ, bật/tắt van, nhận cảnh báo Zalo)</i>"]
        Agronomist[" Kỹ sư Nông nghiệp<br><i>(Cấu hình ngưỡng tưới, phân tích dữ liệu đất)</i>"]
        CoopAdmin[" Ban Quản lý Hợp tác xã<br><i>(Quản trị vùng trồng, phân bổ tài nguyên)</i>"]
        Buyer[" Đơn vị Thu mua / Thanh tra VietGAP<br><i>(Quét QR truy xuất nguồn gốc lô hàng)</i>"]
        FieldTech[" Kỹ thuật viên Bảo trì Thiết bị<br><i>(Lắp đặt sensor, nạp firmware OTA)</i>"]
    end

    %% CORE SYSTEM
    subgraph CoreSystemBoundary[" Ranh giới Hệ thống AgriSense Platform "]
        AgriSense[" <b>HỆ THỐNG AGRISENSE IOT PLATFORM</b><br>(Hybrid Edge-Cloud Smart Agriculture System)<br><i>- Ingestion, Stream Processing, Rule Engine<br>- Device Shadow, Time-Series Storage, Alert Pipeline</i>"]
    end

    %% PHYSICAL FIELD ACTUATORS & SENSORS
    subgraph PhysicalField[" Hiện trường Nông trại (Physical Field) "]
        SensorsNode[" Cảm biến Độ ẩm đất, Nhiệt độ, EC, Ánh sáng<br><i>(LoRaWAN, Zigbee, Modbus, HTTP)</i>"]
        ValvesPumps[" Hệ thống Van điện từ & Máy bơm tưới tiêu<br><i>(Relay 24VDC/220VAC, Cảm biến lưu lượng)</i>"]
    end

    %% EXTERNAL SYSTEMS
    subgraph ExternalSystemsGroup[" Các Hệ thống Ngoại vi (External Services) "]
        ZaloService[" <b>Zalo Cloud Platform (ZNS / OA)</b><br><i>(Gửi tin nhắn cảnh báo khẩn cấp qua ZNS API)</i>"]
        FCMService[" <b>Firebase Cloud Messaging (FCM)</b><br><i>(Đẩy App Push Notification tới điện thoại)</i>"]
        WeatherAPI[" <b>Dịch vụ Thời tiết (OpenWeather / NCHMF)</b><br><i>(Cung cấp dự báo mưa, bức xạ mặt trời)</i>"]
        TimeStampingService[" <b>Cổng Chứng thực Thời gian (TSA)</b><br><i>(Neo Hash Chain phục vụ kiểm định bất biến)</i>"]
    end

    %% RELATIONSHIPS / INTERACTIONS
    Farmer -->|"Theo dõi độ ẩm, điều khiển van qua Mobile App (HTTPS/WSS)"| AgriSense
    Agronomist -->|"Cấu hình công thức tưới, xem báo cáo phân tích (HTTPS)"| AgriSense
    CoopAdmin -->|"Quản lý danh mục nông trại thành viên (HTTPS)"| AgriSense
    Buyer -->|"Tra cứu nhật ký canh tác chỉ đọc qua mã QR (HTTPS)"| AgriSense
    FieldTech -->|"Ủy quyền thiết bị, kích hoạt cập nhật OTA (mTLS/HTTPS)"| AgriSense

    SensorsNode -->|"Gửi telemetry định kỳ 30s/lần (LoRa/Zigbee/MQTT/HTTP)"| AgriSense
    AgriSense -->|"Lệnh đóng/mở van tưới tức thời (Relay GPIO / Modbus)"| ValvesPumps

    AgriSense -->|"Gửi thông báo sự cố nguy kịch (HTTPS REST ZNS API)"| ZaloService
    AgriSense -->|"Đẩy cảnh báo tới ứng dụng di động (HTTPS REST FCM)"| FCMService
    AgriSense <-->|"Truy vấn dự báo mưa phục vụ thuật toán tưới tối ưu (REST JSON)"| WeatherAPI
    AgriSense -->|"Định kỳ neo Root Hash chuỗi canh tác (RFC 3161 / REST)"| TimeStampingService

    ZaloService -.->|"Rung chuông, gửi tin Zalo tới điện thoại"| Farmer
    FCMService -.->|"Hiện thông báo Pop-up trên màn hình khóa"| Farmer
```

---

## 3. Chú giải Sơ đồ (Legend)
- **Hình chữ nhật viền nét liền:** Thành phần cốt lõi của hệ thống AgriSense và các Stakeholder trực tiếp.
- **Hình chữ nhật bo tròn:** Hệ thống ngoại vi thuộc quyền quản lý của bên thứ ba (Zalo, Google Firebase, Nhà cung cấp dữ liệu thời tiết).
- **Mũi tên nét liền (→):** Luồng dữ liệu hoặc lệnh điều khiển tương tác trực tiếp với AgriSense Platform.
- **Mũi tên nét đứt (\dashrightarrow):** Luồng truyền tin gián tiếp từ dịch vụ ngoại vi (Zalo, FCM) tới người dùng cuối.

---

## 4. Tóm tắt Biện luận Kiến trúc cho View này
1. **Phân tách trách nhiệm rõ ràng:** AgriSense không tự xây dựng cổng gửi SMS viễn thông đắt đỏ mà tận dụng hệ sinh thái **Zalo OA/ZNS** – ứng dụng có độ bao phủ > 90% tại nông thôn Việt Nam, giúp đạt cam kết cảnh báo ≤ 1 phút của **QAS-05** với chi phí tối ưu.
2. **Bảo vệ dữ liệu & Quyền riêng tư:** Đơn vị thu mua (Buyer) được thiết kế là một tác nhân ngoại vi độc lập chỉ có quyền tra cứu qua mã QR định danh theo Lô hàng (Batch), cô lập hoàn toàn khỏi hệ thống quản trị và cơ sở dữ liệu nội bộ của nông trại (**QAS-03**, **QAS-06**).
