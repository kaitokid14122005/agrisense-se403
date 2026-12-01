# ADR-013: Triển Khai Cụm EMQX Distributed Cluster Chịu Tải 50.000 Kết Nối Đồng Thời (AgriSense v2)

* **Trạng thái:** Approved (Đã phê duyệt cho v2)
* **Ngày quyết định:** 19/11/2026
* **Người quyết định:** Nhóm Kiến trúc sư AgriSense SE-403
* **Kế thừa / Sửa đổi:** Sửa đổi [ADR-001](ADR-001-mqtt-protocol.md)
* **Liên kết QAS:** QAS-02A (Scalability — Ingestion), QAS-01 (Availability / Resilience)

---

## 1. Bối Cảnh (Context)

Eclipse Mosquitto (được chọn trong ADR-001) là một MQTT Broker mã nguồn mở tuyệt vời cho giai đoạn mẫu thử nghiệm ban đầu (Prototype) nhờ dung lượng siêu nhẹ (< 30 MB RAM) và dễ cấu hình. Tuy nhiên, Mosquitto hoạt động theo mô hình đơn tiến trình, không hỗ trợ mở rộng cụm phân tán (Clustering) nguyên bản. Khi hệ thống mở rộng lên 50.000 thiết bị kết nối TCP đồng thời, Mosquitto sẽ cạn kiệt giới hạn File Descriptors, tạo thành điểm nghẽn đơn lẻ (Single Point of Failure - SPOF) trên toàn hệ thống.

## 2. Tiêu Chí Quyết Định (Decision Drivers)

1. **Khả năng chịu tải đồng thời:** Duy trì ổn định ≥ 50.000 kết nối MQTT TCP qua mTLS.
2. **Tính sẵn sàng cao (High Availability):** Nếu 1 node broker bị sập, các node còn lại tự động nhận diện và tái cân bằng kết nối.
3. **Tích hợp sẵn Data Bridge:** Cầu nối dữ liệu trực tiếp sang Apache Kafka mà không cần viết service chuyển tiếp trung gian.

## 3. Các Phương Án Xem Xét (Options Considered)

- **Phương án 1:** Duy trì Mosquitto và sử dụng HAProxy để cân bằng tải tới nhiều tiến trình Mosquitto độc lập (không chia sẻ session).
- **Phương án 2:** Chuyển sang **EMQX Distributed Cluster (3 nodes)** chạy trên Erlang/OTP.
- **Phương án 3:** Sử dụng dịch vụ đám mây AWS IoT Core / Azure IoT Hub.

## 4. Quyết Định Kiến Trúc (Decision)

Chọn **Phương án 2: Triển khai cụm EMQX Distributed Cluster gồm 3 nodes**:
- Các node EMQX kết nối với nhau qua giao thức phân tán Mnesia/Raft.
- Hỗ trợ tính năng **Shared Subscriptions** (`$share/group/topic`) giúp chia đều tải xử lý tin nhắn đến các worker consumer.
- Tích hợp sẵn **EMQX Data Bridge to Kafka**, chuyển trực tiếp các gói tin telemetry vào topic Kafka với độ trễ < 2 ms, loại bỏ hoàn toàn các service trung gian không cần thiết.

## 5. Hệ Quả & Đánh Đổi (Consequences)

### Tích cực (+):
- **Gánh tải vượt trội:** Mỗi node EMQX có khả năng xử lý hàng triệu kết nối đồng thời nhờ mô hình Erlang Actor Model. Cụm 3 nodes dễ dàng chịu tải 50.000 kết nối với tỷ lệ sử dụng CPU < 25%.
- **Loại bỏ SPOF:** Cho phép cập nhật phiên bản không gián đoạn (Rolling Updates) mà thiết bị biên không bị mất kết nối.
- **Tối ưu hóa Ingestion Pipeline:** Đẩy trực tiếp vào Kafka với cơ chế batching nội tại của Erlang.

### Tiêu cực / Đánh đổi (-):
- **Tốn tài nguyên RAM hơn:** EMQX yêu cầu tối thiểu 1 GB RAM cho mỗi node trong cụm (so với chỉ 30 MB của Mosquitto).
- **Phức tạp hơn trong giám sát:** Cần giám sát cụm Erlang BEAM VM và mạng nội bộ giữa các node broker.
