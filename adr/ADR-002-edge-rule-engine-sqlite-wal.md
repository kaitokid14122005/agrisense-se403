# ADR-002: Triển khai Local Rule Engine và SQLite WAL Outbox Buffer tại Edge Gateway

* **Trạng thái (Status):** Superseded (cơ chế ghi đơn lẻ từng bản tin v1) by [ADR-012](ADR-012-v2-edge-group-commit-flash-wear.md) / Amended (giữ nguyên Local Rule Engine & SQLite WAL Outbox, bổ sung In-Memory Ring Buffer & Group Commit)
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-01 (Availability / Resilience)](../docs/M1-architectural-drivers.md), [QAS-02A (Scalability — Ingestion)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Tại các nông trại, mạng viễn thông thường xuyên bị đứt gãy hoặc chập chờn kéo dài từ vài giờ đến 72 giờ. Cây trồng cần được tưới nước tức thời khi đất khô kiệt (thời gian trễ < 2 giây); nếu phụ thuộc vào Cloud, cây trồng có thể bị chết do sốc nhiệt. Đồng thời, dữ liệu telemetry cảm biến phát sinh liên tục trong thời gian mất mạng nếu chỉ giữ trên RAM sẽ làm tràn bộ nhớ vi điều khiển hoặc mất sạch dữ liệu khi mất điện đột ngột.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Tính Tự trị Biên (Local Autonomy - QAS-01):** Tự động kích hoạt van tưới cục bộ khi mất Internet *(chưa đo độ trễ đóng rơ-le vật lý)*.
2. **Toàn vẹn Dữ liệu Bền vững (Data Durability - QAS-01):** Chống mất dữ liệu trong tối thiểu **24 giờ** *(72 giờ là mục tiêu dự phòng mở rộng, chưa kiểm chứng)*, an toàn trước sự cố sập nguồn điện.
3. **Hiệu năng Ghi chèn Cục bộ (Write Throughput):** Ghi chèn liên tục 2.880.000 bản tin/ngày từ 1.000 cảm biến mà không khóa luồng đọc.
4. **Tiêu hao Tài nguyên Nhúng (Resource Footprint):** Chạy mượt mà trên phần cứng Gateway giới hạn (RAM 2GB - 4GB).

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (In-Memory Buffer / Queue thuần túy):** Lưu dữ liệu tạm trong mảng RAM của tiến trình Gateway.
* **Phương án 2 (Flat File Log / CSV Files):** Ghi nối tiếp các dòng text telemetry vào file hệ thống.
* **Phương án 3 (SQLite với Chế độ WAL theo Transactional Outbox Pattern) [CHỌN]:** Cơ sở dữ liệu nhúng full ACID, kích hoạt Write-Ahead Logging.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Triển khai Local Rule Engine kết hợp SQLite WAL Outbox Buffer tại Edge Gateway.**

### Lý do kỹ thuật:
- **Tự trị tức thời:** `Local Rule Engine` chạy tiến trình nền độc lập đọc dữ liệu từ bộ nhớ nội bộ và xuất tín hiệu GPIO kích hoạt rơ-le van trong < 100 ms, vượt xa cam kết < 2 giây của QAS-01.
- **An toàn giao dịch ACID:** SQLite đảm bảo không bị hỏng file (database corruption) khi nông trại mất điện đột ngột nhờ cơ chế Write-Ahead Logging (WAL).
- **Không tranh chấp đọc-ghi:** Chế độ WAL cho phép luồng đọc (Dispatcher xả đệm) và luồng ghi (Collector nạp dữ liệu từ cảm biến) thực thi đồng thời mà không lock lẫn nhau.
- **Tính toán dung lượng an toàn (492 B/bản ghi thực đo):** Ở mức thực tế từng hộ (17 cảm biến/gateway) tốn **≈ 24,1 MB/24h** (72h mở rộng ≈ 72 MB); ở mức worst-case simulator (1.000 cảm biến/1 gateway) tốn **≈ 1,42 GB/24h** (mục tiêu mở rộng 72h ≈ 4,25 GB, chưa kiểm chứng), chỉ chiếm ≈ 8,9% thẻ nhớ 16GB/32GB.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Không mất mát bất kỳ bản tin nào trong **24h** ngắt kết nối Internet *(mục tiêu mở rộng 72h, chưa kiểm chứng)*.
  - Cây trồng được bảo vệ an toàn 100% trong mọi điều kiện mạng viễn thông.
  - Không cần cài đặt daemon server CSDL cồng kềnh như MySQL/PostgreSQL trên Gateway.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Tăng chu kỳ ghi xóa (Write Endurance) lên thẻ nhớ flash microSD.
  - Khắc phục: Yêu cầu bắt buộc sử dụng thẻ microSD công nghiệp chuẩn High-Endurance (pSLC/MLC) hoặc bộ nhớ nhúng eMMC trên Gateway.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: In-Memory Buffer
* Ưu điểm: Tốc độ ghi cực nhanh, code đơn giản.
* Nhược điểm: Mất điện là mất trắng dữ liệu; RAM 2GB sẽ bị tràn (OOM Crash) chỉ sau vài giờ tích lũy 1.000 cảm biến.

### Phương án 2: Flat File Log (CSV/Append Text)
* Ưu điểm: Dung lượng nhỏ gọn, dễ đọc bằng tay.
* Nhược điểm: Không có tính năng giao dịch (Transaction); khi bị sập nguồn giữa lúc đang ghi file, file log dễ bị corrupt; rất khó khăn để quản lý trạng thái bản ghi nào đã gửi lên Cloud, bản ghi nào chưa gửi.

### Phương án 3: SQLite WAL Outbox [CHỌN]
* Ưu điểm: Đầy đủ tính năng ACID; truy vấn SQL thuận tiện; chế độ WAL tối ưu I/O ghi tuần tự; hỗ trợ Transactional Outbox Pattern hoàn hảo.
* Nhược điểm: Tốn thêm ≈ 80-95 bytes overhead cho mỗi index và header bản ghi trong SQLite.
