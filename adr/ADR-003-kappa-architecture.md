# ADR-003: Lựa chọn Kiến trúc Xử lý Luồng Kappa thay vì Lambda

* **Trạng thái (Status):** Superseded (tiến trình ingestion đơn node v1) by [ADR-011](ADR-011-v2-distributed-kafka-ingestion.md) / Amended (giữ nguyên mô hình Kappa, nâng cấp sang Apache Kafka 16 Partitions + Bulk Batch Ingestion)
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-02A (Scalability — Ingestion)](../docs/M1-architectural-drivers.md), [QAS-05 (Alert Timeliness & Noise Control)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Hệ thống AgriSense tiếp nhận luồng dữ liệu liên tục từ 5.000 đến 50.000 thiết bị IoT (thông lượng chuẩn từ 167 msg/s đến 1.667 msg/s, ngoại suy đỉnh xả tải 5× lên tới 8.333 msg/s ở kiến trúc v2).
Nghiệp vụ đòi hỏi hệ thống phải phục vụ hai nhu cầu tính toán song song:
1. Xử lý tức thời thời gian thực (Real-time Stream): Bắt ngưỡng bất thường và kích hoạt cảnh báo nguy kịch ≤ 1 phút.
2. Xử lý phân tích lịch sử (Historical Analytics): Tổng hợp thống kê nông học theo tuần, tháng, vụ mùa để so sánh năng suất cây trồng.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Độ trễ Xử lý (Latency - QAS-02A & QAS-05):** Thời gian xử lý luồng p95 < 500 ms.
2. **Chi phí Phát triển & Bảo trì (Maintainability):** Tránh việc phải viết và bảo trì hai bộ mã nguồn xử lý dữ liệu khác nhau.
3. **Tính Nhất quán Dữ liệu (Data Consistency):** Loại bỏ hiện tượng lệch số liệu (Data Drift) giữa báo cáo thời gian thực và báo cáo định kỳ theo lô.
4. **Khả năng Tính toán lại (Reprocessability):** Dễ dàng tính toán lại toàn bộ dữ liệu lịch sử khi có thuật toán nông học mới.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Kiến trúc Lambda):** Tách bạch làm 2 luồng: Speed Layer (Storm/Flink) cho thời gian thực và Batch Layer (Hadoop/Spark) cho dữ liệu lịch sử, hợp nhất tại Serving Layer.
* **Phương án 2 (Kiến trúc Kappa) [CHỌN]:** Sử dụng một xương sống lưu trữ bất biến duy nhất (**Apache Kafka**) kết hợp một công cụ xử lý luồng duy nhất (**Stream Processing Engine**).

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 2: Triển khai Kiến trúc Kappa dựa trên Apache Kafka và Stream Workers.**

### Lý do kỹ thuật:
- **Một mã nguồn duy nhất (Single Codebase):** Mọi phép tính tổng hợp số liệu (trung bình, cực trị, tích lũy độ ẩm đất) đều được viết một lần bằng cùng một logic xử lý luồng, triệt tiêu 100% lỗi lệch số liệu giữa Batch và Stream.
- **Tái tính toán dễ dàng:** Khi cần nâng cấp công thức tính toán hoặc bù trừ sai số cảm biến, chỉ cần khởi động một Consumer Group mới và tua lại vị trí đọc (Rewind Offset = 0) từ đầu commit log của Kafka.
- **Đáp ứng xuất sắc QAS-02A:** Kafka xử lý hàng trăm nghìn sự kiện/giây với độ trễ ghi < 10 ms.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Đơn giản hóa kiến trúc hạ tầng Cloud, giảm chi phí vận hành máy chủ hơn 40% so với việc nuôi cả cụm Hadoop/Spark song song.
  - Xử lý cảnh báo tức thời trong vòng vài mili-giây ngay khi bản tin đổ về Kafka.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Đòi hỏi Kafka Cluster phải có dung lượng đĩa đủ lớn để lưu trữ commit log trong thời gian dài (cấu hình retention = 30 ngày cho raw telemetry).
  - Khắc phục: Dữ liệu sau khi nén được đẩy sang TimescaleDB để lưu trữ vĩnh viễn, Kafka chỉ cần lưu trữ cửa sổ 30 ngày.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Kiến trúc Lambda
* Ưu điểm: Đã được kiểm chứng trong các hệ thống Big Data truyền thống.
* Nhược điểm: Phức tạp hóa kiến trúc; đòi hỏi lập trình viên phải viết 2 codebase (ví dụ: Python/Java cho Stream và PySpark/SQL cho Batch); thường xuyên xảy ra tình trạng số liệu trên Dashboard thời gian thực không khớp với Báo cáo ngày hôm sau.

### Phương án 2: Kiến trúc Kappa [CHỌN]
* Ưu điểm: Kiến trúc tinh gọn, luồng dữ liệu minh bạch, dễ dàng kiểm thử và scale ngang bằng cách tăng partition Kafka.
* Nhược điểm: Phụ thuộc vào năng lực lưu trữ và tính sẵn sàng của cụm Kafka Broker.
