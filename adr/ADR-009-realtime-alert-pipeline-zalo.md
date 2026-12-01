# ADR-009: Xây dựng Đường ống Cảnh báo Đa kênh Thời gian thực (Zalo ZNS & FCM)

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-05 (Alert Timeliness & Noise Control)](../docs/M1-architectural-drivers.md), [QAS-01 (Availability)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Khi xảy ra sự cố nông nghiệp khẩn cấp (máy bơm bị ngắt aptomat, vỡ đường ống nước tưới, hoặc độ ẩm đất giảm xuống dưới ngưỡng sinh tồn 20%), thời gian phản ứng tính bằng phút.
Thách thức đặt ra:
1. **Thời gian đáp ứng (Latency):** Từ khi cảm biến phát hiện sự cố đến khi điện thoại nông dân nhận được tin báo phải ≤ 1 phút (60 giây) theo cam kết **QAS-05**.
2. **Kênh thông báo thực tế tại Việt Nam:** Nông dân không thể túc trực 24/7 trên ứng dụng web/app. Zalo là nền tảng tin nhắn phổ biến nhất tại nông thôn Việt Nam.
3. **Triệt tiêu Bão Thông báo (Alert Fatigue):** Cảm biến dao động quanh ngưỡng kích hoạt cảnh báo (ví dụ 19.9% ↔ 20.1%) có thể làm hệ thống gửi hàng trăm tin nhắn Zalo, vừa gây khó chịu vừa làm bùng nổ chi phí cước dịch vụ Zalo ZNS.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Độ trễ Toàn tuyến (End-to-End Latency - QAS-05):** Tổng thời gian truyền tin và xử lý ≤ 60 giây.
2. **Khả năng Lọc Nhiễu & Chống Rung lắc (Noise Reduction):** Cơ chế dải trễ (Hysteresis) và triệt tiêu trùng lặp (Suppression).
3. **Kiểm soát Chi phí Dịch vụ (Cost Governance):** Giới hạn hạn ngạch (Rate Limiting) tin nhắn ZNS có tính phí.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Database Polling / Cronjob định kỳ):** Cứ mỗi 1 phút chạy cronjob quét bảng CSDL tìm các giá trị vượt ngưỡng để gửi cảnh báo.
* **Phương án 2 (Direct Gateway Webhook):** Cổng biên Gateway tự động gọi HTTP API của Zalo mỗi khi phát hiện cảm biến vượt ngưỡng.
* **Phương án 3 (Complex Event Processing - CEP kết hợp Dải trễ Hysteresis, Cửa sổ Trượt 30m và Token-Bucket Rate Limiter) [CHỌN]:** Xử lý sự kiện trực tiếp trên luồng Kafka Ingestion, kết hợp bộ lọc dải trễ và bộ điều phối đa kênh.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Triển khai Đường ống Cảnh báo CEP Stream Processing kết hợp Hysteresis Deadband (20% - 28%), Cửa sổ Triệt tiêu 30 phút và Cổng Zalo ZNS / Firebase FCM.**

### Lý do kỹ thuật:
- **Độ trễ cực thấp (Sub-second Detection):** CEP Worker lắng nghe trực tiếp trên Kafka Topic, phát hiện vi phạm ngưỡng trong < 100 ms. Tổng thời gian toàn tuyến thực tế (Sensor → Gateway → Kafka → CEP → Zalo ZNS API → Điện thoại) đạt **≈ 4,8 - 6,8 giây**, vượt xa mục tiêu ≤ 60 giây.
- **Bộ lọc Dải trễ (Deadband Hysteresis):** Cảnh báo chỉ kích hoạt khi độ ẩm < 20% và **chỉ tự động giải trừ khi độ ẩm đã hồi phục > 28%**. Triệt tiêu 100% hiện tượng chập chờn bật/tắt liên tục.
- **Cửa sổ Triệt tiêu Trùng lặp (Suppression Window 30m):** Với cùng 1 cảm biến, chỉ gửi duy nhất 1 tin thông báo trong 30 phút.
- **Bộ giới hạn Hạn ngạch (Token Bucket):** Tối đa 3 tin ZNS/ngày/trang trại; các tin cảnh báo tiếp theo tự động giáng cấp sang Mobile App Push Notification (FCM hoàn toàn miễn phí).

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Cứu vãn cây trồng kịp thời trước các sự cố khô hạn hoặc ngập úng.
  - Tiết kiệm chi phí vận hành tin nhắn viễn thông cho nông dân và dự án.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Cần đăng ký tài khoản Doanh nghiệp Zalo Official Account (Zalo OA) và tích hợp API ZNS có xác thực OAuth 2.0.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Cronjob Polling
* Ưu điểm: Dễ viết code SQL `SELECT WHERE moist < 20`.
* Nhược điểm: Độ trễ cao (trung bình 30 - 60 giây chỉ riêng cho chu kỳ quét); tải quét liên tục làm nặng CSDL; không có bộ nhớ ngữ cảnh để lọc nhiễu dải trễ.

### Phương án 2: Gateway gọi trực tiếp Zalo
* Ưu điểm: Phản xạ nhanh tại biên.
* Nhược điểm: Nếu nông trại mất Internet thì Gateway không thể gọi API Zalo; để lộ Access Token của Zalo ngoài thiết bị phần cứng hiện trường; không quản lý được hạn ngạch tập trung.

### Phương án 3: CEP + Hysteresis + ZNS/FCM [CHỌN]
* Ưu điểm: Đáp ứng hoàn hảo QAS-05; kiểm soát chi phí tối ưu; kiến trúc phân tầng an toàn.
* Nhược điểm: Phức tạp trong cấu hình đường ống xử lý luồng sự kiện.
