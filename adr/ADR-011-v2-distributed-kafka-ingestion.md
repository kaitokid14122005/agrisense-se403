# ADR-011: Kiến trúc Ingestion Phân Tán qua Apache Kafka & TimescaleDB Bulk Batch Ingestion (AgriSense v2)

* **Trạng thái:** Approved (Đã phê duyệt cho v2)
* **Ngày quyết định:** 19/11/2026
* **Người quyết định:** Nhóm Kiến trúc sư AgriSense SE-403
* **Kế thừa / Sửa đổi:** Sửa đổi [ADR-003](ADR-003-kappa-architecture.md) và [ADR-004](ADR-004-timescaledb-selection.md)
* **Liên kết QAS:** QAS-02A (Scalability — Ingestion)

---

## 1. Bối Cảnh (Context)

Tại Giai đoạn 5 ([Báo cáo Test 3 — QAS-02A](../docs/05-qa-results.md)), kết quả đo đạc thực nghiệm trên phiên bản v1 đơn node chỉ đạt thông lượng nạp trần ≈ 120 msg/s do giới hạn khóa ghi tuần tự của SQLite/PostgreSQL đơn luồng. Khi mở rộng lên 50.000 thiết bị, nhu cầu thông lượng bình thường là 1.666,7 msg/s và tải đỉnh sau bão (Thundering Herd 5×) lên tới 8.333 msg/s. Hệ thống đơn tiến trình không thể đáp ứng được và phát sinh hiện tượng nghẽn Consumer Lag nghiêm trọng.

## 2. Tiêu Chí Quyết Định (Decision Drivers)

1. **Khả năng mở rộng ngang (Horizontal Scalability):** Cho phép tăng số lượng worker xử lý mà không cần dừng hệ thống.
2. **Thông lượng nạp cực đại:** Đạt tối thiểu > 10.000 msg/s trong điều kiện tải đỉnh.
3. **Bảo toàn thứ tự sự kiện:** Dữ liệu từ cùng một nông trại/cảm biến phải được xử lý tuần tự theo thời gian.
4. **Idempotency & Zero-Loss:** Không bị trùng lặp dữ liệu khi nạp lại.

## 3. Các Phương Án Xem Xét (Options Considered)

- **Phương án 1:** Tiếp tục giữ RabbitMQ / Mosquitto đơn node và nâng cấp cấu hình phần cứng CPU/RAM (Vertical Scaling).
- **Phương án 2:** Triển khai **Apache Kafka** với 16 Partitions phân chia theo khóa `farm_id` kết hợp với kỹ thuật **Bulk Batch Ingestion (Executemany / COPY)** nạp vào TimescaleDB.
- **Phương án 3:** Sử dụng Cloud Managed Ingestion Service (AWS Kinesis / GCP PubSub).

## 4. Quyết Định Kiến Trúc (Decision)

Chọn **Phương án 2: Apache Kafka + Bulk Batch Ingestion vào TimescaleDB**:
- Topic `agrisense.telemetry.raw` được cấu hình **16 Partitions**, partition key là `farm_id` nhằm đảm bảo dữ liệu của cùng một nông trại luôn đi vào cùng 1 partition, duy trì thứ tự thời gian tuyệt đối.
- Cụm **Consumer Group** gồm các tiến trình worker độc lập gộp dữ liệu thành từng lô 250 - 500 bản tin và sử dụng lệnh `INSERT ... ON CONFLICT DO NOTHING` dạng bulk transaction (`executemany`) xuống TimescaleDB hypertable.

## 5. Hệ Quả & Đánh Đổi (Consequences)

### Tích cực (+):
- **Thông lượng bứt phá:** Đo đạc thực nghiệm trên prototype đã chứng minh thông lượng nạp tăng từ 123 msg/s lên **28.872,6 msg/s (gấp 234.7 lần)**, vượt xa tải đỉnh của 50.000 thiết bị.
- **Cách ly lỗi (Fault Isolation):** Nếu 1 nông trại gửi lượng tin quá lớn, chỉ partition tương ứng bị ảnh hưởng, các nông trại khác vẫn hoạt động mượt mà.
- **Lưu trữ đệm bền bỉ:** Kafka giữ tin nhắn đệm trên đĩa theo thời gian (retention 7 ngày), cho phép replay và tái tạo dữ liệu khi cần.

### Tiêu cực / Đánh đổi (-):
- **Độ phức tạp DevOps tăng cao:** Đòi hỏi cụm ZooKeeper/KRaft và giám sát cluster Kafka.
- **Độ trễ xử lý tăng nhẹ:** Do cơ chế gộp batch (250 ms hoặc 500 items), độ trễ dữ liệu hiển thị trên dashboard sẽ tăng thêm khoảng 100 - 300 ms (vẫn hoàn toàn nằm trong giới hạn ≤ 3s).
