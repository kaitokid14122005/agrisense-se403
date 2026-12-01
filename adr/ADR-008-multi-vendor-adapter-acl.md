# ADR-008: Tích hợp Đa Nhà cung cấp qua Anti-Corruption Layer (ACL) và Canonical Data Model (CDM)

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-04 (Modifiability / Interoperability)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Nông trại sử dụng thiết bị cảm biến và trạm đo thời tiết từ nhiều hãng sản xuất khác nhau:
- Vendor A (Cảm biến đất): Truyền dữ liệu qua MQTT, payload JSON ngắn gọn: `{"s_id": "SN_01", "v": 45.2, "t": 28.1}`.
- Vendor B (Trạm khí tượng nhập khẩu): Truyền dữ liệu qua HTTP Webhook POST định kỳ theo chuẩn REST: `{"station_code": "ST-01", "temperature_f": 82.5, "moist_ratio": 0.452}`.
Nếu các dịch vụ lõi (Stream Processing, CEP Rule Engine, TSDB Sink, Device Shadow) phải tự đọc và phân tích cấu trúc dữ liệu dị biệt của từng nhà sản xuất:
1. Mã nguồn lõi sẽ tràn ngập các khối lệnh `if/else` và phụ thuộc cứng (tight coupling) vào phần cứng bên ngoài.
2. Mỗi lần hợp tác xã mua thêm cảm biến của Vendor C, toàn bộ hệ thống lõi sẽ phải sửa đổi và kiểm thử lại, vi phạm nghiêm trọng mục tiêu **QAS-04 (Modifiability)**.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Khả năng Mở rộng Nhà cung cấp (Vendor Extensibility - QAS-04):** Bổ sung cảm biến của nhà cung cấp mới mà không phải sửa đổi lõi xử lý luồng (Stream Processor) hay Shadow Service.
2. **Chuẩn hóa Ngữ nghĩa Dữ liệu (Semantic Standardization):** Toàn bộ đơn vị đo lường (độ °C, phần trăm %, thể tích nước m^3) phải được quy chuẩn thống nhất ngay tại tầng đón nhận.
3. **Cô lập Rủi ro Lỗi (Fault Isolation):** Lỗi định dạng payload của một vendor không được làm sụp đổ các tiến trình downstream.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Hardcoded Parsing trong Stream Processor):** Viết logic giải mã trực tiếp trong mã nguồn của Stream Worker.
* **Phương án 2 (Lưu trữ Dạng Raw JSON Schema-less):** Lưu toàn bộ JSON thô vào MongoDB hoặc cột PostgreSQL `JSONB`, tầng ứng dụng tự xử lý khi đọc.
* **Phương án 3 (Triển khai Anti-Corruption Layer kết hợp Canonical Data Model v1) [CHỌN]:** Đặt các Protocol Adapter tại cổng vào và chuyển đổi mọi payload về định dạng Canonical Schema chuẩn duy nhất.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Áp dụng Mẫu thiết kế Anti-Corruption Layer (ACL) và Chuẩn hóa Dữ liệu bằng Canonical Data Model (CDM v1).**

### Lý do kỹ thuật:
- **Ngăn chặn Ô nhiễm Mã nguồn (Anti-Corruption):** Mọi sự dị biệt về giao thức (MQTT, HTTP) và cấu trúc JSON của nhà cung cấp đều bị chặn lại và xử lý tại lớp ngoài cùng (`adapters/`).
- **Mô hình Dữ liệu Chuẩn tắc (AgriSense CDM v1):**
  - Mọi bản tin sau khi qua Adapter đều được ánh xạ về một JSON Schema chuẩn duy nhất:
    ```json
    {
      "message_id": "uuid-v4",
      "farm_id": "f1",
      "device_id": "sensor-01",
      "timestamp_utc": 1732000000,
      "metrics": [{"type": "SOIL_MOISTURE", "unit": "PERCENT", "value": 45.2}]
    }
    ```
  - Tự động chuyển đổi đơn vị đo: Nếu Vendor B gửi nhiệt độ Fahrenheit (°F), Adapter tự động chuyển sang Celsius (°C).
- **Đạt chỉ tiêu QAS-04:** Thêm Vendor mới chỉ cần viết thêm 1 Adapter độc lập dài ≈ 50 dòng code, cắm vào hệ thống mà không cần build lại bất kỳ module xử lý luồng nào.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Giảm thiểu tối đa chi phí tích hợp phần cứng mới trong tương lai.
  - Tầng hiển thị Dashboard và thuật toán AI chỉ cần hiểu duy nhất một cấu trúc CDM.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Phát sinh thêm một bước chuyển đổi (Serialization/Deserialization), làm tăng thêm độ trễ xử lý ≈ 2 - 5 ms (hoàn toàn không đáng kể so với ngân sách trễ 500 ms).

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Hardcoded Parsing
* Ưu điểm: Viết code lúc đầu nhanh nhất.
* Nhược điểm: Mã nguồn nhanh chóng biến thành mớ bòng bong không thể bảo trì; vi phạm nguyên tắc Open/Closed Principle (SOLID).

### Phương án 2: Lưu Raw JSONB
* Ưu điểm: Chấp nhận mọi loại dữ liệu đầu vào mà không cần viết adapter trước.
* Nhược điểm: Chuyển toàn bộ gánh nặng kiểm tra dữ liệu về phía các câu lệnh truy vấn báo cáo và thuật toán AI; Dashboard sẽ phải xử lý hàng chục định dạng khác nhau khi vẽ biểu đồ.

### Phương án 3: ACL + CDM v1 [CHỌN]
* Ưu điểm: Đạt điểm xuất sắc về kiến trúc module hóa; tính độc lập và khả năng tiến hóa phần mềm cao nhất.
* Nhược điểm: Phải duy trì tài liệu đặc tả JSON Schema cho CDM v1.
