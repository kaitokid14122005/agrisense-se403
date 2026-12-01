# Bộ 25 Câu Hỏi Vấn Đáp Kiến Trúc Hệ Thống (Architecture Q&A Bank)

> **Dự án:** Hệ thống IoT Nông Nghiệp Thông Minh AgriSense (SE-403)  
> **Mục đích:** Chuẩn bị cho buổi bảo vệ đồ án kiến trúc trước Hội đồng Giảng viên. Bộ câu hỏi tập trung vào các câu hỏi xoáy, các bẫy kỹ thuật về đánh đổi kiến trúc (Trade-offs), khả năng phục hồi lỗi (Fault Tolerance) và ranh giới an ninh.  
> **Phân chia vai trò:** Được chia đều cho 4 thành viên nhóm để đảm bảo mọi thành viên đều nắm vững chuyên môn của phần mình phụ trách và có thể hỗ trợ chéo lẫn nhau.

---

## PHẦN 1: THÀNH VIÊN 1 — KIẾN TRÚC BIÊN, MẠNG CỤC BỘ & RULE ENGINE (CÂU 1 – 6)

### Câu 1: Tại sao nhóm lại chọn SQLite WAL tại Edge Gateway mà không dùng LevelDB, RocksDB hay đơn giản là ghi file văn bản dạng append-only log?
- **Ý đồ của Giảng viên:** Kiểm tra hiểu biết về bản chất bộ đệm biên (Edge Buffer) và các yêu cầu ACID/Concurrency trên phần cứng nhúng.
- **Gợi ý trả lời:**
  1. *Khả năng đọc/ghi đồng thời (Concurrency):* Chế độ **SQLite Write-Ahead Logging (WAL)** cho phép cơ chế *Readers do not block Writers, and Writers do not block Readers*. Điều này cực kỳ quan trọng vì luồng cảm biến liên tục ghi bản tin mới vào đĩa trong khi luồng `Dispatcher` liên tục đọc các bản tin cũ để xả đệm lên Cloud mà không hề gây tranh chấp khóa (`database is locked`).
  2. *Truy vấn có cấu trúc và đánh chỉ mục:* SQLite hỗ trợ chỉ mục trên cột `status` (`PENDING`/`SENT`) và `id` (AUTOINCREMENT), cho phép lấy một lô 100 bản tin theo thứ tự FIFO trong thời gian O(\log N), nhanh hơn nhiều so với việc parse và quản lý con trỏ trên file văn bản phẳng.
  3. *Khả năng khôi phục khi mất nguồn (Atomic Crash Recovery):* SQLite là một cơ sở dữ liệu nhúng có kiểm chứng ACID chặt chẽ, tự động rollback transaction dang dở khi có điện lại, trong khi file phẳng rất dễ bị ghi đè dở dang (torn write) gây hỏng dữ liệu. LevelDB/RocksDB tuy nhanh hơn ở ghi tuần tự nhưng tiêu tốn nhiều RAM hơn để duy trì MemTable và Compaction, không tối ưu cho vi điều khiển/Gateway ít RAM (< 1 GB).
- **Căn cứ tài liệu:** [ADR-002](../adr/ADR-002-edge-rule-engine-sqlite-wal.md), [ATAM Mục 3.1](06-atam.md).

---

### Câu 2: Trong trường hợp mất mạng kéo dài 3 ngày, bộ đệm SQLite của Gateway bị đầy (Buffer Overflow), chính sách xử lý tràn bộ đệm của nhóm là gì? Drop bản tin cũ nhất (FIFO Drop) hay từ chối bản tin mới (Reject New)?
- **Ý đồ của Giảng viên:** Kiểm tra tư duy xử lý tình huống cực đoan trong hệ thống phân tán và giá trị thông tin cảm biến.
- **Gợi ý trả lời:**
  - Nhóm áp dụng chính sách **FIFO Drop (Drop oldest non-critical telemetry)** kết hợp **Phân loại mức độ ưu tiên của dữ liệu (Priority-based Eviction)**:
    1. *Giá trị thông tin theo thời gian:* Trong nông nghiệp, trạng thái độ ẩm đất của ngày hôm nay quan trọng hơn nhiều so với dữ liệu thời tiết của 3 ngày trước (cây cần nước ngay lúc này).
    2. *Bảo toàn bản tin sự kiện quan trọng:* Dữ liệu telemetry định kỳ bình thường sẽ bị xóa dần từ bản ghi cũ nhất nếu bộ nhớ đệm vượt quá 90% dung lượng ổ đĩa. Tuy nhiên, các bản tin **Nhật ký kích hoạt van (Actuation Log)** và **Cảnh báo khẩn cấp** được đánh dấu cờ `priority = HIGH` và lưu trong bảng riêng, tuyệt đối không bao giờ bị xóa để phục vụ việc truy xuất nguồn gốc (Traceability).
- **Căn cứ tài liệu:** [ADR-002](../adr/ADR-002-edge-rule-engine-sqlite-wal.md), [02-design-rationale.md](02-design-rationale.md#thách-thức-a).

---

### Câu 3: Làm thế nào để Local Rule Engine chống hiện tượng van tưới bị đóng/mở liên tục (Flapping / Oscillation) nếu độ ẩm đất dao động chập chờn quanh ngưỡng 40%?
- **Ý đồ của Giảng viên:** Kiểm tra thuật toán điều khiển và độ vững chắc của Rule Engine tại biên.
- **Gợi ý trả lời:**
  - Nhóm triển khai cơ chế chống rung kép (**Dual Anti-Flapping Mechanism**):
    1. **Thuật toán Hysteresis (Trễ ngưỡng kép):** Ngưỡng kích hoạt mở van là độ ẩm < 40.0%, nhưng ngưỡng ngắt tưới phải đạt ≥ 50.0%. Vùng chênh lệch 10% này tạo ra dải đệm an toàn, ngăn việc van bật tắt liên tục khi độ ẩm nhảy giữa 39.9% và 40.1%.
    2. **Khóa thời gian tối thiểu (Minimum Run Time & Cooldown Window):** Khi van đã được kích hoạt, nó bắt buộc phải chạy đủ thời gian cài đặt (ví dụ: 600 giây) trừ khi có lệnh dừng khẩn cấp; sau khi tắt van, kích hoạt thời gian chờ Cooldown (1.800 giây) trước khi cho phép rule kích hoạt lần tiếp theo để nước kịp ngấm đều vào đất.
- **Căn cứ tài liệu:** Mã nguồn [`src/edge-gateway/rule_engine/evaluator.py`](../src/edge-gateway/rule_engine/evaluator.py), [ADR-002](../adr/ADR-002-edge-rule-engine-sqlite-wal.md).

---

### Câu 4: Nếu Edge Gateway bị sập nguồn đột ngột ngay đúng lúc luồng Dispatcher đang xả đệm lên Cloud, liệu có nguy cơ bản tin bị gửi trùng lặp hoặc mất mát không?
- **Ý đồ của Giảng viên:** Kiểm tra quy trình Two-Phase Commit / ACK giữa Store-and-Forward và Ingestion.
- **Gợi ý trả lời:**
  - *Không bao giờ mất bản tin, nhưng có thể bị gửi trùng (At-Least-Once Delivery):*
    1. Tiến trình `Dispatcher` tại Gateway chỉ đánh dấu bản tin là `SENT` (hoặc xóa khỏi đệm) **SAU KHI** nhận được gói tin xác nhận (`PUBACK` hoặc HTTP `200 OK`) từ Cloud.
    2. Nếu Gateway bị mất điện đúng lúc Cloud vừa nhận bản tin nhưng ACK chưa kịp truyền về tới Gateway: Khi có điện lại, Gateway sẽ đọc lại bản tin đó từ đệm và gửi lại lần 2.
    3. Tại Cloud Ingestion, nhóm đã thiết kế cơ chế **Idempotent Ingestion**: Mỗi bản tin mang một `message_id` là UUID duy nhất được sinh ra từ đầu. Lệnh nạp vào TSDB dùng `INSERT ... ON CONFLICT(message_id) DO NOTHING`. Do đó bản tin trùng lặp sẽ bị loại bỏ trong O(1) mà không bị ghi đè hay tính toán lặp lại.
- **Căn cứ tài liệu:** [ADR-002](../adr/ADR-002-edge-rule-engine-sqlite-wal.md), [QA-01 Verification](05-qa-results.md).

---

### Câu 5: Tại sao Rule Engine lại đặt ở Edge Gateway mà không đưa thẳng xuống từng Sensor Node (vi điều khiển ESP32) để giảm tải hoàn toàn cho Gateway?
- **Ý đồ của Giảng viên:** Kiểm tra sự hiểu biết về ranh giới năng lượng và phân tầng trách nhiệm (Edge vs Far-Edge).
- **Gợi ý trả lời:**
  1. *Hạn chế về Nguồn điện & Chế độ Deep Sleep:* Các sensor node cắm ngoài đồng hoạt động bằng pin mặt trời / pin lithium, phần lớn thời gian vi điều khiển phải ngủ sâu (Deep Sleep) để tiết kiệm pin. Nó chỉ thức dậy trong 2 giây để đọc cảm biến, gửi gói tin LoRa/Zigbee rồi ngủ tiếp. Nó không duy trì kết nối liên tục để chạy State Machine hay canh thời gian tưới 10 phút.
  2. *Quyết định tưới đòi hỏi dữ liệu tổng hợp (Multi-sensor Fusion):* Quyết định bật một van tưới công suất lớn cho cả nhà màng không thể chỉ dựa vào 1 cảm biến đơn lẻ (lỡ cảm biến đó bị hỏng hoặc nằm ngay chỗ rũng nước). Gateway có năng lực CPU mạnh hơn để tổng hợp dữ liệu từ 5–10 cảm biến trong cùng một khu vực (lấy trung vị hoặc trung bình) trước khi ra quyết định mở van.
  3. *An toàn vật lý của rơ-le:* Rơ-le điều khiển van cần nguồn 24V/220V công suất lớn, thường được đấu nối tập trung trong tủ điện của Gateway thay vì gắn rải rác ngoài ruộng.
- **Căn cứ tài liệu:** [02-design-rationale.md](02-design-rationale.md#thách-thức-a).

---

### Câu 6: Nếu pin nuôi chip RTC của Gateway bị hết và mất Internet, đồng hồ hệ thống bị reset về năm 1970, việc đánh dấu thời gian (timestamping) của dữ liệu sẽ bị sai lệch thế nào?
- **Ý đồ của Giảng viên:** Đánh giá điểm nhạy cảm về đồng bộ thời gian (Time Drift Sensitivity) đã nêu trong ATAM.
- **Gợi ý trả lời:**
  - Đây chính là một **Rủi ro (Risk R3.1)** được nhóm phát hiện và ghi nhận trung thực trong [Báo cáo ATAM](06-atam.md):
    1. Khi mất nguồn và không có RTC pin hay NTP, đồng hồ Unix reset về `0`. Nếu Gateway đóng dấu timestamp tuyệt đối này, dữ liệu lưu vào TSDB sẽ bị văng về năm 1970.
    2. *Giải pháp khắc phục của nhóm (Monotonic Counter & Sequence Number):* Mỗi bản tin cảm biến bắt buộc phải mang trường `seq_num` tăng dần đều đặn và thời gian tương đối `uptime_ms`. Khi Gateway kết nối lại Internet và đồng bộ được giờ chuẩn NTP, một tiến trình điều chỉnh (Time Re-aligner) sẽ dùng `seq_num` và mốc thời gian phục hồi để nội suy lại mốc thời gian thực tế tương đối chính xác cho các bản tin đệm trước khi xả lên Cloud.
- **Căn cứ tài liệu:** [ATAM Mục 3.3](06-atam.md).

---

## PHẦN 2: THÀNH VIÊN 2 — CLOUD INGESTION, XỬ LÝ LUỒNG & TSDB (CÂU 7 – 12)

### Câu 7: Tại sao nhóm lại chọn Kiến trúc Kappa thay vì Lambda? Nếu 1 năm sau công thức tính bốc thoát hơi nước (ET0) bị thay đổi và cần tính toán lại dữ liệu lịch sử thì Kappa xử lý như thế nào?
- **Ý đồ của Giảng viên:** Kiểm tra sự hiểu biết sâu sắc về xử lý luồng (Stream Processing) và khả năng Replay của Kappa Architecture.
- **Gợi ý trả lời:**
  1. *Loại bỏ sự phân mảnh mã nguồn (Code Duplication):* Kiến trúc Lambda đòi hỏi viết và duy trì 2 codebase song song (Batch Layer bằng Hadoop/Spark và Speed Layer bằng Storm/Flink), rất dễ dẫn đến sai lệch kết quả giữa báo cáo ngày và số liệu thời gian thực. Kappa chỉ dùng duy nhất 1 luồng xử lý luồng sự kiện (Stream Processing Codebase).
  2. *Cách Kappa xử lý tính toán lại lịch sử (Reprocessing):* Trong Kappa, toàn bộ dữ liệu sự kiện thô được lưu trữ bất biến (Immutable Log) trên Apache Kafka (hoặc TSDB/S3). Khi công thức ET0 thay đổi:
     - Nhóm chỉ cần triển khai một Consumer Group phiên bản mới (v2).
     - Đặt con trỏ offset về đầu (`offset = earliest`).
     - Consumer Group v2 sẽ đọc lại toàn bộ dữ liệu lịch sử và ghi kết quả tính toán mới sang bảng/view mới trong TSDB mà không hề làm gián đoạn luồng v1 đang phục vụ trực tiếp. Khi tính toán xong, chỉ việc trỏ API đọc dữ liệu sang bảng mới.
- **Căn cứ tài liệu:** [ADR-003](../adr/ADR-003-kappa-architecture.md).

---

### Câu 8: Tại sao lại chọn TimescaleDB mà không chọn InfluxDB hay ClickHouse cho bài toán này?
- **Ý đồ của Giảng viên:** Kiểm tra năng lực so sánh và lựa chọn công nghệ lưu trữ chuỗi thời gian dựa trên thuộc tính chất lượng (Trade-off Analysis).
- **Gợi ý trả lời:**
  1. *Hỗ trợ quan hệ và tính toàn vẹn (Relational Integrity):* AgriSense không chỉ có dữ liệu chuỗi thời gian của cảm biến, mà còn có dữ liệu quan hệ chặt chẽ: Nông hộ, Nhà màng, Hợp đồng thu mua, Loại cây trồng, Ngưỡng cảnh báo. TimescaleDB là một extension trên nền PostgreSQL thuần túy, cho phép thực hiện phép `JOIN` trực tiếp giữa bảng chuỗi thời gian (`telemetry_readings`) với bảng quan hệ (`farms`, `devices`) trong cùng 1 câu truy vấn SQL chuẩn.
  2. *So sánh với InfluxDB:* InfluxDB sử dụng ngôn ngữ riêng (Flux/InfluxQL), khả năng `JOIN` dữ liệu metadata rất yếu và tốn nhiều RAM khi số lượng cardinality thiết bị tăng cao.
  3. *So sánh với ClickHouse:* ClickHouse cực mạnh cho các bài toán phân tích đọc OLAP với hàng tỷ bản ghi, nhưng cấu hình cụm phức tạp, không hỗ trợ giao dịch ACID đầy đủ và cập nhật đơn lẻ khá nặng nề. TimescaleDB cung cấp sự cân bằng hoàn hảo giữa thông lượng ghi cao nhờ Hypertables và sự quen thuộc, tin cậy của hệ sinh thái PostgreSQL.
- **Căn cứ tài liệu:** [ADR-004](../adr/ADR-004-timescaledb-selection.md), [02-design-rationale.md](02-design-rationale.md#thách-thức-b).

---

### Câu 9: Khi 500 nông trại đồng loạt có mạng trở lại sau bão (Thundering Herd), làm thế nào để Cloud Ingestion không bị cạn kiệt Connection Pool và sập Broker?
- **Ý đồ của Giảng viên:** Kiểm tra giải pháp chống xung tải và bảo vệ hệ thống phân tán.
- **Gợi ý trả lời:**
  - Nhóm áp dụng chiến lược phòng thủ 3 lớp (**Three-Tier Defense**):
    1. **Exponential Backoff with Full Jitter tại Edge:** Khi phát hiện có mạng lại, các Gateway không kết nối ngay lập tức mà đợi một khoảng thời gian ngẫu nhiên: t_wait = random(0, \min(T_\max, T_base × 2^retry)). Jitter này dàn phẳng đỉnh tải (Peak Flattening) trên diện rộng.
    2. **EMQX Shared Subscriptions & Connection Rate Limiting:** Broker giới hạn tốc độ thiết lập kết nối mới (`max_conn_rate = 500/s`), các kết nối vượt ngưỡng sẽ được xếp hàng thay vì làm tràn socket của hệ điều hành.
    3. **Đệm phân tán Kafka (Buffering Buffer):** Dữ liệu nạp từ Broker được chuyển ngay vào các Partition của Apache Kafka, đóng vai trò như một "hồ chứa nước lũ" (Shock Absorber), ngăn không cho áp lực tải dội trực tiếp xuống cơ sở dữ liệu TimescaleDB.
- **Căn cứ tài liệu:** [ADR-011](../adr/ADR-011-v2-distributed-kafka-ingestion.md), [ADR-013](../adr/ADR-013-v2-emqx-cluster-50k-connections.md).

---

### Câu 10: Làm thế nào cơ chế Ingestion của Cloud đảm bảo Idempotency (không trùng bản tin) khi lưu trữ dữ liệu nạp từ nhiều luồng song song?
- **Ý đồ của Giảng viên:** Kiểm tra tính đúng đắn của logic lưu trữ dưới áp lực xử lý đồng thời (Concurrent Ingestion).
- **Gợi ý trả lời:**
  1. *Khóa chính tự nhiên duy nhất:* Mỗi bản tin mang một trường `message_id` (kết hợp `device_id` + `timestamp` + `seq_num` hoặc UUID). Trường này được định nghĩa là **PRIMARY KEY** (hoặc Unique Constraint) trên bảng chuỗi thời gian.
  2. *Cơ chế UPSERT có kiểm soát:* Khi thực hiện nạp dữ liệu, lệnh SQL được viết dưới dạng:  
     `INSERT INTO telemetry_readings (...) VALUES (...) ON CONFLICT (message_id) DO NOTHING;`
  3. *Hiệu năng:* Do `message_id` được đánh chỉ mục B-Tree/Hash, việc kiểm tra trùng lặp diễn ra tức thì trong bộ nhớ đệm index. Nếu bản tin đã tồn tại, database đơn giản bỏ qua bản ghi đó và trả về `rowcount = 0` mà không gây ra lỗi transaction abort, bảo đảm tính an toàn tuyệt đối cho cả luồng xử lý.
- **Căn cứ tài liệu:** Mã nguồn [`src/cloud-ingestion/tsdb/tsdb_storage.py`](../src/cloud-ingestion/tsdb/tsdb_storage.py), [QA-01 Verification](05-qa-results.md).

---

### Câu 11: Nếu một nhà sản xuất mới (Vendor B / Vendor C) gửi dữ liệu cảm biến có thêm các trường đo lường lạ (ví dụ: độ dẫn điện của đất EC, cường độ bức xạ PAR), Anti-Corruption Layer (ACL) xử lý thế nào?
- **Ý đồ của Giảng viên:** Kiểm tra thuộc tính Modifiability / Interoperability của kiến trúc (**QAS-04**).
- **Gợi ý trả lời:**
  1. *Tách biệt Payload gốc và Canonical Data Model:* Kiến trúc ACL của nhóm áp dụng mô hình **Dual-Representation**:
     - Các trường cảm biến chuẩn (Độ ẩm đất, Nhiệt độ, Độ ẩm không khí, Pin) được chuẩn hóa trực tiếp vào các cột định kiểu cứng (Strongly-typed columns) của CDM v1.
     - Toàn bộ các trường đặc thù của riêng từng Vendor (như EC, PAR, pH, Nitrogen) được đưa vào một trường kiểu **JSONB động (`additional_metrics`)**.
  2. *Lợi ích:* Hệ thống Ingestion, Alert Engine và Dashboard cơ bản vẫn hoạt động trơn tru mà không cần sửa schema database; đồng thời các ứng dụng phân tích nâng cao vẫn có thể truy vấn các trường mở rộng này qua cú pháp JSONB của PostgreSQL (`WHERE additional_metrics->>'soil_ec' > '2.5'`).
- **Căn cứ tài liệu:** [ADR-008](../adr/ADR-008-multi-vendor-adapter-acl.md).

---

### Câu 12: Tại sao nhóm không dùng luôn MQTT QoS 2 để đảm bảo bản tin chỉ được chuyển giao đúng 1 lần (Exactly-Once) mà lại dùng QoS 1 rồi phải tốn công Dedup ở Cloud?
- **Ý đồ của Giảng viên:** Kiểm tra sự hiểu biết sâu sắc về chi phí giao thức mạng không dây (Protocol Overhead & Latency).
- **Gợi ý trả lời:**
  - Đây là một **Điểm đánh đổi kiến trúc kinh điển (Trade-off Point)**:
    1. *Chi phí bắt tay mạng của QoS 2:* QoS 2 đòi hỏi quy trình bắt tay 4 bước (`PUBLISH` → `PUBREC` → `PUBREL` → `PUBCOMP`). Trên sóng di động 4G nông thôn có độ trễ RTT cao (100 - 300 ms) và tỷ lệ mất gói cao, việc thực hiện 4 bước bắt tay sẽ làm độ trễ tăng vọt lên gấp 4 lần và nguy cơ treo socket khi mạng chập chờn.
    2. *Tải lượng mạng:* Khi có 50.000 cảm biến, QoS 2 sẽ tạo ra 200.000 packets/chu kỳ, làm tiêu tốn dung lượng data SIM và pin của thiết bị.
    3. *Giải pháp tối ưu:* Sử dụng **QoS 1 (At-least-once: chỉ 2 bước PUBLISH/PUBACK)** trên đường truyền mạng để tối đa hóa thông lượng và tối thiểu hóa độ trễ, sau đó đẩy trách nhiệm giải quyết trùng lặp (Dedup) về cho Cloud Ingestion — nơi có tài nguyên tính toán và bộ nhớ RAM dồi dào.
- **Căn cứ tài liệu:** [ADR-001](../adr/ADR-001-mqtt-protocol.md), [ATAM Mục 3.2](06-atam.md).

---

## PHẦN 3: THÀNH VIÊN 3 — DEVICE SHADOW, BẢO MẬT & OTA (CÂU 13 – 19)

### Câu 13: Tại sao lại chọn thuật toán ký số Ed25519 mà không dùng RSA-2048 hay ECDSA (secp256r1) vốn rất phổ biến?
- **Ý đồ của Giảng viên:** Đánh giá hiểu biết về mật mã học ứng dụng trên phần cứng IoT hạn chế tài nguyên.
- **Gợi ý trả lời:**
  1. *Kích thước chữ ký và khóa siêu nhỏ:* Chữ ký Ed25519 chỉ đúng **64 bytes** và Public Key chỉ **32 bytes** (trong khi RSA-2048 cần chữ ký 256 bytes). Kích thước nhỏ giúp nhúng chữ ký trực tiếp vào payload MQTT mà không làm phân mảnh gói tin TCP (Packet Fragmentation).
  2. *Tốc độ tính toán vượt trội trên phần cứng biên:* Ed25519 được tối ưu hóa toán học trên đường cong Edwards `Curve25519`, cho tốc độ ký và xác thực nhanh gấp 5–10 lần so với RSA-2048 và ECDSA. Kết quả đo in-process tại [Test 2A (QAS-02B)](05-qa-results.md) chứng minh: Thời gian xác thực chữ ký tại Gateway chỉ mất ≈ 0.05 ms.
  3. *Khả năng chống tấn công kênh kề (Side-channel Attack Resistance):* Ed25519 được thiết kế chạy với thời gian thực thi bất biến (Constant-time execution), miễn nhiễm trước các cuộc tấn công đo thời gian (Timing attacks) mà ECDSA rất dễ mắc phải nếu cài đặt không khéo.
- **Căn cứ tài liệu:** [ADR-006](../adr/ADR-006-command-signing-anti-replay.md), [ADR-007](../adr/ADR-007-secure-ota-ed25519.md).

---

### Câu 14: Kẻ tấn công bắt một gói tin lệnh mở van hợp lệ và phát lại (Replay Attack) sau 16 phút (vừa hết hạn cửa sổ Nonce Cache 15 phút). Hệ thống của nhóm sẽ chặn nó bằng cách nào?
- **Ý đồ của Giảng viên:** "Gài bẫy" về sự phối hợp giữa Nonce Cache, Timestamp Window và Command TTL.
- **Gợi ý trả lời:**
  - Gói tin phát lại sau 16 phút sẽ **BỊ CHẶN NGAY LẬP TỨC ở tầng kiểm tra Timestamp Window**:
    1. Khi lệnh được tạo ra tại phút thứ 0, nó mang mốc thời gian t_0.
    2. Cửa sổ dung sai thời gian của Gateway là `timestamp_drift_tolerance = 300 giây` (5 phút).
    3. Tại phút thứ 16, khi gói tin replay tới Gateway: Mặc dù chuỗi Nonce đã hết hạn trong bộ đệm Nonce Cache, nhưng Gateway sẽ kiểm tra:  
       |t_current - t_0| = 16 phút = 960 giây > 300 giây.
    4. Lệnh bị Gateway từ chối ngay lập tức với mã lỗi: `TIMESTAMP_OUT_OF_WINDOW`.
    - **Kết luận:** Sự kết hợp giữa **Timestamp Window (≤ 5 phút)** và **Nonce Cache (15 phút)** tạo ra một lớp bảo vệ khép kín: Trong 15 phút đầu lệnh bị chặn bởi Nonce; sau 5 phút lệnh đã bị chặn bởi Timestamp Window. Kẻ tấn công hoàn toàn không có bất kỳ khoảng trống thời gian nào để replay thành công!
- **Căn cứ tài liệu:** Mã nguồn [`src/edge-gateway/actuator/command_validator.py`](../src/edge-gateway/actuator/command_validator.py), [ADR-006](../adr/ADR-006-command-signing-anti-replay.md).

---

### Câu 15: Nếu kẻ tấn công đứng giữa (Man-in-the-Middle) sửa lại trường `timestamp` thành thời gian hiện tại để vượt qua Timestamp Window thì sao?
- **Ý đồ của Giảng viên:** Kiểm tra hiểu biết về tính toàn vẹn (Integrity) của dữ liệu ký số.
- **Gợi ý trả lời:**
  - Kẻ tấn công sẽ **THẤT BẠI 100% ở tầng xác thực chữ ký số (Invalid Signature)**:
    1. Chuỗi bytes chuẩn tắc (Canonical Bytes) để tạo chữ ký Ed25519 bao gồm đầy đủ: `cmd_id`, `target`, `action`, `duration_sec`, `nonce`, `timestamp` và `ttl_seconds`.
    2. Nếu kẻ tấn công thay đổi dù chỉ 1 bit trong trường `timestamp`, hàm băm mật mã sẽ thay đổi hoàn toàn.
    3. Do kẻ tấn công không nắm giữ Private Key của Cloud, chúng không thể tạo lại chữ ký mới hợp lệ tương ứng với timestamp vừa sửa. Khi Gateway thực hiện `public_key.verify()`, lệnh sẽ bị ném ngoại lệ `INVALID_SIGNATURE` và loại bỏ ngay lập tức.
- **Căn cứ tài liệu:** [ADR-006](../adr/ADR-006-command-signing-anti-replay.md), [Test 4 — QAS-03 Security Verification](05-qa-results.md).

---

### Câu 16: Khi có mạng trở lại, nếu người dùng trên App vừa gửi lệnh ĐÓNG van (`desired = CLOSE`), nhưng Gateway lúc offline vừa tự động BẬT van (`reported = OPEN`), Device Shadow giải quyết xung đột này như thế nào?
- **Ý đồ của Giảng viên:** Kiểm tra thuật toán hòa giải trạng thái phân tán (Distributed State Reconciliation).
- **Gợi ý trả lời:**
  - Nhóm giải quyết bằng nguyên tắc **Ưu tiên Tự trị Phân cấp (Hierarchical Precedence)** được hoàn thiện trong ATAM v2:
    1. *Nguyên tắc an toàn nông nghiệp:* Quyết định của Gateway tại biên là quyết định cứu cây trồng dựa trên cảm biến thực tế tại ruộng (độ ẩm < 40%). Lệnh của người dùng trên App có thể xuất phát từ việc nhìn thấy dữ liệu cũ khi mất mạng.
    2. *Hòa giải trạng thái:* Khi kết nối phục hồi, trạng thái `reported = OPEN` kèm cờ `offline_rule_override = true` từ Gateway được đẩy lên Cloud. Device Shadow Service sẽ thực hiện **Reported Overrides Desired**: Trạng thái thực tế tại ruộng sẽ ghi đè và hủy bỏ lệnh `CLOSE` chưa thực thi của Cloud.
    3. Đồng thời, một thông báo Push Notification được gửi về điện thoại của nông dân: *"Van khu vực A đã được Gateway tự động bật tưới do đất khô kiệt lúc mất mạng. Lệnh ĐÓNG của bạn đã được hủy để bảo vệ cây trồng."*
- **Căn cứ tài liệu:** [ADR-005 Amended](../adr/ADR-005-device-shadow-pattern.md), [ATAM Mục 5 (Đề xuất 4)](06-atam.md).

---

### Câu 17: Trong quá trình cập nhật OTA, nếu đang nạp firmware qua sóng 4G thì bị mất điện hoặc đứt sóng giữa chừng, thiết bị có bị "biến thành cục gạch" (bricked) không?
- **Ý đồ của Giảng viên:** Kiểm tra tính an toàn của quy trình cập nhật firmware từ xa (**QAS-01 / QAS-03**).
- **Gợi ý trả lời:**
  - Thiết bị **TUYỆT ĐỐI AN TOÀN** nhờ kiến trúc **Dual-Bank A/B Partitioning**:
    1. Bộ nhớ Flash của thiết bị được chia thành 2 phân vùng độc lập: Phân vùng A (Active Firmware đang chạy) và Phân vùng B (Standby Firmware để nạp mới).
    2. Khi tải firmware OTA qua 4G, gói tin được ghi dần vào Phân vùng B. Nếu mất mạng hoặc mất điện: Phân vùng A vẫn nguyên vẹn 100%, thiết bị khởi động lại vẫn chạy bình thường từ Phân vùng A.
    3. Chỉ sau khi Phân vùng B tải xong 100%, kiểm tra băm SHA-256 khớp và xác thực chữ ký số Ed25519 thành công, Bootloader mới đổi cờ `boot_partition = B` và khởi động lại.
    4. Thậm chí sau khi khởi động vào B, Gateway phải chạy tự kiểm tra (Self-test) thành công trong 60 giây và gửi heartbeat về Cloud thì phân vùng B mới được xác nhận vĩnh viễn; nếu self-test thất bại (Watchdog timeout), Bootloader tự động rollback về Phân vùng A.
- **Căn cứ tài liệu:** [ADR-007](../adr/ADR-007-secure-ota-ed25519.md).

---

### Câu 18: Việc sử dụng phân vùng kép Dual A/B làm tăng gấp đôi dung lượng bộ nhớ Flash cần thiết trên thiết bị biên. Chi phí này có xứng đáng không?
- **Ý đồ của Giảng viên:** Đánh giá điểm đánh đổi giữa chi phí phần cứng (BOM Cost) và chi phí vận hành bảo trì (O&M Cost).
- **Gợi ý trả lời:**
  - *Hoàn toàn xứng đáng và mang tính sống còn:*
    1. Giá thành của bộ nhớ Flash hiện nay rất rẻ (việc tăng từ 8 MB lên 16 MB Flash chỉ làm tăng giá thành phần cứng khoảng 0.3 - 0.5 USD cho mỗi bo mạch).
    2. Ngược lại, nếu thiết bị bị "brick" do mất điện khi OTA, nông trại thường ở vùng sâu vùng xa (Lâm Đồng, Đắk Lắk), chi phí cử kỹ sư đến tận vườn tháo bo mạch cắm cáp nạp lại firmware tốn hàng triệu đồng tiền đi lại và làm đình trệ hoạt động tưới tiêu nhiều ngày. Dual A/B là tiêu chuẩn công nghiệp bắt buộc cho mọi hệ thống IoT thương mại.
- **Căn cứ tài liệu:** [ADR-007](../adr/ADR-007-secure-ota-ed25519.md).

---

### Câu 19: Nếu Cloud Private Key dùng để ký lệnh điều khiển van bị hacker đánh cắp, quy trình ứng phó khẩn cấp (Incident Response) của hệ thống sẽ diễn ra như thế nào?
- **Ý đồ của Giảng viên:** Kiểm tra quy trình quản lý vòng đời khóa mật mã và khả năng thu hồi (Key Revocation).
- **Gợi ý trả lời:**
  1. *Cách ly khẩn cấp (Emergency Lockdown):* Bật chế độ `MAINTENANCE_MODE` trên Cloud Ingestion và phát bản tin broadcast qua kênh khẩn cấp yêu cầu tất cả Gateway tạm thời chuyển sang chế độ **Thuần Tự Trị Biên (Pure Autonomous Mode)** — từ chối tất cả các lệnh từ xa gửi xuống.
  2. *Tạo cặp khóa mới:* Tạo cặp khóa Ed25519 mới (`Key Version 2`) trên hệ thống phần cứng chuyên dụng Cloud HSM (Hardware Security Module).
  3. *Cập nhật Public Key xuống Gateway qua OTA ký kép:* Đóng gói bản cập nhật cấu hình Public Key mới, ký số bằng **Master Offline Root Key** (khóa tối cao được lưu trữ offline trong két sắt an toàn) và đẩy xuống toàn bộ Gateway qua kênh OTA an toàn để thay thế Public Key cũ.
- **Căn cứ tài liệu:** [ADR-006](../adr/ADR-006-command-signing-anti-replay.md), [ATAM Mục 3.3](06-atam.md).

---

## PHẦN 4: THÀNH VIÊN 4 — ĐÁNH GIÁ ATAM, TRADE-OFFS & LỘ TRÌNH V2 (CÂU 20 – 25)

### Câu 20: Trong phương pháp đánh giá kiến trúc ATAM, điểm khác biệt cốt lõi giữa "Sensitivity Point" và "Trade-off Point" là gì? Lấy ví dụ minh họa rõ nhất trong dự án AgriSense.
- **Ý đồ của Giảng viên:** Kiểm tra kiến thức học thuật về phương pháp ATAM chuẩn của SEI.
- **Gợi ý trả lời:**
  1. **Sensitivity Point (Điểm nhạy cảm):** Là một thuộc tính hoặc tham số cấu hình đơn lẻ của kiến trúc mà khi thay đổi sẽ tác động mạnh mẽ đến **MỘT** thuộc tính chất lượng duy nhất.
     - *Ví dụ trong AgriSense:* Kích thước bộ đệm SQLite Outbox (`buffer_size_mb`, với kích thước thực đo **492 B/bản ghi**). Ở mức thực tế từng hộ (17 sensor/gateway) cần **~24,1 MB/ngày** (72h ≈ 72 MB); ở mức worst-case simulator (1.000 sensor/1 gateway) cần **~1,42 GB** cho 24 giờ (mở rộng 72h ≈ 4,25 GB) → Tác động trực tiếp lên **Availability (QAS-01)**.
  2. **Trade-off Point (Điểm đánh đổi):** Là một quyết định kiến trúc ảnh hưởng đến **TỪ HAI THUỘC TÍNH CHẤT LƯỢNG TRỞ LÊN**, trong đó một thuộc tính được cải thiện thì thuộc tính kia bắt buộc phải bị suy giảm.
     - *Ví dụ trong AgriSense:* Quyết định chọn **MQTT QoS 1 thay vì QoS 0**. Việc chọn QoS 1 giúp tăng **Reliability/Data Integrity** (có xác nhận ACK, không mất bản tin) nhưng bắt buộc phải đánh đổi làm giảm **Performance / Bandwidth** (tăng gấp đôi số lượng gói tin trên mạng và sinh ra rủi ro bản tin trùng lặp buộc Cloud phải tốn CPU làm dedup).
- **Căn cứ tài liệu:** [06-atam.md Mục 1 & 4](06-atam.md).

---

### Câu 21: Tại sao kết quả đo Giai đoạn 5 lại cho thấy Single-node SQLite chỉ đạt ~120 msg/s? Đây là do code của nhóm viết chưa tối ưu hay là giới hạn vật lý của hệ thống?
- **Ý đồ của Giảng viên:** Kiểm tra sự trung thực khoa học và khả năng phân tích nguyên nhân gốc rễ (Root Cause Analysis).
- **Gợi ý trả lời:**
  - Đây là **Giới hạn vật lý của cơ chế ghi đĩa tuần tự có đảm bảo ACID**, hoàn toàn không phải do logic code:
    1. Ở phiên bản v1, mỗi khi có 1 bản tin đến, tiến trình gọi `insert_telemetry()`. Với mỗi lời gọi, SQLite phải mở giao dịch (`BEGIN TRANSACTION`), ghi vào file WAL, và thực hiện lời gọi hệ thống `fsync()` để đẩy dữ liệu từ RAM của hệ điều hành xuống đĩa từ/SSD nhằm bảo đảm an toàn.
    2. Trên các ổ cứng thông thường, tốc độ quay của đĩa hoặc độ trễ I/O flash giới hạn số lượt `fsync` ở mức 100 - 150 IOPS/giây. Do đó, việc đạt ≈ 120 msg/s là con số hoàn toàn tự nhiên và phản ánh trung thực năng lực của một tiến trình ghi đơn lẻ.
    3. Nhóm đã ghi nhận trung thực giới hạn này trong [Báo cáo Test 3 — QAS-02A](05-qa-results.md) chứ không bịa số hay giả lập dữ liệu ảo, từ đó làm động lực khoa học để phát triển giải pháp kiến trúc v2.
- **Căn cứ tài liệu:** [05-qa-results.md Mục 2.3](05-qa-results.md), [ATAM Mục 3.2](06-atam.md).

---

### Câu 22: Nhóm đã thực hiện cải tiến kỹ thuật cụ thể nào trong mã nguồn prototype để nâng thông lượng từ 123 msg/s lên 28.872 msg/s?
- **Ý đồ của Giảng viên:** Kiểm tra xem nhóm có thực sự bắt tay vào code và đo lường thực tế hay chỉ nói lý thuyết suông.
- **Gợi ý trả lời:**
  - Nhóm đã áp dụng kỹ thuật **Group Commit & Bulk Batch Ingestion (executemany)** trong file `tsdb_storage.py`:
    1. *Thay đổi cơ chế giao dịch:* Thay vì thực hiện N giao dịch riêng biệt với N lần `fsync()` tốn kém, nhóm gom 250 - 500 bản tin vào một lô duy nhất trong bộ nhớ và thực thi bằng một lệnh `cursor.executemany()` bên trong **DUY NHẤT 1 TRANSACTION**.
    2. *Tối ưu hóa I/O đĩa:* Số lần gọi `fsync()` giảm đi từ N lần xuống còn đúng 1 lần cho cả lô. Chi phí ghi đĩa được phân bổ đều (amortized) cho hàng trăm bản ghi.
    3. *Kết quả thực nghiệm:* Chạy kịch bản đo kiểm trực tiếp `qa_v2_optimization_benchmark.py` trên chính máy trạm thực tế cho thấy: Thời gian nạp 5.000 bản tin giảm từ 40.64 giây xuống chỉ còn **0.17 giây**, đạt thông lượng **28.872,6 msg/s (tăng tốc gấp 234.7 lần)**, chứng minh trọn vẹn năng lực kiến trúc v2.
- **Căn cứ tài liệu:** Mã nguồn [`src/cloud-ingestion/tsdb/tsdb_storage.py`](../src/cloud-ingestion/tsdb/tsdb_storage.py), [06-atam.md Mục 6](06-atam.md).

---

### Câu 23: Việc chuyển từ Mosquitto sang EMQX Cluster và bổ sung Apache Kafka ở phiên bản v2 có vi phạm nguyên tắc YAGNI (You Aren't Gonna Need It) và làm tăng độ phức tạp quá mức không?
- **Ý đồ của Giảng viên:** Đánh giá tư duy cân bằng giữa Over-engineering và Future-proofing trong thiết kế phần mềm.
- **Gợi ý trả lời:**
  1. *Tuân thủ lộ trình tiến hóa (Evolutionary Architecture):* Nhóm **KHÔNG** làm phức tạp hóa ngay từ đầu. Ở Giai đoạn 4 (Prototype), nhóm sử dụng Mosquitto và Single Ingestion Process để hệ thống gọn nhẹ, dễ chạy trên Docker một máy tính cá nhân.
  2. *Cơ sở thực nghiệm kích hoạt chuyển giao:* Quyết định nâng cấp lên EMQX Cluster và Kafka chỉ được phê duyệt tại **ADR-011** và **ADR-013** sau khi kết quả đo định lượng tại Giai đoạn 5 chứng minh cấu hình đơn node đã chạm trần vật lý tại 5.000 thiết bị. Khi bài toán kinh doanh mở rộng lên 50.000 thiết bị trên nhiều tỉnh thành, việc dùng Kafka và EMQX là yêu cầu bắt buộc để chống sập hệ thống chứ không phải sở thích công nghệ.
- **Căn cứ tài liệu:** [ADR-011](../adr/ADR-011-v2-distributed-kafka-ingestion.md), [ADR-013](../adr/ADR-013-v2-emqx-cluster-50k-connections.md).

---

### Câu 24: Một giả định chưa kiểm chứng (Unverified Assumption) lớn nhất có thể làm sụp đổ kiến trúc này ngoài thực tế là gì?
- **Ý đồ của Giảng viên:** Đánh giá tính khiêm tốn khoa học và tầm nhìn của một Kiến trúc sư trưởng (Chief Architect).
- **Gợi ý trả lời:**
  - *Đó là Giả định về An toàn Vật lý (Physical Security) của Gateway và Cảm biến:*
    1. Toàn bộ thiết kế an ninh của nhóm (Ed25519, Token, TLS, Nonce) giả định rằng Gateway là một thiết bị tin cậy (Trust Boundary).
    2. *Thực tế thực địa:* Thiết bị IoT nông nghiệp lắp đặt ở các chòi canh, nhà màng hẻo lánh không có người bảo vệ 24/7. Kẻ gian hoàn toàn có thể cạy hộp, tháo thẻ nhớ microSD để trích xuất Public Key, hoặc cắm kẹp nạp phần mềm qua cổng giao tiếp phần cứng (UART/JTAG) trên bo mạch để nạp mã độc qua mặt toàn bộ các lớp bảo vệ mạng.
    3. *Hướng giải quyết trong tương lai:* Cần tích hợp chip bảo mật phần cứng **Secure Element (như ATECC608A hoặc TPM 2.0)** để lưu trữ khóa bí mật trong vùng nhớ chống can thiệp vật lý (Tamper-proof storage) và đổ keo epoxy niêm phong các chân giao tiếp trên bo mạch.
- **Căn cứ tài liệu:** [ATAM Mục 3.3 (UA3.1)](06-atam.md).

---

### Câu 25: Nếu giảng viên yêu cầu mở rộng quy mô hệ thống gấp 10 lần bài toán v2 — lên mức 500.000 thiết bị cảm biến trên cả nước, kiến trúc hiện tại sẽ cần thay đổi những gì ở tầng cơ sở dữ liệu?
- **Ý đồ của Giảng viên:** Thử thách khả năng tư duy mở rộng quy mô cực hạn (Extreme Scalability).
- **Gợi ý trả lời:**
  1. *Quy mô tải của 500.000 thiết bị:* Thông lượng bình thường đạt ≈ 16.667 msg/s, tải đỉnh đạt ≈ 83.333 msg/s. Lưu lượng dữ liệu sinh ra khoảng 600 GB/ngày.
  2. *Những thay đổi bắt buộc ở tầng cơ sở dữ liệu:*
     - **TimescaleDB Distributed Hypertables:** Chuyển từ TimescaleDB đơn node sang **Cụm TimescaleDB Đa Node (Multi-Node Cluster)**: Một Access Node điều phối và nhiều Data Nodes lưu trữ phân tán. Dữ liệu được băm (hash sharded) theo cột `farm_id` sang các Data Nodes khác nhau.
     - **Tiered Storage (Phân tầng lưu trữ tự động):** Dữ liệu nóng (< 7 ngày) lưu trên cụm NVMe SSD để phục vụ cảnh báo và dashboard thời gian thực; dữ liệu từ 7 - 90 ngày được nén bằng thuật toán nén cột của TimescaleDB (tiết kiệm 90% dung lượng); dữ liệu cũ hơn 90 ngày được tự động đẩy về **Data Lakehouse (như Apache Iceberg / Parquet trên AWS S3)** để đào tạo mô hình AI cây trồng với chi phí lưu trữ cực rẻ.
- **Căn cứ tài liệu:** [ADR-004](../adr/ADR-004-timescaledb-selection.md), [ATAM Mục 5](06-atam.md).
