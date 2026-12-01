# ADR-010: Sổ cái Canh tác Bất biến bằng Cryptographic Hash Chain cho Traceability

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-06 (Data Integrity & Traceability)](../docs/M1-architectural-drivers.md), [QAS-03 (Security & Trust)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Để nông sản xuất khẩu đáp ứng các tiêu chuẩn chứng nhận khắt khe (**VietGAP, GlobalGAP, Organic**), các đơn vị thu mua, siêu thị và đối tác nhập khẩu yêu cầu minh bạch toàn bộ nhật ký canh tác (lịch sử tưới, lượng nước tiêu thụ, nhật ký bón phân, phun thuốc bảo vệ thực vật và thời gian cách ly thu hoạch PHI).
Nguy cơ thực tế: Nếu dữ liệu nhật ký canh tác lưu trữ trên các bảng CSDL thông thường, chủ vườn hoặc quản trị viên có thể tự ý sửa đổi lùi ngày phun thuốc BVTV để kịp tiến độ giao hàng, gây mất an toàn vệ sinh thực phẩm và hủy hoại uy tín thương hiệu.
Hệ thống đòi hỏi giải pháp kỹ thuật chứng minh dữ liệu nhật ký là **bất biến (Immutable), không thể sửa đổi hồi tố**, đồng thời hỗ trợ đơn vị thu mua tra cứu công khai qua mã QR chỉ đọc.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Tính Bất biến & Chống Gian lận (Data Immutability - QAS-06):** Không thể sửa đổi lén lút các bản ghi lịch sử mà không bị phát hiện.
2. **Chi phí Vận hành (Cost Efficiency):** Không làm phát sinh chi phí giao dịch (gas fee) đắt đỏ của các mạng blockchain công cộng.
3. **Phân quyền Truy cập Chỉ đọc An toàn (Scoped Read-Only Access - QAS-03):** Đơn vị thu mua chỉ được xem thông tin gắn với Mã lô hàng (Batch QR Code) được cấp phép, không xem được số liệu nội bộ khác.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Bảng SQL RDBMS truyền thống với cờ `is_deleted`):** Lưu trữ trong bảng quan hệ thông thường, khóa quyền truy cập bằng ứng dụng.
* **Phương án 2 (Triển khai Public Blockchain - Ethereum / Polygon):** Đóng gói từng giao dịch tưới và bón phân lên mạng blockchain công khai.
* **Phương án 3 (Sổ cái Append-Only Cryptographic Hash Chain kết hợp Chữ ký số Ed25519) [CHỌN]:** Lưu trữ cục bộ trong PostgreSQL dưới dạng chuỗi băm xâu chuỗi SHA-256 có ký số và neo thời gian.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Thiết kế Bảng Sổ cái Canh tác Bất biến (Immutable Crop Activity Ledger) dựa trên Chuỗi Băm SHA-256 (Cryptographic Hash Chain).**

### Lý do kỹ thuật:
- **Chuỗi Băm Xâu chuỗi (Cryptographic Hash Chaining):**
  Mỗi bản ghi canh tác B_n được gắn chặt với bản ghi liền trước thông qua công thức:
  H_n = SHA-256(H_n-1 \parallel Index_n \parallel BatchID_n \parallel ActivityPayload_n \parallel Timestamp_n)
  Nếu bất kỳ ai can thiệp trực tiếp vào database để sửa lùi ngày phun thuốc ở bản ghi k, mã hash H_k sẽ thay đổi, dẫn đến toàn bộ chuỗi hash từ k+1 đến hiện tại bị sai lệch. Trình kiểm tra toàn vẹn (Audit Verifier) sẽ phát hiện gian lận ngay lập tức.
- **Chi phí 0 Đồng:** Khác với Public Blockchain tốn phí gas cho hàng triệu giao dịch, Hash Chain chạy hoàn toàn bằng hàm băm SHA-256 nội bộ, tiêu tốn cực ít CPU và chi phí vận hành bằng 0.
- **Cổng Tra cứu Mã QR Scoped Read-only:** Mỗi lô hàng được cấp 1 mã QR kèm token xác thực chỉ đọc `Scope: read:batch:{batch_id}`. Đơn vị thu mua có thể quét mã QR để tải chuỗi băm và tự tính toán xác thực lại bằng chứng số (Client-side Verification) ngay trên trình duyệt điện thoại.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Cung cấp bằng chứng minh bạch phục vụ kiểm toán VietGAP/GlobalGAP đạt độ tin cậy tương đương Blockchain.
  - Bảo vệ uy tín nông sản Việt Nam khi xuất khẩu.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Không có tính phi tập trung toàn cầu (Decentralized Consensus) như Ethereum.
  - Khắc phục: Định kỳ mỗi tuần một lần, hệ thống tự động băm cây Merkle của toàn bộ các lô hàng và neo (anchor) Root Hash lên dịch vụ chứng thực thời gian công cộng OpenTimestamps (hoàn toàn miễn phí).

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Bảng SQL thông thường
* Ưu điểm: Đơn giản, tốc độ ghi nhanh.
* Nhược điểm: Quản trị viên CSDL (DBA) hoặc hacker có quyền root hoàn toàn có thể chạy lệnh `UPDATE crop_activity_ledger SET created_at = ...` mà không để lại dấu vết; không thể chứng minh tính khách quan với đối tác quốc tế.

### Phương án 2: Public Blockchain
* Ưu điểm: Bất biến tuyệt đối, phi tập trung toàn cầu.
* Nhược điểm: Chi phí gas fee khổng lồ (vài chục nghìn USD mỗi tháng nếu ghi hàng nghìn sự kiện tưới); độ trễ ghi block chậm (15s - vài phút); để lộ thông tin kinh doanh nội bộ nếu không mã hóa phức tạp.

### Phương án 3: Cryptographic Hash Chain Ledger [CHỌN]
* Ưu điểm: Đạt điểm tối đa về hiệu quả kỹ thuật và kinh tế; chống giả mạo toán học tuyệt đối; dễ dàng kiểm toán; chi phí vận hành 0 đồng.
* Nhược điểm: Cần xây dựng thêm module tính toán hash chain và giao diện xác thực chứng chỉ số phía client.
