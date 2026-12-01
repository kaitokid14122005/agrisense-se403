# Bảng Đối Chiếu Mâu Thuẫn Giữa Số Liệu Baseline Và Tài Liệu Kiến Trúc SAD

> **Tài liệu nguồn baseline:** `baseline/*.txt` (Đo thực tế ngày 28/11/2026 trên máy trạm Windows 11, Python 3.14.7)  
> **Tài liệu đối chiếu:** `docs/M1-architectural-drivers.md`, `docs/05-qa-results.md`, `docs/06-atam.md`, `docs/02-design-rationale.md`, `docs/adr/`  
> **Nguyên tắc phân loại nguyên nhân:**
> - **[ĐÃ XÁC MINH]:** Kèm bằng chứng cụ thể từ mã nguồn (file, dòng code), lịch sử commit (git log) hoặc tệp kết quả đo đạc thực tế có trong kho lưu trữ.
> - **[GIẢ THUYẾT CHƯA XÁC MINH]:** Nhận định hợp lý về mặt lý thuyết nhưng chưa có dữ liệu đo đạc trực tiếp hoặc chưa có mã nguồn cài đặt để đối soát.

---

## Bảng Phân Tích Chi Tiết 5 Điểm Mâu Thuẫn

### 1. Độ trễ lệnh điều khiển van (QAS-02B): $5.33\text{ ms}$ (Baseline) vs $1.8\text{ s}$ (SAD)

- **Số liệu đo trong Baseline:**
  - $p50 = 2.63\text{ ms}$, $p95 = 3.28\text{ ms}$, **$p99 = 5.33\text{ ms}$** *(nguồn: `baseline/qa_performance.txt`)*.
- **Số liệu ghi trong SAD / QA Results:**
  - $p50 \approx 450 - 600\text{ ms}$, $p95 \approx 1.2\text{ s}$, **$p99 \approx 1.8\text{ s}$** (ngưỡng kiến trúc $\le 3.0\text{ s}$) *(nguồn: `docs/05-qa-results.md` dòng 99, 102; `docs/02-design-rationale.md` dòng 26)*.
- **Xuất xứ con số trong SAD:**
  - **[ĐÃ XÁC MINH]:** Con số $p99 \approx 1.8\text{ s}$ (và $p95 \approx 1.2\text{ s}$) xuất phát từ các đợt chạy script kiểm thử đầu-cuối qua Docker MQTT phân tán [`scripts/qas02b_bench.py`](../scripts/qas02b_bench.py) kết hợp giả lập suy hao đường truyền 4G (`tc netem`) (tại tag pre-unify: prototype/scripts/qas02b_bench.py). Dữ liệu thô được ghi nhận trong các file CSV: [`data/qas02b_linux_1000.csv`](../data/qas02b_linux_1000.csv) và [`data/qas02b_rest_1000.csv`](../data/qas02b_rest_1000.csv) (tại tag pre-unify: prototype/data/qas02b_linux_1000.csv, prototype/data/qas02b_rest_1000.csv).
- **Phân loại nguyên nhân mâu thuẫn:**
  - **[ĐÃ XÁC MINH]:** `prototype/tests/qa/qa_performance.py` (dòng 37-61) là **in-process micro-benchmark**, chỉ đo thời gian CPU thực thi hàm `signer.create_signed_command()` (ký Ed25519) và `validator.validate_command()` (verify chữ ký, kiểm tra nonce) cộng thêm `time.sleep(0.002)` giả lập rơ-le trong 1 hàm Python duy nhất. Toàn bộ chu trình này chỉ tốn $\sim 3 - 5\text{ ms}$ CPU.
  - **[ĐÃ XÁC MINH]:** Ngược lại, bài đo $1.8\text{ s}$ trong SAD là chu trình phân tán đầu-cuối (End-to-End): Client gửi REST POST $\rightarrow$ `device-shadow-svc` $\rightarrow$ MQTT Cloud Broker $\rightarrow$ Mạng WAN ảo $\rightarrow$ `edge-gateway` $\rightarrow$ SQLite I/O $\rightarrow$ gửi MQTT Reported State ACK ngược lại Cloud.

---

### 2. Độ trễ phát hiện cảnh báo CEP (QAS-05): $0.010\text{ ms}$ (Baseline) vs $2.1\text{ s}$ (SAD)

- **Số liệu đo trong Baseline:**
  - Trung bình $= 0.006\text{ ms}$, **$p95 = 0.010\text{ ms}$** ($10\ \mu\text{s}$) *(nguồn: `baseline/qa_performance.txt`)*.
- **Số liệu ghi trong SAD / QA Results:**
  - Tổng độ trễ phát hiện và bắn cảnh báo: **$\approx 2.1\text{ s}$** (ngưỡng kiến trúc $\le 60.0\text{ s}$) *(nguồn: `docs/M1-architectural-drivers.md` dòng 40; `docs/02-design-rationale.md` dòng 29)*.
- **Xuất xứ con số trong SAD:**
  - **[ĐÃ XÁC MINH]:** Con số $2.1\text{ s}$ **KHÔNG PHẢI LÀ SỐ LIỆU ĐO THỰC NGHIỆM**, mà là **CÔNG THỨC ƯỚC TÍNH GIẢI TÍCH (Analytical Estimation)** do nhóm kiến trúc sư tự đặt ra tại tài liệu [M1-architectural-drivers.md](M1-architectural-drivers.md) (dòng 40):
    $$\text{Tổng độ trễ} \approx 1.5\text{s (chu kỳ cảm biến)} + 0.1\text{s (xử lý CEP)} + 0.5\text{s (gọi Zalo API)} \approx 2.1\text{s} \le 60\text{s}$$
    Chính tài liệu M1 dòng 40 đã ghi chú: *"độ trễ gọi Zalo API & missed-heartbeat là phân tích kiến trúc, chưa đo thực nghiệm"*.
- **Phân loại nguyên nhân mâu thuẫn:**
  - **[ĐÃ XÁC MINH]:** `prototype/tests/qa/qa_performance.py` (dòng 72-88) chỉ đo thời gian CPU thực thi của hàm `alert_engine.check_telemetry(telemetry_sample)` trên 1 dictionary Python trong bộ nhớ RAM, nên chỉ mất đúng $0.010\text{ ms}$ ($10\ \mu\text{s}$).
  - **[ĐÃ XÁC MINH]:** Hệ thống AgriSense v1 **HOÀN TOÀN CHƯA NỐI VỚI ZALO ZNS HOẶC FCM THẬT**. Module gửi cảnh báo ngoại vi mới dừng lại ở lệnh `print()` console và lưu bảng `alerts_log` trong [`src/cloud-ingestion/main.py`](../src/cloud-ingestion/main.py) (tại tag pre-unify: prototype/cloud-ingestion/main.py:94-97). Do đó, con số $0.5\text{s}$ gọi Zalo trong SAD hoàn toàn là giả định lý thuyết trên giấy.

---

### 3. Thông lượng tiếp nhận TSDB đơn node (QAS-02A): $\sim 500\text{ msg/s}$ (Baseline) vs trần $120\text{ msg/s}$ (SAD)

- **Số liệu đo trong Baseline:**
  - Tier 1K: **$485.5\text{ msg/s}$**; Tier 5K: **$494.9\text{ msg/s}$**; Tier 10K: **$507.1\text{ msg/s}$** *(nguồn: `baseline/qa_scalability.txt`)*.
- **Số liệu ghi trong SAD / QA Results:**
  - Trần thông lượng tiếp nhận đơn node SQLite WAL: **$\approx 120\text{ msg/s}$** *(nguồn: `docs/05-qa-results.md` dòng 171; `docs/06-atam.md` dòng 89)*.
- **Xuất xứ con số trong SAD:**
  - **[ĐÃ XÁC MINH]:** Con số $\approx 120\text{ msg/s}$ xuất phát từ kết quả đo đạc thực nghiệm ban đầu ghi tại `docs/05-qa-results.md` Mục 2.1 dòng 46 & 90: bài đo ngày 18/11/2026 đạt `120.1 msg/s` (xả 400 bản tin trong 3.331s).
- **Phân loại nguyên nhân mâu thuẫn:**
  - **[ĐÃ XÁC MINH]:** Con số $120\text{ msg/s}$ trong SAD phản ánh phiên bản mã nguồn cũ của `TSDBStorage` khi mỗi lần gọi `insert_telemetry()` đều thực hiện `sqlite3.connect()` và đóng kết nối với `PRAGMA synchronous = FULL`, gây nghẽn tại lệnh gọi hệ thống `fsync()` (tốc độ đĩa bị chặn ở 120 - 150 ops/s).
  - **[ĐÃ XÁC MINH]:** Trong mã nguồn hiện tại của [`src/cloud-ingestion/tsdb/tsdb_storage.py`](../src/cloud-ingestion/tsdb/tsdb_storage.py) (tại tag pre-unify: prototype/cloud-ingestion/tsdb/tsdb_storage.py:35-46), module đã được nâng cấp lên **v1.1-0**: sử dụng kết nối ghi lâu dài (Thread-local Persistent Connection `_get_write_connection`) kết hợp WAL mode, giúp loại bỏ chi phí mở/đóng kết nối liên tục, nâng thông lượng in-process lên $\sim 500\text{ msg/s}$ trên máy trạm Windows 11.
  - **[GIẢ THUYẾT CHƯA XÁC MINH]:** Khi chạy trong Docker Compose với nhiều container chia sẻ tài nguyên CPU/RAM và có tải mạng thật từ simulator, thông lượng thực tế có thể sẽ tụt xuống thấp hơn con số $500\text{ msg/s}$ của bài đo in-process đơn độc.

---

### 4. Tốc độ xả đệm Store-and-Forward (QAS-01): $488.2\text{ msg/s}$ (Baseline) vs $25 - 27\text{ msg/s}$ (SAD)

- **Số liệu đo trong Baseline:**
  - Thời gian xả: **$0.819\text{ s}$**; Tốc độ xả: **$488.2\text{ msg/s}$** *(nguồn: `baseline/qa_availability.txt`)*.
- **Số liệu ghi trong SAD / QA Results:**
  - Tốc độ xả đệm quy định: **$25 - 27\text{ msg/s/gateway}$**; Thời gian xả thực tế 400 tin: **$8.615\text{ s}$** *(nguồn: `docs/05-qa-results.md` dòng 50-51; `adr/ADR-014-thundering-herd-mitigation.md` dòng 45)*.
- **Xuất xứ con số trong SAD:**
  - **[ĐÃ XÁC MINH]:** Con số **$27\text{ msg/s}$** là phép tính lý thuyết bảo vệ tải: $8.333\text{ msg/s}$ (tải đỉnh v2) $/ 300\text{ hộ} \approx 27.7\text{ msg/s/gateway}$.
  - **[ĐÃ XÁC MINH]:** Con số **$25\text{ msg/s}$** xuất phát trực tiếp từ cấu hình tham số trong mã nguồn [`src/edge-gateway/main.py`](../src/edge-gateway/main.py) (tại tag pre-unify: prototype/edge-gateway/main.py:43-44): `SYNC_BATCH_SIZE = 50` (hoặc `25` theo ADR-014) và `SYNC_INTERVAL_SEC = 1.0` (tức xả 25 tin mỗi giây).
  - **[ĐÃ XÁC MINH]:** Con số thời gian xả $8.615\text{ s}$ xuất phát từ tệp log đo 300 giây [`scripts/measure_sim_300s.py`](../scripts/measure_sim_300s.py) (tại tag pre-unify: prototype/scripts/measure_sim_300s.py).
- **Phân loại nguyên nhân mâu thuẫn:**
  - **[ĐÃ XÁC MINH]:** Script `prototype/tests/qa/qa_availability.py` (dòng 115-135) chạy vòng lặp `while True: batch = gateway_storage.get_pending_batch(); cloud_storage.insert_telemetry()` liên tục trong RAM/disk cục bộ **MÀ KHÔNG CÓ LỆNH SLEEP**, đẩy tốc độ xả lên tối đa năng lực phần cứng ($488.2\text{ msg/s}$).
  - **[ĐÃ XÁC MINH]:** Trong mã nguồn Gateway thực tế (`sync_dispatcher_worker` dòng 270-308), tiến trình có cơ chế `time.sleep(SYNC_INTERVAL_SEC)` bắt buộc để ghìm tốc độ xả theo thiết kế ADR-014 nhằm chống bão tải Thundering Herd.

---

### 5. Cảnh báo mất tín hiệu cảm biến (QAS-05): Chưa có code vs $\approx 45.6\text{ s}$ (SAD)

- **Số liệu đo trong Baseline:**
  - Hoàn toàn chưa có kịch bản đo; mã nguồn chưa có timer quét missed-heartbeat.
- **Số liệu ghi trong SAD:**
  - *"Mất tín hiệu (1 missed-heartbeat = 45s): 45 + 0,1 + 0,5 ≈ 45,6s ≤ 60s"* *(nguồn: `docs/M1-architectural-drivers.md` dòng 40)*.
- **Xuất xứ con số trong SAD:**
  - **[ĐÃ XÁC MINH]:** Đây là con số giải tích lý thuyết thuần túy: Chu kỳ 30s + 15s timeout = 45s, cộng 0.1s CEP + 0.5s gọi Zalo.
- **Phân loại nguyên nhân mâu thuẫn:**
  - **[ĐÃ XÁC MINH]:** SAD dòng 40 đã ghi rõ: *"độ trễ gọi Zalo API & missed-heartbeat là phân tích kiến trúc, chưa đo thực nghiệm"*. Đây là tính năng thuộc Nhiệm vụ 2 cần được cài đặt trong `cloud-ingestion` và đo lường thực tế bằng script `qa_offline_detection.py`.

---

### 6. Dao động giữa các lần đo in-process và nguồn gốc Baseline

- **Hiện tượng:**
  - `baseline/*.txt` ban đầu được ghi nhận khi máy trạm còn các thay đổi chưa commit trong working tree (chưa thuần túy đúng với mã nguồn tại tag `pre-unify`).
  - Độ trễ lệnh van p99 đo được ở lần đầu là **$34.53\text{ ms}$** (sau chuyển), nhưng **hoàn toàn không tái hiện ở 6 lần đo đối đầu sau đó** (cả 6 lần đo A/B đều đạt $3.25 - 11.00\text{ ms}$).
  - Thông lượng Ingestion tier 1K dao động từ **$485.5\text{ msg/s}$** (baseline) xuống **$370.5\text{ msg/s}$** ở lần đo đơn lẻ đầu tiên, nhưng ở các lần đo lặp lại đạt $524 - 665\text{ msg/s}$.
- **Phân loại nguyên nhân:**
  - **[GIẢ THUYẾT CHƯA XÁC MINH]:** Con số p99 $34.53\text{ ms}$ ở lần đo đầu nghi do nhiễu tức thời của máy trạm (CPU scheduling, I/O spike khi chạy chung với các container nền `neo4j_db`, `qdrant_db`, `graphmind_postgres`, `aegis_file_watcher`), **CHƯA xác minh** bằng profiling chuyên sâu.
  - **[ĐÃ XÁC MINH QUA THỬ NGHIỆM A/B $n=3$]:** Kết quả thử nghiệm đối đầu $n=3$ giữa phiên bản có và không có các thay đổi logic cho thấy năng lực đơn node trung bình ($624.7\text{ msg/s}$ vs $630.2\text{ msg/s}$) không có khác biệt có ý nghĩa thống kê (chênh lệch $< 1\%$), tuy nhiên không loại trừ các khác biệt nhỏ ở mức vi mô.
- **Lưu ý quan trọng về ASR (Architectural Significant Requirements):**
  - Đánh dấu kết luận *"cần Kafka"* (từ kịch bản ngoại suy 50.000 thiết bị) và *"tăng tốc 85x"* (từ benchmark group commit v1 vs v2) là **chỉ báo in-process**, **không phải bằng chứng ASR**.
  - Mọi đánh giá ASR chính thức về độ trễ và thông lượng phải dựa trên bài đo Docker E2E thật qua mạng WAN và MQTT broker sau khi môi trường máy chủ đạt điều kiện chuẩn ($\ge 4.0\text{ GB}$ RAM).
- **Về hàm tính số lượng bản tin `COALESCE(MAX(rowid), 0)`:**
  - Thực nghiệm kiểm chứng độc lập trên bảng mới đã chứng minh: `MAX(rowid)` **không tương đương** với `COUNT(*)` khi có xóa dòng (Case a) hoặc có dọn dẹp dữ liệu cũ theo chính sách retention (Case c).
  - Với Case (b) thuần túy (chỉ chèn trùng lặp với `ON CONFLICT DO NOTHING`, không xóa dòng): `MAX(rowid)` vẫn khớp với `COUNT(*)` và không tái hiện hiện tượng đốt `rowid`. Vì vậy, không đưa giả thuyết đốt `rowid` do conflict vào tài liệu; sai lệch của `MAX(rowid)` được xác định bắt nguồn từ việc xóa dữ liệu. Hệ thống giữ nguyên `SELECT COUNT(*) FROM telemetry_tsdb;` chuẩn v1.
