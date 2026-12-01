# ADR-006: Bảo mật Lệnh Điều khiển Van bằng Ký số và Chống Tấn công Phát lại

* **Trạng thái (Status):** Accepted
* **Ngày quyết định (Date):** 2026-11-18
* **Người quyết định (Deciders):** Kiến trúc sư Hệ thống AgriSense
* **Liên kết Thuộc tính Chất lượng (QAS):** [QAS-03 (Security & Trust)](../docs/M1-architectural-drivers.md)

---

## 1. Bối cảnh và Vấn đề (Context)
Cơ cấu chấp hành của hệ thống AgriSense bao gồm các van điện từ cao áp và máy bơm công suất lớn. Nếu kẻ tấn công (hoặc người dùng trái phép) phát tán các lệnh điều khiển giả mạo (Rogue Commands) hoặc bắt gói tin mở van hợp lệ lúc 8h sáng rồi phát lại (Replay Attack) vào ban đêm, nông trại sẽ bị ngập úng, cháy máy bơm hoặc thất thoát hàng triệu lít nước tưới.
Hệ thống đòi hỏi một cơ chế bảo vệ Zero-Trust ở tầng ứng dụng, đảm bảo:
1. 100% lệnh điều khiển phải xuất phát từ máy chủ xác thực hợp pháp của AgriSense.
2. Không thể can thiệp sửa đổi nội dung lệnh trên đường truyền (Tamper-proof).
3. Không thể bắt lại lệnh cũ để tái sử dụng (Replay-proof).

---

## 2. Các Yếu tố Thúc đẩy Quyết định (Decision Drivers)
1. **Chống Tấn công Phát lại (Anti-Replay Defense - QAS-03):** Loại trừ 100% nguy cơ replay attack.
2. **Toàn vẹn Dữ liệu Lệnh (Command Integrity - QAS-03):** Phát hiện ngay lập tức nếu kẻ xấu sửa đổi thời lượng tưới hoặc mã van.
3. **Hiệu năng Xác thực tại Biên (Verification Latency):** Thời gian kiểm tra chữ ký tại Gateway phải < 50 ms.
4. **Không Đòi hỏi Đồng bộ Thời gian Tuyệt đối:** Chấp nhận độ lệch giờ nhỏ giữa Cloud và Gateway ngoài đồng ruộng (± 300 giây).

---

## 3. Các Phương án Xem xét (Considered Options)
* **Phương án 1 (Chỉ dựa vào Bảo mật Kênh truyền TLS/mTLS):** Giả định kênh TLS là an toàn tuyệt đối, bản tin điều khiển bên trong gửi dạng raw JSON không ký.
* **Phương án 2 (JWT HS256 / HMAC-SHA256 hoặc JWT Bất đối xứng EdDSA/RS256):** Đóng gói lệnh dưới dạng JSON Web Token (JWT) có chữ ký số.
* **Phương án 3 (Ký số Bất đối xứng Ed25519 kết hợp Timestamp Window, Nonce Cache & Command TTL) [CHỌN]:** Cloud ký lệnh bằng Private Key, Gateway xác thực bằng Public Key kết hợp cơ chế kiểm soát Nonce trượt 15 phút, cửa sổ Timestamp ±300s và TTL 900s.

---

## 4. Quyết định (Decision Outcome)
**Chọn Phương án 3: Ký số lệnh điều khiển bằng Ed25519 kết hợp Cửa sổ Thời gian 300s và Bộ đệm Nonce tại Edge Gateway.**

### Lý do kỹ thuật:
- **Nguyên tắc Khóa Bất đối xứng (Asymmetric Cryptography):** Gateway chỉ cần lưu trữ **Public Key** của Cloud để xác thực chữ ký. Ngay cả khi kẻ trộm đột nhập vào nông trại tháo thẻ nhớ Gateway ra đọc mã nguồn, chúng cũng **không thể lấy được Private Key** để làm giả lệnh điều khiển van.
- **Cơ chế Chống Phát lại Đa tầng (Anti-Replay Mechanism):**
  1. *Cửa sổ Timestamp:* Lệnh chỉ có hiệu lực trong vòng |t_edge - t_cmd| ≤ 300 giây. Toàn bộ các gói tin phát lại sau 5 phút đều bị từ chối ngay từ bước 1.
  2. *Bộ nhớ đệm Nonce (Sliding Window Nonce Cache):* Mỗi lệnh mang một chuỗi ngẫu nhiên duy nhất `nonce` (UUID/Random 64-bit). Gateway lưu các `nonce` đã nhận trong vòng 15 phút vào bộ nhớ RAM. Nếu gặp lại `nonce` cũ → Hủy lệnh và ghi log cảnh báo tấn công.

### Hệ quả (Consequences):
* **Tích cực (Positive):**
  - Chặn 100% (0/500 tấn công lọt) các lệnh giả mạo và lệnh phát lại (kiểm chứng qua `tests/qa/qa_security.py`).
  - An toàn ngay cả khi Gateway bị xâm nhập vật lý (do Gateway không chứa Private Key).
* **Tiêu cực & Đánh đổi (Negative / Trade-offs):**
  - Tăng kích thước payload của lệnh điều khiển thêm ≈ 120 bytes (chứa nonce, timestamp và signature).
  - Yêu cầu Gateway phải có đồng hồ tương đối chính xác (đồng bộ qua NTP định kỳ hoặc đồng hồ RTC phần cứng).

---

## 5. Đánh giá Ưu và Nhược điểm các Phương án

### Phương án 1: Chỉ dựa vào mTLS
* Ưu điểm: Đơn giản, không tốn tài nguyên ký thêm ở tầng ứng dụng.
* Nhược điểm: Không bảo vệ được nếu kẻ tấn công chiếm được token của một service trung gian trong nội bộ Cloud; không có cơ chế chống Replay ở cấp độ ứng dụng.

### Phương án 2: Sử dụng JWT (HS256/HMAC hoặc JWT Bất đối xứng EdDSA/RS256)
* Ưu điểm: Định dạng chuẩn hóa công nghiệp, hỗ trợ trường hạn dùng `exp` tích hợp sẵn, thư viện JWT phong phú.
* Nhược điểm (Lý do loại): 
  - *Nếu dùng ký đối xứng (HS256 / HMAC):* Bắt buộc phải lưu khóa bí mật (Secret Key / PSK) trực tiếp trên Gateway ngoài ruộng. Nếu kẻ trộm can thiệp phần cứng Gateway lấy được khóa này, chúng có thể tự do phát hành lệnh mở van tùy ý.
  - *Nếu dùng ký bất đối xứng (EdDSA / RS256):* Dù khắc phục được rủi ro lộ khóa bí mật, JWT vẫn bị loại vì cơ chế thời hạn mặc định `exp` không giải quyết được tấn công phát lại (Replay Attack) trong cửa sổ hiệu lực (trong 5–15 phút còn hạn, kẻ tấn công vẫn phát lại lệnh mở van được nhiều lần). Để chặn replay, Gateway vẫn bắt buộc phải tự duy trì bảng băm Nonce Cache + Timestamp Window riêng biệt; ngoài ra cấu trúc đóng gói Base64URL của JWT tạo thêm overhead kích thước header/claims không cần thiết trên đường truyền 4G/NB-IoT hạn hẹp. Do đó, việc áp dụng chữ ký raw Ed25519 trực tiếp trên payload JSON nhỏ gọn, chuẩn xác và tối ưu hơn nhiều.

### Phương án 3: Ed25519 + Timestamp Window + Nonce Cache [CHỌN]
* Ưu điểm: Bảo vệ an ninh cấp độ cao nhất; Public Key trên Gateway an toàn tuyệt đối trước nguy cơ can thiệp vật lý; triệt tiêu hoàn toàn Replay Attack.
* Nhược điểm: Gateway tốn thêm một lượng nhỏ RAM (≈ 2 MB) để duy trì danh sách Nonce trong 15 phút.
