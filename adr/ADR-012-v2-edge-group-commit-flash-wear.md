# ADR-012: Cơ Chế Group Commit & In-Memory WAL Ring Buffer Giảm Hao Mòn Flash Tại Edge Gateway (AgriSense v2)

* **Trạng thái:** Approved (Đã phê duyệt cho v2)
* **Ngày quyết định:** 19/11/2026
* **Người quyết định:** Nhóm Kiến trúc sư AgriSense SE-403
* **Kế thừa / Sửa đổi:** Sửa đổi [ADR-002](ADR-002-edge-rule-engine-sqlite-wal.md)
* **Liên kết QAS:** QAS-01 (Availability / Resilience), QAS-02A (Scalability — Ingestion)

---

## 1. Bối Cảnh (Context)

Ở phiên bản v1, Edge Gateway dùng SQLite WAL ghi đĩa tức thời cho từng bản tin cảm biến đến (`insert_telemetry` đơn lẻ). Tại quy mô 1.000 cảm biến gửi định kỳ 30 giây, Gateway phải thực hiện ≈ 2.000 write operations/phút kèm lời gọi `fsync()`. Ở môi trường nhiệt đới nóng ẩm ngoài trời (35°C-45°C), tần suất ghi đĩa liên tục này làm mòn các cell nhớ Flash của thẻ microSD/eMMC trong vòng 6–12 tháng. Ngoài ra, tốc độ xả đệm sau khi có mạng lại bị kìm hãm ở mức ~ 120 msg/s.

## 2. Tiêu Chí Quyết Định (Decision Drivers)

1. **Kéo dài tuổi thọ phần cứng Gateway:** Giảm tối thiểu 90% số chu kỳ ghi (write cycles) xuống chip nhớ Flash.
2. **Tăng tốc độ xả đệm:** Nâng tốc độ replay sau khi mạng phục hồi lên > 1.000 msg/s.
3. **An toàn dữ liệu khi mất nguồn:** Không bị mất quá 5 giây dữ liệu nếu Gateway mất điện đột ngột.

## 3. Các Phương Án Xem Xét (Options Considered)

- **Phương án 1:** Giữ nguyên ghi đĩa tức thời và thay thế thẻ nhớ công nghiệp SLC đắt tiền.
- **Phương án 2:** Sử dụng cơ chế **In-Memory Ring Buffer kết hợp Group Commit**: Lưu dữ liệu tạm thời trên RAM; chỉ xả hàng loạt xuống SQLite WAL mỗi 5 giây hoặc khi đủ 100 bản tin. Tích hợp mạch giám sát nguồn UPS (Power-loss detector) để lập tức flush RAM xuống đĩa khi sụt áp.
- **Phương án 3:** Bỏ lưu trữ đệm tại Gateway, chỉ dùng RAM buffer và chấp nhận mất dữ liệu nếu cạn RAM.

## 4. Quyết Định Kiến Trúc (Decision)

Chọn **Phương án 2: In-Memory Ring Buffer + Group Commit + Adaptive Replay Rate**:
- Dữ liệu cảm biến đẩy vào bộ nhớ vòng RAM Ring Buffer (dung lượng 10.000 slots ≈ 5 MB).
- Một tiến trình nền (Flush Daemon) thực hiện **Group Commit** ghi cả lô vào SQLite WAL định kỳ mỗi 5 giây hoặc khi bộ đệm đạt 80% dung lượng.
- Khi mạng WAN phục hồi, áp dụng **Adaptive Replay Rate**: Tự động đo độ trễ RTT đường truyền 4G; nếu RTT < 80 ms thì đẩy lô lớn (250 msg/lô); nếu mạng nghẽn (RTT > 300 ms), tự động hạ tốc độ xả để không làm nghẽn kênh điều khiển van.

## 5. Hệ Quả & Đánh Đổi (Consequences)

### Tích cực (+):
- **Bảo vệ phần cứng:** Giảm số lần ghi đĩa từ 2.000 ops/phút xuống còn 12 ops/phút (giảm 99.4%), kéo dài tuổi thọ thẻ nhớ lên trên 5 năm.
- **Tốc độ xả đệm vượt bậc:** Xả lô theo transaction lớn nâng throughput replay từ 120 msg/s lên > 2.000 msg/s.

### Tiêu cực / Đánh đổi (-):
- **Rủi ro mất dữ liệu nhỏ khi mất điện:** Nếu Gateway bị cắt nguồn bất ngờ và không có pin dự phòng UPS, tối đa 5 giây dữ liệu trong RAM chưa kịp ghi xuống đĩa có thể bị mất. Đánh đổi này được chấp nhận vì dữ liệu cảm biến nông nghiệp có tính chu kỳ liên tục, mất 5 giây không ảnh hưởng tới cây trồng.
