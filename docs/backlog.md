# Kế Hoạch Tối Ưu Hóa & Tồn Đọng (Backlog)

Tài liệu này ghi nhận các đề xuất cải tiến logic và giao diện được phát hiện trong quá trình chuẩn hóa mã nguồn, cùng trạng thái và điều kiện kích hoạt.

---

## Danh Sách Hạng Mục Tồn Đọng

### Mục A: Chuyển đổi FastAPI Handlers từ `async def` sang synchronous `def`
- **Mô tả:** Đổi các endpoint đọc dữ liệu SQLite (`/api/v1/telemetry/stats`, `/count`, `/recent`, `/overview`, `/alerts`) trong `cloud-ingestion/main.py` từ `async def` sang `def` để FastAPI tự động đẩy vào ThreadPool worker.
- **Trạng thái:** **Chưa cần, hoãn.**
- **Điều kiện thực hiện:** Khi có số đo benchmark chứng minh việc gọi SQLite đồng bộ trong `async def` thực sự làm nghẽn Event Loop của tiến trình Ingestion và ảnh hưởng đến luồng WebSocket / MQTT subscriber.
- **Vị trí mã nguồn hiện tại:** Đang nằm trên nhánh `feature/dashboard-perf` tại commit `db3bc3e` (gốc từ `aa6b663`).

---

### Mục B: Thêm Index `idx_tsdb_timestamp` và Cache 2.5s cho `get_zone_summary()`
- **Mô tả:** Thêm index phụ cho trường `timestamp` trong `telemetry_tsdb` và lưu đệm 2.5s kết quả truy vấn thống kê vùng trồng trong RAM.
- **Trạng thái:** **Chưa cần, hoãn.**
- **Điều kiện thực hiện:** Khi có số đo chứng minh truy vấn tính trung bình khu vực của Dashboard polling (mỗi 2s) gây suy giảm thông lượng nạp dữ liệu (Ingestion Throughput) hoặc khóa bảng SQLite.
- **Vị trí mã nguồn hiện tại:** Đang nằm trên nhánh `feature/dashboard-perf` tại commit `db3bc3e` (gốc từ `aa6b663`).

---

### Mục C: Bảng đếm Metadata riêng cho số lượng bản tin (`sys_metadata`)
- **Mô tả:** Thay thế `COUNT(*)` bằng bảng đếm $O(1)$ cập nhật tăng/giảm theo rowcount.
- **Trạng thái:** **BỎ (Không thực hiện).**
- **Lý do:** Hệ thống giữ nguyên `SELECT COUNT(*) FROM telemetry_tsdb;` theo đúng thiết kế kiến trúc chuẩn v1. Thực nghiệm đã chứng minh `COUNT(*)` trên SQLite chạy trong vài mili-giây, không cần thiết phải thêm bảng phụ gây phức tạp logic transaction.

---

### Mục D: Giao diện Sáng/Tối (Light/Dark Theme Toggle) & Tinh chỉnh CSS
- **Mô tả:** Thêm nút chuyển đổi theme Sáng/Tối và hoàn thiện hiển thị danh sách cảnh báo trên Web Dashboard (`src/dashboard-ui/index.html`).
- **Trạng thái:** **Chưa cần, hoãn.**
- **Điều kiện thực hiện:** Sau khi hoàn thành toàn bộ các kịch bản kiểm chứng chất lượng kiến trúc (ASR) và có yêu cầu cải thiện trải nghiệm người dùng cuối (UX).
- **Vị trí mã nguồn hiện tại:** Đang nằm trên nhánh `feature/dashboard-perf` tại commit `db3bc3e` (gốc từ `aa6b663`).

---

## Các Vấn Đề Kiến Trúc & Kiểm Thử Cần Rà Soát (Architecture & Testing Backlog)

### (i) Xem xét đổi Status của ADR-004, 011, 013 sang 'Accepted (partial: prototype uses in-memory/stub)'
- **Mô tả:** Trong tài liệu, ADR-004 (TimescaleDB), ADR-011 (Kafka Ingestion), ADR-013 (EMQX Cluster) được ghi nhận là kiến trúc chính/v2, trong khi prototype hiện tại dùng SQLite và Mosquitto đơn node để chạy demo nhẹ nhàng.
- **Trạng thái:** Chưa cần, hoãn.
- **Điều kiện làm:** Sau khi có quyết định kiến trúc thống nhất từ nhóm kiến trúc sư.

---

### (ii) Tích hợp thật với Zalo/FCM cho notification-service
- **Mô tả:** ADR-009 thiết kế đường ống cảnh báo đa kênh thời gian thực qua Zalo ZNS và FCM, nhưng prototype v1 hiện đo đạc bằng CEP detector in-process mô phỏng độ trễ, chưa kết nối API bên thứ ba.
- **Trạng thái:** Chưa cần, hoãn.
- **Điều kiện làm:** Khi có tài khoản dịch vụ chính thức (Zalo OA / Firebase Service Account).

---

### (iii) Thiết kế OTA và Traceability
- **Mô tả:** ADR-007 (Secure OTA dual-bank A/B) và ADR-010 (Sổ cái canh tác hashchain) chỉ là mục tiêu kiến trúc và thuật toán ký số/băm, chưa có code prototype hoàn chỉnh trong luồng container.
- **Trạng thái:** Chưa cần, hoãn.
- **Điều kiện làm:** Khi phát triển giai đoạn tiếp theo cần hiện thực hóa mã nguồn prototype cho OTA và Traceability.

---

### (v) Chuẩn hóa file baseline sang UTF-8 và ghi lại lệnh đo chuẩn
- **Mô tả:** Các file `baseline/*.txt` ban đầu xuất ra qua PowerShell redirect mang định dạng UTF-16LE BOM khiến Git nhận dạng là binary files.
- **Trạng thái:** Chưa cần, hoãn.
- **Điều kiện làm:** Khi cần benchmark lại.

---

### (vi) Ghim version trong requirements.txt của từng service
- **Mô tả:** Các file `requirements.txt` của các dịch vụ (`src/cloud-ingestion`, `src/edge-gateway`, `src/device-shadow-svc`, `src/sensor-simulator`) hiện để phiên bản mở (unpinned), cần ghim chặt version để tránh xung đột môi trường.
- **Trạng thái:** Chưa cần, hoãn.
- **Điều kiện làm:** Trước khi chạy E2E.

---

## Bắt buộc theo đề môn (bước 12): nhóm quyết định risk và ADR Superseded

### Mục (iv): Ghi nhận trạng thái Superseded theo vòng đời MADR cho lộ trình v1 → v2
- **Mô tả:** Tiến trình tiến hóa kiến trúc v1 sang v2 (ADR-011 Kafka Bulk Ingestion, ADR-012 Group Commit & Ring Buffer, ADR-013 EMQX Cluster) thay thế các lựa chọn đơn node v1 trong ADR-001, ADR-002, ADR-003.
- **Trạng thái:** **Đã hoàn thành** (đã cập nhật trạng thái `Superseded ... by ADR-011/012/013` trong `adr/ADR-001`, `ADR-002`, `ADR-003` và bảng chỉ mục `adr/README.md`).
