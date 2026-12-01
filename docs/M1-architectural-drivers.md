# M1 — Architectural Drivers & Quality Attribute Scenarios (AgriSense)

> **Tài liệu nguồn sự thật duy nhất (Single Source of Truth)** cho toàn bộ **7 kịch bản thuộc tính chất lượng (7 scenarios: `QAS-01`, `QAS-02A`, `QAS-02B`, `QAS-03`, `QAS-04`, `QAS-05`, `QAS-06`)** của hệ thống IoT Nông nghiệp Thông minh **AgriSense (SE-403)**.  
> Mọi tài liệu thiết kế (`02-design-rationale.md`), góc nhìn (`03-views/`), quyết định kiến trúc (`adr/`), kiểm chứng (`05-qa-results.md`) và đánh giá ATAM (`06-atam.md`) đều truy vết trực tiếp về bảng dưới đây.

---

## 1. Mục tiêu Nghiệp vụ (Business Goals)
- **BG-01:** Tự động hóa giám sát độ ẩm đất, nhiệt độ, độ ẩm không khí và điều khiển van tưới cho nông trại quy mô từ **300 hộ (~5.000 cảm biến)** đến mở rộng **50.000 thiết bị**.
- **BG-02:** Đảm bảo cây trồng vẫn được tưới tự động ngay cả khi mất kết nối Internet (WAN) từ nông trại lên Cloud (**Local Autonomy**), không mất dữ liệu trong ít nhất **24 giờ** mất mạng.
- **BG-03:** Đảm bảo an toàn điều khiển van từ xa, hỗ trợ đa nhà cung cấp thiết bị (Multi-vendor) và cung cấp nhật ký canh tác minh bạch cho đơn vị thu mua (VietGAP/GlobalGAP).

---

## 2. Cây Tiện Ích (Utility Tree)

Xếp hạng ưu tiên theo cặp `(Tầm quan trọng với Stakeholders, Độ khó / Rủi ro Kiến trúc)`: **High (H), Medium (M), Low (L)**.

| Nhánh Thuộc tính (QA) | Mã Kịch bản | Tóm tắt Kịch bản | Ưu tiên *(Biz, Diff)* |
| :--- | :---: | :--- | :---: |
| **Availability / Resilience** | **QAS-01** | Tự trị tưới tại biên & Store-and-Forward 0% mất bản tin trong 24h mất WAN | **(H, H)** |
| **Scalability (Ingestion)** | **QAS-02A** | Tiếp nhận 5.000 → 50.000 cảm biến (167 → 1.667 msg/s) & chịu xung xả đệm Thundering Herd | **(H, H)** |
| **Performance (Command)** | **QAS-02B** | Độ trễ lệnh mở/đóng van từ App → Thiết bị biên p99 ≤ 3 giây | **(H, M)** |
| **Security & Trust** | **QAS-03** | Xác thực thiết bị, ký lệnh Ed25519 + chống Replay + TTL, OTA ký số, RBAC (0/500 tấn công lọt) | **(H, M)** |
| **Modifiability / Interoperability** | **QAS-04** | Tích hợp ≥ 2 nhà cung cấp (MQTT + HTTP) qua Adapter/ACL với 0 dòng sửa ở core | **(M, M)** |
| **Alert Timeliness & Noise Control** | **QAS-05** | Phát hiện vượt ngưỡng & mất tín hiệu, gửi tới Zalo API ≤ 60s, lọc bão cảnh báo & phân biệt Gateway/Sensor offline | **(H, M)** |
| **Data Integrity & Traceability** | **QAS-06** | Nhật ký canh tác append-only Hash-chain bất biến, quyền xem Read-Only cho đơn vị thu mua | **(M, M)** |

---

## 3. Bảng 7 Kịch bản Thuộc tính Chất lượng (7 Scenarios: QAS-01, 02A, 02B, 03, 04, 05, 06)

| ID | Thuộc tính (QA) | Tác nhân (Source) | Kích thích (Stimulus) | Môi trường (Environment) | Thành phần (Artifact) | Phản hồi (Response) | Đo lường (Response Measure) | Cách kiểm chứng |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **QAS-01** | **Availability / Resilience** | Đường truyền WAN nông trại | Đứt kết nối Internet giữa Edge Gateway và Cloud | Vận hành bình thường tại nông trại | `edge-gateway` (`rule_engine`, `sqlite_outbox`) | Chạy Local Rule Engine bật/tắt van cục bộ; đệm telemetry vào SQLite WAL và xả đệm Store-and-Forward khi có mạng lại | **0% mất bản tin trong 24 giờ** *(đo thực kích thước 492 B/bản ghi: ~24,1 MB/ngày cho 17 sensor/hộ; ~1,42 GB/ngày ở worst-case 1.000 sensor/1 gateway; 72h tương ứng ~72 MB / ~4,25 GB là mục tiêu mở rộng, chưa kiểm chứng)*. Local Rule kích hoạt tự trị khi offline *(chưa đo độ trễ rơ-le vật lý)*. | **Test 1** (`qa_availability.py`) & `make demo-offline-full` (300s) trong [05-qa-results.md](05-qa-results.md) |
| **QAS-02A** | **Scalability (Ingestion)** | 5.000 → 50.000 cảm biến & các Edge Gateway | Gửi telemetry chu kỳ 30s (2 msg/phút) và xả đệm đồng loạt sau mất mạng (Thundering Herd) | Vận hành chuẩn & tải đỉnh | `mqtt-broker`, `cloud-ingestion`, `tsdb_storage` | Tiếp nhận bất đồng bộ, mở rộng ngang theo partition `farm_id` | Chịu tải chuẩn **167 → 1.667 msg/s**, tỷ lệ rớt gói **0%**, xử lý luồng **p95 < 500 ms** *(tải đỉnh 5× = 8.333 msg/s chỉ đánh giá ở ngoại suy v2 trong `06-atam.md`)*. | **Test 3** (`qa_scalability.py` in-process 1K→10K + ngoại suy 50K) & đo 1.000 sim MQTT thật trên Docker trong [05-qa-results.md](05-qa-results.md) |
| **QAS-02B** | **Performance (Command Latency)** | Nông dân / Kỹ sư trên App & Dashboard | Gửi lệnh điều khiển mở/đóng van tưới từ xa (≥ 1.000 lệnh) | Vận hành bình thường có mạng WAN (và có nhiễu mạng) | `device-shadow-svc`, `mqtt-broker`, `edge-gateway` | Ký lệnh Ed25519, đẩy qua kênh MQTT trực tiếp (bypass TSDB), Gateway xác thực và thực thi | Độ trễ lệnh van App → Thiết bị biên **p99 ≤ 3 giây** (báo cáo đầy đủ `p50/p95/p99/max` và cỡ mẫu N ≥ 1.000). | **Test 2A** (`qa_performance.py` in-process, N = 250) & đo end-to-end Docker MQTT + `tc netem` (N ≥ 1.000) trong [05-qa-results.md](05-qa-results.md) |
| **QAS-03** | **Security & Trust** | Kẻ tấn công / Thiết bị giả mạo / MITM | Gửi lệnh không chữ ký, sửa payload, phát lại (Replay), lệnh quá hạn TTL hoặc firmware OTA sai chữ ký | Mạng WAN công cộng | `device-shadow-svc`, `edge-gateway` (`command_validator`, `ota_verifier`) | Xác thực credential từng thiết bị, kiểm tra Ed25519 + Nonce 15 phút + Timestamp ±300s + TTL 900s, xác minh OTA, RBAC | **0/500 tấn công được chấp nhận** (tỷ lệ từ chối **100%** trên 5 vector × 100 lượt thử). | **Test 4** (`qa_security.py`, N = 500) trong [05-qa-results.md](05-qa-results.md) |
| **QAS-04** | **Modifiability / Interoperability** | Cảm biến từ ≥ 2 nhà cung cấp (Vendor A MQTT, Vendor B HTTP, Vendor C mở rộng) | Bổ sung nhà cung cấp mới có cấu trúc payload & đơn vị đo khác nhau | Mở rộng phần cứng | `cloud-ingestion` (`adapters/`), `edge-gateway` | Anti-Corruption Layer (ACL) chuẩn hóa payload về Canonical Data Model (CDM v1) | **0 dòng code sửa đổi** ở Stream Processor, TSDB và Device Shadow — chỉ thêm module Adapter mới + 4 dòng đăng ký trong `adapters/acl_normalizer.py`. | Commit thêm **Adapter Vendor C** (`7507099`: chỉ sửa thư mục `adapters/`) + unit test `test_vendor_c_pipeline.py` |
| **QAS-05** | **Alert Timeliness & Noise Control** | Cảm biến vượt ngưỡng (đất khô, nhiệt > 40°C, pin < 15%) hoặc **mất tín hiệu** (chu kỳ 30s ± 5s) | Vượt ngưỡng kéo dài, flapping quanh ngưỡng, lỡ heartbeat cảm biến, hoặc cả Gateway mất WAN | Vận hành 24/7 trên mạng 4G nông thôn | `cloud-ingestion` (`cep_detector`), Notification Dispatcher (App + Zalo ZNS) | CEP đánh giá cửa sổ trượt, hysteresis, dedup & suppression 30 phút; phân biệt **Gateway offline (MQTT LWT)** vs **Sensor offline** để chặn bão cảnh báo | Tổng độ trễ **tính đến lúc gọi sang Zalo API ≤ 60s**:<br>• *Vượt ngưỡng:* 1,5 + 0,1 + 0,5 ≈ 2,1s ≤ 60s<br>• *Mất tín hiệu (1 missed-heartbeat = 45s):* 45 + 0,1 + 0,5 ≈ 45,6s ≤ 60s<br>*(Lưu ý: cảnh báo vượt ngưỡng cục bộ khi mất WAN không tới được Zalo cho tới khi có mạng lại)*. | **Test 2B** (`qa_performance.py` đo CEP in-process); **độ trễ gọi Zalo API & missed-heartbeat là phân tích kiến trúc, chưa đo thực nghiệm** |
| **QAS-06** | **Data Integrity & Traceability** | Đơn vị thu mua / Kiểm định VietGAP–GlobalGAP | Yêu cầu truy xuất lịch sử tưới tiêu, cảm biến và kiểm tra sửa đổi hồi tố | Tra cứu chỉ đọc sau thu hoạch | `timescaledb`, Traceability Hash-chain Ledger | Lưu nhật ký canh tác append-only nối chuỗi băm SHA-256; phân quyền Read-Only theo RBAC | **0 bản ghi bị sửa đổi lọt qua** khi xác minh hash chain; **100%** truy cập thu mua là Read-Only.<br>⚠️ *Risk:* Hash chain nội bộ **không chống được tấn công viết lại toàn chuỗi** nếu kẻ tấn công chiếm quyền DB mà head hash không được neo (anchor) định kỳ ra hệ thống bên ngoài. | **Phân tích kiến trúc ([ADR-010](../adr/ADR-010-immutable-traceability-hashchain.md)), chưa cài đặt & chưa đo trong prototype v1** |

---

## 4. Các Giả Định & Ràng Buộc Kiến Trúc Quan Trọng (Assumptions & Constraints)
1. **Kích thước bản tin chuẩn thực đo:** Đo trực tiếp từ `sensor-simulator` và `SQLiteOutboxBuffer`: JSON payload thật của Vendor A = **256 bytes** (Vendor B = 264 bytes), tổng dung lượng lưu trữ thực tế trong SQLite WAL (gồm row header + B-Tree index) = **492 bytes/bản ghi** (làm tròn kỹ thuật 500 bytes). Số liệu này được dùng thống nhất xuyên suốt toàn bộ báo cáo.
2. **Đồng bộ thời gian sau mất điện (Time Synchronization Assumption):** Hệ thống xác thực lệnh điều khiển van (`QAS-03`) yêu cầu sai lệch đồng hồ giữa Cloud và Edge Gateway nằm trong cửa sổ **± 300 giây**. Nếu Edge Gateway không có pin nuôi chip RTC và bị mất điện kèm mất mạng Internet, đồng hồ thiết bị sẽ lệch/reset sau khi khởi động lại, làm từ chối oan các lệnh hợp lệ cho tới khi đồng bộ lại NTP thành công.
3. **Phạm vi đo cảnh báo Zalo (QAS-05):** Điểm kết thúc phép đo ≤ 60 giây là thời điểm Notification Dispatcher hoàn tất gọi HTTPS POST sang Zalo ZNS API (không cam kết SLA nội bộ bên thứ 3 của hạ tầng Zalo).
