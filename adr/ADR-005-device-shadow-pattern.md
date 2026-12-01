# ADR-005: Quản lý Trạng thái Thiết bị bằng Mẫu Device Shadow

* **Trạng thái (Status):** Amended by ATAM v2 (Bổ sung Vector Clocks & Quy tắc Hierarchical Precedence: Edge Override > Cloud Desired khi offline)
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-01 (Availability / Resilience)](../docs/M1-architectural-drivers.md), [QAS-03 (Security & Safety)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Các thiết bị chấp hành (van tưới, máy bơm) ngoài hiện trường thường xuyên bị ngoại tuyến tạm thời (do mất sóng 4G, mất nguồn hoặc Gateway đang khởi động lại).
Khi nông dân gửi lệnh mở van từ Mobile App trong lúc thiết bị offline:
1. Nếu gọi API đồng bộ trực tiếp, lệnh sẽ thất bại ngay lập tức, làm giảm trải nghiệm người dùng.
2. Nếu lệnh được lưu lại nhưng không có hạn sử dụng (TTL), khi thiết bị online trở lại sau nhiều giờ (ví dụ lệnh gửi lúc 10h trưa nhưng 16h chiều mạng mới có), việc thực thi lệnh trễ sẽ làm úng rễ hoặc hỏng lịch sinh học của cây trồng.
3. Khi Gateway ngoại tuyến, `Local Rule Engine` có thể đã tự động đóng van để chống ngập úng khi mưa to; nếu Cloud thiếu cơ chế phân giải xung đột, Cloud sẽ ghi đè mở lại van gây nguy hiểm cho cây trồng.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Trải nghiệm Người dùng Bất đồng bộ (Eventual Consistency):** Người dùng có thể phát lệnh và xem trạng thái ảo ngay cả khi thiết bị đang offline.
2. **Loại trừ Xung đột Đồng hồ (No Clock Drift Dependency):** Không phụ thuộc vào đồng hồ thời gian thực (RTC/NTP) tại Gateway khi phân giải xung đột.
3. **An toàn Cây trồng Tuyệt đối (Safety First - QAS-01):** Nguyên tắc ưu tiên an toàn cục bộ (Edge Local Safety Override) và cơ chế tự hủy lệnh quá hạn (Command TTL).

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Direct Synchronous RPC / REST Command):** Gửi lệnh trực tiếp tới thiết bị, nếu không nhận được phản hồi trong 5 giây thì trả về lỗi HTTP 504.
* **Phương án 2 (Device Shadow với Last-Writer-Wins dựa trên Wall-Clock Timestamp):** Lưu trạng thái Desired/Reported; bản tin nào có timestamp mới hơn sẽ ghi đè.
* **Phương án 3 (Device Shadow với Monotonic Versioning kết hợp Command TTL & Safety Interlock) [CHỌN]:** Lưu trữ 3 khối `desired`, `reported`, `delta` kết hợp số phiên bản tuần tự và thời hạn sống của lệnh.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Triển khai Device Shadow Pattern với Monotonic Versioning, Command TTL (15 phút) và Local Safety Override.**

### Lý do kỹ thuật:
- **Tách biệt giao diện và phần cứng:** Mobile App tương tác với bản sao số `desired` trên Cloud với độ trễ phản hồi < 100 ms. Bất cứ khi nào desired \neq reported, hệ thống sinh ra `delta` để đẩy xuống Gateway.
- **Monotonic Version Counter:** Mỗi lần cập nhật trạng thái, trường `version` tăng thêm 1 đơn vị. Tránh hoàn toàn lỗi do trôi đồng hồ RTC tại cổng biên ngoài cánh đồng.
- **Thời hạn Lệnh Tưới (Command TTL = 900s):** Mỗi lệnh điều khiển đính kèm `ttl_seconds = 900`. Khi Gateway kết nối lại, nếu \Delta t > 900 s, lệnh tự động bị hủy (Drop expired command), triệt tiêu nguy cơ tưới sai giờ.
- **Quyền Phủ quyết An toàn (Local Safety Override):** Khi Gateway phát hiện mưa to, nó cưỡng chế đóng van và gửi `reported.state = "CLOSED"` kèm cờ `override_reason = "RAIN_INTERLOCK"`. Cloud sẽ cập nhật `desired = "CLOSED"` để khớp với thực địa.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Trải nghiệm người dùng mượt mà, kiểm soát chặt chẽ trạng thái thiết bị thực và số.
  - An toàn tuyệt đối cho cây trồng trước các tình huống mạng chập chờn.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Phải quản lý thêm logic máy trạng thái (State Machine) và lưu trữ trạng thái Shadow trong PostgreSQL.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Direct Synchronous RPC
* Ưu điểm: Đơn giản, không cần dịch vụ Shadow trung gian.
* Nhược điểm: Tỷ lệ báo lỗi trên App cực cao vì mạng 4G nông thôn thường xuyên có độ trễ lớn hoặc rớt gói; không hỗ trợ thiết bị ngủ sâu.

### Phương án 2: Shadow với Last-Writer-Wins (LWW)
* Ưu điểm: Dễ cài đặt so sánh t_1 > t_2.
* Nhược điểm: Rất nguy hiểm trong IoT nông nghiệp. Khi mất điện hoặc Gateway bị hết pin CMOS, đồng hồ hệ thống có thể bị reset về năm 1970, khiến toàn bộ trạng thái không bao giờ được cập nhật lên Cloud; hoặc NTP clock skew làm lệnh cũ ghi đè lệnh mới.

### Phương án 3: Shadow với Monotonic Version & TTL [CHỌN]
* Ưu điểm: Đạt điểm xuất sắc về an toàn (Safety) và tính nhất quán logic; giải quyết trọn vẹn bài toán mạng gián đoạn.
* Nhược điểm: Phức tạp hơn trong việc cài đặt dịch vụ `device-shadow-svc`.
