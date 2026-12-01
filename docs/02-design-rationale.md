# Giai đoạn 2: Thiết kế Kiến trúc và Biện luận (Architecture Design Rationale)
## Dự án: AgriSense — Hệ thống IoT Nông nghiệp Thông minh Giám sát & Điều khiển Tưới tự động

---

## Mục lục
1. [Tổng quan & Phương pháp luận Thiết kế](#1-tổng-quan--phương-pháp-luận-thiết-kế)
2. [Thách thức A: Phân chia Biên – Cổng biên – Đám mây & Store-and-Forward](#thách-thức-a-phân-chia-biên--cổng-biên--đám-mây--store-and-forward)
3. [Thách thức B: Xử lý Luồng & Lưu trữ Dữ liệu Chuỗi thời gian (TSDB)](#thách-thức-b-xử-lý-luồng--lưu-trữ-dữ-liệu-chuỗi-thời-gian-tsdb)
4. [Thách thức C: Quản lý Trạng thái Thiết bị (Device Shadow / Digital Twin)](#thách-thức-c-quản-lý-trạng-thái-thiết-bị-device-shadow--digital-twin)
5. [Thách thức D: Bảo mật Toàn diện (Provisioning, Chống Replay, OTA, RBAC)](#thách-thức-d-bảo-mật-toàn-diện-provisioning-chống-replay-ota-rbac)
6. [Thách thức E: Khả năng Tương tác Đa nhà cung cấp (Interoperability & ACL)](#thách-thức-e-khả-năng-tương-tác-đa-nhà-cung-cấp-interoperability--acl)
7. [Thách thức F: Đường ống Cảnh báo Đa kênh Thời gian thực (App + Zalo OA/ZNS)](#thách-thức-f-đường-ống-cảnh-báo-đa-kênh-thời-gian-thực-app--zalo-oazns)
8. [Thách thức G: Nhật ký Canh tác Bất biến & Truy xuất Nguồn gốc (Traceability)](#thách-thức-g-nhật-ký-canh-tác-bất-biến--truy-xuất-nguồn-gốc-traceability)
9. [Bảng Ma trận Truy vết Kiến trúc Toàn diện (QAS → Tactic → Component)](#9-bảng-ma-trận-truy-vết-kiến-trúc-toàn-diện-qas--tactic--component)

---

## 1. Tổng quan & Phương pháp luận Thiết kế

Tài liệu này trình bày các quyết định thiết kế kiến trúc và biện luận kỹ thuật (Architecture Design Rationale) cho hệ thống **AgriSense**. Mọi lựa chọn công nghệ và cấu trúc trong tài liệu này **bắt buộc phải gắn liền với các Kịch bản Thuộc tính Chất lượng (Quality Attribute Scenarios - QAS)** đã xác lập tại Giai đoạn 1 (tài liệu [M1-architectural-drivers.md](M1-architectural-drivers.md)), tuyệt đối không lựa chọn theo cảm tính hay xu hướng công nghệ nhất thời.

### Danh mục 7 Kịch bản QAS Nền tảng làm căn cứ đối soát (`QAS-01, 02A, 02B, 03, 04, 05, 06`):
- **QAS-01 (Availability / Resilience):** Nông trại tự vận hành điều khiển van tưới cục bộ khi mất kết nối WAN/Cloud; lưu trữ không mất mát dữ liệu telemetry trong tối thiểu **24 giờ** gián đoạn mạng *(72 giờ là mục tiêu dự phòng mở rộng, chưa kiểm chứng; chưa đo độ trễ đóng rơ-le phần cứng)*.
- **QAS-02A (Scalability — Ingestion):** Hệ thống chịu tải chuẩn từ 5.000 đến 50.000 cảm biến (thông lượng 167 đến 1.667 msg/s), thời gian xử lý luồng p95 < 500 ms, tỷ lệ rớt gói 0%, và có cơ chế chống xung xả đệm Thundering Herd.
- **QAS-02B (Performance — Command Latency):** Lệnh điều khiển mở/đóng van từ App/Dashboard tới thiết bị biên hoàn tất với độ trễ **p99 ≤ 3 giây** (kiểm chứng với cỡ mẫu N ≥ 1.000 lệnh ở bài đo end-to-end).
- **QAS-03 (Security & Trust):** Ngăn chặn 100% (0/500 tấn công được chấp nhận) các lệnh điều khiển van giả mạo (Rogue Command), chống tấn công phát lại (Anti-replay), cập nhật firmware ký số an toàn (OTA), và phân quyền đa người dùng nghiêm ngặt.
- **QAS-04 (Modifiability / Interoperability):** Dễ dàng cắm ghép thiết bị của ≥ 2 nhà cung cấp (MQTT, HTTP REST) với **0 dòng code sửa đổi** ở lõi xử lý luồng (Stream Processor), TSDB hay Device Shadow — chỉ thêm Adapter mới.
- **QAS-05 (Alert Timeliness & Noise Control):** Cảnh báo sự cố vượt ngưỡng (độ ẩm khô kiệt, nhiệt độ > 40°C, pin < 15%) và **thiết bị mất tín hiệu** (chu kỳ 30s, ngưỡng missed-heartbeat) đến lúc gọi sang Zalo API trong thời gian ≤ 1 phút (60 giây), có cơ chế lọc nhiễu và phân biệt *Gateway offline* với *Sensor offline*.
- **QAS-06 (Data Integrity & Traceability):** Nhật ký canh tác phục vụ đơn vị thu mua và kiểm định chất lượng (VietGAP/GlobalGAP) phải bất biến (Append-only Hash-chain), hỗ trợ xác thực bằng chứng số và cung cấp giao diện tra cứu chỉ đọc an toàn *(kèm ghi chú rủi ro neo head hash ra ngoài)*.

---

## Thách thức A: Phân chia Biên – Cổng biên – Đám mây & Store-and-Forward

### 1. Nêu vấn đề (Problem Statement)
Hạ tầng viễn thông tại các vùng nông nghiệp Việt Nam (Tây Nguyên, Đồng bằng sông Cửu Long) thường xuyên gặp sự cố mất điện lưới, đứt cáp quang hoặc nghẽn sóng 4G/LTE kéo dài từ vài giờ đến nhiều ngày. Cây trồng (như sầu riêng, cà phê, dưa lưới nhà màng) có độ nhạy cảm cao với ẩm độ rễ: nếu đất khô kiệt mà van tưới không mở kịp thời, cây sẽ sốc nhiệt và héo úa; ngược lại, nếu van mở mà không đóng được sẽ gây úng thối rễ và lãng phí điện nước.
Do đó:
1. Logic điều khiển tưới sống còn phải phản ứng tức thời (< 2 giây) ngay tại hiện trường mà không phụ thuộc vào kết nối Internet.
2. Dữ liệu cảm biến vẫn tiếp tục được thu thập trong suốt thời gian mất mạng; thiết bị không được làm tràn bộ nhớ (RAM/Flash) và không được làm mất bất kỳ bản tin nào.
3. Khi kết nối Internet khôi phục, hiện tượng hàng loạt cổng biên đồng loạt xả bộ đệm (hiện tượng **Thundering Herd**) có nguy cơ đánh sập máy chủ Cloud Ingestion, gây trùng lặp bản tin hoặc xáo trộn thứ tự thời gian.

---

### 2. Liệt kê các phương án kiến trúc (Alternatives)

- **Phương án A1: Kiến trúc Tập trung Đám mây (Cloud-Centric Architecture)**
  - *Mô tả:* Các cảm biến và cơ cấu chấp hành (van, máy bơm) kết nối trực tiếp hoặc qua gateway chuyển tiếp đơn giản (dumb forwarder) lên Cloud qua 4G/NB-IoT. Mọi dữ liệu telemetry được Cloud xử lý; Rule Engine trên Cloud ra quyết định và gửi lệnh bật/tắt van xuống.
- **Phương án A2: Kiến trúc Biên Dày / Thiết bị Tự trị Đơn lẻ (Thick Edge / Fully Distributed Smart Nodes)**
  - *Mô tả:* Từng vi điều khiển cảm biến và van (ESP32, STM32) tự trang bị EEPROM/SD Card, tự tích hợp logic so sánh ngưỡng và tự kích hoạt relay đóng/mở van độc lập không cần gateway trung gian.
- **Phương án A3: Kiến trúc Phân tầng Biên - Cổng biên - Đám mây kết hợp Store-and-Forward SQLite/WAL & Outbox Pattern (Edge-Gateway-Cloud Hybrid) [CHỌN]**
  - *Mô tả:* 
    - **Cảm biến mỏng (Thin Sensors):** Đo đạc và truyền tin không dây tầm ngắn (LoRa/Zigbee/RS485-Modbus) về Cổng biên nông trại (`edge-gateway`).
    - **Cổng biên (`edge-gateway` - Raspberry Pi / Industrial IPC):** Chạy tiến trình **Local Rule Engine** cục bộ phản hồi tức thời < 2 giây; tích hợp cơ sở dữ liệu nhúng **SQLite ở chế độ WAL (Write-Ahead Logging)** vận hành theo **Transactional Outbox Pattern** để đệm dữ liệu bền vững xuống thẻ nhớ công nghiệp eMMC/SD khi mất mạng.
    - **Đám mây (`cloud-ingestion`):** Quản lý bức tranh tổng thể, huấn luyện mô hình học máy tối ưu lịch tưới, đồng bộ cấu hình luật xuống Gateway, và lưu trữ dữ liệu lịch sử dài hạn.

---

### 3. Ma trận so sánh & Biện luận theo QAS

| Tiêu chí Đánh giá (gắn với QAS) | PA A1: Cloud-Centric | PA A2: Thiết bị Tự trị (Thick Edge) | PA A3: Edge-Gateway-Cloud (SQLite WAL) [CHỌN] |
| :--- | :---: | :---: | :---: |
| **QAS-01: Tính sẵn sàng & Tự trị khi mất WAN (Availability)** | **Kém (1/5):** Mất Internet là tê liệt hoàn toàn, van không thể tự mở/đóng. | **Tốt (4/5):** Thiết bị tự chạy được nhưng khó phối hợp đa cảm biến trong khu vực. | **Xuất sắc (5/5):** Gateway phối hợp logic nhiều cảm biến, tự trị 100% khi mất WAN *(chưa đo độ trễ rơ-le vật lý)*. |
| **QAS-01: Chống mất mát dữ liệu trong 24h (Data Durability)** | **Kém (1/5):** Drop toàn bộ telemetry khi mất kết nối mạng. | **Trung bình (2/5):** Thẻ nhớ gắn trên node cảm biến dễ hỏng do ẩm ướt ngoài đồng, dung lượng chip nhỏ. | **Xuất sắc (5/5):** SQLite WAL đệm bền vững trên Gateway công nghiệp đủ 24h (mở rộng 72h), chịu lỗi mất điện đột ngột. |
| **QAS-02A: Kiểm soát Tải đỉnh & Chống nghẽn (Scalability)** | **Trung bình (3/5):** Không có đệm nên không có Thundering Herd, nhưng Cloud chịu tải liên tục. | **Kém (2/5):** Hàng nghìn node độc lập cùng xả mạng gây nghẽn nghiêm trọng không kiểm soát được. | **Xuất sắc (5/5):** Gateway kiểm soát xả đệm theo lô (batching) kèm Jittered Backoff, bảo vệ Cloud. |
| **Chi phí Phần cứng & Bảo trì (Cost & Maintainability)** | **Thấp (4/5):** Node rẻ, nhưng cước phí SIM 4G cho từng node cực kỳ đắt đỏ. | **Kém (2/5):** Node đắt tiền, khó cập nhật thuật toán đồng loạt cho hàng nghìn vi điều khiển. | **Tốt (4/5):** Node cảm biến rẻ (dùng LoRa/Zigbee không tốn cước SIM), Gateway tập trung dễ bảo trì. |
| **Độ tin cậy Transaction (ACID)** | **Không có tại biên** | **Rất yếu (ghi raw flash dễ hỏng)** | **Rất cao (SQLite WAL full ACID)** |

---

### 4. Chọn phương án và Lý do kỹ thuật
**Chọn Phương án A3.**
*Lý do:*
1. **Đáp ứng triệt để QAS-01:** Đảm bảo tính mạng cây trồng nhờ Local Rule Engine tại Gateway tự trị hoàn toàn khi mất WAN *(chưa đo độ trễ rơ-le phần cứng)*, không phụ thuộc kết nối Internet.
2. **Đảm bảo toàn vẹn dữ liệu:** SQLite WAL cung cấp cơ chế ghi tuần tự cực nhanh, không gây lock giữa luồng đọc và ghi (concurrency cao), bảo vệ dữ liệu toàn vẹn ngay cả khi mất điện đột ngột (nhờ cờ `PRAGMA synchronous = NORMAL;`).
3. **Hiệu quả kinh tế vượt trội:** Gom cụm hàng trăm cảm biến qua sóng nội bộ LoRa/Zigbee về 1 Gateway, chỉ cần duy trì 1 đường truyền mạng (Ethernet hoặc 1 SIM 4G công nghiệp) thay vì gắn module viễn thông đắt đỏ cho từng cảm biến đơn lẻ.

---

### 5. Thiết kế Kỹ thuật Chi tiết: Tính toán Kích thước Buffer 24h & Chính sách Đồng bộ

#### a. Tính toán định lượng dung lượng bộ đệm cho 1.000 cảm biến trong 24 giờ
- **Số lượng cảm biến (N):** 1.000 cảm biến (độ ẩm đất, nhiệt độ, EC, ánh sáng).
- **Tần suất gửi tin (f):** 2 bản tin/phút/cảm biến (tức mỗi 30 giây gửi 1 bản tin).
- **Tổng số bản tin sinh ra trong 24 giờ (M_24h):**
  - **Kích thước bản tin thực đo từ Simulator & SQLite WAL (`sensor-simulator/main.py` + `sqlite_outbox.py`):**
    - Payload JSON thật của Vendor A (đo UTF-8): **256 bytes** *(Vendor B: 264 bytes)*.
      ```json
      {"message_id":"msg_sensor_0042_10452_a1b2c3d4","device_id":"sensor_0042","seq_num":10452,"timestamp":1795015412.1,"soil_moisture":34.2,"temperature":28.3,"humidity":75.0,"battery_pct":98.0,"zone":"Zone_A_SauRieng","vendor":"vendor_a"}
      ```
    - **Điều kiện đo SQLite WAL thực tế:** `PRAGMA page_size = 4096` bytes, `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`; bảng `outbox_telemetry` gồm 8 cột (`id`, `message_id UNIQUE`, `device_id`, `seq_num`, `payload`, `status`, `created_at`, `retry_count`) và **3 index** (`sqlite_autoindex` trên `message_id`, `idx_outbox_status_id(status, id)`, `idx_outbox_device_seq(device_id, seq_num)`). Đo trên N = 500 bản ghi thật sau `PRAGMA wal_checkpoint(TRUNCATE)` cho tổng kích thước file `245.760 bytes` (lưu ý: cỡ file SQLite tăng theo bội số nguyên của page 4 KB = 4096 B, nên giá trị 491,5 B/bản ghi đo trên N = 500 đã bao gồm phần phân mảnh cuối page) → ≈ 236 bytes/dòng overhead.
    - **Chốt MỘT kích thước bản ghi dùng xuyên suốt toàn dự án:** **S_record = 492 bytes/bản ghi** *(làm tròn kỹ thuật: 500 bytes; đơn vị thập phân SI: 1 MB = 10^6 B, 1 GB = 10^9 B).*
  - **Tính toán dung lượng Buffer 24 giờ theo 2 mức tải:**
    1. **(a) Mức thực tế theo từng hộ nông dân** (5.000 thiết bị / 300 hộ ≈ 17 thiết bị/Gateway):
       - Số bản tin 24h: M_24h,hộ = 17 × 2 × 60 × 24 = 48.960 bản tin/ngày.
       - Dung lượng 24h: V_24h,hộ = 48.960 × 492 B = 24.088.320 B ≈ 24,1 MB/ngày *(mục tiêu mở rộng 72h: ≈ 72 MB, chưa kiểm chứng)*.
    2. **(b) Mức Worst-case Simulator** (1.000 cảm biến dồn qua 1 Gateway duy nhất):
       - Số bản tin 24h: M_24h,max = 1.000 × 2 × 60 × 24 = 2.880.000 bản tin/ngày.
       - Dung lượng 24h: V_24h,max = 2.880.000 × 492 B = 1.416.960.000 B ≈ 1,42 GB/ngày *(mục tiêu mở rộng 72h: ≈ 4,25 GB, chưa kiểm chứng)*.
- *Kết luận phần cứng:* Gateway sử dụng thẻ nhớ microSD công nghiệp chuẩn High-Endurance hoặc eMMC tối thiểu 16 GB (khuyên dùng 32 GB). Ở mức thực tế từng hộ (24,1 MB/ngày) chỉ chiếm < 0,2%; ngay cả ở worst-case 1.000 cảm biến/1 gateway (1,42 GB/ngày) cũng chỉ chiếm ≈ 8,9% thẻ 16 GB, hoàn toàn an toàn trong 24 giờ cam kết của **QAS-01**.

#### b. Vận hành Transactional Outbox Pattern & SQLite WAL
- Kích hoạt chế độ WAL tối ưu hiệu năng I/O trên Gateway:
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA temp_store = MEMORY;
  PRAGMA busy_timeout = 5000;
  ```
- Tiến trình nhận tin từ cảm biến (Ingestion Worker) thực hiện transaction ghi chèn dữ liệu vào bảng `outbox_telemetry` với trạng thái `PENDING`. Luồng này chạy độc lập hoàn toàn, không bao giờ bị nghẽn bởi tiến trình mạng.
- Tiến trình gửi tin (Dispatcher Worker) liên tục đọc các bản ghi `PENDING` theo từng khối lô (Batch size = 100 bản tin), chuyển trạng thái sang `IN_FLIGHT` và gửi qua MQTT Client lên Cloud.

#### c. Chính sách Retry, Thundering Herd, Dedup & Bảo toàn Thứ tự (Ordering)
- **Retry với Exponential Backoff & Full Jitter:**
  Khi mất kết nối Cloud, Dispatcher Worker tạm dừng và thực hiện thăm dò mạng. Khi kết nối Internet vừa phục hồi, tránh xả đệm ồ ạt bằng công thức tính thời gian chờ ngẫu nhiên:
  T_retry = random(0, \min(T_max, T_base × 2^attempt))
  Với T_base = 1 giây, T_max = 60 giây. Tránh đồng bộ hóa đỉnh xung nhịp mạng giữa các nông trại lân cận.
- **Xả đệm theo Lô giới hạn (Rate-limited Batch Flushing):**
  Giới hạn thông lượng xả buffer tối đa 100 msg/s tại mỗi Gateway để không làm quá tải CPU Gateway và Broker Cloud.
- **Idempotency & Dedup tại Cloud Ingestion:**
  Mỗi bản tin mang cặp khóa định danh duy nhất: `(device_id, seq_num)`. Cloud Ingestion duy trì Redis Caching Set hoặc Bảng Unique Constraint trên DB trong cửa sổ trượt 7 ngày. Nếu bản tin bị gửi lặp lại do lỗi mạng ACK thất lạc, Cloud tự động nhận diện và bỏ qua (drop duplicate) nhưng vẫn trả ACK để Gateway xóa bản ghi khỏi SQLite.
- **Bảo toàn Thứ tự (Message Ordering):**
  Mỗi bản tin mang `seq_num` tăng đơn điệu do Gateway/Device cấp phát kèm `ts` (UTC timestamp). Tại Cloud Ingestion, dữ liệu được sắp xếp lại dựa trên `(device_id, seq_num)` trong bộ nhớ đệm trượt 10 giây trước khi ghi vào TSDB, đảm bảo biểu đồ phân tích không bị hiện tượng "nhảy ngược thời gian".

---

### 6. Tactics & Patterns áp dụng
- **Tactic:** Local Autonomy (Fault Tolerance / Availability), Outbox Buffering (Data Integrity), Heartbeat & Retry with Jitter (Fault Recovery).
- **Pattern:** Transactional Outbox Pattern, Store-and-Forward Pattern, Idempotent Consumer Pattern.
- **Truy vết:** **QAS-01**, **QAS-02A**.

---

## Thách thức B: Xử lý Luồng & Lưu trữ Dữ liệu Chuỗi thời gian (TSDB)

### 1. Nêu vấn đề (Problem Statement)
Hệ thống AgriSense được thiết kế để mở rộng từ giai đoạn đầu (5.000 thiết bị) lên quy mô thương mại hóa toàn quốc (50.000 thiết bị cảm biến và van điều khiển). Dữ liệu telemetry chuỗi thời gian đổ về liên tục với thông lượng lớn.
Thách thức đặt ra:
1. Kiến trúc xử lý luồng phải đáp ứng đồng thời hai nhu cầu nghiệp vụ trái ngược:
   - **Xử lý thời gian thực (Speed):** Phát hiện bất thường (ví dụ: độ ẩm tụt đột ngột) để kích hoạt cảnh báo < 500 ms.
   - **Xử lý phân tích lịch sử (Batch/Analytical):** Tổng hợp thống kê nông học theo tuần, tháng, vụ mùa để nông dân so sánh năng suất cây trồng.
2. Lựa chọn Message Broker đủ khả năng chịu tải hàng chục nghìn kết nối đồng thời với độ trễ thấp và tài nguyên tối ưu.
3. Cơ sở dữ liệu chuỗi thời gian (TSDB) phải tối ưu hóa tốc độ ghi chèn dữ liệu cao, đồng thời hỗ trợ nén dung lượng và tự động tổng hợp (downsampling) để giảm chi phí lưu trữ máy chủ trong nhiều năm canh tác.

---

### 2. Tính toán Thông lượng Dữ liệu (Throughput Calculations)

| Tham số Tính toán | Giai đoạn 1: 5.000 Thiết bị | Giai đoạn 2: 50.000 Thiết bị |
| :--- | :---: | :---: |
| **Tần suất gửi tin trung bình** | 2 msg/phút/thiết bị | 2 msg/phút/thiết bị |
| **Thông lượng Trung bình (Normal Throughput)** | (5.000 × 2) / (60) ≈ 166,67 msg/s ≈ 167 msg/s | (50.000 × 2) / (60) ≈ 1.666,67 msg/s ≈ 1.667 msg/s |
| **Băng thông mạng Ingestion (256B JSON thật/msg)** | 167 × 256 B ≈ 42,7 KB/s = 0,34 Mbps | 1.667 × 256 B ≈ 426,7 KB/s = 3,41 Mbps |
| **Hệ số Tải đỉnh khi xả đệm Thundering Herd (× 5, xét ở v2)** | ≈ 833 msg/s | ≈ 8.333 msg/s |
| **Băng thông mạng tại Tải đỉnh (× 5)** | ≈ 213 KB/s = 1,71 Mbps | ≈ 2,13 MB/s = 17,1 Mbps |
| **Tổng số bản ghi sinh ra mỗi ngày** | 14.400.000 records/ngày | 144.000.000 records/ngày |
| **Dung lượng đĩa ghi thô/ngày (492B/record thực đo, chưa nén)** | ≈ 7,08 GB/ngày | ≈ 70,8 GB/ngày |
| **Dung lượng sau khi nén Columnar (tỷ lệ 90%)** | ≈ 0,71 GB/ngày ≈ 21,2 GB/tháng | ≈ 7,08 GB/ngày ≈ 212 GB/tháng |

---

### 3. So sánh Kiến trúc Xử lý: Lambda vs. Kappa

- **Lambda Architecture:** Chia tách 2 đường ống độc lập: Batch Layer (lưu raw data lên HDFS/S3, chạy MapReduce/Spark định kỳ) và Speed Layer (xử lý streaming qua Storm/Flink). Sau đó hợp nhất dữ liệu tại Serving Layer.
  - *Nhược điểm chí mạng:* Phải duy trì hai bộ mã nguồn (codebase) khác nhau cho cùng một logic tổng hợp số liệu; thường xuyên bị lệch số liệu (drift) giữa batch và stream; chi phí vận hành hạ tầng gấp đôi.
- **Kappa Architecture [CHỌN]:** Mọi dữ liệu telemetry đi qua một đường ống duy nhất: **Stream Ingestion Backbone (Kafka/Redpanda)**. Toàn bộ logic tính toán thời gian thực lẫn tổng hợp thống kê được thực hiện bởi cùng một Stream Processing Engine. Khi cần tái tính toán dữ liệu lịch sử (reprocess), hệ thống chỉ cần tua lại (replay offset) từ đầu luồng lưu trữ bất biến của Kafka.
  - *Ưu điểm:* Đơn giản hóa kiến trúc, chỉ duy trì 1 codebase duy nhất, loại bỏ hoàn toàn hiện tượng lệch dữ liệu, đáp ứng xuất sắc p95 < 500 ms của QAS-02A.

---

### 4. So sánh & Lựa chọn Message Broker

| Tiêu chí Đánh giá | Eclipse Mosquitto | EMQX (Distributed MQTT) [CHỌN INGESTION] | Apache Kafka [CHỌN BACKBONE] |
| :--- | :---: | :---: | :---: |
| **Bản chất công nghệ** | C, đơn luồng (Single-threaded) | Erlang/OTP, phân tán cao | Java/Scala, Distributed Commit Log |
| **Khả năng chịu tải kết nối đồng thời** | Kém (< 10.000 client) | Xuất sắc (> 1.000.000 client đồng thời) | Không tối ưu cho kết nối IoT client trực tiếp |
| **Hỗ trợ giao thức IoT (MQTT v3.1/v5)** | Tốt (Cơ bản) | Xuất sắc (MQTT 5.0, Rule Engine nội bộ) | Cần MQTT Proxy bổ trợ bên ngoài |
| **Khả năng Lưu trữ & Replay dữ liệu** | Không có (chỉ lưu RAM) | Có đệm tạm thời (Buffer) | Xuất sắc (Lưu trữ bất biến, replay offset) |
| **Đánh giá phù hợp với AgriSense** | Phù hợp test môi trường nhỏ | **Lựa chọn số 1 làm Edge/DMZ Ingestion Gateway** | **Lựa chọn số 1 làm Event Streaming Backbone** |

*Quyết định Tích hợp Phân tầng:*
Sử dụng mô hình phối hợp **EMQX làm Lớp biên đón kết nối (IoT Edge Broker)** kết nối trực tiếp với hàng nghìn Gateway/Device qua giao thức MQTT bảo mật mTLS; EMQX sử dụng Data Bridge tích hợp sẵn để đẩy luồng tin vào **Apache Kafka** làm xương sống phân phối sự kiện cho các dịch vụ nội bộ (Stream Processor, Rule Engine, Alert Service, TSDB Sink).

---

### 5. So sánh & Lựa chọn Cơ sở Dữ liệu Chuỗi thời gian (TSDB)

| Tiêu chí Đánh giá | InfluxDB (v2 / v3) | ClickHouse | TimescaleDB [CHỌN] |
| :--- | :---: | :---: | :---: |
| **Nền tảng cốt lõi** | Custom TSM Engine / IOx Rust | Columnar DBMS (C++) | PostgreSQL Extension |
| **Khả năng JOIN với Bảng Quan hệ (RDBMS)** | Rất kém (Flux phức tạp, không hỗ trợ ACID chuẩn) | Khá (hỗ trợ Dictionary, JOIN bộ nhớ) | **Hoàn hảo (Full SQL, JOIN trực tiếp bảng Farm, Crop, User, RBAC)** |
| **Tốc độ ghi chèn (Insert Throughput)** | Cao (≈ 50.000 msg/s) | Cực cao (> 100.000 msg/s) | Rất cao (≈ 40.000 msg/s với Hypertables) |
| **Tỷ lệ nén dữ liệu (Data Compression)** | Tốt (≈ 80%) | Xuất sắc (> 90%) | **Xuất sắc (> 90% với Columnar Compression)** |
| **Downsampling Tự động** | Tác vụ chạy nền (Tasks) | Materialized Views | **Continuous Aggregates tự động cập nhật thời gian thực** |
| **Chi phí Vận hành & Hệ sinh thái** | Độc lập, công cụ riêng biệt | Cần kỹ năng quản trị chuyên sâu | **Tận dụng 100% công cụ PostgreSQL (DBeaver, Grafana, ORM)** |

*Lý do chọn TimescaleDB:*
1. Nông nghiệp đòi hỏi phân tích dữ liệu đa chiều: Phải JOIN liên tục giữa chỉ số cảm biến (chuỗi thời gian) với thông tin nông học quan hệ (loại cây trồng, giai đoạn sinh trưởng, lô đất, nông dân sở hữu, ma trận phân quyền RBAC). TimescaleDB xử lý việc này trong cùng 1 câu lệnh SQL chuẩn, không phải đồng bộ dữ liệu chéo giữa 2 hệ CSDL khác nhau.
2. Cơ chế **Continuous Aggregates** tự động hóa hoàn toàn việc downsampling phục vụ báo cáo vụ mùa mà không tốn tài nguyên truy vấn dữ liệu thô.

> **Ghi chú thực thi trong Prototype v1:** Để nguyên mẫu thực nghiệm có thể chạy độc lập, gọn nhẹ trên máy tính cá nhân/laptop cá nhân mà không đòi hỏi thêm 1 container TimescaleDB/PostgreSQL nặng nề (ngốn > 1 GB RAM và yêu cầu cấu hình kernel shared memory), module `TSDBStorage` trong `src/cloud-ingestion/tsdb/tsdb_storage.py` sử dụng **SQLite trong chế độ WAL Mode (`/data/cloud_tsdb.db`)** làm backend mô phỏng chuỗi thời gian nhúng. Toàn bộ thiết kế kiến trúc chuẩn sản xuất và bản v2 (ADR-004 & ADR-011) sử dụng CSDL TimescaleDB chính thức trên nền PostgreSQL.

---

### 6. Chính sách Downsampling & Lưu trữ Dữ liệu Vụ mùa (Data Retention Policy)

Nhằm tối ưu hóa chi phí lưu trữ đĩa cứng trong khi vẫn đảm bảo tra cứu phục vụ báo cáo mùa vụ nhiều năm:
- **Tầng 1: Dữ liệu Thô (Raw Telemetry - Độ phân giải 30s):**
  - Lưu trữ đầy đủ toàn bộ bản tin để phục vụ gỡ lỗi, phân tích chi tiết sự cố và huấn luyện mô hình AI điều khiển tưới.
  - Thời gian lưu trữ (**Retention**): 30 ngày.
  - Sau 7 ngày: Tự động kích hoạt nén Columnar (TimescaleDB Compression Policy) giúp giảm 90% dung lượng đĩa.
- **Tầng 2: Dữ liệu Tổng hợp 15 phút (15-Minute Aggregates):**
  - Tự động tính toán: `avg_moist`, `min_moist`, `max_moist`, `avg_temp`, `avg_hum`, `accumulated_water_liters`.
  - Phục vụ: Dashboard hiển thị biểu đồ tháng và báo cáo vụ mùa hiện tại.
  - Thời gian lưu trữ (**Retention**): 12 tháng (tương đương 3 - 4 vụ mùa).
- **Tầng 3: Dữ liệu Tổng hợp 1 Ngày (Daily Rollups):**
  - Tự động tính toán các chỉ số tích lũy: Tổng lượng nước tưới/ngày, số giờ nhiệt độ vượt ngưỡng, độ ẩm trung bình ngày.
  - Phục vụ: Báo cáo so sánh năng suất liên vụ (năm này qua năm khác), hồ sơ truy xuất nguồn gốc nông sản cho đơn vị thu mua.
  - Thời gian lưu trữ (**Retention**): Lưu trữ vĩnh viễn (5 - 10 năm). Dung lượng 1 ngày của 1 nông trại chỉ tốn ≈ 2 KB, hoàn toàn không ảnh hưởng tới chi phí lưu trữ.

---

### 7. Chiến lược Mở rộng Ngang (Horizontal Scaling via Partitioning)

Để hệ thống mở rộng mượt mà từ 5.000 lên 50.000 thiết bị mà không cần sửa đổi kiến trúc:
1. **Phân vùng Kafka (Topic Partitioning):**
   - Thiết kế Topic: `agrisense.telemetry.v1`.
   - Cấu hình khóa phân vùng: `partition_key = farm_id`.
   - *Lý do kỹ thuật:* Đảm bảo toàn bộ telemetry của các cảm biến trong cùng một trang trại luôn rơi vào cùng một Partition của Kafka. Nhờ đó, một Stream Worker chuyên trách sẽ tiêu thụ tuần tự (in-order) dữ liệu của trang trại đó, loại bỏ hoàn toàn xung đột trạng thái (race condition) khi cập nhật logic tưới.
   - Khi tăng số lượng thiết bị, chỉ cần tăng số partition của Kafka (ví dụ: từ 16 lên 64 partitions) và scale ngang số lượng container `stream-worker`.
2. **Phân vùng TimescaleDB (Hypertables Chunking):**
   - Phân chia Chunk đa chiều: theo thời gian (`time_interval = 7 days`) và theo không gian (`space_partition = farm_id`, 16 hash partitions).
   - Tốc độ ghi dữ liệu phân tán đều trên các chunk bộ nhớ, tránh tình trạng nghẽn I/O index của bảng đơn thông thường.

---

### 8. Tactics & Patterns áp dụng
- **Tactic:** Kappa Stream Processing (Latency Reduction), Continuous Materialized Aggregation (Performance), Horizontal Partitioning / Sharding (Scalability).
- **Pattern:** Publish-Subscribe Pattern, Distributed Commit Log Pattern, Tiered Data Storage Lifecycle Pattern.
- **Truy vết:** **QAS-02A**, **QAS-01**.

---

## Thách thức C: Quản lý Trạng thái Thiết bị (Device Shadow / Digital Twin)

### 1. Nêu vấn đề (Problem Statement)
Hệ thống điều khiển van tưới trong nông nghiệp đối mặt với các tình huống vật lý đặc thù:
- Nông dân sử dụng Mobile App để bấm lệnh "BẬT VAN TƯỚI LÔ A" trong khi Gateway của Lô A đang bị mất mạng (offline). Nếu dùng kết nối đồng bộ trực tiếp (RPC/HTTP), lệnh sẽ báo lỗi thất bại, gây ức chế cho người dùng.
- Khi Gateway có mạng trở lại: Nếu lệnh bật van được gửi từ 6 tiếng trước (lúc 10h trưa nắng gắt) nhưng đến 16h chiều mạng mới có lại, việc thực thi lệnh cũ sẽ làm ngập úng cây vào chiều tối (sai lệch thời điểm nông học).
- Xung đột trạng thái (State Conflict): Trong thời gian Gateway offline, Local Rule Engine tại Gateway đã tự động kích hoạt đóng van khẩn cấp vì phát hiện mưa lớn, nhưng trên Cloud Dashboard người dùng lại thấy van đang mở. Cần có cơ chế đồng bộ và phân giải xung đột trạng thái một cách tường minh và an toàn.

---

### 2. Mô hình Device Shadow: Desired – Reported – Delta

Kiến trúc triển khai dịch vụ `device-shadow-svc` theo mô hình chuẩn **Digital Twin / Device Shadow**:
```text
               +-------------------------------------------+
               |               DEVICE SHADOW               |
               |                                           |
  Mobile App ->|  desired:   {"valve_state": "ON"}         |
 (Cloud User)  |  reported:  {"valve_state": "OFF"}        |
               |  delta:     {"valve_state": "ON"}         |
               |  version:   142                           |
               |  command:   {ttl: 900s, ts: 1732000000}   |
               +-------------------------------------------+
                                     |
                          MQTT Delta Topic Publish
                                     v
               +-------------------------------------------+
               |           EDGE GATEWAY / ACTUATOR         |
               |  - Nhận Delta                             |
               |  - Kiểm tra TTL (còn hạn?)                |
               |  - Kiểm tra Local Safety (có mưa không?)  |
               |  - Thực thi vật lý (Rơ-le đóng/mở)        |
               |  - Gửi Reported Update lên Cloud          |
               +-------------------------------------------+
```

1. **Khối `desired`:** Trạng thái mong muốn do người dùng (Mobile App/Web) hoặc thuật toán AI trên Cloud yêu cầu.
2. **Khối `reported`:** Trạng thái thực tế hiện tại do Gateway/Cảm biến đọc được từ phần cứng và báo cáo lên.
3. **Khối `delta`:** Độ chênh lệch giữa `desired` và `reported`. Bất cứ khi nào desired \neq reported, hệ thống Shadow sẽ tự động phát sinh một sự kiện Delta và bắn gói tin xuống Edge Gateway qua MQTT topic:
   `agrisense/farms/{farm_id}/devices/{device_id}/shadow/update/delta`
4. **Trường `version`:** Số nguyên tăng đơn điệu (Monotonic Integer Counter) được quản lý tập trung tại `device-shadow-svc`. Mỗi lần thay đổi trạng thái (dù là `desired` hay `reported`), `version` sẽ tăng thêm 1 đơn vị.

---

### 3. Giải quyết Xung đột khi Thiết bị Kết nối lại: Last-Writer-Wins vs. Monotonic Versioning kết hợp Safety Override

| Tiêu chí | Last-Writer-Wins (LWW) dựa trên Timestamp | Monotonic Versioning + Edge Safety Priority [CHỌN] |
| :--- | :--- | :--- |
| **Nguyên lý hoạt động** | So sánh Wall-Clock Timestamp (t). Bản ghi nào có thời gian lớn hơn sẽ ghi đè. | Dựa vào số Version tuần tự kết hợp ma trận thẩm quyền an toàn (Safety Matrix). |
| **Rủi ro Lệch giờ (Clock Drift)** | **Cực kỳ nguy hiểm:** Đồng hồ RTC tại Gateway bị trôi hoặc mất pin CMOS dẫn đến ghi đè sai toàn bộ trạng thái. | **An toàn tuyệt đối:** Version là số đếm logic, không phụ thuộc vào độ chính xác của đồng hồ phần cứng. |
| **Xử lý Xung đột An toàn Cây trồng** | Kém: Lệnh người dùng vô tình ghi đè phán quyết an toàn của cảm biến đo mưa tại chỗ. | **Xuất sắc:** Quy định rõ quyền phủ quyết cục bộ (**Local Safety Override**). |

*Quy tắc Phân giải Xung đột (Conflict Resolution Rule):*
1. **Kiểm soát đồng thời lạc quan (Optimistic Concurrency Control):** Khi Gateway gửi bản tin cập nhật `reported`, bản tin phải đính kèm `expected_version`. Nếu `expected_version < shadow.version`, Cloud từ chối cập nhật và gửi lại trạng thái mới nhất cho Gateway đồng bộ lại.
2. **Nguyên tắc Ưu tiên An toàn Cục bộ (Edge Local Safety Override):**
   Trong trường hợp Gateway ngoại tuyến, nếu Local Rule Engine phát hiện điều kiện nguy hiểm (ví dụ: phát hiện mưa to hoặc rò rỉ áp lực ống nước), Gateway có quyền **tự đóng van và ghi đè trạng thái `reported.state = "OFF"`**.
   Khi kết nối lại, Gateway gửi bản tin Reported kèm cờ `override_reason = "LOCAL_RAIN_SAFETY_INTERLOCK"`. Cloud Device Shadow sẽ lập tức đồng bộ lại khối `desired` thành `"OFF"` để khớp với thực địa, đồng thời gửi thông báo giải thích rõ cho người dùng trên App.

---

### 4. Xử lý Lệnh Tưới khi Thiết bị Offline: Cơ chế Command TTL (Time-To-Live)

Để triệt tiêu hoàn toàn rủi ro "tưới nhầm giờ" sau khi mạng phục hồi:
- Mỗi lệnh điều khiển phát xuất từ người dùng đều bắt buộc đính kèm tham số **`command_ttl_seconds`** (mặc định: 900 giây = 15 phút).
- Cấu trúc bản tin điều khiển gửi qua Shadow:
  ```json
  {
    "command_id": "cmd-8842-9912",
    "target_actuator": "valve_zone_1",
    "action": "OPEN",
    "duration_minutes": 20,
    "issued_at": 1732000000,
    "ttl_seconds": 900
  }
  ```
- **Xử lý tại Edge Gateway:**
  Khi Gateway nhận được lệnh (ngay khi mạng vừa có lại), Gateway sẽ tính toán:
  \Delta t = t_current\_utc - t_issued\_at
  - **Nếu \Delta t ≤ ttl\_seconds:** Lệnh còn hiệu lực → Gateway thực thi mở van, sau đó báo cáo `reported.state = "OPEN"`.
  - **Nếu \Delta t > ttl\_seconds:** Lệnh đã hết hạn → Gateway **tự động hủy bỏ (Drop expired command)**, không mở van, và gửi bản tin phản hồi lên Cloud:
    `status = "EXPIRED_DROPPED"`, `reason = "Network reconnection delay exceeded 15m TTL"`.
  - Trên Mobile App của nông dân, trạng thái lệnh sẽ chuyển thành: *"Lệnh tưới đã hủy tự động do nông trại mất mạng quá 15 phút, vui lòng kiểm tra lại độ ẩm trước khi bật lại"*.

---

### 5. Tactics & Patterns áp dụng
- **Tactic:** Heartbeat State Reconciliation (Availability), Optimistic Concurrency Control (Consistency), Dead-Letter & Command Expiration (Safety).
- **Pattern:** Device Shadow Pattern, Digital Twin Pattern, Local Safety Interlock Pattern.
- **Truy vết:** **QAS-01**, **QAS-03**.

---

## Thách thức D: Bảo mật Toàn diện (Provisioning, Chống Replay, OTA, RBAC)

### 1. Nêu vấn đề (Problem Statement)
Thiết bị IoT nông nghiệp thường được lắp đặt ở không gian mở ngoài cánh đồng, không có hàng rào bảo vệ vật lý kiên cố.
Các nguy cơ an ninh hiện hữu:
1. Kẻ xấu có thể bắt trộm bản tin điều khiển trên sóng vô tuyến và phát lại (Replay Attack) để liên tục xả van tưới gây ngập úng và thiệt hại kinh tế.
2. Thiết bị giả mạo mạo danh cảm biến của nông trại để bơm dữ liệu sai lệch (Spoofing) nhằm đánh lừa hệ thống điều khiển tự động.
3. Kẻ tấn công can thiệp vào quá trình nạp phần mềm từ xa (OTA Update) để cài mã độc chiếm quyền điều khiển toàn bộ mạng lưới gateway nông trại.
4. Xung đột thẩm quyền: Đơn vị thu mua nông sản hoặc công nhân thời vụ có thể vô tình hoặc cố ý điều khiển đóng/mở van tưới trái phép.

---

### 2. So sánh Cơ chế Cấp phát (Provisioning) & Xác thực Thiết bị

| Tiêu chí So sánh | Token tĩnh / Pre-Shared Key (PSK) | Token HMAC động theo phần cứng | mutual TLS (mTLS) X.509 [CHỌN CHO GATEWAY] |
| :--- | :---: | :---: | :---: |
| **Cơ chế hoạt động** | Khóa bí mật dùng chung lưu tĩnh trong mã nguồn. | Token sinh động dựa trên Hardware UID + Secret. | Chứng chỉ số X.509 hai chiều giữa Client và Server. |
| **Khả năng chống giả mạo** | Rất yếu (Lộ mã nguồn là lộ toàn bộ hệ thống). | Tốt (Khóa riêng biệt từng thiết bị). | **Tuyệt đối (Private Key được bảo vệ, xác thực 2 chiều).** |
| **Khả năng thu hồi (Revocation)** | Rất khó khăn (phải đổi mã toàn bộ thiết bị). | Khá (vô hiệu hóa token trên cơ sở dữ liệu). | **Tức thời qua danh sách thu hồi CRL / OCSP Stapling.** |
| **Chi phí tính toán & Bộ nhớ** | Cực thấp (vài bytes, vài chu kỳ CPU). | Thấp (chỉ cần hàm băm SHA-256). | Yêu cầu CPU giải mã mã hóa khóa công khai (RSA/ECC). |
| **Lựa chọn triển khai** | Không sử dụng | Dành cho Node cảm biến cực nhỏ (LoRa/Zigbee) | **Bắt buộc áp dụng giữa Edge Gateway và Cloud Broker** |

*Chính sách Xác thực Phân tầng của AgriSense:*
- **Tầng Gateway ↔ Cloud Ingestion (EMQX):** Bắt buộc triển khai **mTLS (mutual TLS v1.3)** với thuật toán đường cong elip **ECDSA (secp256r1)**. Mỗi Gateway khi xuất xưởng được nạp một Chứng chỉ X.509 riêng biệt lưu trong phân vùng bảo mật. EMQX kiểm tra tính hợp lệ của chứng chỉ và đối soát Device ID trước khi cho phép kết nối MQTT.
- **Tầng Node Cảm biến ↔ Gateway:** Sử dụng cơ chế mã hóa mức liên kết phần cứng **AES-128-CCM** tích hợp sẵn của chuẩn LoRaWAN / Zigbee Pro.

---

### 3. Ký Lệnh Điều khiển & Chống Tấn công Phát lại (Anti-Replay Mechanism)

Để đảm bảo mọi lệnh điều khiển van xuất phát từ Cloud gửi xuống Gateway đều là lệnh thật và không thể bị kẻ xấu phát lại:
- **Cấu trúc Gói Lệnh Điều Khiển Có Chữ Ký (Signed Command Payload):**
  ```json
  {
    "cmd_id": "c7a8b9d0-1234-5678-9abc-def012345678",
    "target_device": "valve-dalat-01",
    "action": "OPEN",
    "duration_sec": 600,
    "timestamp": 1732000120,
    "nonce": "a9f3b8e7c1d2e3f4",
    "ttl_seconds": 300,
    "signature": "MEQCID...32bytes_ECDSA_P256_Signature..."
  }
  ```
- **Quy trình Xác minh 4 bước tại Edge Gateway (Zero-Trust Command Verification):**
  1. **Bước 1 — Kiểm tra Cửa sổ Thời gian (Timestamp Window):**
     Gateway tính chênh lệch giữa giờ Gateway (t_edge) và timestamp của lệnh. Nếu |t_edge - timestamp| > 300 giây → Từ chối ngay lập tức (Lệnh quá hạn hoặc clock lệch).
  2. **Bước 2 — Kiểm tra Nonce Chống Phát Lại (Anti-Replay Cache):**
     Gateway duy trì một cấu trúc bộ nhớ đệm trượt (Sliding Window In-Memory Cache) lưu các giá trị `nonce` đã nhận trong vòng 15 phút. Nếu `nonce` đã tồn tại trong danh sách → **Cảnh báo tấn công Replay Attack, hủy lệnh và kích hoạt còi báo động nội bộ**.
  3. **Bước 3 — Xác thực Chữ ký Số (Cryptographic Verification):**
     Gateway dùng Khóa công khai của Cloud Auth Server (đã lưu sẵn trên Gateway) để kiểm tra chữ ký số ECDSA/Ed25519 trên chuỗi hash của toàn bộ nội dung lệnh:
     Verify(Public\_Key, Hash(cmd\_id + action + timestamp + nonce), signature) == TRUE
     Nếu chữ ký sai lệch → Hủy lệnh (bảo vệ chống can thiệp tham số Man-in-the-Middle).
  4. **Bước 4 — Thực thi & Lưu Log Kiểm toán:**
     Ghi nhận lệnh hợp lệ vào sổ nhật ký SQLite và kích hoạt rơ-le van tưới.

---

### 4. Cập nhật Firmware Từ xa Ký số An toàn (Secure OTA via Ed25519)

Quá trình cập nhật phần mềm điều khiển từ xa (FOTA) cho Gateway và Node cảm biến tiềm ẩn nguy cơ biến thiết bị thành botnet. AgriSense thiết lập quy trình bảo vệ nghiêm ngặt:
- **Lựa chọn Thuật toán Ký số:** Sử dụng thuật toán đường cong EdDSA (**Ed25519**).
  - *Lý do kỹ thuật:* Ed25519 cung cấp độ bảo mật tương đương RSA-3072 bit nhưng kích thước khóa công khai chỉ 32 bytes và chữ ký chỉ 64 bytes; tốc độ xác thực chữ ký cực nhanh, tiêu hao cực ít RAM/CPU, tối ưu cho vi xử lý nhúng.
- **Quy trình Phân phối OTA:**
  1. Build Server tạo bản build firmware binary `firmware_v2.1.0.bin`.
  2. Dịch vụ bảo mật CI/CD ký số bằng Private Key (lưu trong Cloud KMS/Vault):
     Signature = Ed25519\_Sign(Private\_Key, SHA256(firmware\_bin))
  3. Gateway tải firmware qua kênh HTTPS kèm file metadata chứa mã băm SHA-256 và chữ ký Ed25519.
  4. Bootloader tại Gateway xác minh chữ ký thành công trước khi ghi vào phân vùng khởi động dự phòng (**A/B Partitioning System**).
  5. Gateway khởi động lại vào phân vùng mới. Nếu trong 3 phút không xác nhận tự kiểm tra thành công (Self-test Watchdog), hệ thống tự động quay lui (Rollback) về phân vùng cũ an toàn.

---

### 5. Ma trận Phân quyền Truy cập (RBAC Matrix)

Hệ thống thiết lập ma trận kiểm soát truy cập dựa trên vai trò (Role-Based Access Control) cho 4 nhóm đối tượng người dùng chính:

| Nhóm Vai trò (Role) | Đối tượng thực tế | Quyền Hạn Chi tiết & Phạm vi (Scope) |
| :--- | :--- | :--- |
| **Nông dân (Farmer / Owner)** | Chủ vườn, người trực tiếp canh tác | - Xem toàn bộ telemetry thời gian thực thuộc nông trại của mình.<br>- Ra lệnh bật/tắt van thủ công, thiết lập lịch tưới.<br>- Nhận cảnh báo nguy kịch qua App/Zalo.<br>- *Không có quyền can thiệp vào trang trại khác.* |
| **Kỹ sư Nông nghiệp (Agronomist)** | Chuyên gia tư vấn kỹ thuật, viện nghiên cứu | - Xem dữ liệu phân tích đất, thời tiết, lịch sử tưới tiêu.<br>- Hiệu chỉnh công thức ngưỡng cảm biến (Set moisture threshold).<br>- *Không có quyền ra lệnh đóng/mở van trực tiếp ngoài hiện trường.* |
| **Ban Quản trị HTX (Co-op Admin)** | Hợp tác xã, liên minh nông nghiệp | - Xem báo cáo tổng hợp diện rộng (sản lượng nước, cảnh báo khô hạn vùng).<br>- Phê duyệt cấp phát Gateway/Thiết bị mới vào hệ sinh thái.<br>- Quản lý tài khoản nông dân thành viên. |
| **Đơn vị Thu mua (Buyer / Inspector)** | Doanh nghiệp xuất khẩu, siêu thị, thanh tra VietGAP | - **Quyền xem CHỈ ĐỌC (Read-Only Scoped Access).**<br>- Chỉ được truy cập dữ liệu nhật ký canh tác (lịch sử tưới, chứng chỉ bón phân) gắn liền với Mã lô hàng (Batch QR Code) được cấp phép.<br>- *Tuyệt đối không xem được số liệu nội bộ khác và không có quyền điều khiển.* |

---

### 6. Tactics & Patterns áp dụng
- **Tactic:** Authenticate Actors (mTLS), Authorize Actors (RBAC), Verify Message Integrity (Ed25519 Signatures), Resist Replay Attacks (Nonce + Timestamp Window), Maintain Audit Trail (Command Log).
- **Pattern:** Secure Boot / Dual-Partition A/B Pattern, Nonce-based Anti-Replay Pattern, Least Privilege Access Pattern.
- **Truy vết:** **QAS-03**, **QAS-01**.

---

## Thách thức E: Khả năng Tương tác Đa nhà cung cấp (Interoperability & ACL)

### 1. Nêu vấn đề (Problem Statement)
Trong thực tế triển khai, một hợp tác xã nông nghiệp không bao giờ sử dụng thiết bị đồng nhất của một hãng duy nhất:
- **Cảm biến Đất Vendor A:** Sử dụng chuẩn truyền thông MQTT công nghiệp, gửi payload JSON nén dạng mã hóa riêng: `{"s_id": "SN_01", "v": 45.2, "t": 28.1, "c": 1204}`.
- **Trạm Thời tiết Vendor B:** Thiết bị ngoại nhập chỉ hỗ trợ gửi dữ liệu qua HTTP Webhook POST định kỳ theo chuẩn REST, payload dạng: `{"station_code": "ST-DALAT", "humidity_pct": 82.5, "temperature_celsius": 24.8, "rain_accumulated_mm": 12.0}`.
- Nếu để hệ thống xử lý luồng lõi (Stream Processor) hoặc cơ sở dữ liệu chuỗi thời gian phụ thuộc trực tiếp vào các định dạng dữ liệu riêng lẻ này:
  1. Mã nguồn sẽ bị biến thành "mớ bòng bong" (Spaghetti Code) với hàng loạt câu lệnh `if/else` kiểm tra loại vendor.
  2. Bất cứ khi nào tích hợp thêm cảm biến của Vendor C, toàn bộ hệ thống xử lý luồng và dashboard sẽ phải sửa đổi, kiểm thử lại từ đầu, vi phạm nghiêm trọng thuộc tính chất lượng **QAS-04 (Modifiability)**.

---

### 2. Mô hình Anti-Corruption Layer (ACL) & Protocol Adapters

Kiến trúc AgriSense áp dụng mẫu thiết kế **Anti-Corruption Layer (ACL)** kết hợp **Protocol Adapters** để cô lập hoàn toàn lõi nghiệp vụ khỏi sự biến động của phần cứng bên ngoài:

```text
  +----------------------+      +----------------------+
  |   Vendor A Sensors   |      |   Vendor B Station   |
  |  (MQTT Protocol)     |      |  (HTTP REST Webhook) |
  +----------------------+      +----------------------+
             |                             |
             v                             v
  +----------------------+      +----------------------+
  |    MQTT Adapter      |      |     HTTP Adapter     |
  | (Topic Parser / ACL) |      |  (REST Endpoint/ACL) |
  +----------------------+      +----------------------+
             \                             /
              \                           /
               v                         v
        +---------------------------------------+
        |     CANONICAL NORMALIZATION ENGINE    |
        |  - Ánh xạ trường vendor -> Chuẩn CDM  |
        |  - Chuyển đổi đơn vị đo (F -> C, m3)  |
        |  - Bổ sung định danh Farm/Tenant ID   |
        +---------------------------------------+
                           |
                           v  Định dạng Chuẩn duy nhất
        +---------------------------------------+
        |   KAFKA BACKBONE: agrisense.telemetry |
        |        (Canonical Data Model)         |
        +---------------------------------------+
                           |
         +-----------------+-----------------+
         v                                   v
+------------------+               +------------------+
| Stream Processor |               |   TimescaleDB    |
+------------------+               +------------------+
```

---

### 3. Thiết kế Mô hình Dữ liệu Chuẩn tắc (Canonical Data Model - CDM)

Mọi bản tin sau khi đi qua Protocol Adapter bắt buộc phải được chuẩn hóa về định dạng JSON schema duy nhất (AgriSense CDM v1):

```json
{
  "$schema": "https://agrisense.vn/schemas/telemetry.cdm.v1.json",
  "message_id": "c7a8b9d0-1234-5678-9abc-def012345678",
  "farm_id": "farm-dalat-01",
  "device_id": "sensor-soil-zone3",
  "vendor": "vendor_a",
  "device_type": "SOIL_MULTI_SENSOR",
  "timestamp_utc": 1732000000000,
  "metrics": [
    {
      "metric_type": "SOIL_MOISTURE",
      "unit": "PERCENT",
      "value": 45.2,
      "status": "VALID"
    },
    {
      "metric_type": "SOIL_TEMPERATURE",
      "unit": "CELSIUS",
      "value": 28.1,
      "status": "VALID"
    },
    {
      "metric_type": "SOIL_EC",
      "unit": "MICROSIEMENS_PER_CM",
      "value": 1204.0,
      "status": "VALID"
    }
  ],
  "battery": {
    "level_pct": 98,
    "voltage_v": 3.6
  },
  "ingestion_metadata": {
    "adapter_id": "adapter-mqtt-prod-01",
    "received_at": 1732000000120
  }
}
```

*Đặc tả kỹ thuật của CDM:*
- Toàn bộ đơn vị đo lường được chuẩn hóa quốc tế (Nhiệt độ luôn là `CELSIUS`, Độ ẩm là `PERCENT`, Thể tích nước là `LITERS`). Nếu Vendor gửi độ Fahrenheit (°F), Adapter tự động chuyển đổi sang Celsius (°C) trước khi xuất xưởng bản tin CDM.
- Các module xử lý phía sau (Stream Worker, Alert Service, Dashboard) chỉ phụ thuộc duy nhất vào Schema CDM này.

---

### 4. Tactics & Patterns áp dụng
- **Tactic:** Abstract Common Services / Encapsulate (Modifiability), Semantic Interoperability Mapping (Interoperability).
- **Pattern:** Anti-Corruption Layer (ACL) Pattern, Protocol Adapter Pattern, Canonical Data Model (CDM) Pattern.
- **Truy vết:** **QAS-04**.

---

## Thách thức F: Đường ống Cảnh báo Đa kênh Thời gian thực (App + Zalo OA/ZNS)

### 1. Nêu vấn đề (Problem Statement)
Khi xảy ra sự cố nông học nghiêm trọng (ví dụ: máy bơm chập cháy ngắt nguồn, vỡ đường ống tưới, độ ẩm đất giảm xuống dưới ngưỡng sinh tồn 20%), thời gian cứu vãn cây trồng tính bằng phút.
Yêu cầu đặt ra:
1. **Thời gian đáp ứng (Latency):** Từ khi cảm biến phát hiện ngưỡng nguy hiểm đến khi điện thoại nông dân rung chuông thông báo **không được vượt quá 1 phút (60 giây)** theo cam kết **QAS-05**.
2. **Kênh tiếp cận phù hợp nông dân Việt Nam:** Nông dân không thể túc trực màn hình Dashboard 24/7. Kênh thông báo hiệu quả và thông dụng nhất tại Việt Nam là **Zalo (Zalo Notification Service - ZNS / Zalo Official Account)** kết hợp **Mobile App Push Notification (Firebase Cloud Messaging - FCM)**.
3. **Triệt tiêu "Bão Cảnh báo" (Alert Fatigue & Hysteresis):** Khi cảm biến dao động rung lắc quanh ngưỡng cảnh báo (ví dụ: 19.9% → 20.1% → 19.8%), nếu không có cơ chế lọc nhiễu, hệ thống sẽ gửi hàng trăm tin nhắn Zalo trong vài phút, gây ức chế cho người dùng và làm bùng nổ chi phí cước viễn thông ZNS.

---

### 2. Thiết kế Đường ống Cảnh báo Sự kiện Phức hợp (CEP Alert Pipeline)

```text
  [ Cảm biến gửi dữ liệu qua Kafka: agrisense.telemetry ]
                          |
                          v
  +-------------------------------------------------------+
  |    COMPLEX EVENT PROCESSING ENGINE (CEP WORKER)       |
  |  - Phát hiện vượt ngưỡng (Rule Engine < 100ms)        |
  |  - Áp dụng Dải trễ Chống rung lắc (Hysteresis Filter) |
  +-------------------------------------------------------+
                          |
                          v
  +-------------------------------------------------------+
  |        ALERT DEDUPLICATION & RATE-LIMIT ENGINE        |
  |  - Cửa sổ triệt tiêu trùng lặp (Sliding Window 30m)   |
  |  - Bộ giới hạn hạn ngạch Token-Bucket (Max 3 ZNS/ngày)|
  +-------------------------------------------------------+
                          |
                          v
  +-------------------------------------------------------+
  |         MULTI-TIER NOTIFICATION DISPATCHER            |
  |  - Phân tầng mức độ: CRITICAL vs WARNING vs INFO      |
  +-------------------------------------------------------+
            /                         \
           /                           \
          v                             v
  +-----------------------+     +-----------------------+
  | Firebase FCM Push     |     | Zalo ZNS / OA Webhook |
  | (Độ trễ: 1 - 2 giây)  |     | (Độ trễ: 2 - 4 giây)  |
  +-----------------------+     +-----------------------+
```

---

### 3. Cơ chế Khử Nhiễu: Dải Trễ Hysteresis & Cửa sổ Triệt tiêu Trùng lặp (Debounce)

1. **Bộ lọc Dải trễ (Deadband / Hysteresis Filter):**
   - Không sử dụng một ngưỡng đơn lẻ để bật/tắt trạng thái cảnh báo.
   - Thiết lập cặp ngưỡng động:
     - **Ngưỡng kích hoạt cảnh báo (Trigger Threshold):** Độ ẩm đất < 20%.
     - **Ngưỡng giải trừ cảnh báo (Clear/Recovery Threshold):** Độ ẩm đất > 28%.
   - Khi độ ẩm tụt xuống 19.9%, cảnh báo `SOIL_DROUGHT_CRITICAL` được phát sinh. Nếu độ ẩm sau đó nhích lên 20.2% rồi lại tụt về 19.8%, hệ thống giữ nguyên trạng thái cảnh báo hiện tại, tuyệt đối **không phát sinh sự kiện cảnh báo mới**.
2. **Cửa sổ Triệt tiêu Trùng lặp (Suppression Sliding Window):**
   - Với cùng một thiết bị và cùng một loại sự cố, trong vòng **30 phút**, hệ thống chỉ gửi duy nhất 1 tin thông báo đầu tiên.
   - Toàn bộ các vi phạm tiếp theo trong khoảng thời gian này chỉ được ghi vào bảng log lịch sử mà không bắn thêm tin nhắn ra bên ngoài.
3. **Bộ Giới hạn Hạn ngạch (Token Bucket Rate Limiter cho Zalo ZNS):**
   - Tin nhắn ZNS qua Zalo có tính phí viễn thông. Để kiểm soát chi phí cho nông dân, hệ thống giới hạn: Mỗi nông trại tối đa nhận 3 tin ZNS khẩn cấp/ngày.
   - Từ tin thứ 4 trở đi trong ngày, hệ thống tự động giáng cấp kênh gửi sang **Mobile App Push Notification (hoàn toàn miễn phí)** và gửi cảnh báo âm thanh chuông lớn.

---

### 4. Bảng Phân tầng Mức độ Cảnh báo (Severity Tiers)

| Mức độ Cảnh báo | Tình huống Nghiệp vụ | Kênh Phân phối Thông báo | Thời gian Cam kết |
| :--- | :--- | :--- | :---: |
| **CRITICAL (Nguy kịch)** | - Mất nguồn máy bơm khi đang tưới.<br>- Độ ẩm đất < 15% kéo dài quá 1 giờ.<br>- Rò rỉ vỡ đường ống tưới (Áp suất tụt đột ngột). | **Zalo ZNS + App Push Notification + Còi hú tại Gateway** | **≤ 15 giây** |
| **WARNING (Cảnh báo)** | - Pin cảm biến < 15%.<br>- Mất tín hiệu 1 cảm biến trong cụm (lỡ 1 chu kỳ heartbeat 30s ± 5s → timeout 45s).<br>- Độ ẩm đất chớm chạm ngưỡng 20%. | **App Push Notification** (Gửi ngay lập tức) | **≤ 60 giây** |
| **INFO (Thông tin)** | - Chu trình tưới hoàn thành thành công.<br>- Lịch cập nhật firmware sẵn sàng. | **Ghi log Dashboard + In-app Bell Notification** | Không yêu cầu tức thời |

> **Cơ chế phân biệt `Gateway Offline` vs. `Sensor Offline` (Chặn bão cảnh báo khi mất WAN):**
> - Khi cả hộ nông dân mất kết nối Internet (WAN), MQTT Broker nhận sự kiện **Last Will and Testament (LWT)** hoặc timeout heartbeat của **Gateway** (`gateway/{gw_id}/status = OFFLINE`).
> - CEP Alert Engine lập tức gán trạng thái `GATEWAY_OFFLINE` và **chặn toàn bộ cảnh báo `SENSOR_OFFLINE` của ~17 (hoặc 1.000) cảm biến con phía sau Gateway đó**, chỉ gửi duy nhất **1 cảnh báo tổng hợp cấp Gateway**.
> - *Lưu ý giới hạn vật lý:* Khi Gateway mất WAN, các cảnh báo vượt ngưỡng phát hiện cục bộ tại biên vẫn kích hoạt van/còi tại chỗ nhưng **không thể gửi tới Zalo API cho tới khi kết nối WAN phục hồi**.

---

### 5. Tính toán Tổng Độ trễ Toàn tuyến đến lúc gửi sang Zalo API (QAS-05 Verification)

Điểm kết thúc đo của hệ thống AgriSense là thời điểm Notification Dispatcher hoàn tất gọi HTTPS POST sang **Zalo ZNS API** (không phụ thuộc SLA nội bộ bên thứ 3 của Zalo):
1. **Trường hợp sự cố vượt ngưỡng (độ ẩm, nhiệt độ > 40°C, pin < 15%):**
   - Cảm biến truyền tin về Gateway + Gateway chuyển tiếp qua MQTT + Kafka Ingestion: T_ingest ≈ 1,5 giây.
   - CEP Engine kiểm tra ngưỡng, chạy Hysteresis & Dedup: T_cep ≈ 0,1 giây.
   - Notification Dispatcher tạo payload và gọi HTTPS POST API sang Zalo ZNS: T_api ≈ 0,5 giây.
   - **Tổng độ trễ đến lúc gọi Zalo API:** T_threshold = 1,5 + 0,1 + 0,5 = 2,1 giây ≤ 60 giây.
2. **Trường hợp thiết bị mất tín hiệu (chu kỳ 30s ± 5s jitter):**
   - Chọn ngưỡng **1 missed-heartbeat** (T_window = 30s + 5s jitter + 10s grace = 45 giây).
   - Cộng xử lý CEP/Dedup (0,1s) + gọi Zalo API (0,5s):
   - **Tổng độ trễ đến lúc gọi Zalo API:** T_offline = 45,0 + 0,1 + 0,5 = 45,6 giây ≤ 60 giây.
   - *(Ghi chú Trade-off cho ATAM: Ngưỡng 1 missed-heartbeat đảm bảo ≤ 60s nhưng tăng rủi ro báo động giả khi mạng 4G rớt 1 gói; nếu nâng lên 2 missed-heartbeats = 65–70s để giảm báo động giả thì vượt ngưỡng 60s).*

---

### 6. Tactics & Patterns áp dụng
- **Tactic:** Limit Event Rate (Noise Control), Prioritize Events (Severity Tiers), Minimize Latency Pipeline (Performance).
- **Pattern:** Complex Event Processing (CEP) Pattern, Debounce & Hysteresis Pattern, Token Bucket Rate Limiter, Multi-Channel Notification Dispatcher.
- **Truy vết:** **QAS-05**, **QAS-01**.

---

## Thách thức G: Nhật ký Canh tác Bất biến & Truy xuất Nguồn gốc (Traceability)

### 1. Nêu vấn đề (Problem Statement)
Để nông sản có thể xuất khẩu sang các thị trường khó tính (Châu Âu, Hoa Kỳ, Nhật Bản) hoặc vào các chuỗi siêu thị cao cấp, nông trại phải tuân thủ nghiêm ngặt các quy chuẩn thực hành nông nghiệp tốt (**VietGAP, GlobalGAP, Organic**).
Các đơn vị thu mua và cơ quan chứng nhận chất lượng đòi hỏi bằng chứng minh bạch:
1. Nhật ký tưới tiêu, lượng nước tiêu thụ, nhật ký châm phân bón và phun thuốc bảo vệ thực vật (BVTV) phải được lưu trữ chính xác.
2. **Nguy cơ sửa đổi dữ liệu hồi tố (Data Tampering):** Nếu lưu dữ liệu trên bảng CSDL thông thường, chủ nông trại hoặc quản trị viên có thể tự ý sửa lùi ngày phun thuốc BVTV để đáp ứng "thời gian cách ly thu hoạch" (PHI - Pre-Harvest Interval), gây mất an toàn vệ sinh thực phẩm.
3. Yêu cầu kiến trúc: Cung cấp giải pháp kỹ thuật chứng minh dữ liệu nhật ký canh tác là **bất biến (Immutable), không thể làm giả hay sửa đổi**, đồng thời mở cổng tra cứu công khai cho đơn vị thu mua với quyền **chỉ đọc an toàn (Read-Only Scoped Access)**.

---

### 2. So sánh Phương án Kỹ thuật: SQL Audit Log vs. Public Blockchain vs. Cryptographic Hash Chain Ledger

| Tiêu chí Đánh giá | PA G1: RDBMS Audit Table | PA G2: Public Blockchain (Ethereum/Polygon) | PA G3: Cryptographic Hash Chain Ledger [CHỌN] |
| :--- | :---: | :---: | :---: |
| **Tính bất biến & Chống gian lận** | Kém (DB Admin có thể chạy lệnh `UPDATE/DELETE` sửa trực tiếp). | Tuyệt đối (Phân tán toàn cầu). | **Xuất sắc (Mỗi block băm xâu chuỗi SHA-256, chữ ký số).** |
| **Chi phí Vận hành (Operational Cost)** | Rất thấp (Tận dụng Postgres sẵn có). | Rất đắt đỏ (Tốn phí gas fee cho hàng triệu giao dịch tưới). | **Cực thấp (Chỉ tiêu tốn năng lực tính toán CPU nội bộ).** |
| **Thông lượng & Độ trễ Ghi** | Rất cao (> 10.000 tx/s). | Rất chậm (Vài giây đến vài phút/block). | **Rất cao (> 5.000 tx/s, ghi tức thì).** |
| **Khả năng Xác thực Độc lập** | Không thể chứng minh khách quan. | Dễ dàng qua blockchain explorer. | **Dễ dàng qua hàm Verify Cryptographic Proof công khai.** |
| **Bảo mật Dữ liệu Riêng tư** | Dễ phân quyền. | Khó kiểm soát lộ lọt thông tin bí mật kinh doanh. | **Phân quyền Scoped Read-only linh hoạt theo Lô hàng.** |

*Quyết định:* **Chọn Phương án G3 (Cryptographic Hash Chain Ledger).** Phương án này mang lại độ tin cậy và tính bất biến ngang tầm Blockchain nhưng không phải chịu chi phí gas fee vô lý và độ trễ giao dịch chậm của mạng phi tập trung công cộng.

---

### 3. Thiết kế Cấu trúc Sổ cái Canh tác Bất biến (Immutable Crop Ledger)

Mỗi sự kiện canh tác quan trọng (phiên tưới nước tự động hoàn tất, bón phân, phun thuốc, kiểm tra mẫu đất) được đóng gói thành một bản ghi bất biến trong bảng `crop_activity_ledger`. Mỗi bản ghi được xâu chuỗi mật mã (Cryptographic Chaining) với bản ghi liền trước thông qua thuật toán băm **SHA-256**:

```sql
CREATE TABLE crop_activity_ledger (
    ledger_index BIGSERIAL PRIMARY KEY,
    batch_id TEXT NOT NULL,              -- Mã lô mùa vụ (Ví dụ: BATCH-SR-2026-01)
    farm_id TEXT NOT NULL,
    activity_type TEXT NOT NULL,         -- IRRIGATION_EVENT, FERTILIZATION, PESTICIDE
    details JSONB NOT NULL,              -- Số lít nước, loại phân, nồng độ, cảm biến liên quan
    recorded_at TIMESTAMPTZ NOT NULL,
    actor_id TEXT NOT NULL,              -- Hệ thống tự động hoặc Mã nhân viên thực hiện
    previous_hash TEXT NOT NULL,         -- SHA-256 hash của bản ghi ledger_index - 1
    record_hash TEXT NOT NULL,           -- SHA-256(previous_hash + ledger_index + batch_id + details + recorded_at)
    digital_signature TEXT NOT NULL      -- Ed25519 signature của Server chứng thực
);

CREATE INDEX idx_ledger_batch ON crop_activity_ledger(batch_id, ledger_index);
```

- **Công thức tính băm toàn vẹn:**
  H_n = SHA-256(H_n-1 \parallel Index_n \parallel BatchID_n \parallel ActivityData_n \parallel Timestamp_n)
- **Tính bất biến (Immutability Proof):** Nếu bất kỳ ai can thiệp trực tiếp vào database để sửa đổi lượng nước tưới của ngày hôm trước trong bản ghi k, giá trị hash H_k sẽ thay đổi. Khi đó, toàn bộ chuỗi hash từ k+1 đến hiện tại sẽ bị phá vỡ. Hàm kiểm tra toàn vẹn định kỳ (Audit Verifier) sẽ phát hiện ngay lập tức vị trí bị can thiệp.

---

### 4. Cổng Tra cứu Dành riêng cho Đơn vị Thu mua (Buyer Read-Only Scoped Portal)

Để cung cấp thông tin minh bạch cho thương lái, siêu thị và đối tác xuất khẩu:
1. **Mã QR Động trên Thùng Nông sản (Batch QR Code):**
   - Mỗi lô nông sản xuất kho được gắn 1 mã QR chứa đường dẫn ký số an toàn:
     `https://trace.agrisense.vn/verify?batch=BATCH-SR-2026-01&token=eyJhbGciOi...`
2. **Quyền truy cập Chỉ đọc có Phạm vi (Scoped Read-Only Access):**
   - Token truy cập được cấp phát với phạm vi giới hạn nghiêm ngặt:
     `Scope: read:batch:BATCH-SR-2026-01`
   - Đơn vị thu mua khi quét mã QR chỉ xem được duy nhất dòng thời gian canh tác (Timeline) của lô nông sản tương ứng:
     - Ngày gieo hạt, tổng lượng nước tưới tích lũy trong cả vụ.
     - Biểu đồ biến thiên độ ẩm đất thực tế từ cảm biến IoT (chứng minh cây không bị ngập úng hoặc khô hạn).
     - Ngày phun thuốc BVTV lần cuối (chứng minh cách ly đủ 14 ngày trước thu hoạch).
   - Hệ thống tự động cung cấp nút **"Xác minh Tính Toàn vẹn Dữ liệu" (Verify Cryptographic Proof)**: Trình duyệt của đơn vị thu mua sẽ tải hash chain và tự tính toán lại SHA-256 trên máy khách để chứng minh dữ liệu chưa từng bị sửa đổi.

---

### 5. Tactics & Patterns áp dụng
- **Tactic:** Maintain Audit Trail (Data Integrity), Verify Information Integrity (Hash Chaining), Restrict Access Scope (Security / Privacy).
- **Pattern:** Append-Only Ledger Pattern, Cryptographic Hash Chain Pattern, Verifiable Data Audit Pattern, Scoped Read-Only Token Pattern.
- **Truy vết:** **QAS-06**, **QAS-03**.

---

## 9. Bảng Ma trận Truy vết Kiến trúc Toàn diện (QAS → Tactic → Component)

Bảng ma trận dưới đây tổng kết sự liên kết chặt chẽ giữa các **Yêu cầu Chất lượng (QAS)**, **Chiến thuật Kiến trúc (Tactics & Patterns)** và **Thành phần Hệ thống Triển khai Thực tế (Components)**:

| Mã QAS | Thuộc tính Chất lượng & Yêu cầu Cốt lõi | Tactic / Pattern Kiến trúc Áp dụng | Thành phần Hệ thống Triển khai (Artifacts) | Quyết định Công nghệ & Cơ sở Lý do |
| :--- | :--- | :--- | :--- | :--- |
| **QAS-01** | **Availability / Resilience**<br>- Tự trị tại hiện trường khi đứt WAN *(chưa đo độ trễ rơ-le vật lý)*.<br>- Không mất dữ liệu trong **24h** *(72h là mục tiêu mở rộng, chưa kiểm chứng)*. | - Local Autonomy Tactic<br>- Transactional Outbox Pattern<br>- Store-and-Forward Buffer<br>- Heartbeat & Jittered Retry | `edge-gateway`<br>(`local-rule-engine`, `outbox-worker`) | - **Python AsyncIO + SQLite WAL Mode**: Kích thước thực đo **492 B/bản ghi** (256 B JSON + ~236 B SQLite).<br>- Buffer 24h: **~24,1 MB/ngày** (17 sensor/hộ) và **~1,42 GB/ngày** (worst-case 1.000 sensor/1 gateway). |
| **QAS-02A** | **Scalability (Ingestion)**<br>- Quy mô 5.000 → 50.000 cảm biến.<br>- Thông lượng chuẩn 167 → 1.667 msg/s.<br>- Độ trễ xử lý luồng p95 < 500ms, rớt gói 0%. | - Kappa Stream Architecture<br>- Message Bus Partitioning<br>- Continuous Aggregates<br>- Tiered Storage Lifecycle | `cloud-ingestion`<br>`emqx-broker`<br>`kafka-cluster`<br>`timescale-db` | - **EMQX Cluster + Apache Kafka (partition theo `farm_id`) + TimescaleDB**: Xử lý luồng bất đồng bộ, tách biệt nạp đỉnh Thundering Herd (v2). |
| **QAS-02B** | **Performance (Command Latency)**<br>- Lệnh điều khiển mở/đóng van App → Thiết bị **p99 ≤ 3 giây** (kiểm chứng N ≥ 1.000 lệnh end-to-end). | - Direct Control Path (Bypass TSDB)<br>- Persistent MQTT Connection<br>- Async Command ACK | `device-shadow-svc`<br>`mqtt-broker`<br>`edge-gateway` | - Lệnh van đi thẳng qua MQTT Broker không qua hàng đợi ghi đĩa TSDB, đảm bảo độ trễ thấp kể cả khi có nhiễu mạng. |
| **QAS-03** | **Security & Trust**<br>- Ngăn chặn 100% (**0/500** tấn công lọt) lệnh giả mạo, replay, quá hạn TTL, OTA sai chữ ký.<br>- Phân quyền 4 nhóm đối tượng. | - Authenticate Actors (mTLS/Per-device cred)<br>- Nonce-based Anti-Replay (15p)<br>- Ed25519 Digital Signature<br>- Secure A/B Boot Partitioning<br>- Role-Based Access Control | `edge-gateway`<br>`device-shadow-svc`<br>`auth-service`<br>`ota-manager` | - **Ed25519 + Nonce + Timestamp Window ± 300s + TTL 900s**: Triệt tiêu giả mạo & replay.<br>- ⚠️ Giả định: Thiết bị cần đồng bộ thời gian sau mất điện để không bị từ chối nhầm do lệch > 300s. |
| **QAS-04** | **Modifiability / Interoperability**<br>- Kết nối ≥ 2 nhà cung cấp (MQTT + HTTP).<br>- **0 dòng code sửa** ở Stream Processor/TSDB/Shadow khi thêm vendor mới. | - Anti-Corruption Layer (ACL)<br>- Protocol Adapter Pattern<br>- Canonical Data Model (CDM v1) | `cloud-ingestion`<br>(`adapters/`, `cdm-normalizer`) | - **Protocol Adapter + CDM v1**: Chỉ thêm module Adapter mới trong `adapters/` (đã kiểm chứng bằng commit Vendor C riêng biệt). |
| **QAS-05** | **Alert Timeliness & Noise Control**<br>- Cảnh báo vượt ngưỡng (pin < 15%, nhiệt > 40°C, đất khô) & **mất tín hiệu** (45s) đến lúc gọi Zalo API ≤ 60s.<br>- Phân biệt Gateway offline (LWT) vs Sensor offline. | - Complex Event Processing (CEP)<br>- Debounce & Hysteresis Deadband<br>- MQTT LWT Gateway Suppression<br>- Token Bucket Rate Limiting | `alert-service`<br>`zalo-connector`<br>`fcm-push-svc` | - **CEP + Hysteresis + Suppression 30m + Gateway LWT**: Độ trễ đến Zalo API ≈ 2,1s (vượt ngưỡng) và ≈ 45,6s (mất tín hiệu, 1 missed-heartbeat). |
| **QAS-06** | **Data Integrity & Traceability**<br>- Minh bạch quy trình VietGAP/GlobalGAP.<br>- Chống sửa đổi hồi tố; quyền Read-Only cho đơn vị thu mua. | - Append-Only Ledger Pattern<br>- Cryptographic Hash Chaining<br>- Scoped Read-Only Token<br>- External Head-Hash Anchoring | `traceability-service`<br>`crop-ledger-db`<br>`qr-portal` | - **SHA-256 Hash Chain Ledger** *(phân tích, chưa cài trong prototype v1)*.<br>- ⚠️ *Risk:* Không chống viết lại toàn chuỗi nếu không neo (anchor) head hash ra hệ thống bên ngoài. |

---

> **Kết luận:** Thiết kế kiến trúc AgriSense giai đoạn 2 đã giải quyết toàn diện 7 thách thức kỹ thuật cốt lõi (A đến G). Mỗi quyết định công nghệ đều có luận cứ khoa học định lượng (tính toán kích thước buffer, thông lượng throughput, độ trễ toàn tuyến) và được truy vết 1-1 về các yêu cầu chất lượng (QAS-01 đến QAS-06), tạo nền tảng vững chắc cho việc triển khai chi tiết mã nguồn và kiểm chứng thực nghiệm.
