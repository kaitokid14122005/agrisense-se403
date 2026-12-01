# ADR-014: Chiến lược Kiểm soát Thundering Herd bằng Exponential Backoff with Full Jitter và Rate-Limited Batching

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-19
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Kế thừa / Hợp nhất:** Kế thừa ý tưởng cốt lõi từ bản nháp cũ `adr-005.md` và mở rộng theo chuẩn MADR.
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-02A (Scalability — Ingestion)](../docs/M1-architectural-drivers.md), [QAS-01 (Availability / Resilience)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Khi hàng trăm Edge Gateway nông trại (hoặc 1.000 cảm biến trong simulator) đồng loạt khởi động lại sau mất điện hoặc đồng loạt có kết nối 4G/WAN trở lại sau bão, hàng triệu bản tin tồn đọng trong bộ đệm SQLite WAL sẽ đổ dồn về MQTT Broker và Cloud Ingestion trong cùng một thời điểm (hiện tượng **Thundering Herd**). Nếu không kiểm soát tốc độ kết nối lại và tốc độ xả đệm, Broker sẽ cạn socket pool, Consumer Lag tăng vọt và gây sập dây chuyền (Cascading Failure).

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Bảo vệ Broker & Cloud Ingestion (QAS-02A):** Dàn phẳng đỉnh tải khi mạng phục hồi, không để tỷ lệ rớt gói vượt quá 0% và không vượt trần thông lượng thiết kế của Cloud Ingestion (8.333 msg/s ở v2).
2. **Bảo toàn dữ liệu đệm & thứ tự (QAS-01):** Xả hết bản tin tồn đọng theo thứ tự FIFO mà không làm nghẽn kênh điều khiển van ưu tiên (QAS-02B).
3. **Đơn giản triển khai tại Gateway nhúng:** Tham số hóa rõ ràng, dễ cấu hình và không đòi hỏi hạ tầng điều phối trung tâm phức tạp.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Reconnect ngay lập tức + Xả toàn bộ không giới hạn):** Gateway kết nối lại ngay khi có mạng và đẩy hết toàn bộ SQLite buffer với tốc độ tối đa qua kết nối TCP/MQTT.
* **Phương án 2 (Fixed-interval Retry — Thử lại theo chu kỳ cố định 10s):** Các Gateway chờ cố định 10 giây rồi kết nối lại.
* **Phương án 3 (Exponential Backoff with Full Jitter + Rate-Limited Batch Flushing) [CHỌN]:** Kết hợp thời gian chờ lùi theo hàm mũ có nhiễu ngẫu nhiên toàn phần (Full Jitter) khi kết nối lại và giới hạn tốc độ xả theo lô (Batching) có điều tiết.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Exponential Backoff with Full Jitter kết hợp Rate-Limited Batch Flushing.**

### 4.1. Cơ chế kỹ thuật & Định lượng Tham số
1. **Exponential Backoff with Full Jitter khi Reconnect:**
   - Công thức: `T_retry = random(0, min(T_max, T_base * 2^attempt))` với `T_base = 1.0s`, `T_max = 60.0s`.
   - Phân tán ngẫu nhiên thời điểm kết nối lại của 300 Gateway trong khoảng [0..60s], triệt tiêu xung nhọn kết nối đồng thời.
2. **Tính toán Tốc độ Xả đệm Tối đa từ Năng lực Ingest:**
   - **Năng lực trần Ingestion (v2):** Hệ thống được thiết kế để tiếp nhận tối đa `8.333 msg/s` (tương ứng 50.000 cảm biến tại tải đỉnh).
   - **Phân bổ cho 300 Edge Gateway:** Khi 300 hộ nông dân cùng phục hồi kết nối sau bão:
     `Tốc độ xả an toàn mỗi gateway = (8.333 msg/s * 0.9 dự phòng) / 300 gateway ≈ 25 - 27 msg/s/gateway`.
   - **Cấu hình mã nguồn tại Edge Gateway:** 
     - Tham số hóa qua biến môi trường: `SYNC_BATCH_SIZE = 25` bản tin/batch, `SYNC_INTERVAL_SEC = 1.0` giây.
     - Tốc độ xả mặc định đạt đúng mức an toàn: `25 bản tin / 1,0s = 25 msg/s/gateway`.
     - Tổng thông lượng xả của 300 gateway đồng thời: `300 * 25 = 7.500 msg/s`, cộng thêm lưu lượng realtime bình thường (~167 msg/s) = `7.667 msg/s < 8.333 msg/s` (nằm trong ngưỡng an toàn 92% tải trần).
3. **Đề xuất Nâng cao (Adaptive Rate / Backpressure ở v2):**
   - Nếu chỉ có 1 hộ cục bộ mất mạng (299 hộ khác bình thường), Gateway đó có thể nâng tốc độ lên `100 - 200 msg/s` để xả nhanh.
   - Cơ chế Adaptive Backpressure: Gateway theo dõi RTT của MQTT PUBACK (nếu RTT > 500ms thì tự động giảm batch size về 10 và tăng interval lên 2.0s), hoặc nhận bản tin cảnh báo nghẽn từ Cloud qua topic broadcast `agrisense/system/backpressure` dựa trên Kafka Consumer Lag.

### 4.2. Thời gian Xả Backlog (Dung lượng vs. Thời gian phục hồi)
- **Kịch bản 1: Backlog 1 giờ toàn hệ thống (300 hộ = 5.000 cảm biến):**
  - Số lượng bản tin tích lũy: `5.000 cảm biến * (3.600s / 30s) = 600.000 bản tin` (tương đương ~612.000 bản tin nếu tính cả nhịp biến động).
  - Với 300 Gateway xả đồng thời ở tốc độ 27 msg/s (tổng thông lượng xả toàn hệ thống ≈ 8.100 msg/s):
    `Thời gian xả hết backlog 1h = 612.000 / 8.100 ≈ 75,5 giây ≈ 1,26 phút`.
- **Kịch bản 2: Backlog 24 giờ của một hộ (17 cảm biến/gateway):**
  - Số lượng bản tin tích lũy: `17 cảm biến * (86.400s / 30s) = 48.960 bản tin` (~24,1 MB).
  - Với tốc độ xả chuẩn 27 msg/s:
    `Thời gian xả hết backlog 24h của 1 hộ = 48.960 / 27 ≈ 1.813 giây ≈ 30,2 phút`.
  - Nếu áp dụng cơ chế Adaptive (chỉ 1 hộ mất mạng, Cloud cho phép tăng tốc lên 100 msg/s): thời gian xả rút ngắn chỉ còn `48.960 / 100 ≈ 489 giây ≈ 8,15 phút`.

### 4.3. Định lượng Thất bại của Phương án 1 (Xả không giới hạn)
- Nếu xả không giới hạn (ví dụ đọc lô 50 bản tin/100ms = 500 msg/s/gateway):
  - Khi 300 Gateway cùng có mạng: lưu lượng ồ ạt đổ về Broker đạt: `300 * 500 = 150.000 msg/s` (hoặc lên tới `300.000 msg/s` nếu Gateway mở đa luồng không throttle).
  - Con số `150.000 msg/s` vượt gấp **18 lần** tải thiết kế tối đa của cụm Ingestion v2 (8.333 msg/s) và vượt gấp **60 lần** khả năng chịu tải của cụm đơn v1 (2.500 msg/s).
  - **Hệ quả thực tế (dẫn chứng từ Test 3 Scalability):**
    - Hàng đợi TCP socket buffer của MQTT Broker cạn kiệt, tỷ lệ rớt kết nối tăng vọt.
    - CPU của Stream Processor chạm 100%, Consumer Lag trong hàng đợi tăng đột biến (> 15.000 ms).
    - Bộ đệm RAM phình to gây tràn bộ nhớ, kích hoạt Linux OOM-Killer làm sập tiến trình Ingestion.
    - Làm tê liệt kênh điều khiển van khẩn cấp (QAS-02B) và trễ các cảnh báo nguy kịch (QAS-05) lên tới hàng chục phút.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án
* **Phương án 1 (Immediate + Unbounded Flush):** Đơn giản nhất nhưng chắc chắn làm sập Ingestion do Thundering Herd (150.000 msg/s >> 8.333 msg/s).
* **Phương án 2 (Fixed-interval Retry):** Giảm tải ban đầu nhưng nếu 300 Gateway mất mạng cùng lúc do trạm BTS khu vực gặp sự cố, chu kỳ cố định 10s vẫn tạo ra các đợt sóng va chạm đồng bộ lặp lại mỗi 10 giây.
* **Phương án 3 (Full Jitter + Rate-Limited Batch 25 msg/s) [CHỌN]:** 
  - Đảm bảo tải nạp luôn nằm dưới 8.333 msg/s, an toàn tuyệt đối cho Ingestion.
  - Được tham số hóa qua biến môi trường `SYNC_BATCH_SIZE` và `SYNC_INTERVAL_SEC`.
  - Đánh đổi (Trade-off): Thời gian đồng bộ dữ liệu quá khứ kéo dài tối đa ~30 phút cho 24h mất mạng, chấp nhận để bảo vệ tính sẵn sàng và thời gian thực của toàn hệ thống.
