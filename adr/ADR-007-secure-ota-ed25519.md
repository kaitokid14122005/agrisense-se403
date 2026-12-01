# ADR-007: Cập nhật Phần mềm Từ xa An toàn (Secure OTA via Ed25519 & Dual A/B Partition)

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-03 (Security & Trust)](../docs/M1-architectural-drivers.md), [QAS-01 (Availability / Resilience)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Hệ thống AgriSense gồm hàng trăm Edge Gateway phân tán tại nhiều tỉnh thành. Khi có tính năng mới hoặc bản vá lỗ hổng bảo mật, việc cử kỹ thuật viên đến từng nông trại để cắm thẻ nạp thủ công là bất khả thi về mặt chi phí.
Quá trình cập nhật phần mềm từ xa (Firmware Over-The-Air - FOTA) đối mặt với hai rủi ro sống còn:
1. **Rủi ro An ninh (Security Risk):** Kẻ tấn công có thể giả mạo máy chủ cập nhật để bơm mã độc vào firmware, biến gateway thành botnet tấn công từ chối dịch vụ.
2. **Rủi ro Treo thiết bị (Bricking Risk):** Nếu đang nạp firmware mà bị mất điện đột ngột hoặc bản build mới bị lỗi Kernel Panic, Gateway sẽ bị "treo cứng" và không thể khởi động lại được, làm tê liệt toàn bộ hệ thống tưới của nông trại.

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Xác thực Nguồn gốc Firmware (Origin Authenticity - QAS-03):** Đảm bảo 100% firmware nạp vào thiết bị phải do chính đội ngũ kỹ sư AgriSense phát hành.
2. **Khả năng Phục hồi Tự động (Fail-safe Rollback - QAS-01):** Nếu bản cập nhật bị lỗi, hệ thống phải tự động quay về phiên bản cũ an toàn mà không cần con người can thiệp.
3. **Hiệu năng & Kích thước Chữ ký (Signature Footprint):** Kích thước chữ ký nhỏ gọn, thuật toán tính toán nhanh trên vi xử lý nhúng.

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Cập nhật Đơn phân vùng chỉ kiểm tra Checksum MD5/SHA-256):** Ghi đè trực tiếp firmware lên phân vùng đang chạy, chỉ so khớp mã băm SHA-256.
* **Phương án 2 (Ký số RSA-2048 trên Đơn phân vùng):** Ký số bằng RSA, ghi đè trực tiếp lên hệ điều hành.
* **Phương án 3 (Ký số Ed25519 kết hợp Kiến trúc Phân vùng Kép Dual A/B Partition & Watchdog) [CHỌN]:** Ký số bằng đường cong EdDSA, nạp vào phân vùng dự phòng và kiểm soát boot bằng Hardware Watchdog.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Triển khai Secure OTA sử dụng Ký số Ed25519 kết hợp Cơ chế Phân vùng Kép (Dual A/B Partitioning) và Hardware Watchdog 180s.**

### Lý do kỹ thuật:
- **Ký số Ed25519:** Khóa công khai chỉ 32 bytes, chữ ký chỉ 64 bytes. Thuật toán Ed25519 có tốc độ xác thực nhanh gấp 4 lần so với RSA-2048 và miễn nhiễm hoàn toàn với các kỹ thuật tấn công Side-channel timing attacks.
- **Cơ chế Phân vùng Kép (Dual A/B Boot):**
  - Gateway luôn duy trì 2 phân vùng hệ thống độc lập: **Partition A (Active)** và **Partition B (Inactive)**.
  - Khi cập nhật, tệp binary mới được ghi vào Partition B (phân vùng đang ngủ). Quá trình ghi hoàn toàn không ảnh hưởng tới hoạt động tưới tiêu đang diễn ra trên Partition A.
  - Sau khi ghi xong, Bootloader đánh dấu thử khởi động vào Partition B kèm kích hoạt **Hardware Watchdog Timer (180 giây)**.
  - Nếu hệ thống khởi động lên Partition B và chạy bộ tự kiểm tra (Self-test) thành công trong 180s → Hủy Watchdog và chuyển Partition B thành Active vĩnh viễn.
  - Nếu bản build bị lỗi sập nguồn, treo đĩa hoặc Kernel Panic → Watchdog hết giờ sẽ tự động kích hoạt khởi động lại và Bootloader tự động **quay lui (Rollback) về Partition A** an toàn.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Chống 100% mã độc giả mạo firmware (nhờ khóa Private Key lưu trữ bảo mật trong Cloud KMS).
  - Triệt tiêu 100% nguy cơ bị brick thiết bị ngoài đồng ruộng.
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Đòi hỏi dung lượng bộ nhớ thẻ nhớ eMMC/microSD trên Gateway phải tăng gấp đôi (để chứa đồng thời 2 phân vùng A và B).
  - Đánh đổi hoàn toàn xứng đáng với mức giá rẻ của thẻ nhớ 16GB/32GB hiện nay.

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Checksum đơn thuần (SHA-256)
* Ưu điểm: Đơn giản, không cần cấu trúc phân vùng phức tạp.
* Nhược điểm: Chỉ chống được lỗi truyền dẫn mạng; không chống được kẻ tấn công mạo danh máy chủ (vì kẻ xấu có thể tự sinh mã băm SHA-256 khớp với file mã độc); nếu mất điện khi đang ghi đè, thiết bị bị brick hoàn toàn.

### Phương án 2: RSA-2048 đơn phân vùng
* Ưu điểm: Có chữ ký số chống giả mạo.
* Nhược điểm: Vẫn bị nguy cơ brick thiết bị nếu bản cập nhật bị crash lúc boot hoặc mất điện khi đang nạp đè phân vùng duy nhất.

### Phương án 3: Ed25519 + Dual A/B Partition [CHỌN]
* Ưu điểm: Đạt điểm tuyệt đối về An toàn (Security) và Tính sẵn sàng (Availability); cập nhật mượt mà không làm gián đoạn việc tưới.
* Nhược điểm: Phức tạp trong cấu hình U-Boot / GRUB ban đầu.
