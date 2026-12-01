# ADR-001: Sử dụng MQTT v5.0 làm Giao thức Truyền thông IoT Chính

* **Trạng thái (Status):** Superseded (cơ chế Mosquitto đơn node v1) by [ADR-013](ADR-013-v2-emqx-cluster-50k-connections.md) / Amended (giữ nguyên giao thức MQTT v5.0 cho Edge-to-Cloud)
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-02A (Scalability — Ingestion)](../docs/M1-architectural-drivers.md), [QAS-02B (Performance — Command Latency)](../docs/M1-architectural-drivers.md), [QAS-04 (Modifiability / Interoperability)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Hệ thống AgriSense cần thu thập dữ liệu định kỳ từ hàng chục nghìn cảm biến ngoài cánh đồng (5.000 → 50.000 thiết bị) và truyền lệnh điều khiển van tưới hai chiều giữa Cloud và Gateway. Hạ tầng viễn thông nông nghiệp dựa trên sóng 4G/LTE có băng thông giới hạn, chi phí data SIM cao và độ trễ biến động.
Cần lựa chọn một giao thức truyền thông tầng ứng dụng tối ưu hóa băng thông, hỗ trợ mô hình Publish/Subscribe bất đồng bộ, có cơ chế xác nhận gói tin tin cậy (QoS) và hỗ trợ kiểm soát kết nối Keepalive.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Tiết kiệm Băng thông (Overhead):** Header gói tin phải cực nhỏ để giảm cước phí 4G cho nông dân.
2. **Khả năng Mở rộng (Scalability - QAS-02A):** Chịu tải hàng chục nghìn kết nối đồng thời với độ trễ thấp (< 500 ms).
3. **Độ tin cậy Truyền thông (Reliability - QAS-01):** Hỗ trợ cơ chế QoS để đảm bảo lệnh điều khiển van không bị thất lạc trên mạng chập chờn.
4. **Hỗ trợ Giao tiếp Hai chiều (Bi-directional Communication):** Cho phép Cloud chủ động đẩy lệnh điều khiển xuống Edge Gateway mà không cần Gateway mở cổng inbound ra Internet (vượt qua NAT/Firewall của mạng di động).

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (HTTP/1.1 REST):** Giao thức hướng kết nối Request/Response thông dụng, dễ triển khai.
* **Phương án 2 (CoAP - Constrained Application Protocol):** Giao thức UDP nhẹ, chuyên dụng cho vi điều khiển siêu nhỏ.
* **Phương án 3 (MQTT v5.0 over TLS 1.3) [CHỌN]:** Giao thức Publish/Subscribe hướng thông điệp nhị phân tối ưu cho IoT.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: MQTT v5.0 over TLS 1.3 kết hợp broker phân tán EMQX.**

### Lý do kỹ thuật:
- Header gói tin MQTT cực nhỏ (chỉ từ 2 bytes), tiết kiệm hơn 85% băng thông so với HTTP header (thường > 500 bytes).
- Mô hình Publish/Subscribe giúp Cloud gửi lệnh điều khiển xuống Gateway tức thì mà không cần Gateway có IP tĩnh công khai (vượt qua NAT 4G dễ dàng).
- MQTT 5.0 bổ sung các tính năng nâng cao quan trọng: User Properties (truyền metadata chữ ký số), Message Expiry Interval (hỗ trợ TTL cho lệnh tưới), Reason Codes (gỡ lỗi ngắt kết nối chính xác).

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Tối ưu hóa băng thông mạng di động, giảm chi phí vận hành SIM 4G.
  - Hỗ trợ QoS 1 (At-least-once delivery) bảo đảm lệnh điều khiển van luôn đến đích.
  - EMQX hỗ trợ kết nối đồng thời hàng triệu thiết bị với độ trễ p95 < 100 ms.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Đòi hỏi duy trì kết nối TCP socket liên tục (Persistent Connection), tốn pin hơn so với UDP nếu thiết bị ngủ sâu (Deep Sleep).
  - Khắc phục: Với các node cảm biến dùng pin siêu nhỏ ngoài đồng, sử dụng sóng LoRaWAN/Zigbee truyền về Gateway, chỉ duy trì kết nối MQTT từ Gateway lên Cloud.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: HTTP/1.1 REST
* Ưu điểm: Phổ biến, dễ debug bằng cURL/Postman, không cần cài đặt broker chuyên dụng.
* Nhược điểm: Overhead header quá lớn; mô hình Request/Response không cho phép Cloud chủ động đẩy lệnh xuống thiết bị nếu thiết bị nằm sau mạng di động CGNAT; lãng phí năng lượng khi phải polling liên tục.

### Phương án 2: CoAP (UDP)
* Ưu điểm: Cực nhẹ, chạy trên UDP nên tiết kiệm pin và băng thông tối đa.
* Nhược điểm: UDP dễ bị rớt gói trên mạng 4G nông thôn; không có cơ chế quản lý phiên kết nối bền vững; hệ sinh thái công cụ quản trị và hỗ trợ bảo mật mTLS phức tạp hơn so với MQTT.

### Phương án 3: MQTT v5.0 [CHỌN]
* Ưu điểm: Đạt điểm tối đa trên mọi tiêu chí của Decision Drivers (Overhead thấp, QoS 1, Push real-time, mTLS X.509).
* Nhược điểm: Cần duy trì và vận hành cụm MQTT Broker (EMQX).
