# Đặc Tả Phương Pháp Đo Lường Của Các Script QA (What Each Script Measures)

Tài liệu này ghi nhận phương pháp đo lường kỹ thuật, phạm vi, điểm bắt đầu/kết thúc bộ đếm giờ và môi trường thực thi của 5 script kiểm thử QA trong `prototype/tests/qa/`.

---

## 1. `qa_availability.py` (Kiểm chứng QAS-01: Availability & Offline Resilience)

- **Môi trường thực thi:** **Trong cùng tiến trình (In-Process Emulation)**.
- **Có chạy trên container Docker thật không:** **KHÔNG**. Script tự khởi tạo trực tiếp 3 đối tượng Python:
  - `SQLiteOutboxBuffer(db_path=...)` đại diện cho bộ đệm Edge Gateway.
  - `LocalRuleEngine(...)` đại diện cho engine luật tưới tại biên.
  - `TSDBStorage(db_path=...)` đại diện cho kho lưu trữ Cloud TSDB.
  Tất cả thao tác trên 2 tệp cơ sở dữ liệu SQLite tạm thời trong thư mục `tempfile.mkdtemp()`.
- **Điểm bắt đầu & kết thúc của bộ đếm thời gian:**
  - **Đo thời gian xả đệm (`sync_duration`):**
    - *Bắt đầu (`t_sync_start = time.perf_counter()`):* Ngay trước vòng lặp lấy lô `gateway_storage.get_pending_batch(batch_size=100)`.
    - *Kết thúc (`t_sync_end = time.perf_counter()`):* Ngay sau khi toàn bộ bản tin backlog đã được insert vào `cloud_storage` và đánh dấu `mark_sent()`.
    - *Công thức:* `sync_duration = t_sync_end - t_sync_start`; `sync_throughput = offline_count / sync_duration`.
- **Bản chất đo lường:** Đo tốc độ đọc/ghi I/O giữa 2 tệp SQLite cục bộ trong bộ nhớ đĩa; **không** có độ trễ truyền thông mạng TCP, **không** có rate-limiting sleep của luồng Dispatcher thực địa.

---

## 2. `qa_performance.py` (Kiểm chứng QAS-02B: Command Latency & QAS-05: Alert Latency)

- **Môi trường thực thi:** **Trong cùng tiến trình (In-Process Micro-benchmark)**.
- **Có chạy trên container Docker thật không:** **KHÔNG**.
- **Điểm bắt đầu & kết thúc của bộ đếm thời gian:**
  - **Đo độ trễ lệnh van (Command Latency):**
    - *Bắt đầu (`t0 = time.perf_counter()`):* Trước khi gọi `signer.create_signed_command()` (hàm ký số Ed25519 bằng Private Key).
    - *Tiến trình trung gian:* Lệnh được chuyển trực tiếp vào hàm `validator.validate_command()` (xác minh chữ ký số Ed25519 bằng Public Key, kiểm tra Timestamp window và Nonce cache) $\rightarrow$ gọi `time.sleep(0.002)` giả lập 2ms trễ đóng ngắt rơ-le phần cứng.
    - *Kết thúc (`t1 = time.perf_counter()`):* Ngay sau khi hoàn tất xác minh và giả lập rơ-le.
    - *Công thức:* `latency_ms = (t1 - t0) * 1000.0` (đo trên $N = 250$ lệnh, tính $p50, p95, p99$).
  - **Đo độ trễ phát hiện cảnh báo CEP (Alert Detection Latency):**
    - *Bắt đầu (`t_alert_start = time.perf_counter()`):* Trước khi truyền 1 mẫu dictionary đo đạc dị thường vào hàm `alert_engine.check_telemetry(telemetry_sample)`.
    - *Kết thúc (`t_alert_end = time.perf_counter()`):* Ngay sau khi hàm `check_telemetry` trả về danh sách các cảnh báo được kích hoạt.
- **Bản chất đo lường:** Đây là vi đo lường (Micro-benchmark) về năng lực tính toán mật mã Ed25519 và logic so sánh ngưỡng trên CPU; **không** đo độ trễ mạng Internet WAN, hàng đợi MQTT broker, và **chưa** gọi sang Zalo ZNS API ngoại vi.

---

## 3. `qa_scalability.py` (Kiểm chứng QAS-02A: Scalability & Ingestion Stress)

- **Môi trường thực thi:** **Trong cùng tiến trình (In-Process Direct Storage Ingestion)**.
- **Có chạy trên container Docker thật không:** **KHÔNG**.
- **Điểm bắt đầu & kết thúc của bộ đếm thời gian:**
  - *Bắt đầu (`t0 = time.perf_counter()`):* Trước khi bắt đầu vòng lặp gọi hàm `storage.insert_telemetry(telemetry)` cho $N$ bản tin tương ứng với từng nấc quy mô (1.000, 5.000, 10.000 cảm biến).
  - *Kết thúc (`t1 = time.perf_counter()`):* Sau khi toàn bộ các bản ghi đã được ghi và commit vào SQLite WAL.
  - *Công thức:* `throughput = inserted_count / (t1 - t0)`.
  - *Tài nguyên CPU/RAM:* Thu thập qua thư viện `psutil` từ tiến trình Python đang chạy (`process.memory_info().rss`).
- **Bản chất đo lường:** Đo năng lực nạp bản tin trực tiếp vào module lưu trữ TSDB trên ổ cứng; **không** bao gồm luồng mạng đón nhận từ MQTT broker và không có consumer lag phân tán.

---

## 4. `qa_security.py` (Kiểm chứng QAS-03: Security & Cryptographic Attack Vector Rejection)

- **Môi trường thực thi:** **Trong cùng tiến trình (In-Process Unit/Integration Harness)**.
- **Có chạy trên container Docker thật không:** **KHÔNG**.
- **Điểm bắt đầu & kết thúc của bộ đếm thời gian:** Script **không** đo thời gian phản hồi, mà đếm tỷ lệ chặn thành công trên 100 lần lặp cho mỗi vector tấn công:
  1. *Vector 1 (Rogue Unsigned):* Gửi lệnh thiếu trường `signature`.
  2. *Vector 2 (Tampered Payload):* Sửa trường `action` sau khi lệnh đã được ký bằng Private Key.
  3. *Vector 3 (Replay Attack):* Phát lại lệnh hợp lệ lần thứ 2 với cùng mã `nonce`.
  4. *Vector 4 (Expired TTL):* Gửi lệnh có `timestamp` lệch quá hạn TTL.
  5. *Vector 5 (Malicious OTA):* Nạp firmware giả mạo đã bị sửa đổi bytecode.
- **Bản chất đo lường:** Đánh giá tính đúng đắn toán học của thuật toán mật mã học Ed25519 và cache Nonce trượt 15 phút.

---

## 5. `qa_v2_optimization_benchmark.py` (Đo Lường Cải Tiến Kiến Trúc Ingestion)

- **Môi trường thực thi:** **Trong cùng tiến trình (In-Process A/B Comparison)**.
- **Có chạy trên container Docker thật không:** **KHÔNG**.
- **Điểm bắt đầu & kết thúc:** Đo thời gian `time.perf_counter()` hoàn thành nạp $N$ bản tin giữa 2 chiến lược:
  - *v1 (Single-record commit):* Gọi `insert_telemetry()` từng bản ghi với `PRAGMA synchronous = FULL`.
  - *v2 (Group Commit):* Gọi `insert_batch_telemetry()` theo lô 250 bản ghi trong 1 transaction duy nhất.
- **Bản chất đo lường:** Chứng minh hiệu quả giảm tải I/O đĩa từ $O(N)$ xuống $O(1)$ lần fsync.
