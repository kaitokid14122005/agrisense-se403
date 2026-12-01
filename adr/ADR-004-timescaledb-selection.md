# ADR-004: Chọn TimescaleDB làm Cơ sở Dữ liệu Chuỗi thời gian (TSDB)

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-02A (Scalability — Ingestion)](../docs/M1-architectural-drivers.md), [QAS-06 (Data Integrity & Traceability)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Dữ liệu từ 50.000 cảm biến sinh ra ≈ 144.000.000 bản ghi/ngày (≈ 21,6 GB dữ liệu thô/ngày).
Hệ thống cần một giải pháp cơ sở dữ liệu chuỗi thời gian (Time-Series Database - TSDB) thỏa mãn:
1. Tốc độ ghi chèn dữ liệu cao (> 10.000 inserts/s) mà không suy giảm hiệu năng index theo thời gian.
2. Khả năng truy vấn phân tích kết hợp giữa dữ liệu chuỗi thời gian (ẩm độ, nhiệt độ) với dữ liệu quan hệ nghiệp vụ (thông tin nông trại, loại cây trồng, người sở hữu, phân quyền RBAC).
3. Hỗ trợ tự động hóa việc tổng hợp giảm mẫu (Downsampling) và nén dữ liệu cũ để tiết kiệm chi phí đĩa cứng lưu trữ trong nhiều năm.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Khả năng JOIN với Bảng Quan hệ (RDBMS Integration):** Truy vấn báo cáo nông nghiệp đòi hỏi JOIN trực tiếp với các bảng nghiệp vụ.
2. **Hiệu quả Lưu trữ & Tỷ lệ Nén (Compression Ratio):** Giảm thiểu chi phí thuê ổ cứng SSD/NVMe trên đám mây.
3. **Tính năng Downsampling Tự động:** Tự động tạo bản tổng hợp 15 phút và 1 ngày mà không cần viết cronjob ngoài.
4. **Hệ sinh thái & Chuẩn truy vấn (SQL Standard):** Tận dụng hệ sinh thái SQL chuẩn, dễ dàng kết nối Grafana, PowerBI, DBeaver và các thư viện ORM.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (InfluxDB v2/v3):** TSDB chuyên dụng phổ biến trong IoT.
* **Phương án 2 (ClickHouse):** Hệ quản trị CSDL cột (Columnar OLAP) hiệu năng xử lý cực cao.
* **Phương án 3 (TimescaleDB - PostgreSQL Extension) [CHỌN]:** TSDB xây dựng trên nền tảng PostgreSQL với Hypertables.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Sử dụng TimescaleDB trên nền PostgreSQL.**

### Lý do kỹ thuật:
- **Full SQL & Native JOIN:** Nông nghiệp đòi hỏi phân tích phức tạp: *"Độ ẩm trung bình của giống dưa lưới TL3 tại Lô A của nông dân Ba Tri trong tuần thứ 4 sinh trưởng"*. TimescaleDB giải quyết câu hỏi này trong 1 câu truy vấn SQL chuẩn nhờ khả năng JOIN tự nhiên giữa Hypertable telemetry và các bảng quan hệ `farms`, `crops`, `users`.
- **Continuous Aggregates:** Tự động duy trì và cập nhật các bảng tổng hợp 15 phút và 1 ngày theo thời gian thực (Real-time Materialized Views) mà không cần quét lại hàng triệu dòng dữ liệu thô.
- **Tỷ lệ nén Columnar > 90%:** Chính sách nén tự động sau 7 ngày giúp dung lượng 1 tháng của 50.000 thiết bị chỉ chiếm ≈ 65 GB (thay vì 650 GB nếu không nén).

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Tận dụng 100% các công cụ sao lưu, phân quyền, replication và giám sát của PostgreSQL có sẵn.
  - Tối ưu hóa chi phí phần cứng lưu trữ dài hạn cho dự án.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Tốc độ ghi chèn thô tối đa thấp hơn một chút so với ClickHouse thuần túy (khoảng 40.000 msg/s so với > 100.000 msg/s).
  - Đánh đổi hoàn toàn chấp nhận được vì nhu cầu ngoại suy đỉnh 5× của hệ thống ở v2 là 8.333 msg/s (vẫn nằm trong vùng an toàn của TimescaleDB).

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: InfluxDB
* Ưu điểm: Tối ưu chuyên biệt cho chuỗi thời gian đơn giản, thời gian cài đặt nhanh.
* Nhược điểm: Ngôn ngữ truy vấn Flux phức tạp; khả năng JOIN với bảng dữ liệu quan hệ rất yếu; quản trị phân quyền đa tenant hạn chế.

### Phương án 2: ClickHouse
* Ưu điểm: Tốc độ đọc và ghi khủng khiếp, nén dữ liệu cực tốt.
* Nhược điểm: Phức tạp trong việc cập nhật/xóa bản ghi; thiếu các tính năng toàn vẹn quan hệ (ACID transactions hạn chế); đội ngũ phát triển cần học thêm cú pháp và kiến trúc mới.

### Phương án 3: TimescaleDB [CHỌN]
* Ưu điểm: Đáp ứng hoàn hảo bài toán nghiệp vụ nông nghiệp (vừa chuỗi thời gian vừa quan hệ); Continuous Aggregates tự động hóa; chi phí bảo trì thấp.
* Nhược điểm: Tiêu tốn RAM nhiều hơn so với Postgres thuần để duy trì chỉ mục chunk trên bộ nhớ.

---

## 6. Ghi chú Thực thi trong Prototype v1 (Implementation Note)
* **Hiện trạng trong Prototype v1:** Module `TSDBStorage` (`src/cloud-ingestion/tsdb/tsdb_storage.py`) hiện đang sử dụng **SQLite trong chế độ WAL Mode (`/data/cloud_tsdb.db`)** làm cơ sở dữ liệu chuỗi thời gian nhúng (embedded time-series emulation). Lý do: Để nguyên mẫu có thể khởi chạy gọn nhẹ, độc lập trên môi trường máy tính cá nhân/laptop của sinh viên và giảng viên mà không đòi hỏi thêm 1 container TimescaleDB/PostgreSQL nặng nề (tiêu tốn > 1 GB RAM và yêu cầu cấu hình shared memory phức tạp).
* **Môi trường Sản xuất (Production / v2):** TimescaleDB trên nền PostgreSQL (như đã chọn tại Mục 4 và triển khai theo ADR-011) là CSDL chuỗi thời gian chính thức để phục vụ 50.000 cảm biến với khả năng ghi song song đa worker và nén Columnar nạp đỉnh.
